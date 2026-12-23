# SMART AFO AI V2

Load cells -> HX711 -> ESP32 -> Bluetooth or USB -> Streamlit dashboard with a personalized weight-bearing threshold.
EMG and MPU6050 are planned; the data format already has columns for them.

## Wiring

| HX711 | Connects to |
|---|---|
| VCC / GND | ESP32 3V3 / GND |
| DT / SCK | ESP32 D25 / D26 |
| E+ | cell 1 white, cell 2 black |
| E- | cell 1 black, cell 2 white |
| A+ / A- | cell 1 red / cell 2 red |

Colours differ between makers: check that red is the signal wire. The two 3-wire cells form one
bridge, so the reading is the **total** load on both cells. For separate readings (heel and toe),
each spot needs its own full bridge and its own HX711.

## Upload the firmware

Open `esp32/smart_afo_esp32/smart_afo_esp32.ino` in the Arduino IDE, choose board **ESP32 Dev Module**
and the ESP32 COM port, then Upload. Uploading always needs the USB cable. It needs the `HX711 Arduino Library` by Bogdan Necula.
`esp32/smart_afo_simulator` is the older sketch that sends made-up values, for testing without sensors.

## Run the dashboard

```text
uv sync
uv run streamlit run dashboard/app.py
```

1. Wireless: turn Bluetooth on in Windows, power the ESP32 from a USB power bank, choose
   **ESP32 wireless (Bluetooth)** and press **Connect**. No pairing is needed.
2. Or by cable: close the Arduino Serial Monitor (only one program can use the COM port), choose
   **ESP32 USB (Serial)**, select the COM port and press **Connect**.
3. First time: open **Zero and calibrate**, set zero with the cells empty, put a known weight on
   both cells, enter it in kg and press **Calibrate**. The board remembers both.
4. **Start recording** saves the session to `dataset/`; **Stop recording** shows its analysis.

Other input modes: **Simulated sensors** (no hardware) and **Upload CSV**.

## Data format (USB at 115200 baud, or Bluetooth LE)

Bluetooth uses the Nordic UART service, device name `SMART-AFO`, one connection at a time. It has no
pairing or encryption yet, so anyone nearby could connect: add that before using it with patients.

`time_s,force_n,emg,ax,ay,az,raw`. `nan` means no value: force before calibration, or a sensor that
is not fitted. Lines starting with `#` are board messages. Commands: `t` zero, `c5` calibrate with
5 kg, `?` info.

## Calculations

- Threshold (N) = body weight (kg) × permitted WB (%) × 9.81. Example: 80 × 25% × 9.81 = 196.2 N.
- Pressure (kPa) = force (N) ÷ contact area (m²) ÷ 1000. The area is typed in, so measure it.

Most HX711 boards give 10 readings per second. That is enough for load, but coarse for gait timing.

Prototype only: calibration, sensor validation and clinical testing are required before patient use.
EMG represents electrical muscle activity; it does not directly diagnose muscle strain.
