# Planned features

- [x] **Real load cell readings on a live dashboard** — replace the simulated ESP32 values
- [x] **Wireless readings over Bluetooth LE** — tested on the real board 2026-12-23
- [ ] **Bluetooth pairing and encryption** — anyone nearby can connect now; needed before patient use
- [ ] **EMG and MPU6050 readings** — columns exist, sensors are not wired yet
- [ ] **Separate heel and toe readings** — needs a second HX711 and a full bridge at each spot
  - The old pin plan put the buzzer on GPIO25, which is now HX711 DT. Move the buzzer.
