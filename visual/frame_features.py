#!/usr/bin/env python3
"""Continuous visual feature logger for the ambient-pi rig.

Grabs a small frame every second, extracts a compact visual descriptor with
:mod:`ambiscape.vision`, and logs it to a per-day CSV --- then **discards the
frame**. Like the audio and light loggers, it keeps the room's visual
*behaviour* (brightness, colour, where the light is, motion), not imagery, so
the privacy stance holds and a year fits in megabytes. The 1 Hz cadence
matches the light logger and the audio deposit, so all three line up.

Camera backends, auto-detected:

  - **picamera2** (Raspberry Pi Camera Module) --- preferred on a Pi;
  - **OpenCV VideoCapture** (any USB / fisheye camera) --- fallback.

Frames are downscaled to a small size (default 160x120) before feature
extraction: enough for brightness, colour and coarse spatial structure, far
too little to be recognisable imagery, and cheap enough to run all year.

Usage:
    python3 frame_features.py --root /data/room [--interval 1.0] [--size 160x120]

Writes /data/room/<YYYY-MM-DD>/vision/vision.csv (one row/second).
Runs under systemd alongside `ambiscape capture` and the light logger.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import signal
import sys
import time
from pathlib import Path

import numpy as np

from ambiscape import vision

_STOP = False


def _stop(*_a):
    global _STOP
    _STOP = True


def open_camera(size):
    """Return (name, grab_fn). grab_fn() -> (H, W, 3) uint8 RGB at `size`.

    Tries picamera2, then OpenCV. Raises RuntimeError if neither works.
    """
    w, h = size
    # --- Raspberry Pi camera -------------------------------------------
    try:
        from picamera2 import Picamera2
        cam = Picamera2()
        cfg = cam.create_still_configuration(
            main={"size": (w, h), "format": "RGB888"})
        cam.configure(cfg)
        cam.start()
        time.sleep(1.0)                       # let AE/AWB settle

        def grab():
            return np.asarray(cam.capture_array(), dtype=np.uint8)[..., :3]
        return "picamera2", grab
    except Exception:
        pass

    # --- OpenCV / USB camera -------------------------------------------
    try:
        import cv2
        cap = cv2.VideoCapture(0)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, w)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, h)
        if not cap.isOpened():
            raise RuntimeError("VideoCapture(0) did not open")

        def grab():
            ok, bgr = cap.read()
            if not ok:
                raise RuntimeError("frame grab failed")
            bgr = cv2.resize(bgr, (w, h))
            return bgr[..., ::-1].copy()      # BGR -> RGB
        return "opencv", grab
    except Exception as e:
        raise RuntimeError(f"no camera backend available ({e})")


def run(root: Path, interval: float = 1.0, size=(160, 120)):
    name, grab = open_camera(size)
    print(f"camera: {name} @ {size[0]}x{size[1]}; logging every {interval}s "
          f"to {root}")
    fields = list(vision.frame_features(np.zeros((size[1], size[0], 3))).keys())
    fieldnames = ["timestamp", "camera", *fields, "motion"]
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    day, writer, fh, prev = None, None, None, None
    try:
        while not _STOP:
            t0 = time.monotonic()
            now = dt.datetime.now()
            d = now.date().isoformat()
            if d != day:                              # daily file rollover
                if fh:
                    fh.close()
                vdir = root / d / "vision"
                vdir.mkdir(parents=True, exist_ok=True)
                path = vdir / "vision.csv"
                new = not path.exists()
                fh = open(path, "a", newline="")
                writer = csv.DictWriter(fh, fieldnames=fieldnames)
                if new:
                    writer.writeheader()
                day = d
            try:
                frame = grab()
                feats = vision.frame_features(frame)
                motion = vision.frame_delta(prev, frame) if prev is not None \
                    else 0.0
                prev = frame
                writer.writerow({"timestamp": now.isoformat(
                    timespec="milliseconds"), "camera": name,
                    "motion": motion, **feats})
                fh.flush()
            except Exception as e:                    # never die on a glitch
                sys.stderr.write(f"frame error: {e}\n")
            dts = interval - (time.monotonic() - t0)
            if dts > 0:
                time.sleep(dts)
    finally:
        if fh:
            fh.close()
        print("vision logger stopped")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="ambient-pi visual feature logger")
    ap.add_argument("--root", required=True, help="data root (same as capture)")
    ap.add_argument("--interval", type=float, default=1.0, help="seconds")
    ap.add_argument("--size", default="160x120", help="grab size WxH")
    args = ap.parse_args()
    w, h = (int(v) for v in args.size.lower().split("x"))
    run(Path(args.root), args.interval, (w, h))
