import os
import unittest
import numpy as np
import pandas as pd

from src import flights
from src.flights import cleanData, extractFlightData, loadData, loadToDatabase, transformData


class TestFlightETL(unittest.TestCase):
    def testMissingCredentialsRaisesError(self):
        originalDir = flights.SCRIPT_DIR
        flights.SCRIPT_DIR = "/non_existent_folder"

        with self.assertRaises(FileNotFoundError):
            extractFlightData()

        flights.SCRIPT_DIR = originalDir

    def testLoadDataMissingFile(self):
        result = loadData("non_existent_file.csv")
        self.assertIsNone(result)

    def testLoadDataValidCsv(self):
        testCSV = "temp_test_flights.csv"
        with open(testCSV, mode="w", encoding="utf-8") as f:
            f.write("callsign,originAirport\nRYR123,EIDW\n")

        df = loadData(testCSV)
        os.remove(testCSV)

        self.assertIsNotNone(df)
        self.assertEqual(len(df), 1)
        self.assertEqual(df.iloc[0]["callsign"], "RYR123")

    # Test data cleaning: duplicates and whitespace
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

def t():
    unittest.main(argv=["ignored"], exit=False, buffer=True)

if __name__ == "__main__":
    t()