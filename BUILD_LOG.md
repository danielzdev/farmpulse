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
   TTL), compares it with the safe ranges (15 to 32 °C, 30 to 60 % moisture), and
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

## Results

| Memory | Run | Readings | Cold starts | p50 (ms) | p95 (ms) |
|---|---|---|---|---|---|
| 128 MB | 1 | 500 | 10 | 108 | 146 |
| 128 MB | 2 | 500 | 10 | 107 | 158 |
| 128 MB | 3 | 500 | 10 | 105 | 145 |
| 1024 MB | 1 | 500 | 7 | 74 | 113 |
| 1024 MB | 2 | 500 | 6 | 75 | 114 |
| 1024 MB | 3 | 500 | 7 | 78 | 119 |
| **128 MB, all** | | 1500 | 30 | **107** | **156** |
| **1024 MB, all** | | 1500 | 20 | **75** | **118** |

The hypothesis held. 1024 MB cut p50 by about 30 % and p95 by about 24 %. The function's own run time fell from about 72 ms to about 13 ms, and each call costs about 1.9 times as much compute (about 0.34 instead of 0.18 USD per million readings).

## Still to do

- After the demo on Dec 9: run `infra/teardown.sh`, then take the teardown and billing screenshots and fill in the cost table.
- Each of us adds what we reviewed or changed to the AI use disclosure.

## Links (while deployed)

- Dashboard: http://farmpulse-dashboard-771458419729.s3-website.us-east-2.amazonaws.com
- API: https://qgwcmblofb.execute-api.us-east-2.amazonaws.com/readings
