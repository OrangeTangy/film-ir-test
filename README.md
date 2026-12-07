# Film heat and IR transmission test

ESP32 (MicroPython) rig for testing tinted vs clear film:

- `heat_test.py`: BME280 temperature under a lamp (SDA = GPIO 33, SCL = GPIO 32)
- `ir_test.py`: QSD123 IR phototransistor (long leg → 3V3, short leg → GPIO 27, 1 kΩ GPIO 27 → GND). It samples over 200 ms per reading to cancel lamp flicker.
- `live_view.py` + `live_view.html`: live graph at http://localhost:8000, with trial recording and an IR transmission calculator
- `log_trial.py`: records one trial to CSV
- `plot_trials.py`: plots the trial CSVs to a PNG

## Setup

```bash
python3 -m venv .venv
.venv/bin/pip install esptool mpremote matplotlib
```

Download the ESP32_GENERIC .bin from https://micropython.org/download/ESP32_GENERIC/ into `firmware/` (not committed), then flash it once:

```bash
.venv/bin/esptool --port /dev/cu.usbserial-120 erase-flash
.venv/bin/esptool --port /dev/cu.usbserial-120 --baud 460800 write-flash 0x1000 firmware/ESP32_GENERIC-*.bin
```

## Use

```bash
.venv/bin/python live_view.py                    # live IR graph (use --sensor temp for the BME280)
.venv/bin/python log_trial.py tinted --sensor ir # one 180 s trial
.venv/bin/python plot_trials.py --sensor ir      # -> ir_trials.png
```

Only one program can use the serial port at a time: stop `live_view.py` before running `log_trial.py`.

Transmission % = (V_film − V_dark) ÷ (V_reference − V_dark) × 100
