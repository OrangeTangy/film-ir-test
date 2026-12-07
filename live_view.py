#!/usr/bin/env python3
"""Live sensor readings from the ESP32 in your browser, at http://localhost:8000

Usage:
    python3 live_view.py                  # IR sensor (ir_test.py)
    python3 live_view.py --sensor temp    # BME280 temperature (heat_test.py)
    python3 live_view.py --port /dev/cu.usbserial-120 --http-port 8000

The page can also record a trial. It saves the same <prefix>_<name>_<timestamp>.csv
files as log_trial.py, so plot_trials.py picks them up. (Only one program can use
the serial port at a time, so stop this before running log_trial.py.)
"""
import argparse
import csv
import json
import os
import re
import subprocess
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from log_trial import HERE, SENSORS, find_mpremote

MAX_POINTS = 3600  # keep the last hour of readings in memory


class Station:
    """Runs the sensor script on the board, keeps recent readings, records trials."""

    def __init__(self, serial_port, script, sensor):
        self.sensor = sensor
        self.cfg = SENSORS[sensor]
        self.serial_port = serial_port
        self.script = script
        self.lock = threading.Lock()
        self.t0 = time.time()
        self.readings = []  # (seq, unix_time, value)
        self.seq = 0
        self.status = "starting"
        self.message = ""
        self.trial = None  # dict while recording
        self.last_trial = None  # summary of the last finished trial
        self.proc = None
        self.stopping = False

    # ---- board ----
    def run(self):
        mp = find_mpremote()
        while not self.stopping:
            with self.lock:
                self.status = "connecting"
            self.proc = subprocess.Popen(
                [mp, "connect", self.serial_port, "run", self.script],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
            for line in self.proc.stdout:
                self.handle_line(line.strip())
            self.proc.wait()
            if self.stopping:
                break
            with self.lock:
                self.status = "disconnected"
                if not self.message:
                    self.message = "Lost the board. Retrying in 3 s..."
            time.sleep(3)

    def handle_line(self, line):
        now = time.time()
        with self.lock:
            if self.cfg["start"].search(line):
                self.status = "live"
                self.message = ""
                return
            m = self.cfg["reading"].search(line)
            if m:
                self.status = "live"
                temp = float(m.group(1))
                self.seq += 1
                self.readings.append((self.seq, now, temp))
                del self.readings[:-MAX_POINTS]
                self.add_to_trial(now, temp)
            elif line:
                self.message = line  # e.g. "Sensor not found - ..."

    def stop(self):
        self.stopping = True
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()

    # ---- trials (call with lock held) ----
    def start_trial(self, name, duration):
        if self.trial:
            return "A trial is already running."
        if not self.readings:
            return "No readings yet, so there is no starting value."
        safe = re.sub(r"[^A-Za-z0-9_-]+", "-", name).strip("-") or "trial"
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        path = os.path.join(HERE, f"{self.cfg['prefix']}_{safe}_{stamp}.csv")
        f = open(path, "w", newline="")
        w = csv.writer(f)
        w.writerow(self.cfg["columns"])
        f.flush()
        self.trial = {"name": safe, "path": path, "file": f, "writer": w,
                      "start_time": time.time(), "start_temp": self.readings[-1][2],
                      "duration": duration, "rows": 0, "rise": 0.0}
        self.last_trial = None
        return None

    def add_to_trial(self, now, temp):
        tr = self.trial
        if not tr:
            return
        secs = now - tr["start_time"]
        if secs > tr["duration"]:
            self.finish_trial()
            return
        rise = round(temp - tr["start_temp"], 2)
        tr["writer"].writerow([round(secs, 1), temp, rise])
        tr["file"].flush()
        tr["rows"] += 1
        tr["rise"] = rise
        if secs >= tr["duration"] - 0.5:
            self.finish_trial()

    def finish_trial(self, stopped_early=False):
        tr = self.trial
        if not tr:
            return
        tr["file"].close()
        self.trial = None
        if tr["rows"] == 0:
            os.remove(tr["path"])
            self.last_trial = {"name": tr["name"], "file": None, "rise": None,
                               "stopped_early": stopped_early}
            return
        self.last_trial = {"name": tr["name"], "file": os.path.basename(tr["path"]),
                           "rise": tr["rise"], "rows": tr["rows"],
                           "stopped_early": stopped_early}

    def snapshot(self, after):
        with self.lock:
            tr = self.trial
            return {
                "status": self.status,
                "message": self.message,
                "now": time.time(),
                "sensor": self.sensor,
                "readings": [{"seq": s, "t": t, "temp": c} for s, t, c in self.readings if s > after],
                "trial": None if not tr else {
                    "name": tr["name"], "start_time": tr["start_time"],
                    "start_temp": tr["start_temp"], "duration": tr["duration"],
                    "rise": tr["rise"], "rows": tr["rows"]},
                "last_trial": self.last_trial,
            }


def make_handler(station):
    page = open(os.path.join(HERE, "live_view.html"), "rb").read()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # keep the terminal quiet

        def send_json(self, obj, code=200):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(page)))
                self.end_headers()
                self.wfile.write(page)
            elif self.path.startswith("/api/state"):
                m = re.search(r"after=(\d+)", self.path)
                self.send_json(station.snapshot(int(m.group(1)) if m else 0))
            else:
                self.send_error(404)

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            try:
                data = json.loads(self.rfile.read(length) or b"{}")
            except ValueError:
                data = {}
            if self.path == "/api/trial/start":
                try:
                    duration = float(data.get("duration") or 180)
                except (TypeError, ValueError):
                    duration = 180
                duration = max(5, min(duration, 3600))
                with station.lock:
                    err = station.start_trial(str(data.get("name") or "trial"), duration)
                self.send_json({"error": err} if err else {"ok": True}, 409 if err else 200)
            elif self.path == "/api/trial/stop":
                with station.lock:
                    station.finish_trial(stopped_early=True)
                self.send_json({"ok": True})
            else:
                self.send_error(404)

    return Handler


def main():
    ap = argparse.ArgumentParser(description="Live ESP32 sensor readings in the browser.")
    ap.add_argument("--port", default="/dev/cu.usbserial-120", help="ESP32 serial port")
    ap.add_argument("--http-port", type=int, default=8000, help="web page port (default 8000)")
    ap.add_argument("--sensor", choices=sorted(SENSORS), default="ir",
                    help="ir = IR sensor on GPIO 27 (default), temp = BME280 temperature")
    ap.add_argument("--script", help="script to run on the ESP32 (default depends on --sensor)")
    args = ap.parse_args()

    station = Station(args.port, args.script or os.path.join(HERE, SENSORS[args.sensor]["script"]), args.sensor)
    threading.Thread(target=station.run, daemon=True).start()
    server = ThreadingHTTPServer(("127.0.0.1", args.http_port), make_handler(station))
    print(f"Live readings at http://localhost:{args.http_port}   (Ctrl-C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping.")
    finally:
        with station.lock:
            station.finish_trial(stopped_early=True)
        station.stop()
        server.server_close()


if __name__ == "__main__":
    main()
