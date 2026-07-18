#!/usr/bin/env python3
"""Merge and plot a day's sound, light and vision streams.

The rig writes three aligned 1 Hz streams per day (audio features, light,
vision). This joins them onto one time axis and draws the coupled day --- the
figure that makes the whole rig legible at a glance: the diurnal sound, light
and visual rhythms of a room, one above the other, sharing a clock.

    python3 day_report.py --root /data/room --date 2024-03-21
    python3 day_report.py --root /data/room            # latest day

Writes ``<day>/analysis/day.png`` and a merged ``<day>/analysis/day.csv``.
Needs pandas and matplotlib (analysis-side, not on the Pi); audio loading
needs ambiscape.
"""
from __future__ import annotations

import argparse
import datetime as dt
from pathlib import Path

import numpy as np


def _first(cols, candidates):
    for c in candidates:
        if c in cols:
            return c
    return None


def load_audio(daydir: Path, date: dt.date):
    """Per-second sound descriptors from the day's feature npz (or None)."""
    import pandas as pd
    paths = sorted((daydir / "features").glob("*.npz"))
    if not paths:
        return None
    from ambiscape import features
    F = features.load_features(paths)
    base = dt.datetime.combine(date, dt.time())
    idx = pd.DatetimeIndex([base + dt.timedelta(seconds=float(s))
                            for s in F["t"]])
    lvl = 10 * np.log10(np.maximum(F["rms_w"].astype(float) ** 2, 1e-12))
    return pd.DataFrame({"level_db": lvl, "centroid_hz": F["centroid"],
                         "diffuseness": F["diffuse"]}, index=idx)


def load_csv(daydir: Path, sub: str):
    """Numeric columns of a stream CSV (``light``/``vision``), or None."""
    import pandas as pd
    p = daydir / sub / f"{sub}.csv"
    if not p.exists():
        return None
    df = pd.read_csv(p, parse_dates=["timestamp"]).set_index("timestamp")
    return df.select_dtypes("number")


def merge_streams(audio, light, vision, freq="1min"):
    """Resample each stream to ``freq`` and outer-join on time."""
    import pandas as pd
    parts = []
    for df, prefix in ((audio, "sound"), (light, "light"), (vision, "vision")):
        if df is None or df.empty:
            continue
        r = df.resample(freq).mean()
        r.columns = [f"{prefix}_{c}" for c in r.columns]
        parts.append(r)
    return pd.concat(parts, axis=1) if parts else None


def plot_day(merged, date, out_path):
    """Three stacked panels (sound / light / vision) sharing a time axis."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.dates as mdates

    BLUE, ORANGE, GREEN, MUT = "#2a78d6", "#d66a2a", "#3d9970", "#8a8a8a"
    cols = merged.columns
    t = merged.index
    fig, ax = plt.subplots(3, 1, figsize=(12, 7.5), dpi=130, sharex=True)

    def draw(a, col, color, lw=1.3):
        # plot only the valid samples so a coarse stream still connects
        s = merged[col].dropna()
        if len(s):
            a.plot(s.index, s.values, color=color, lw=lw)
        return len(s)

    # night shading (before 06:00, after 22:00)
    base = t[0].normalize()
    for a in ax:
        a.axvspan(base, base + dt.timedelta(hours=6), color="#eef1f4", zorder=0)
        a.axvspan(base + dt.timedelta(hours=22), base + dt.timedelta(hours=24),
                  color="#eef1f4", zorder=0)
        a.grid(alpha=0.25)

    # 1) SOUND
    c = _first(cols, ["sound_level_db"])
    if c:
        draw(ax[0], c, BLUE)
    cd = _first(cols, ["sound_diffuseness"])
    if cd:
        tw = ax[0].twinx()
        draw(tw, cd, MUT, lw=1.0)
        tw.set_ylabel("diffuseness ψ", color=MUT)
        tw.set_ylim(0, 1)
    ax[0].set_ylabel("sound level (dB)", color=BLUE)
    ax[0].set_title("Sound", loc="left", fontsize=10)

    # 2) LIGHT
    c = _first(cols, ["light_lux", "light_brightness", "light_clear",
                      "light_visible"])
    if c:
        draw(ax[1], c, ORANGE)
        ax[1].set_ylabel(c.replace("light_", "light "), color=ORANGE)
    cw = _first(cols, ["light_warm_cool_ratio"])
    if cw:
        tw = ax[1].twinx()
        draw(tw, cw, MUT, lw=1.0)
        tw.set_ylabel("warm/cool", color=MUT)
    ax[1].set_title("Light", loc="left", fontsize=10)

    # 3) VISION
    c = _first(cols, ["vision_brightness"])
    if c:
        draw(ax[2], c, GREEN)
        ax[2].set_ylabel("visual brightness", color=GREEN)
    cm = _first(cols, ["vision_motion"])
    if cm:
        tw = ax[2].twinx()
        draw(tw, cm, MUT, lw=1.0)
        tw.set_ylabel("motion", color=MUT)
    ax[2].set_title("Vision", loc="left", fontsize=10)

    ax[2].xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
    ax[2].set_xlabel("time of day")
    fig.suptitle(f"Room day — {date.isoformat()}  (sound · light · vision)",
                 x=0.01, ha="left", fontsize=12)
    fig.tight_layout(rect=(0, 0, 1, 0.98))
    fig.savefig(out_path)
    plt.close(fig)
    return out_path


def build(root: Path, date: dt.date):
    daydir = root / date.isoformat()
    audio = load_audio(daydir, date)
    light = load_csv(daydir, "light")
    vision = load_csv(daydir, "vision")
    merged = merge_streams(audio, light, vision)
    if merged is None:
        raise SystemExit(f"no streams found under {daydir}")
    outdir = daydir / "analysis"
    outdir.mkdir(parents=True, exist_ok=True)
    merged.to_csv(outdir / "day.csv")
    plot_day(merged, date, outdir / "day.png")
    return outdir / "day.png", outdir / "day.csv"


def _latest_day(root: Path):
    days = sorted(p.name for p in root.iterdir()
                  if p.is_dir() and len(p.name) == 10 and p.name[4] == "-")
    return dt.date.fromisoformat(days[-1]) if days else None


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="ambient-pi day report")
    ap.add_argument("--root", required=True)
    ap.add_argument("--date", default=None, help="YYYY-MM-DD (default latest)")
    args = ap.parse_args()
    root = Path(args.root)
    date = dt.date.fromisoformat(args.date) if args.date else _latest_day(root)
    if date is None:
        raise SystemExit(f"no day folders under {root}")
    png, csv = build(root, date)
    print(f"wrote {png}\nwrote {csv}")
