"""FarmPulse experiment: does the ingest Lambda get faster with more memory?

For each run it sets the ingest Lambda's memory, publishes N readings from
experiment sensors (exp-1 ... exp-5) through IoT Core, then reads the ingest
Lambda's log lines for that run from CloudWatch Logs. Latency per reading is
doneTs - brokerTs: from IoT Core receiving the reading to the reading being
saved and the sensor's status updated. Both times are AWS clocks.

    python experiment/run_experiment.py                     # 128,1024 x 3 runs, 500 readings
    python experiment/run_experiment.py --runs 1 --readings 50   # quick check

Writes experiment/results/raw.csv (one row per reading) and summary.csv.
"""
import argparse
import csv
import json
import math
import sys
import time
from pathlib import Path

import boto3

sys.path.insert(0, str(Path(__file__).parents[1] / "simulator"))
from simulator import TOPIC, connect  # noqa: E402

FUNCTION = "farmpulse-ingest"
LOG_GROUP = f"/aws/lambda/{FUNCTION}"
RESULTS = Path(__file__).parent / "results"
lam = boto3.client("lambda", region_name="us-east-2")
logs = boto3.client("logs", region_name="us-east-2")


def nearest_rank(values, pct):
    """p-th percentile by the nearest-rank method: the value at position ceil(p/100 * n)."""
    ordered = sorted(values)
    return ordered[max(math.ceil(pct / 100 * len(ordered)), 1) - 1]


def set_memory(mb):
    lam.update_function_configuration(FunctionName=FUNCTION, MemorySize=mb)
    lam.get_waiter("function_updated_v2").wait(FunctionName=FUNCTION)


def publish(client, run_id, count, sensors, rate):
    """Send `count` in-range readings spread over `sensors`, at `rate` per second."""
    gap = 1.0 / rate
    start = time.time()
    for i in range(count):
        sensor_id = f"exp-{i % sensors + 1}"
        reading = {"sensorId": sensor_id, "temperature": 75.0, "soilMoisture": 45.0,
                   "sentTs": int(time.time() * 1000), "runId": run_id}
        client.publish(TOPIC.format(sensor_id=sensor_id), json.dumps(reading), qos=1)
        time.sleep(max(0.0, start + (i + 1) * gap - time.time()))


def collect(run_id, expected, since_ms, timeout=180):
    """Read this run's ingest log lines until all readings are in or the timeout passes."""
    found = {}
    deadline = time.time() + timeout
    while time.time() < deadline:
        kwargs = {"logGroupName": LOG_GROUP, "startTime": since_ms,
                  "filterPattern": f'"{run_id}"'}
        while True:
            page = logs.filter_log_events(**kwargs)
            for event in page["events"]:
                line = json.loads(event["message"][event["message"].index("{"):])
                found[(line["sensorId"], line["sentTs"])] = line
            if "nextToken" not in page:
                break
            kwargs["nextToken"] = page["nextToken"]
        if len(found) >= expected:
            break
        time.sleep(10)
    # Count cold starts in this run from the REPORT lines that carry an Init Duration.
    page = logs.filter_log_events(logGroupName=LOG_GROUP, startTime=since_ms,
                                  filterPattern='"Init Duration"')
    return list(found.values()), len(page["events"])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sizes", default="128,1024")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--readings", type=int, default=500)
    parser.add_argument("--sensors", type=int, default=5)
    parser.add_argument("--rate", type=float, default=10.0, help="readings per second")
    args = parser.parse_args()

    sizes = [int(s) for s in args.sizes.split(",")]
    RESULTS.mkdir(exist_ok=True)
    client = connect("farmpulse-experiment")
    raw_rows, summary = [], []
    try:
        for run in range(1, args.runs + 1):
            for mb in sizes:  # alternate sizes so a slow period in AWS hits both
                run_id = f"{mb}mb-run{run}-{int(time.time())}"
                print(f"\n== Run {run}, {mb} MB ({run_id})")
                set_memory(mb)
                since = int(time.time() * 1000) - 5000
                publish(client, run_id, args.readings, args.sensors, args.rate)
                print(f"   sent {args.readings} readings, collecting logs ...")
                lines, cold_starts = collect(run_id, args.readings, since)
                latencies = [l["doneTs"] - l["brokerTs"] for l in lines]
                for l in lines:
                    raw_rows.append({"memoryMB": mb, "run": run, "runId": run_id, "sensorId": l["sensorId"],
                                     "brokerTs": l["brokerTs"], "doneTs": l["doneTs"],
                                     "latencyMs": l["doneTs"] - l["brokerTs"]})
                row = {"memoryMB": mb, "run": run, "readings": len(latencies), "coldStarts": cold_starts,
                       "p50": nearest_rank(latencies, 50), "p95": nearest_rank(latencies, 95),
                       "p99": nearest_rank(latencies, 99)}
                summary.append(row)
                print(f"   {row['readings']} readings, {cold_starts} cold starts, "
                      f"p50 {row['p50']} ms, p95 {row['p95']} ms, p99 {row['p99']} ms")
    finally:
        client.loop_stop()
        client.disconnect()
        set_memory(128)

    for mb in sizes:
        all_lat = [r["latencyMs"] for r in raw_rows if r["memoryMB"] == mb]
        summary.append({"memoryMB": mb, "run": "all", "readings": len(all_lat),
                        "coldStarts": sum(r["coldStarts"] for r in summary if r["memoryMB"] == mb and r["run"] != "all"),
                        "p50": nearest_rank(all_lat, 50), "p95": nearest_rank(all_lat, 95),
                        "p99": nearest_rank(all_lat, 99)})

    with open(RESULTS / "raw.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(raw_rows[0]))
        w.writeheader(); w.writerows(raw_rows)
    with open(RESULTS / "summary.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(summary[0]))
        w.writeheader(); w.writerows(summary)

    print("\nMemory  Run  Readings  Cold  p50(ms)  p95(ms)  p99(ms)")
    for r in summary:
        print(f"{r['memoryMB']:>6}  {r['run']:>3}  {r['readings']:>8}  {r['coldStarts']:>4}  {r['p50']:>7}  {r['p95']:>7}  {r['p99']:>7}")


if __name__ == "__main__":
    main()
