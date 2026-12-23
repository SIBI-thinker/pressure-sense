"""Live USB link to the SMART AFO ESP32: reads samples in the background, sends commands, records CSV.

    link = Esp32Link("COM5")
    link.frame(seconds=30)   # DataFrame with COLUMNS
    link.send("t")           # t = zero, c5 = calibrate with 5 kg, ? = info
    link.close()
"""
import csv
import math
import threading
import time
from collections import deque

import pandas as pd
import serial

COLUMNS = ["time_s", "force_n", "emg", "ax", "ay", "az", "raw"]
NAN = float("nan")


def parse_line(line):
    """One firmware line -> ("sample", [7 floats]), ("message", text) or None for noise."""
    line = line.strip()
    if line.startswith("#"):
        return "message", line[1:].strip()
    parts = line.split(",")
    if len(parts) not in (6, 7):    # 6 = older sketch and simulator, without raw
        return None
    try:
        values = [float(p) for p in parts]
    except ValueError:
        return None
    if not math.isfinite(values[0]):
        return None
    return "sample", values + [NAN] * (7 - len(values))


def open_port(port, baud):
    ser = serial.Serial()
    ser.port, ser.baudrate, ser.timeout, ser.write_timeout = port, baud, 0.5, 2
    ser.dtr = ser.rts = False       # keeps the ESP32 from resetting when we connect
    ser.open()
    return ser


class Esp32Link:
    def __init__(self, port, baud=115200, opener=open_port, keep=20000):
        self.port, self.baud = port, baud
        self.error = None
        self.recording_path = None
        self._opener = opener
        self._samples = deque(maxlen=keep)
        self._messages = deque(maxlen=20)
        self._lock = threading.Lock()
        self._serial = None
        self._file = self._writer = None
        self._last_sample_at = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True, name=f"esp32-{port}")
        self._thread.start()

    @property
    def connected(self):
        return self._serial is not None

    @property
    def receiving(self):
        return self._last_sample_at is not None and time.monotonic() - self._last_sample_at < 2

    @property
    def messages(self):
        """Recent board messages as ("HH:MM:SS", text)."""
        with self._lock:
            return list(self._messages)

    def frame(self, seconds=None):
        with self._lock:
            rows = list(self._samples)
        df = pd.DataFrame(rows, columns=COLUMNS, dtype=float)
        if seconds and not df.empty:
            df = df[df.time_s >= df.time_s.iloc[-1] - seconds].reset_index(drop=True)
        return df

    def send(self, command):
        ser = self._serial
        if ser is None:
            return False
        try:
            ser.write((command + "\n").encode())
            return True
        except (serial.SerialException, OSError):
            return False

    def start_recording(self, path):
        self.stop_recording()
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            self._file = open(path, "w", newline="", encoding="utf-8")
            self._writer = csv.writer(self._file)
            self._writer.writerow(COLUMNS)
            self.recording_path = path

    def stop_recording(self):
        with self._lock:
            path, self.recording_path = self.recording_path, None
            if self._file:
                self._file.close()
            self._file = self._writer = None
        return path

    def close(self):
        self._stop.set()
        self._thread.join(timeout=3)
        self.stop_recording()

    def _handle(self, line):
        parsed = parse_line(line)
        if parsed is None:
            return
        kind, value = parsed
        with self._lock:
            if kind == "message":
                self._messages.append((time.strftime("%H:%M:%S"), value))
                return
            if self._samples and value[0] < self._samples[-1][0]:
                self._samples.clear()   # the board restarted, its clock is back at 0
            self._samples.append(value)
            self._last_sample_at = time.monotonic()
            if self._writer:
                self._writer.writerow(["" if math.isnan(v) else v for v in value])

    def _run(self):
        while not self._stop.is_set():
            try:
                self._serial = self._opener(self.port, self.baud)
                self.error = None
                while not self._stop.is_set():
                    raw = self._serial.readline()
                    if raw:
                        self._handle(raw.decode("utf-8", "ignore"))
            except (serial.SerialException, OSError) as e:
                self.error = str(e)
            finally:
                ser, self._serial = self._serial, None
                if ser is not None:
                    try:
                        ser.close()
                    except OSError:
                        pass
            self._stop.wait(2)          # unplugged or busy: try again
