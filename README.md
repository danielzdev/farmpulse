# FarmPulse

Live greenhouse monitoring on AWS, built for CS 446 Cloud Computing (Fall 2026, Group 10).

Sensors send temperature and soil moisture every five seconds. FarmPulse stores every
reading, shows each sensor on a live dashboard, and emails the farmer when a value
leaves its safe range and again when it is back to normal. Everything is serverless
and pay-per-use, so nothing bills while it is idle.

![Architecture](report/screenshots/architecture.png)

| Part | AWS service | Code |
|---|---|---|
| Sensors (simulated) | IoT Core (MQTT over TLS) | `simulator/simulator.py` |
| Route each reading | IoT rule `farmpulse_ingest` | `infra/template.yaml` |
| Store, check, alert | Lambda `farmpulse-ingest`, DynamoDB, SNS | `lambdas/ingest/app.py` |
| Dashboard data | API Gateway (HTTP API), Lambda `farmpulse-query` | `lambdas/query/app.py` |
| Dashboard page | S3 static website | `dashboard/` |
| Everything | One CloudFormation stack | `infra/` |

Safe ranges are 59 to 90 °F and 30 to 60 % soil moisture (template parameters).

## Requirements

- AWS CLI v2, signed in to an account (region us-east-2 by default)
- Python 3.10 or newer, `zip`, `curl`, `bash`

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

## Deploy

```bash
ALERT_EMAIL=you@example.com infra/deploy.sh
```

This packages both Lambdas, deploys the stack, uploads the dashboard, and creates the
simulator's IoT certificate in `simulator/certs/` (never committed). It prints the
dashboard URL and the API URL. AWS sends a "Subscription Confirmation" email to
`ALERT_EMAIL`; click its link once or no alerts arrive.

## Run the demo

```bash
.venv/bin/python simulator/simulator.py                        # 3 sensors, every 5 s
.venv/bin/python simulator/simulator.py --spike greenhouse-1   # greenhouse-1 too hot for 30 s
```

Open the dashboard URL. During a spike, greenhouse-1 turns red and one alert email
arrives. When the spike ends, a "back to normal" email arrives.

## Run the experiment

Does the ingest Lambda get faster with more memory? The script sets the memory to
128 MB or 1024 MB, sends 500 readings per run (5 sensors, 10 per second), three runs per
size in alternating order, and measures each reading from IoT Core receiving it to the
Lambda finishing (both AWS clocks, read from CloudWatch Logs).

```bash
.venv/bin/python experiment/run_experiment.py     # about 10 minutes
.venv/bin/python experiment/make_chart.py         # chart from the results
```

Results go to `experiment/results/` (`raw.csv` per reading, `summary.csv` with p50/p95/p99).

## Tests

```bash
.venv/bin/python -m unittest discover -s tests
```

## Tear down

```bash
infra/teardown.sh
```

Deletes the certificate, empties the dashboard bucket, deletes the stack and the code
bucket, then lists every FarmPulse resource type to prove nothing is left.

## Repository

```
simulator/    sensor simulator
lambdas/      ingest and query functions
dashboard/    static dashboard page
infra/        CloudFormation template, deploy.sh, teardown.sh
experiment/   experiment script, chart script, results
tests/        unit tests
report/       final report (LaTeX + PDF) and screenshots
BUILD_LOG.md  every step we ran, in order
```
