"""Build a comparative table and retain per-run numbers for later shells."""
import json
from pathlib import Path
from statistics import median
import sys


def summarize(directory):
    runs = {}
    modules = (directory / "cold1/modules.txt").read_text()
    for kind in ("cold", "warm"):
        for number in range(1, 6):
            name = f"{kind}{number}"
            path = directory / name
            if (path / "modules.txt").read_text() != modules:
                print(f"Module list differs in {name}", file=sys.stderr)
            runs[name] = json.loads((path / "metrics.json").read_text())

    (directory / "runs.json").write_text(json.dumps(runs, indent=2) + "\n")
    lines = [
        "# Offscreen measurements",
        "",
        "Each cell gives the median and [minimum, maximum] across five processes. "
        "The p95 rows summarize five separate within-run percentiles. "
        "See [method and limitations](README.md) and [individual runs](runs.json).",
        "",
        "| Measurement | Cold QML cache | Warm QML cache |",
        "|---|---:|---:|",
    ]

    def row(label, read):
        cells = []
        for kind in ("cold", "warm"):
            values = [read(run) for name, run in runs.items() if name.startswith(kind)]
            cells.append(f"{median(values)} [{min(values)}, {max(values)}]")
        lines.append(f"| {label} | {cells[0]} | {cells[1]} |")

    for stage in ("launch", "idle", "playing"):
        if stage == "launch":
            row("Launch ms", lambda r: r["launch"]["ms"])
        else:
            row(f"{stage} CPU %", lambda r: r[stage]["cpuPct"])
            row(f"{stage} swaps", lambda r: r[stage]["frames"])
        row(f"{stage} RSS MiB", lambda r: round(r[stage]["rssKiB"] / 1024, 1))
    row("Playback advance s", lambda r: r["playing"]["advance"])
    for stage in ("tracks", "albums", "drag"):
        for metric, label in (("frames", "swaps"), ("median", "median ms"),
                              ("p95", "p95 ms"), ("over25", "gaps above 25 ms"),
                              ("additions", "child additions"), ("requests", "cover calls")):
            row(f"{stage} {label}", lambda r: r[stage][metric])
    row("Column changes during drag", lambda r: r["drag"]["during"])
    row("Column changes after release", lambda r: r["drag"]["after"])
    row("Details RSS cycle 1 MiB", lambda r: round(r["cycles"][0] / 1024, 1))
    row("Details RSS cycle 10 − cycle 1 KiB", lambda r: r["cycles"][-1] - r["cycles"][0])
    for key in ("instances", "objects", "running", "connections"):
        row(f"Details {key} after", lambda r: r["after"][key])
        row(f"Details {key} change", lambda r: r["after"][key] - r["before"][key])
    (directory / "measurements.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    summarize(Path(sys.argv[1]))
