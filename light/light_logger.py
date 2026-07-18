#!/usr/bin/env python3
"""Continuous light logger for the ambient-pi rig.

Logs illuminance (and, with a spectral sensor, colour) once a second to a
per-day CSV, mirroring the 1 Hz cadence of the ambiscape audio deposit so the
two streams line up sample-for-sample. A room's light has a diurnal rhythm
just as its sound does; logged over a year, the pair is the "sound-light"
record the AMBIENT project is built around.

Supported sensors (auto-detected on the I2C bus, in order of richness):

  - AS7341   -- 11-channel spectral (violet..NIR + clear + flicker): gives
                illuminance-like brightness AND a colour/spectrum estimate,
                including a flicker flag that catches mains-driven lighting;
  - TSL2591  -- high-dynamic-range lux (0.0001 .. 88,000 lux): brightness
                only, but an enormous range (moonlight to direct sun);
  - BH1750   -- simple lux, cheapest fallback.

Only the libraries for the sensor you have are needed. Output columns adapt
to the sensor; a `sensor` column records which was used.

Usage:
    python3 light_logger.py --root /data/room [--interval 1.0]

Writes /data/room/<YYYY-MM-DD>/light/light.csv (appended, one row/second).
Designed to run under systemd alongside `ambiscape capture`.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import signal
import sys
import time
from pathlib import Path

_STOP = False


def _stop(*_a):
    global _STOP
    _STOP = True


def open_sensor():
    """Return (name, read_fn, fieldnames). read_fn() -> dict of readings.

    Tries AS7341, then TSL2591, then BH1750. Raises RuntimeError if none is
    present. Uses board/busio (Adafruit Blinka) so it runs on a Pi.
    """
    import board
    import busio
    i2c = busio.I2C(board.SCL, board.SDA)

    # --- AS7341 spectral -------------------------------------------------
    try:
        import adafruit_as7341
        s = adafruit_as7341.AS7341(i2c)
        chans = ("415nm", "445nm", "480nm", "515nm", "555nm", "590nm",
                 "630nm", "680nm", "clear", "nir")

        def read():
            ch = (s.channel_415nm, s.channel_445nm, s.channel_480nm,
                  s.channel_515nm, s.channel_555nm, s.channel_590nm,
                  s.channel_630nm, s.channel_680nm, s.channel_clear,
                  s.channel_nir)
            d = {c: v for c, v in zip(chans, ch)}
            # crude correlated-brightness proxy + warm/cool ratio
            d["brightness"] = int(s.channel_clear)
            warm = s.channel_630nm + s.channel_680nm + s.channel_590nm
            cool = s.channel_445nm + s.channel_480nm + s.channel_415nm
            d["warm_cool_ratio"] = round(warm / (cool + 1), 3)
            try:
                d["flicker_hz"] = s.flicker_detected or 0
            except Exception:
                d["flicker_hz"] = 0
            return d
        return "AS7341", read, list(read().keys())
    except (ImportError, ValueError):
        pass

    # --- TSL2591 HDR lux -------------------------------------------------
    try:
        import adafruit_tsl2591
        s = adafruit_tsl2591.TSL2591(i2c)

        def read():
            return {"lux": round(float(s.lux or 0), 4),
                    "visible": int(s.visible), "infrared": int(s.infrared)}
        return "TSL2591", read, list(read().keys())
    except (ImportError, ValueError):
        pass

    # --- BH1750 simple lux ----------------------------------------------
    try:
        import adafruit_bh1750
        s = adafruit_bh1750.BH1750(i2c)

        def read():
            return {"lux": round(float(s.lux), 2)}
        return "BH1750", read, list(read().keys())
    except (ImportError, ValueError):
        pass

    raise RuntimeError("no supported light sensor found on the I2C bus "
                       "(AS7341 / TSL2591 / BH1750)")


def run(root: Path, interval: float = 1.0):
    name, read, fields = open_sensor()
    print(f"light sensor: {name}; logging every {interval}s to {root}")
    fieldnames = ["timestamp", "sensor", *fields]
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    day, writer, fh = None, None, None
    try:
        while not _STOP:
            t0 = time.monotonic()
            now = dt.datetime.now()
            d = now.date().isoformat()
            if d != day:                                  # daily file rollover
                if fh:
                    fh.close()
                ldir = root / d / "light"
                ldir.mkdir(parents=True, exist_ok=True)
                path = ldir / "light.csv"
                new = not path.exists()
                fh = open(path, "a", newline="")
                writer = csv.DictWriter(fh, fieldnames=fieldnames)
                if new:
                    writer.writeheader()
                day = d
            try:
                row = {"timestamp": now.isoformat(timespec="milliseconds"),
                       "sensor": name, **read()}
                writer.writerow(row)
                fh.flush()
            except Exception as e:                        # never die on a glitch
                sys.stderr.write(f"read error: {e}\n")
            dts = interval - (time.monotonic() - t0)
            if dts > 0:
                time.sleep(dts)
    finally:
        if fh:
            fh.close()
        print("light logger stopped")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="ambient-pi light logger")
    ap.add_argument("--root", required=True, help="data root (same as capture)")
    ap.add_argument("--interval", type=float, default=1.0, help="seconds")
    args = ap.parse_args()
    run(Path(args.root), args.interval)
