"""Draw p50, p95, and p99 per run and memory size from experiment/results/summary.csv."""
import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

RESULTS = Path(__file__).parent / "results"
OUT = Path(__file__).parents[1] / "report" / "screenshots" / "exp-chart.png"

rows = [r for r in csv.DictReader(open(RESULTS / "summary.csv")) if r["run"] != "all"]
sizes = sorted({int(r["memoryMB"]) for r in rows})
runs = sorted({int(r["run"]) for r in rows})

fig, axes = plt.subplots(1, 3, figsize=(12, 4))
for ax, metric in zip(axes, ["p50", "p95", "p99"]):
    width = 0.8 / len(sizes)
    for i, mb in enumerate(sizes):
        values = [int(next(r[metric] for r in rows if int(r["memoryMB"]) == mb and int(r["run"]) == run)) for run in runs]
        bars = ax.bar([run + (i - (len(sizes) - 1) / 2) * width for run in runs], values, width, label=f"{mb} MB",
                      color=["#d35400", "#2e5e3a"][i % 2])
        ax.bar_label(bars, fontsize=8)
    ax.set_title(f"{metric} latency per run")
    ax.set_xlabel("Run")
    ax.set_ylabel("Milliseconds")
    ax.set_xticks(runs)
    ax.set_ylim(0, max(int(r[metric]) for r in rows) * 1.3)
    ax.legend(loc="upper center", ncol=2, frameon=False)
fig.suptitle("Ingest Lambda latency, IoT Core receive to reading saved")
fig.tight_layout()
fig.savefig(OUT, dpi=200)
print(f"wrote {OUT}")
