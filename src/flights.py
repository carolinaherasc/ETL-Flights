# https://openskynetwork.github.io/opensky-api/python.html

import time
import csv
import os
from opensky_api import OpenSkyApi, TokenManager
import pandas as pd
import numpy as np
from sqlalchemy import create_engine, text

# Directory path constants
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")


# ETL configuration constants
AIRPORT="EIDW"
HOURS_BACK=2
DUBLIN_AIRLINES = {
    "RYR": "Ryanair",
    "EIN": "Aer Lingus",
    "REA": "Emerald Airlines",
    "EZY": "easyJet",
    "BAW": "British Airways",
    "AFR": "Air France",
    "AAL": "American Airlines",
    "BCS": "European Air Transport / DHL",
    "CFE": "BA CityFlyer",
    "CHH": "Hainan Airlines",
    "DAL": "Delta Air Lines",
    "DLH": "Lufthansa",
    "EAI": "Emerald Airlines",
    "ETD": "Etihad Airways",
    "FDX": "FedEx Express",
    "FPO": "ASL Airlines France",
    "IBS": "Iberia Express",
    "KLM": "KLM Royal Dutch Airlines",
    "LGL": "Luxair",
    "LHX": "Lufthansa Cargo",
    "MSR": "EgyptAir",
    "NJE": "NetJets Europe",
    "QTR": "Qatar Airways",
    "SAS": "Scandinavian Airlines",
    "SWR": "Swiss International Air Lines",
    "THY": "Turkish Airlines",
    "TVF": "Transavia France",
    "UAE": "Emirates",
    "UAL": "United Airlines",
    "UPS": "UPS Airlines"
}
RAW_CSV = "dublinFlightsRaw.csv"



def extractFlightData(airportIcao=AIRPORT, hoursBack=HOURS_BACK, outputCsv=RAW_CSV):
    """Extracts arrivals and departures from OpenSky API and save raw records to CSV.
    Parameters:
        airportIcao (str): ICAO code of the target airport (Dublin).
        hoursBack (int): Look back time window in hours from the current time.
        outputCsv (str): Filename for the raw CSV output saved inside DATA_DIR.

    Returns:
        str: File path to the generated raw CSV file.

    Raises:
        FileNotFoundError: If credentials.json is not found in SCRIPT_DIR.
    """
    credentialsPath = os.path.join(SCRIPT_DIR, "credentials.json")

    outputPath = os.path.join(DATA_DIR, outputCsv)

    if not os.path.exists(credentialsPath):
        raise FileNotFoundError(f"Missing '{credentialsPath}'. Ensure the credentials file is located in the working directory.")

    os.makedirs(DATA_DIR, exist_ok=True)

    tokenMgr = TokenManager.from_json_file(credentialsPath)
    api = OpenSkyApi(token_manager=tokenMgr)

    # OpenSky: not exceed 1 UTC calendar day
    endTime = int(time.time())
    beginTime = endTime - (hoursBack * 3600)

    arrivals = api.get_arrivals_by_airport(airportIcao, beginTime, endTime)
    departures = api.get_departures_by_airport(airportIcao, beginTime, endTime)

    fieldNames = [
        "flightType",
        "callsign",
        "icao24",
        "originAirport",
        "destinationAirport",
        "departureUnix",
        "arrivalUnix",
        "originHorizDistance",
        "originVertDistance",
        "destinationHorizDistance",
        "destinationVertDistance"
    ]

    with open(outputPath, mode="w", newline="", encoding="utf-8") as csvFile:
        writer = csv.DictWriter(csvFile, fieldnames=fieldNames)
        writer.writeheader()

        for flightType, flights in [("Arrival", arrivals), ("Departure", departures)]:
            if flights:
                for flight in flights:
                    writer.writerow({
                        "flightType": flightType,
                        "callsign": flight.callsign,
                        "icao24": flight.icao24,
                        "originAirport": flight.estDepartureAirport,
                        "destinationAirport": flight.estArrivalAirport,
                        "departureUnix": flight.firstSeen,
                        "arrivalUnix": flight.lastSeen,
                        "originHorizDistance": flight.estDepartureAirportHorizDistance,
                        "originVertDistance": flight.estDepartureAirportVertDistance,
                        "destinationHorizDistance": flight.estArrivalAirportHorizDistance,
                        "destinationVertDistance": flight.estArrivalAirportVertDistance
                    })

    return outputPath



def loadData(filePath):
    """Loads raw flight records from a CSV file into a DataFrame.

    Parameters:
        filePath (str): Path to the raw CSV file to read.

    Returns:
        pd.DataFrame: DataFrame containing the raw flight data.

    Raises:
        FileNotFoundError: If the specified CSV file does not exist.
    """
    if not os.path.exists(filePath):
        raise FileNotFoundError(f"File '{filePath}' not found.")
    df = pd.read_csv(filePath)
    return df



def cleanData(df):
    """Cleans raw flight records.

    Parameters:
        df (DataFrame): Raw flight DataFrame.

    Returns:
        DataFrame: Cleaned DataFrame
    """
    #Remove duplicates
    df = df.drop_duplicates()

    #Standardize and clean Callsign
    df["callsign"] = df["callsign"].astype(str).str.strip()
    df["callsign"] = df["callsign"].replace([""], "UNKNOWN")

    # Fill missing airport information
    df["originAirport"] = df["originAirport"].fillna("UNKNOWN")
    df["destinationAirport"] = df["destinationAirport"].fillna("UNKNOWN")

    #Replace missing distance
    distanceCols = ["originHorizDistance","originVertDistance","destinationHorizDistance","destinationVertDistance"]

    for col in distanceCols:
        if col in df.columns:
            df[col] = df[col].fillna(0.0)

    #Filter out invalid flight records
    validFlights = df["arrivalUnix"] > df["departureUnix"]
    df = df[validFlights]

    return df



def transformData(df):
    """Enriches cleaned flight records

    Parameters:
        df (DataFrame): Cleaned flight DataFrame.

    Returns:
        DataFrame: Transformed DataFrame ready for PostgreSQL ingestion.
    """
    #Dates and Times
    df["departureTime"] = pd.to_datetime(df["departureUnix"], unit='s')
    df["arrivalTime"] = pd.to_datetime(df["arrivalUnix"], unit='s')
    df["departureHour"] = df["departureTime"].dt.hour
    df["dayOfWeek"] = df["arrivalTime"].dt.day_name()

    #Identifying weekend flights (Saturday = 5, Sunday = 6)
    df["isWeekend"] = np.where(df["arrivalTime"].dt.day_of_week >= 5, "Weekend", "Weekday")

    #Flight duration and convert horizontal distances to kilometers
    df["durationMinutes"] = (df["arrivalUnix"] - df["departureUnix"]) / 60
    df["durationMinutes"] = df["durationMinutes"].round(2)

    df["originDistanceKm"] = (df["originHorizDistance"] / 1000).round(2)
    df["destDistanceKm"] = (df["destinationHorizDistance"] / 1000).round(2)

    #Categorization of flights based on duration
    df["flightCategory"] = np.where(df["durationMinutes"] < 180, "Short-Range",
                                    np.where(df["durationMinutes"] < 360, "Medium-Range", "Long-Range"))

    #Set time of day based on departure hour
    df["timeOfDay"] = np.where((df["departureHour"] >= 5) & (df["departureHour"] < 12), "Morning",
                               np.where((df["departureHour"] >= 12) & (df["departureHour"] < 17), "Afternoon",
                                        np.where((df["departureHour"] >= 17) & (df["departureHour"] < 22), "Evening", "Night")))

    #If both airports start with EI (Ireland) it is domestic
    df["flightScope"] = np.where((df["originAirport"].str.startswith("EI", na=False)) &
                                 (df["destinationAirport"].str.startswith("EI", na=False)),"Domestic", "International")

    #Get airline code from the first 3 letters of the callsign
    df["airlineCode"] = df["callsign"].str[:3]

    #Map codes to the actual airline names
    df["airlineName"] = df["airlineCode"].map(DUBLIN_AIRLINES).fillna("Other/Unknown")

    finalCols = [
        "flightType", "callsign", "airlineName", "icao24",
        "originAirport", "destinationAirport", "flightScope",
        "departureTime", "arrivalTime", "timeOfDay", "dayOfWeek", "isWeekend",
        "durationMinutes", "flightCategory",
        "originDistanceKm", "destDistanceKm"
    ]

    return df[finalCols]



def loadToDatabase(df, tableName="flights"):
    """Appends transformed flight records to PostgreSQL and checks for deduplication.

    Parameters:
        df (pd.DataFrame): Transformed flight DataFrame matching the database schema.
        tableName (str): Target PostgreSQL table named "flights".
    """
    db_url = "postgresql+psycopg2://postgres:carolina@localhost:5432/dublin_flights"
    engine = create_engine(db_url)

    df.to_sql(tableName, engine, if_exists="append", index=False)

    with engine.begin() as conn:
        conn.execute(text(f"""
            DELETE FROM {tableName}
            WHERE ctid NOT IN (
                SELECT MIN(ctid)
                FROM {tableName}
                GROUP BY "callsign", "departureTime", "originAirport", "destinationAirport"
            );
        """))



if __name__ == "__main__":
    rawFile = extractFlightData(hoursBack=HOURS_BACK)
    rawDf = loadData(rawFile)

    if not rawDf.empty:
        cleanDf = cleanData(rawDf)
        if not cleanDf.empty:
            transformDf = transformData(cleanDf)
            loadToDatabase(transformDf)