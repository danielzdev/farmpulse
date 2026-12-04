# FarmPulse build log

Every step we took to build, deploy, test and measure FarmPulse, in order, with the
command that did it. Use it to retrace a step, or to explain how the system works
in the presentation. Account region is **us-east-2 (Ohio)**. Commands run from the
repository root on a Mac with the AWS CLI signed in.

## How FarmPulse works, in one minute

1. `simulator/simulator.py` acts as 3 greenhouse sensors. Every 5 s each one sends
   `{sensorId, temperature, soilMoisture, sentTs}` over MQTT (TLS, X.509 certificate)
   to the topic `farmpulse/sensors/<sensorId>` in **AWS IoT Core**.
2. The **IoT rule** `farmpulse_ingest` runs
   `SELECT *, timestamp() AS brokerTs FROM 'farmpulse/sensors/+'`, so every reading
   gets the time IoT Core received it, and calls the **ingest Lambda**.
3. The **ingest Lambda** (`lambdas/ingest/app.py`) saves the reading in the
   DynamoDB table `farmpulse-readings` (key `sensorId` + `ts`, deleted after 7 days by
   TTL), compares it with the safe ranges (59 to 90 °F, 30 to 60 % moisture), and
   updates the sensor's row in `farmpulse-sensor-state`. If the status changed
   (OK to ALERT or back), it publishes to the **SNS topic** `farmpulse-alerts`, which
   emails the farmer.
4. The **dashboard** (`dashboard/`) is a static page in an **S3** bucket. Every 5 s it
   calls `GET /readings` on **API Gateway**, whose **query Lambda**
   (`lambdas/query/app.py`) returns each sensor's status and last 15 minutes of
   readings. The page draws one chart per sensor.
5. Everything above is one **CloudFormation** stack (`infra/template.yaml`), created by
   `infra/deploy.sh` and removed by `infra/teardown.sh`.

## Steps

| # | Date | What | Command | Result |
|---|---|---|---|---|
| 1 | 2026-11-19 | Created the private repo `danielzdev/farmpulse` | `gh repo create` | Done |
| 2 | 2026-11-19 | Wrote the code: simulator, two Lambdas, dashboard, template, scripts, experiment, tests | (files in this repo) | Done |
| 3 | 2026-11-19 | Python environment for the simulator, tests and experiment | `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt` | Done |
| 4 | 2026-11-19 | Unit tests for the range check and payload parsing | `.venv/bin/python -m unittest discover -s tests` | 8 of 8 pass |
| 5 | 2026-11-19 | Checked the template | `aws cloudformation validate-template --template-body file://infra/template.yaml` | Valid |
| 6 | 2026-11-19 | AWS budget `cs446-farmpulse-budget`, 10 USD a month, email at 50 % and 90 % actual and 100 % forecast | `aws budgets create-budget ...` | Created |
| 7 | 2026-11-19 | Deployed everything (code bucket, Lambda zips, stack, dashboard, simulator certificate) | `ALERT_EMAIL=<gmail> infra/deploy.sh` | Stack `farmpulse` CREATE_COMPLETE on the first try |
| 8 | 2026-11-19 | First end-to-end test: 3 rounds from 3 sensors | `.venv/bin/python simulator/simulator.py --count 3 --interval 3` | 9 readings in DynamoDB, API returns 3 sensors OK, dashboard HTTP 200 |
| 9 | 2026-11-19 | Alert email subscription | (automatic in the stack) | PendingConfirmation until the confirm link in Gmail is clicked |
| 10 | 2026-11-19 | Short trial of the experiment script (40 readings, 128 MB) | `.venv/bin/python experiment/run_experiment.py --runs 1 --readings 40 --sizes 128` | Works: 40 of 40 readings measured. Trial results deleted |
| 11 | 2026-11-19 | Full experiment: 128 and 1024 MB, 3 runs each, 500 readings per run. The first attempt stopped when the laptop session restarted, so it was rerun as a detached process | `nohup .venv/bin/python experiment/run_experiment.py > experiment/results/run.log &` | Done, see Results below. Memory reset to 128 MB at the end |
| 12 | 2026-11-19 | Chart of p50 and p95 per run | `.venv/bin/python experiment/make_chart.py` | `report/screenshots/exp-chart.png` |
| 13 | 2026-11-19 | Confirmed the alert email subscription | Clicked "Confirm subscription" in the AWS email | Subscription confirmed |
| 14 | 2026-11-19 | Dashboard polish: charts drawn after the grid is laid out, safe-range labels, time labels, one decimal place | Uploaded the changed `dashboard/` files to the dashboard bucket | Charts render at full width |
| 15 | 2026-11-19 | Alert demo: pushed greenhouse-1 to about 38 °C for 30 s | `.venv/bin/python simulator/simulator.py --spike greenhouse-1` | Dashboard turned red. Emails "FarmPulse alert: greenhouse-1 out of safe range" (2:16 PM) and "FarmPulse: greenhouse-1 back to normal" (2:17 PM) |
| 16 | 2026-11-19 | Screenshots for the report and slides, plus `demo-backup.png` (dashboard in ALERT and both emails) for the slides in case the live demo fails | `report/screenshots/` | Done. Billing and teardown screenshots come after the demo |
| 17 | 2026-11-19 | Report filled with the results and recompiled | `cd report && tectonic FarmPulse_Report.tex` | 21 pages. Cost table and team AI review sentence still open |
| 18 | 2026-11-19 | Three full demo runs in a row, screen recorded. Each run is 30 rounds of 3 sensors with greenhouse-1 too hot for the first 40 s | `.venv/bin/python simulator/simulator.py --count 30 --spike greenhouse-1 --spike-seconds 40` | All 3 runs: dashboard ALERT, then OK. 6 emails (alert and back to normal per run). Logs in `experiment/results/demo-run*.log` |
| 19 | 2026-11-19 | Measured what each run used (Lambda REPORT lines, CloudWatch metrics) and priced it at us-east-2 list prices | `.venv/bin/python experiment/demo_cost.py --run N --start <ms> --end <ms>` | See Cost below. `experiment/results/demo_costs.csv` |
| 20 | 2026-11-19 | Report: cost tables, abstract, new section 3.7 on the demo runs | `cd report && tectonic FarmPulse_Report.tex` | 23 pages. Billing figure added Nov 20 |
| 21 | 2026-12-02 | Switched simulator, Lambdas, dashboard, template (`59–90 °F`), tests, and README from Celsius to Fahrenheit; redeployed stack | `ALERT_EMAIL=<gmail> infra/deploy.sh` | 8 of 8 unit tests pass; stack `UPDATE_COMPLETE` |
| 22 | 2026-12-02 | Ran three full Fahrenheit demo runs (30 rounds, 40 s spike on `greenhouse-1`), re-ran the 6-run experiment with `p50`/`p95`/`p99`, and replaced all CLI screenshots with real macOS Terminal captures | `.venv/bin/python experiment/run_experiment.py && .venv/bin/python experiment/make_chart.py` | Updated `raw.csv`, `summary.csv`, `exp-chart.png`, and all report screenshots |

## Results (Dec 2, 2026)

| Memory | Run | Readings | Cold starts | p50 (ms) | p95 (ms) | p99 (ms) |
|---|---|---|---|---|---|---|
| 128 MB | 1 | 500 | 10 | 118 | 188 | 1309 |
| 128 MB | 2 | 500 | 10 | 117 | 184 | 1321 |
| 128 MB | 3 | 500 | 10 | 118 | 180 | 1309 |
| 1024 MB | 1 | 500 | 8 | 78 | 131 | 784 |
| 1024 MB | 2 | 500 | 6 | 80 | 137 | 710 |
| 1024 MB | 3 | 500 | 6 | 81 | 132 | 721 |
| **128 MB, all** | | 1500 | 30 | **118** | **184** | **1321** |
| **1024 MB, all** | | 1500 | 20 | **80** | **134** | **744** |

The hypothesis held across all three percentiles. 1024 MB cut p50 by about 32 %, p95 by about 27 %, and p99 by about 44 %. The function's warm run time fell from about 62 ms to about 13 ms, and each call costs about twice as much compute (about 0.35 instead of 0.18 USD per million readings).

## Cost (list prices, before the free tier)

| Demo run | Readings | Dashboard requests | Emails | USD |
|---|---|---|---|---|
| 1 | 90 | 31 | 2 | 0.000398 |
| 2 | 90 | 31 | 2 | 0.000398 |
| 3 | 90 | 31 | 2 | 0.000403 |
| **Average** | 90 | 31 | 2 | **0.000400** |

Whole project through Nov 19 (testing, experiment, 3 demo runs, 4779 readings): about **0.0163 USD**. DynamoDB 0.0061, IoT Core 0.0048, Lambda 0.0022, IoT rule 0.0014, CloudWatch Logs 0.0014, SNS 0.0002, API Gateway 0.0002, S3 under 0.0001.

Screen recordings: stored in the shared Google Drive project folder (not in the repo, about 40 MB each).

## Still to do

- After the demo on Dec 9: run `infra/teardown.sh` and take the teardown screenshot.
- Each of us adds what we reviewed or changed to the AI use disclosure.

## Links (while deployed)

- Dashboard: http://farmpulse-dashboard-771458419729.s3-website.us-east-2.amazonaws.com
- API: https://qgwcmblofb.execute-api.us-east-2.amazonaws.com/readings
