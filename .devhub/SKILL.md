---
name: smart-afo-ai-v2
description: ESP32 + HX711 load cells with a live Streamlit weight-bearing dashboard. Use when working on SMART_AFO_AI_V2 or when a project needs an ESP32 load cell or a USB serial sensor reader.
---

# SMART_AFO_AI_V2

Ankle-foot orthosis prototype: measures load on two load cells and compares it with a personal
weight-bearing target. Wiring, upload, calibration and data format are in `README.md`.

## How to run
`uv sync`, then `uv run streamlit run dashboard/app.py`. Firmware is uploaded from the Arduino IDE
(board ESP32 Dev Module). Close the Serial Monitor before connecting the dashboard.

## Features

### Load cell firmware — `esp32/smart_afo_esp32`
HX711 on D25/D26, about 10 readings a second. Zero and calibration live in Preferences namespace
`scale` (`offset`, `factor` in counts per kg). Reports missing HX711 and out-of-range readings.

### Simulator firmware — `esp32/smart_afo_simulator`
Sends made-up force, EMG and motion values, for testing without sensors.

### USB link — `ai/esp32_link.py`
`Esp32Link(port)` reads in a background thread, reconnects, sends commands and records CSV.
Reusable for any board that sends the same line format.

### Bluetooth link — `ai/ble_serial.py`
`open_ble` gives `Esp32Link` a wireless connection with the same data and commands as USB. Reconnects
by itself. No pairing or encryption.

### Live dashboard — `dashboard/app.py`
Force, load, pressure, percent of target, overload warning, live chart, zero/calibrate, recording to `dataset/`.

### Session analysis — `ai/processing.py`, `render_analysis` in `dashboard/app.py`
Mean/peak force, compliance, status, EMG RMS, steps and gait timing. Used for recordings,
uploaded CSV files and simulated data.
