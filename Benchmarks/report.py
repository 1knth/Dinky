#!/usr/bin/env python3
"""Summarises a results directory written by run.py.

    Benchmarks/report.py Benchmarks/results/<run> [--json]

For every measurement it prints the median, the 90th percentile and the range, per window manager, in
milliseconds from the trigger (the command starting, or the key going down) to the result on screen.
"""

import json
import statistics
import sys
from pathlib import Path

# (title, sample group, field): which number of each sample is the result.
ROWS = [
    ("Workspace switch, 2 windows each, by key", "switch (key)", "shown"),
    ("Workspace switch, 2 windows each, by command", "switch (command)", "shown"),
    ("Workspace switch, 6 windows each, by key", "switch, 6 windows (key)", "shown"),
    ("Workspace switch, 6 windows each, by command", "switch, 6 windows (command)", "shown"),
    ("Focus the next window, by key", "focus (key)", "focused"),
    ("Focus the next window, by command", "focus (command)", "focused"),
    ("Swap two windows, by command", "move (command)", "settled"),
    ("Send a window to another workspace", "send away", "settled"),
    ("Bring a window from another workspace", "send back", "settled"),
    ("New window: on screen to tiled", "open", "tiled"),
    ("Closed window: gone to reflowed", "close", "reflowed"),
    ("Start: launch to windows tiled", "startup", "tiled"),
    ("Query all windows from the command line", "query", "ms"),
]
ORDER = ["ring", "aerospace", "dinky"]


def percentile(values, share):
    ordered = sorted(values)
    if not ordered:
        return None
    position = (len(ordered) - 1) * share
    low, high = int(position), min(int(position) + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def summarise(directory):
    directory = Path(directory)
    managers = {}
    for name in ORDER:
        path = directory / f"{name}.json"
        if path.exists():
            managers[name] = json.loads(path.read_text())
    summary = {"machine": json.loads((directory / "machine.json").read_text()), "managers": {}, "rows": []}
    for name, data in managers.items():
        summary["managers"][name] = {key: data.get(key) for key in ("version", "idle", "end", "notes", "failed",
                                                                    "cpu_ms_per_operation", "frames")}
    for title, group, field in ROWS:
        row = {"title": title, "group": group, "values": {}}
        for name, data in managers.items():
            values = [s[field] for s in data.get("samples", {}).get(group, []) if s.get(field) is not None]
            if values:
                row["values"][name] = {"n": len(values), "median": statistics.median(values),
                                       "p90": percentile(values, 0.9), "min": min(values), "max": max(values)}
        summary["rows"].append(row)
    return summary


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    summary = summarise(sys.argv[1])
    if "--json" in sys.argv:
        print(json.dumps(summary, indent=1))
        return
    names = [n for n in ORDER if n in summary["managers"]]
    machine = summary["machine"]
    print(f"{machine['model']} ({machine['chip']}), macOS {machine['macos']}, {machine['power']}, {machine['date']}")
    for name in names:
        print(f"  {name}: {summary['managers'][name]['version']}")
    print()
    width = max(len(row["title"]) for row in summary["rows"])
    print(f"{'median / p90 (min-max) ms':{width}}  " + "  ".join(f"{n:>28}" for n in names))
    for row in summary["rows"]:
        cells = []
        for name in names:
            v = row["values"].get(name)
            cells.append(f"{v['median']:7.1f} /{v['p90']:7.1f} ({v['min']:.0f}-{v['max']:.0f}) n={v['n']}" if v else "-")
        print(f"{row['title']:{width}}  " + "  ".join(f"{c:>28}" for c in cells))
    print()
    for name in names:
        info = summary["managers"][name]
        idle = info.get("idle")
        if idle:
            print(f"{name}: idle {idle['cpu_percent']:.2f}% CPU, {idle['wakeups_per_second']:.1f} wakeups/s, "
                  f"{idle['footprint_mb']:.1f} MB footprint")
        for note in info.get("notes") or []:
            print(f"  {name} note: {note}")
        if info.get("failed"):
            print(f"  {name} FAILED: {info['failed']}")


if __name__ == "__main__":
    main()
