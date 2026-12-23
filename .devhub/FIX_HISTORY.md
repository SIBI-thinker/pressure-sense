# Fix history

## 2026-12-23 — Bluetooth connection added
The ESP32 now sends the same lines over Bluetooth LE and USB, and takes commands from both. Chosen over
Wi-Fi: no password or router, and the PC keeps its internet.
Tested on the board: 10.7 readings a second, none missed in 20 s, commands and a second connection work.
First connection took 20 s, the next 6 s. Not yet tested on battery power or at a distance.
Files: `esp32/smart_afo_esp32`, `ai/ble_serial.py`, `dashboard/app.py`, `tests/`, `pyproject.toml`.

## 2026-12-23 — Idle noise no longer fills the live graph
The axis zoomed in on about 200 counts of normal noise, so an empty sensor looked unstable. Raw graph
now spans at least 20,000 counts, force graph always covers 0 to the target. Board messages show a time.
Measured unloaded for 38 s: std 43 counts, no steady drift, no missed readings.
Files: `dashboard/app.py`, `ai/esp32_link.py`, `tests/`.

## 2026-12-23 — Real load cells and live dashboard
The ESP32 sketch only sent simulated values and the dashboard collected a fixed batch before showing
anything. New firmware reads the HX711 on D25/D26; the dashboard shows live force and pressure, can
zero, calibrate and record. Sensors that are not fitted show as missing, not as made-up numbers.
Files: `esp32/smart_afo_esp32`, `esp32/smart_afo_simulator` (the old sketch), `ai/esp32_link.py`,
`dashboard/app.py`, `tests/`, `pyproject.toml`, `README.md`.
Uploaded and checked on the board: HX711 answers at 10.7 readings a second, unloaded noise about 36 counts (std). Not calibrated yet.
