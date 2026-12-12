import os
import unittest
import numpy as np
import pandas as pd
from sqlalchemy import create_engine, text

from src import flights
from src.flights import cleanData, extractFlightData, loadData, loadToDatabase, transformData


class TestFlightETL(unittest.TestCase):
    #Test data extraction: missing credentials raises FileNotFoundError
    def testMissingCredentialsRaisesError(self):
        originalDir = flights.SCRIPT_DIR
        flights.SCRIPT_DIR = "/non_existent_folder"

        with self.assertRaises(FileNotFoundError):
            extractFlightData()

        flights.SCRIPT_DIR = originalDir

    #Test CSV loading: missing file raises FileNotFoundError
    def testLoadDataMissingFileRaisesError(self):
        with self.assertRaises(FileNotFoundError):
            loadData("non_existent_file.csv")

    #Test CSV loading: valid CSV file loads into DataFrame
    def testLoadDataValidCsv(self):
        testCSV = "temp_test_flights.csv"
        with open(testCSV, mode="w", encoding="utf-8") as f:
            f.write("callsign,originAirport\nRYR123,EIDW\n")

        df = loadData(testCSV)
        os.remove(testCSV)

        self.assertIsNotNone(df)
        self.assertEqual(len(df), 1)
        self.assertEqual(df.iloc[0]["callsign"], "RYR123")

    #Test data cleaning: duplicates and whitespaces
    def testCleanDataRemovesDuplicates(self):
        dfRaw = pd.DataFrame([
            {
                "callsign": "  RYR101  ",
                "originAirport": "EIDW",
                "destinationAirport": "EGLL",
                "departureUnix": 1795255200,
                "arrivalUnix": 1795260600,
                "originHorizDistance": 1000.0,
                "originVertDistance": 100.0,
                "destinationHorizDistance": 2000.0,
                "destinationVertDistance": 200.0,
            },
            {
                "callsign": "  RYR101  ",
                "originAirport": "EIDW",
                "destinationAirport": "EGLL",
                "departureUnix": 1795255200,
                "arrivalUnix": 1795260600,
                "originHorizDistance": 1000.0,
                "originVertDistance": 100.0,
                "destinationHorizDistance": 2000.0,
                "destinationVertDistance": 200.0,
            },
        ])

        cleaned = cleanData(dfRaw)
        self.assertEqual(len(cleaned), 1)
        self.assertEqual(cleaned.iloc[0]["callsign"], "RYR101")

    # Test data cleaning: invalid times (arrival earlier than departure)
    def testCleanDataFiltersInvalidTimes(self):
        dfRaw = pd.DataFrame([
            {
                "callsign": "RYR101",
                "originAirport": "EIDW",
                "destinationAirport": "EGLL",
                "departureUnix": 1795255200,
                "arrivalUnix": 1795260600,
                "originHorizDistance": 1000.0,
                "originVertDistance": 100.0,
                "destinationHorizDistance": 2000.0,
                "destinationVertDistance": 200.0,
            },
            {
                "callsign": "EIN202",
                "originAirport": "EIDW",
                "destinationAirport": "KJFK",
                "departureUnix": 1795260600,
                "arrivalUnix": 1795255200,
                "originHorizDistance": 500.0,
                "originVertDistance": 50.0,
                "destinationHorizDistance": 500.0,
                "destinationVertDistance": 50.0,
            },
        ])

        cleaned = cleanData(dfRaw)
        self.assertEqual(len(cleaned), 1)
        self.assertEqual(cleaned.iloc[0]["callsign"], "RYR101")

    # Test data cleaning: zero-duration flight
    def testCleanDataFiltersZeroDurationTimes(self):
        dfRaw = pd.DataFrame([
            {
                "callsign": "RYR101",
                "originAirport": "EIDW",
                "destinationAirport": "EGLL",
                "departureUnix": 1795255200,
                "arrivalUnix": 1795260600,
                "originHorizDistance": 1000.0,
                "originVertDistance": 100.0,
                "destinationHorizDistance": 2000.0,
                "destinationVertDistance": 200.0,
            },
            {
                "callsign": "BAW303",
                "originAirport": "EIDW",
                "destinationAirport": "EGLL",
                "departureUnix": 1795255200,
                "arrivalUnix": 1795255200,
                "originHorizDistance": 500.0,
                "originVertDistance": 50.0,
                "destinationHorizDistance": 500.0,
                "destinationVertDistance": 50.0,
            },
        ])

        cleaned = cleanData(dfRaw)
        self.assertEqual(len(cleaned), 1)
        self.assertEqual(cleaned.iloc[0]["callsign"], "RYR101")

    # Test data cleaning: missing values NaN and empty
    def testCleanDataFillsMissingValues(self):
        dfRaw = pd.DataFrame([
            {
                "callsign": "   ",
                "originAirport": np.nan,
                "destinationAirport": None,
                "departureUnix": 1795255200,
                "arrivalUnix": 1795260600,
                "originHorizDistance": np.nan,
                "originVertDistance": np.nan,
                "destinationHorizDistance": np.nan,
                "destinationVertDistance": np.nan,
            }
        ], dtype=object)

        cleaned = cleanData(dfRaw)
        self.assertEqual(cleaned.iloc[0]["callsign"], "UNKNOWN")
        self.assertEqual(cleaned.iloc[0]["originAirport"], "UNKNOWN")
        self.assertEqual(cleaned.iloc[0]["destinationAirport"], "UNKNOWN")
        self.assertEqual(cleaned.iloc[0]["originHorizDistance"], 0.0)
        self.assertEqual(cleaned.iloc[0]["originVertDistance"], 0.0)
        self.assertEqual(cleaned.iloc[0]["destinationHorizDistance"], 0.0)
        self.assertEqual(cleaned.iloc[0]["destinationVertDistance"], 0.0)

    # Test pipeline stability with empty DataFrame (0 flights)
    def testEmptyDataFrame(self):
        dfEmpty = pd.DataFrame(columns=[
            "flightType", "callsign", "icao24",
            "originAirport", "destinationAirport",
            "departureUnix", "arrivalUnix",
            "originHorizDistance", "originVertDistance",
            "destinationHorizDistance", "destinationVertDistance",
        ])

        cleaned = cleanData(dfEmpty)
        transformed = transformData(cleaned)

        self.assertEqual(len(cleaned), 0)
        self.assertEqual(len(transformed), 0)

    # Test data transformations: Domestic, Short-Range, Weekend, Morning
    def testTransformDataDomesticShortRangeFlight(self):
        dfClean = pd.DataFrame([
            {
                "flightType": "Departure",
                "callsign": "RYR45A",
                "icao24": "4ca123",
                "originAirport": "EIDW",
                "destinationAirport": "EICK",
                "departureUnix": 1795255200,  # Saturday 10:00h
                "arrivalUnix": 1795260600,    # Saturday 11:30h (90 min)
                "originHorizDistance": 1500.0,
                "destinationHorizDistance": 3200.0,
            }
        ])

        transformed = transformData(dfClean)

        self.assertEqual(transformed.iloc[0]["airlineName"], "Ryanair")
        self.assertEqual(transformed.iloc[0]["flightScope"], "Domestic")
        self.assertEqual(transformed.iloc[0]["durationMinutes"], 90.0)
        self.assertEqual(transformed.iloc[0]["flightCategory"], "Short-Range")
        self.assertEqual(transformed.iloc[0]["isWeekend"], "Weekend")
        self.assertEqual(transformed.iloc[0]["timeOfDay"], "Morning")
        self.assertEqual(transformed.iloc[0]["originDistanceKm"], 1.5)
        self.assertEqual(transformed.iloc[0]["destDistanceKm"], 3.2)

    # Test data transformations: International, Medium-Range, Weekday, Afternoon
    def testTransformDataInternationalMediumRangeFlight(self):
        dfClean = pd.DataFrame([
            {
                "flightType": "Arrival",
                "callsign": "EIN105",
                "icao24": "4ca456",
                "originAirport": "KJFK",
                "destinationAirport": "EIDW",
                "departureUnix": 1795615200,  # Wednesday 14:00h
                "arrivalUnix": 1795629600,    # Wednesday 18:00h (240 min)
                "originHorizDistance": 5000.0,
                "destinationHorizDistance": 1200.0,
            }
        ])

        transformed = transformData(dfClean)

        self.assertEqual(transformed.iloc[0]["airlineName"], "Aer Lingus")
        self.assertEqual(transformed.iloc[0]["flightScope"], "International")
        self.assertEqual(transformed.iloc[0]["durationMinutes"], 240.0)
        self.assertEqual(transformed.iloc[0]["flightCategory"], "Medium-Range")
        self.assertEqual(transformed.iloc[0]["isWeekend"], "Weekday")
        self.assertEqual(transformed.iloc[0]["timeOfDay"], "Afternoon")

    # Test data transformations: Long-Range, Evening, Unknown airline
    def testTransformDataLongRangeEveningUnknownAirline(self):
        dfClean = pd.DataFrame([
            {
                "flightType": "Departure",
                "callsign": "XYZ777",         # Unmapped airline code
                "icao24": "4ca777",
                "originAirport": "EIDW",
                "destinationAirport": "KLAX",
                "departureUnix": 1795287600,  # 19:00 Evening
                "arrivalUnix": 1795312800,    # +420 min Long-Range
                "originHorizDistance": 2000.0,
                "destinationHorizDistance": 4000.0,
            }
        ])

        transformed = transformData(dfClean)

        self.assertEqual(transformed.iloc[0]["airlineName"], "Other/Unknown")
        self.assertEqual(transformed.iloc[0]["timeOfDay"], "Evening")
        self.assertEqual(transformed.iloc[0]["flightCategory"], "Long-Range")

    # Test data transformations: Night flight
    def testTransformDataNightFlight(self):
        dfClean = pd.DataFrame([
            {
                "flightType": "Arrival",
                "callsign": "RYR888",
                "icao24": "4ca888",
                "originAirport": "LEMD",
                "destinationAirport": "EIDW",
                "departureUnix": 1795226400,  # 02:00 Night
                "arrivalUnix": 1795230000,    # +60 mins
                "originHorizDistance": 1000.0,
                "destinationHorizDistance": 1000.0,
            }
        ])

        transformed = transformData(dfClean)

        self.assertEqual(transformed.iloc[0]["timeOfDay"], "Night")


    # Test output DataFrame schema
    def testTransformDataOutputSchema(self):
        dfClean = pd.DataFrame([
            {
                "flightType": "Arrival",
                "callsign": "RYR101",
                "icao24": "4ca101",
                "originAirport": "LEMD",
                "destinationAirport": "EIDW",
                "departureUnix": 1795255200,
                "arrivalUnix": 1795260600,
                "originHorizDistance": 1000.0,
                "destinationHorizDistance": 1000.0,
            }
        ])

        transformed = transformData(dfClean)
        expectedColumns = [
            "flightType", "callsign", "airlineName", "icao24",
            "originAirport", "destinationAirport", "flightScope",
            "departureTime", "arrivalTime", "timeOfDay", "dayOfWeek", "isWeekend",
            "durationMinutes", "flightCategory",
            "originDistanceKm", "destDistanceKm",
        ]
        self.assertEqual(list(transformed.columns), expectedColumns)

    #Integration test: Python ETL pipeline <-> PostgreSQL-Google Cloud
    #Requires SSH tunnel to be active: ssh -N -L 5432:localhost:5432 34.154.208.197
    def testEndToEndPipelineToPostgreSQL(self):
        # Simulation of duplicate flight records
        sampleRaw = pd.DataFrame([
            {
                "flightType": "Arrival",
                "callsign": "RYR999",
                "icao24": "4ca999",
                "originAirport": "LEMD",
                "destinationAirport": "EIDW",
                "departureUnix": 1795255200,
                "arrivalUnix": 1795264200,
                "originHorizDistance": 1200.0,
                "originVertDistance": 100.0,
                "destinationHorizDistance": 2500.0,
                "destinationVertDistance": 150.0,
            },
            {
                "flightType": "Arrival",
                "callsign": "RYR999",
                "icao24": "4ca999",
                "originAirport": "LEMD",
                "destinationAirport": "EIDW",
                "departureUnix": 1795255200,
                "arrivalUnix": 1795264200,
                "originHorizDistance": 1200.0,
                "originVertDistance": 100.0,
                "destinationHorizDistance": 2500.0,
                "destinationVertDistance": 150.0,
            },
        ])
        #Cleaning (removes duplicates) and business transformations
        cleaned = cleanData(sampleRaw)
        transformed = transformData(cleaned)

        #Connection to PostgreSQL via local SSH tunnel using an isolated test table
        testTable = "test_flights_integration"
        dbURL = "postgresql+psycopg2://postgres:carolina@localhost:5432/dublin_flights"
        engine = create_engine(dbURL)

        #Loading twice to simulate overlapping runs and test SQL deduplication
        loadToDatabase(transformed, tableName=testTable)
        loadToDatabase(transformed, tableName=testTable)

        #Verify persisted data
        with engine.connect() as conn:
            rowCount = conn.execute(text(f"SELECT COUNT(*) FROM {testTable};")).scalar()
            airline = conn.execute(text(f'SELECT "airlineName" FROM {testTable} LIMIT 1;')).scalar()

        #Drop temporary table
        with engine.begin() as conn:
            conn.execute(text(f"DROP TABLE IF EXISTS {testTable};"))

        self.assertEqual(rowCount, 1)
        self.assertEqual(airline, "Ryanair")

#Executes tests
def runTests():
    unittest.main(argv=["ignored"], exit=False)

if __name__ == "__main__":
    runTests()