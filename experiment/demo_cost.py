"""Measure what one demo run used on AWS and what it costs at list prices.

Usage: python experiment/demo_cost.py --run 1 --start <epoch ms> --end <epoch ms>

Counts come from AWS itself: Lambda REPORT lines in CloudWatch Logs (calls and
billed time), and CloudWatch metrics for DynamoDB, SNS, API Gateway and Logs.
Prices are the us-east-2 list prices from the AWS Price List API (Nov 2026),
before the free tier. Appends one row to experiment/results/demo_costs.csv.
"""
import argparse
import csv
import re
from datetime import datetime, timezone
from pathlib import Path

import boto3

REGION = "us-east-2"
PRICE = {  # USD per unit, us-east-2 list prices
    "iot_message": 1.00 / 1e6,
    "iot_connect_minute": 0.08 / 1e6,
    "iot_rule": 0.15 / 1e6,
    "iot_action": 0.15 / 1e6,
    "lambda_request": 0.20 / 1e6,
    "lambda_gb_second": 0.0000166667,
    "ddb_write_unit": 0.625 / 1e6,
    "ddb_read_unit": 0.125 / 1e6,
    "sns_publish": 0.50 / 1e6,
    "sns_email": 2.00 / 1e5,
    "api_request": 1.00 / 1e6,
    "s3_get": 0.0004 / 1000,
    "logs_gb": 0.50,
}
RESULTS = Path(__file__).parent / "results" / "demo_costs.csv"

logs = boto3.client("logs", region_name=REGION)
cw = boto3.client("cloudwatch", region_name=REGION)


def lambda_usage(function, start, end):
    """Calls, billed GB-seconds from the function's REPORT lines in the window."""
    calls, gb_s, kwargs = 0, 0.0, {}
    while True:
        page = logs.filter_log_events(logGroupName=f"/aws/lambda/{function}", startTime=start, endTime=end,
                                      filterPattern='"REPORT RequestId"', **kwargs)
        for event in page["events"]:
            billed = re.search(r"Billed Duration: (\d+) ms", event["message"])
            memory = re.search(r"Memory Size: (\d+) MB", event["message"])
            calls += 1
            gb_s += int(billed.group(1)) / 1000 * int(memory.group(1)) / 1024
        if "nextToken" not in page:
            return calls, gb_s
        kwargs = {"nextToken": page["nextToken"]}


def metric_sum(namespace, name, dimensions, start, end):
    """Sum of a CloudWatch metric over whole minutes covering the window."""
    out = cw.get_metric_statistics(
        Namespace=namespace, MetricName=name, Dimensions=[{"Name": k, "Value": v} for k, v in dimensions.items()],
        StartTime=datetime.fromtimestamp(start // 60000 * 60, timezone.utc),
        EndTime=datetime.fromtimestamp((end // 60000 + 1) * 60, timezone.utc),
        Period=60, Statistics=["Sum"])
    return sum(p["Sum"] for p in out["Datapoints"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True)
    parser.add_argument("--start", type=int, required=True)
    parser.add_argument("--end", type=int, required=True)
    parser.add_argument("--page-loads", type=int, default=1, help="dashboard page loads (4 S3 GETs each)")
    parser.add_argument("--api-id", default="7z1190qg2a")
    parser.add_argument("--topic", default="farmpulse-alerts")
    a = parser.parse_args()

    ingest_calls, ingest_gbs = lambda_usage("farmpulse-ingest", a.start, a.end)
    query_calls, query_gbs = lambda_usage("farmpulse-query", a.start, a.end)
    minutes = (a.end - a.start) / 60000
    wcu = sum(metric_sum("AWS/DynamoDB", "ConsumedWriteCapacityUnits", {"TableName": t}, a.start, a.end)
              for t in ("farmpulse-readings", "farmpulse-sensor-state"))
    rcu = sum(metric_sum("AWS/DynamoDB", "ConsumedReadCapacityUnits", {"TableName": t}, a.start, a.end)
              for t in ("farmpulse-readings", "farmpulse-sensor-state"))
    published = metric_sum("AWS/SNS", "NumberOfMessagesPublished", {"TopicName": a.topic}, a.start, a.end)
    emails = metric_sum("AWS/SNS", "NumberOfNotificationsDelivered", {"TopicName": a.topic}, a.start, a.end)
    api = metric_sum("AWS/ApiGateway", "Count", {"ApiId": a.api_id, "Stage": "$default"}, a.start, a.end)
    log_bytes = sum(metric_sum("AWS/Logs", "IncomingBytes", {"LogGroupName": f"/aws/lambda/{f}"}, a.start, a.end)
                    for f in ("farmpulse-ingest", "farmpulse-query"))
    s3_gets = 4 * a.page_loads

    cost = {
        "IoT Core": ingest_calls * (PRICE["iot_message"] + PRICE["iot_rule"] + PRICE["iot_action"])
                    + minutes * PRICE["iot_connect_minute"],
        "Lambda": (ingest_calls + query_calls) * PRICE["lambda_request"] + (ingest_gbs + query_gbs) * PRICE["lambda_gb_second"],
        "DynamoDB": wcu * PRICE["ddb_write_unit"] + rcu * PRICE["ddb_read_unit"],
        "SNS": published * PRICE["sns_publish"] + emails * PRICE["sns_email"],
        "API Gateway": api * PRICE["api_request"],
        "S3": s3_gets * PRICE["s3_get"],
        "CloudWatch Logs": log_bytes / 1e9 * PRICE["logs_gb"],
    }
    row = {"run": a.run, "minutes": round(minutes, 2), "readings": ingest_calls, "ingestGBs": round(ingest_gbs, 4),
           "dashboardCalls": query_calls, "queryGBs": round(query_gbs, 4), "apiRequests": int(api),
           "ddbWriteUnits": wcu, "ddbReadUnits": rcu, "snsPublished": int(published), "emails": int(emails),
           "s3Gets": s3_gets, "logBytes": int(log_bytes)}
    row.update({f"usd {k}": f"{v:.8f}" for k, v in cost.items()})
    row["usd total"] = f"{sum(cost.values()):.8f}"

    new = not RESULTS.exists()
    with open(RESULTS, "a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(row))
        if new:
            writer.writeheader()
        writer.writerow(row)
    for k, v in row.items():
        print(f"{k:>18}: {v}")


if __name__ == "__main__":
    main()
