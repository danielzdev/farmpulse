"""Ingest Lambda: called by the IoT rule once per sensor reading.

Stores the reading in DynamoDB, checks it against the safe ranges, and sends
one SNS alert when a sensor goes out of range (and one when it recovers).
"""
import json
import os
import time
from decimal import Decimal

import boto3

READINGS_TABLE = os.environ["READINGS_TABLE"]
STATE_TABLE = os.environ["STATE_TABLE"]
TOPIC_ARN = os.environ["TOPIC_ARN"]
TTL_DAYS = int(os.environ.get("TTL_DAYS", "7"))
RANGES = {
    "temperature": (float(os.environ["TEMP_MIN"]), float(os.environ["TEMP_MAX"])),
    "soilMoisture": (float(os.environ["MOISTURE_MIN"]), float(os.environ["MOISTURE_MAX"])),
}
UNITS = {"temperature": "°C", "soilMoisture": "%"}

dynamodb = boto3.resource("dynamodb")
readings = dynamodb.Table(READINGS_TABLE)
state = dynamodb.Table(STATE_TABLE)
sns = boto3.client("sns")


def check_ranges(reading, ranges=RANGES):
    """Return a list of human-readable problems; empty means all values are safe."""
    problems = []
    for field, (low, high) in ranges.items():
        value = reading[field]
        if value < low:
            problems.append(f"{field} {value}{UNITS[field]} is below {low}{UNITS[field]}")
        elif value > high:
            problems.append(f"{field} {value}{UNITS[field]} is above {high}{UNITS[field]}")
    return problems


def parse(event):
    """Validate the MQTT payload and return a clean reading dict."""
    sensor_id = event.get("sensorId")
    if not isinstance(sensor_id, str) or not sensor_id:
        raise ValueError("sensorId is missing")
    reading = {
        "sensorId": sensor_id,
        "temperature": float(event["temperature"]),
        "soilMoisture": float(event["soilMoisture"]),
        "brokerTs": int(event["brokerTs"]),
    }
    reading["ts"] = int(event.get("sentTs") or reading["brokerTs"])
    if event.get("runId"):
        reading["runId"] = str(event["runId"])
    return reading


def handler(event, context):
    start_ms = int(time.time() * 1000)
    try:
        reading = parse(event)
    except (KeyError, TypeError, ValueError) as err:
        print(json.dumps({"level": "WARN", "msg": "bad reading dropped", "error": str(err)}))
        return {"stored": False}

    problems = check_ranges(reading)
    status = "ALERT" if problems else "OK"

    item = {k: Decimal(str(v)) if isinstance(v, float) else v for k, v in reading.items()}
    item["status"] = status
    item["expiresAt"] = int(time.time()) + TTL_DAYS * 86400
    readings.put_item(Item=item)

    # Remember the last status per sensor so we alert on the change, not on every reading.
    old = state.update_item(
        Key={"sensorId": reading["sensorId"]},
        UpdateExpression="SET lastStatus = :s, lastTs = :t, temperature = :temp, soilMoisture = :m",
        ExpressionAttributeValues={
            ":s": status,
            ":t": reading["ts"],
            ":temp": item["temperature"],
            ":m": item["soilMoisture"],
        },
        ReturnValues="UPDATED_OLD",
    ).get("Attributes", {})
    previous = old.get("lastStatus", "OK")

    if status != previous:
        sensor = reading["sensorId"]
        if status == "ALERT":
            subject = f"FarmPulse alert: {sensor} out of safe range"
            body = f"Sensor {sensor} needs attention:\n- " + "\n- ".join(problems)
        else:
            subject = f"FarmPulse: {sensor} back to normal"
            body = f"Sensor {sensor} is back inside its safe ranges."
        sns.publish(TopicArn=TOPIC_ARN, Subject=subject, Message=body)

    done_ms = int(time.time() * 1000)
    # One line per reading; the experiment reads these from CloudWatch Logs.
    print(json.dumps({
        "metric": "ingest",
        "sensorId": reading["sensorId"],
        "runId": reading.get("runId"),
        "sentTs": reading["ts"],
        "brokerTs": reading["brokerTs"],
        "startTs": start_ms,
        "doneTs": done_ms,
        "status": status,
    }))
    return {"stored": True, "status": status}
