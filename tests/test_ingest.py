"""Unit tests for the ingest Lambda's range check and payload parsing (no AWS calls)."""
import importlib.util
import os
import pathlib
import unittest

os.environ.update({
    "AWS_DEFAULT_REGION": "us-east-2",
    "AWS_ACCESS_KEY_ID": "test", "AWS_SECRET_ACCESS_KEY": "test",
    "READINGS_TABLE": "t", "STATE_TABLE": "s", "TOPIC_ARN": "arn:aws:sns:us-east-2:0:x",
    "TEMP_MIN": "59", "TEMP_MAX": "90", "MOISTURE_MIN": "30", "MOISTURE_MAX": "60",
})
spec = importlib.util.spec_from_file_location(
    "ingest", pathlib.Path(__file__).parents[1] / "lambdas" / "ingest" / "app.py")
ingest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ingest)


class CheckRanges(unittest.TestCase):
    def test_safe_values(self):
        self.assertEqual(ingest.check_ranges({"temperature": 75, "soilMoisture": 45}), [])

    def test_limits_are_safe(self):
        self.assertEqual(ingest.check_ranges({"temperature": 90, "soilMoisture": 30}), [])

    def test_too_hot(self):
        problems = ingest.check_ranges({"temperature": 100.4, "soilMoisture": 45})
        self.assertEqual(len(problems), 1)
        self.assertIn("above 90", problems[0])
        self.assertIn("°F", problems[0])

    def test_too_dry_and_too_cold(self):
        self.assertEqual(len(ingest.check_ranges({"temperature": 50, "soilMoisture": 20})), 2)


class Parse(unittest.TestCase):
    def test_valid(self):
        r = ingest.parse({"sensorId": "greenhouse-1", "temperature": "75.5",
                          "soilMoisture": 40, "brokerTs": 1000, "sentTs": 990})
        self.assertEqual(r["ts"], 990)
        self.assertEqual(r["temperature"], 75.5)

    def test_falls_back_to_broker_time(self):
        r = ingest.parse({"sensorId": "a", "temperature": 1, "soilMoisture": 2, "brokerTs": 1000})
        self.assertEqual(r["ts"], 1000)

    def test_missing_sensor(self):
        with self.assertRaises(ValueError):
            ingest.parse({"temperature": 1, "soilMoisture": 2, "brokerTs": 1})

    def test_missing_value(self):
        with self.assertRaises(KeyError):
            ingest.parse({"sensorId": "a", "soilMoisture": 2, "brokerTs": 1})


if __name__ == "__main__":
    unittest.main()
