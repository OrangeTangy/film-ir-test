#!/usr/bin/env python3
"""Plot every trial in this folder, one line per trial.

Usage:
    python3 plot_trials.py              # trial_*.csv (temperature) -> trials.png
    python3 plot_trials.py --sensor ir  # ir_*.csv (IR signal)      -> ir_trials.png
"""
import argparse
import csv
import glob
import os
import re
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
# Fixed colour order, so each trial name keeps the same colour every time you re-plot.
COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
PLOTS = {
    "temp": {"prefix": "trial", "column": "rise_c", "out": "trials.png",
             "title": "Temperature rise under lamp: tinted vs clear film",
             "ylabel": "Temperature rise (°C)", "end": "{:+.2f} °C", "end_avg_s": 0},
    "ir": {"prefix": "ir", "column": "change_mv", "out": "ir_trials.png",
           "title": "IR signal through film: tinted vs clear",
           "ylabel": "Change in IR signal (mV, higher = more IR)", "end": "{:+.0f} mV",
           "end_avg_s": 30},  # IR is noisy: label each line with its last-30-s average
}


def load(path, column):
    secs, vals = [], []
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            secs.append(float(row["seconds"]))
            vals.append(float(row[column]))
    return secs, vals


def main():
    ap = argparse.ArgumentParser(description="Plot all trials in this folder.")
    ap.add_argument("--sensor", choices=sorted(PLOTS), default="temp")
    ap.add_argument("--dir", default=HERE, help="folder with the CSVs; the PNG is saved there too")
    ap.add_argument("--note", help="small grey note under the title, e.g. 'Example data'")
    args = ap.parse_args()
    cfg = PLOTS[args.sensor]
    name_re = re.compile(re.escape(cfg["prefix"]) + r"_(.+)_(\d{8})-(\d{6})\.csv$")

    files = sorted(glob.glob(os.path.join(args.dir, cfg["prefix"] + "_*.csv")))
    if not files:
        sys.exit(f"No {cfg['prefix']}_*.csv files found in {args.dir}")

    trials = []
    for path in files:
        m = name_re.search(os.path.basename(path))
        name = m.group(1) if m else os.path.basename(path)[:-4]
        stamp = f"{m.group(3)[:2]}:{m.group(3)[2:4]}" if m else ""
        secs, rise = load(path, cfg["column"])
        if secs:
            trials.append((name, stamp, secs, rise))

    # Repeated names (e.g. two "tinted" runs) get the time added to their label.
    counts = {}
    for name, *_ in trials:
        counts[name] = counts.get(name, 0) + 1
    names_in_order = sorted({t[0] for t in trials})
    color_of = {n: COLORS[i % len(COLORS)] for i, n in enumerate(names_in_order)}

    fig, ax = plt.subplots(figsize=(10, 5.6), dpi=200)
    seen = {}
    styles = ["-", "--", ":", "-."]
    for name, stamp, secs, rise in trials:
        k = seen.get(name, 0)
        seen[name] = k + 1
        label = name if counts[name] == 1 else f"{name} ({stamp})"
        ax.plot(secs, rise, color=color_of[name], linestyle=styles[k % len(styles)],
                linewidth=2.2, label=label)
        tail = [v for s_, v in zip(secs, rise) if s_ >= secs[-1] - cfg["end_avg_s"]]
        end = sum(tail) / len(tail)
        text = cfg["end"].format(end).replace("-", "\u2212")
        if cfg["end_avg_s"]:
            text += f" (avg last {cfg['end_avg_s']} s)"
        ax.annotate(text, xy=(secs[-1], end), xytext=(6, 0),
                    textcoords="offset points", va="center", fontsize=11, color="#191919")

    ax.set_title(cfg["title"], fontsize=17, pad=22 if args.note else 14, color="#191919")
    if args.note:
        ax.text(0.5, 1.015, args.note, transform=ax.transAxes, ha="center", va="bottom",
                fontsize=11, color="#666666")
    ax.set_xlabel("Time under lamp (s)", fontsize=13, color="#191919")
    ax.set_ylabel(cfg["ylabel"], fontsize=13, color="#191919")
    ax.axhline(0, color="#999999", linewidth=0.8)
    ax.grid(True, color="#e6e6e6", linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#999999")
    ax.tick_params(colors="#666666", labelsize=11)
    ax.set_xlim(left=0)
    ax.margins(x=0.08 if not cfg["end_avg_s"] else 0.2)
    ax.legend(frameon=False, fontsize=12, loc="best")
    fig.tight_layout()

    out = os.path.join(args.dir, cfg["out"])
    fig.savefig(out, facecolor="white")
    print(f"Plotted {len(trials)} trial(s) -> {out}")


if __name__ == "__main__":
    main()
