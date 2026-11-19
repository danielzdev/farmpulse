"""Query Lambda: behind API Gateway, feeds the dashboard.

GET /readings?minutes=15 returns every sensor's latest status and its readings
from the last N minutes, plus the safe ranges for drawing limit lines.
"""
import json
import os
import time
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Key

READINGS_TABLE = os.environ["READINGS_TABLE"]
STATE_TABLE = os.environ["STATE_TABLE"]
MAX_POINTS = 720  # 1 hour at one reading every 5 s
RANGES = {
    "temperature": [float(os.environ["TEMP_MIN"]), float(os.environ["TEMP_MAX"])],
    "soilMoisture": [float(os.environ["MOISTURE_MIN"]), float(os.environ["MOISTURE_MAX"])],
}

dynamodb = boto3.resource("dynamodb")
readings = dynamodb.Table(READINGS_TABLE)
state = dynamodb.Table(STATE_TABLE)


def to_json(value):
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    raise TypeError(f"cannot serialize {type(value)}")


def response(code, body):
    return {
        "statusCode": code,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body, default=to_json),
    }


def handler(event, context):
    params = event.get("queryStringParameters") or {}
    try:
        minutes = min(max(int(params.get("minutes", "15")), 1), 60)
    except ValueError:
        return response(400, {"error": "minutes must be a number from 1 to 60"})
    since = int(time.time() * 1000) - minutes * 60_000

    # The state table has one small row per sensor, so a scan stays cheap.
    sensors = [s for s in state.scan()["Items"] if not s["sensorId"].startswith("exp-")]
    result = []
    for sensor in sorted(sensors, key=lambda s: s["sensorId"]):
        rows = readings.query(
            KeyConditionExpression=Key("sensorId").eq(sensor["sensorId"]) & Key("ts").gte(since),
            ProjectionExpression="ts, temperature, soilMoisture",
            ScanIndexForward=False,
            Limit=MAX_POINTS,
        )["Items"]
        result.append({
            "sensorId": sensor["sensorId"],
            "status": sensor.get("lastStatus", "OK"),
            "readings": list(reversed(rows)),
        })
    return response(200, {"ranges": RANGES, "minutes": minutes, "sensors": result})
