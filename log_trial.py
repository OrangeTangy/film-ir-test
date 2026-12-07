#!/usr/bin/env python3
"""Run heat_test.py on the ESP32 for a fixed time and save the readings as CSV.

Usage:
    python3 log_trial.py tinted
    python3 log_trial.py clear --duration 120 --port /dev/cu.usbserial-120
    python3 log_trial.py tinted --sensor ir     # IR sensor -> ir_tinted_<time>.csv
"""
import argparse
import csv
import os
import re
import selectors
import shutil
import subprocess
import sys
import time
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
READING = re.compile(r"Temp_C:\s*(-?[\d.]+)\s+Rise_C:\s*(-?[\d.]+)")
START = re.compile(r"Start temp:\s*(-?[\d.]+)")

# What each sensor's ESP32 script prints, and how its CSV is named and laid out.
SENSORS = {
    "temp": {"script": "heat_test.py", "prefix": "trial", "columns": ["seconds", "temp_c", "rise_c"],
             "reading": READING, "start": START, "unit": "°C", "fmt": "{:6.2f}", "change": "rise"},
    "ir": {"script": "ir_test.py", "prefix": "ir", "columns": ["seconds", "ir_mv", "change_mv"],
           "reading": re.compile(r"IR_mV:\s*(-?[\d.]+)\s+Change_mV:\s*(-?[\d.]+)"),
           "start": re.compile(r"Start IR_mV:\s*(-?[\d.]+)"), "unit": "mV", "fmt": "{:6.0f}", "change": "change"},
}


def find_mpremote():
    local = os.path.join(HERE, ".venv", "bin", "mpremote")
    if os.path.exists(local):
        return local
    found = shutil.which("mpremote")
    if not found:
        sys.exit("mpremote not found. Install it with: pip install mpremote")
    return found


def main():
    ap = argparse.ArgumentParser(description="Log one lamp trial from the ESP32.")
    ap.add_argument("name", help="trial name, e.g. tinted or clear")
    ap.add_argument("--duration", type=float, default=180, help="seconds to record (default 180)")
    ap.add_argument("--port", default="/dev/cu.usbserial-120", help="ESP32 serial port")
    ap.add_argument("--sensor", choices=sorted(SENSORS), default="temp",
                    help="temp = BME280 temperature (heat_test.py), ir = IR sensor on GPIO 27 (ir_test.py)")
    ap.add_argument("--script", help="script to run on the ESP32 (default depends on --sensor)")
    args = ap.parse_args()
    cfg = SENSORS[args.sensor]
    script = args.script or os.path.join(HERE, cfg["script"])
    unit, fmt = cfg["unit"], cfg["fmt"]

    safe_name = re.sub(r"[^A-Za-z0-9_-]+", "-", args.name).strip("-") or "trial"
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out_path = os.path.join(HERE, f"{cfg['prefix']}_{safe_name}_{stamp}.csv")

    cmd = [find_mpremote(), "connect", args.port, "run", script]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, bufsize=1)
    sel = selectors.DefaultSelector()
    sel.register(proc.stdout, selectors.EVENT_READ)

    print(f"{args.sensor.upper()} trial '{args.name}': recording {args.duration:g} s on {args.port}  (Ctrl-C stops early)")
    t0 = None
    last_rise = None
    rows = 0
    connect_deadline = time.monotonic() + 20  # time allowed to reach the first reading

    f = open(out_path, "w", newline="")
    writer = csv.writer(f)
    writer.writerow(cfg["columns"])
    try:
        while True:
            now = time.monotonic()
            if t0 is not None and now - t0 >= args.duration:
                break
            if t0 is None and now > connect_deadline:
                print("No readings from the ESP32 within 20 s. Is the board plugged in and the port right?")
                break
            if not sel.select(timeout=0.5):
                if proc.poll() is not None:
                    break
                continue
            line = proc.stdout.readline()
            if not line:
                if proc.poll() is not None:
                    break
                continue
            line = line.strip()
            m = cfg["start"].search(line)
            if m:
                t0 = time.monotonic()
                print(f"Start: {fmt.format(float(m.group(1))).strip()} {unit}")
                continue
            m = cfg["reading"].search(line)
            if m and t0 is not None:
                secs = round(time.monotonic() - t0, 1)
                temp, rise = float(m.group(1)), float(m.group(2))
                writer.writerow([secs, temp, rise])
                f.flush()
                rows += 1
                last_rise = rise
                print(f"{secs:6.1f} s   {fmt.format(temp)} {unit}   {cfg['change']} {rise:+g} {unit}")
            elif line:
                print(line)  # errors, "Sensor not found", etc.
    except KeyboardInterrupt:
        print("\nStopped early.")
    finally:
        f.close()
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()

    if rows == 0:
        os.remove(out_path)
        sys.exit("No readings recorded, so no CSV was saved.")
    print(f"\nSaved {rows} readings to {os.path.basename(out_path)}")
    print(f"Final {cfg['change']}: {last_rise:+g} {unit}")


if __name__ == "__main__":
    main()
