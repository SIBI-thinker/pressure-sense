/*
  SMART AFO AI V2 - ESP32 firmware (real load cells)

  Wiring (one HX711, two 3-wire half-bridge load cells joined into one full bridge):
    HX711 VCC -> 3V3    GND -> GND    DT -> D25    SCK -> D26
    Cell 1: E+ / E- / signal to A+
    Cell 2: E- / E+ (swapped) / signal to A-
  The bridge measures the TOTAL load on both cells, not each cell on its own.

  Output on USB (115200 baud) and Bluetooth LE at the same time, one line per HX711 reading:
    time_s,force_n,emg,ax,ay,az,raw
  "nan" means "no value": force before calibration, EMG and MPU6050 until they are fitted.
  Lines starting with '#' are messages for people and for the dashboard.

  Bluetooth: device name "SMART-AFO", Nordic UART service, one connection at a time, no pairing.

  Commands on USB or Bluetooth (end with newline):
    t     set zero, cells empty
    c5    calibrate with a known 5 kg on the cells
    ?     show the saved zero and calibration

  Zero and calibration are kept in flash. The board does not re-zero at power-up when a zero
  is saved, so a reset while someone is standing on the cells cannot spoil it.
*/
#include <BLE2902.h>
#include <BLEDevice.h>
#include <BLEServer.h>
#include <Preferences.h>
#include "HX711.h"

const int PIN_DT = 25;
const int PIN_SCK = 26;
const float GRAVITY = 9.81f;
const long MIN_CAL_COUNTS = 1000;   // smaller than this is noise, not a weight
const long ADC_MAX = 8388607L;
const long ADC_MIN = -8388608L;

HX711 scale;
Preferences prefs;
float factor = 0;                   // counts per kg, 0 = not calibrated
unsigned long lastReading = 0;
unsigned long lastError = 0;

// ---- Bluetooth ----
const char *BLE_NAME = "SMART-AFO";
const char *UART_SERVICE = "6E400001-B5A3-F393-E0A9-E50E24DCCA9E";
const char *UART_RX = "6E400002-B5A3-F393-E0A9-E50E24DCCA9E";   // PC -> board
const char *UART_TX = "6E400003-B5A3-F393-E0A9-E50E24DCCA9E";   // board -> PC

struct Command { char text[24]; };
QueueHandle_t commands;             // Bluetooth runs in its own task, loop() runs the commands
BLEServer *bleServer = nullptr;
BLECharacteristic *bleTx = nullptr;
volatile bool bleConnected = false;
volatile bool bleRestart = false;
volatile unsigned long bleLostAt = 0;

class ServerEvents : public BLEServerCallbacks {
  void onConnect(BLEServer *) override { bleConnected = true; }
  void onDisconnect(BLEServer *) override {
    bleConnected = false;
    bleLostAt = millis();
    bleRestart = true;
  }
};

class CommandEvents : public BLECharacteristicCallbacks {
  void onWrite(BLECharacteristic *c) override {
    String value = c->getValue();
    Command cmd = {};
    strlcpy(cmd.text, value.c_str(), sizeof(cmd.text));
    xQueueSend(commands, &cmd, 0);
  }
};

void startBluetooth() {
  commands = xQueueCreate(4, sizeof(Command));
  BLEDevice::init(BLE_NAME);
  bleServer = BLEDevice::createServer();
  bleServer->setCallbacks(new ServerEvents());
  BLEService *service = bleServer->createService(UART_SERVICE);
  bleTx = service->createCharacteristic(UART_TX, BLECharacteristic::PROPERTY_NOTIFY);
  bleTx->addDescriptor(new BLE2902());
  service->createCharacteristic(UART_RX, BLECharacteristic::PROPERTY_WRITE)
      ->setCallbacks(new CommandEvents());
  service->start();
  BLEAdvertising *advertising = BLEDevice::getAdvertising();
  advertising->addServiceUUID(UART_SERVICE);
  advertising->setScanResponse(true);
  BLEDevice::startAdvertising();
}

// Sends one line to USB and, when connected, to Bluetooth.
void emit(const char *format, ...) {
  char line[160];
  va_list args;
  va_start(args, format);
  vsnprintf(line, sizeof(line), format, args);
  va_end(args);
  Serial.print(line);
  if (!bleConnected) return;

  size_t length = strlen(line);
  int mtu = bleServer->getPeerMTU(bleServer->getConnId());
  size_t chunk = constrain(mtu - 3, 20, (int)sizeof(line));
  for (size_t i = 0; i < length; i += chunk) {
    bleTx->setValue((uint8_t *)line + i, min(chunk, length - i));
    bleTx->notify();
  }
}

bool sensorReady() {
  if (scale.wait_ready_timeout(1500)) return true;
  emit("# ERROR HX711 not found. Check VCC, GND, DT=D25, SCK=D26\n");
  return false;
}

void showInfo() {
  emit("# INFO zero=%ld factor=%.3f %s\n", scale.get_offset(), factor,
                factor != 0 ? "calibrated" : "not calibrated");
}

void setZero() {
  if (!sensorReady()) return;
  scale.tare(20);
  prefs.putLong("offset", scale.get_offset());
  emit("# OK zero saved\n");
}

void calibrate(float knownKg) {
  if (knownKg <= 0) {
    emit("# ERROR send the weight in kg, for example c5\n");
    return;
  }
  if (!sensorReady()) return;
  float change = scale.get_value(20);
  if (fabs(change) < MIN_CAL_COUNTS) {
    emit("# ERROR calibration failed: no weight detected on the cells\n");
    return;
  }
  factor = change / knownKg;
  prefs.putFloat("factor", factor);
  emit("# OK calibrated with %.2f kg\n", knownKg);
}

void handleCommand() {
  String cmd;
  Command fromBle;
  if (xQueueReceive(commands, &fromBle, 0) == pdTRUE) cmd = fromBle.text;
  else if (Serial.available()) cmd = Serial.readStringUntil('\n');
  else return;
  cmd.trim();
  if (cmd == "t") setZero();
  else if (cmd.startsWith("c")) calibrate(cmd.substring(1).toFloat());
  else if (cmd == "?") showInfo();
}

void setup() {
  Serial.begin(115200);
  Serial.setTimeout(100);
  delay(500);
  emit("\n# SMART AFO load cell firmware\n");

  prefs.begin("scale", false);
  factor = prefs.getFloat("factor", 0);
  if (isnan(factor) || isinf(factor)) factor = 0;
  scale.begin(PIN_DT, PIN_SCK);
  startBluetooth();

  if (prefs.isKey("offset")) scale.set_offset(prefs.getLong("offset", 0));
  else setZero();
  showInfo();
  lastReading = millis();
}

void loop() {
  handleCommand();
  if (bleRestart && millis() - bleLostAt > 500) {   // let the PC find us again
    bleRestart = false;
    BLEDevice::startAdvertising();
  }

  unsigned long now = millis();
  if (!scale.is_ready()) {
    if (now - lastReading > 1500 && now - lastError > 1500) {
      emit("# ERROR HX711 not found. Check VCC, GND, DT=D25, SCK=D26\n");
      lastError = now;
    }
    delay(1);
    return;
  }

  long raw = scale.read();
  lastReading = millis();

  float forceN = NAN;
  if (raw >= ADC_MAX || raw <= ADC_MIN) {
    if (now - lastError > 1500) {
      emit("# ERROR reading out of range. Check the load cell wires on E+, E-, A+, A-\n");
      lastError = now;
    }
  } else if (factor != 0) {
    forceN = (raw - scale.get_offset()) / factor * GRAVITY;
  }

  emit("%.3f,%.2f,nan,nan,nan,nan,%ld\n", lastReading / 1000.0, forceN, raw);
}
