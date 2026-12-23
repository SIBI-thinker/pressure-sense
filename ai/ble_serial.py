"""Bluetooth LE connection to the ESP32 that behaves like a serial port, for use with Esp32Link.

    link = Esp32Link("SMART-AFO", opener=open_ble)
"""
import asyncio
import queue
import threading

from bleak import BleakClient, BleakScanner

BLE_NAME = "SMART-AFO"
UART_RX = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"
UART_TX = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"


class BleSerial:
    """readline / write / close over the Nordic UART service. Problems are raised as OSError."""

    def __init__(self, name, scanner=BleakScanner, client=BleakClient, scan_seconds=8):
        self._lines = queue.Queue()
        self._buffer = b""
        self._lost = threading.Event()
        self._client = None
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, daemon=True, name="ble")
        self._thread.start()
        try:
            self._call(self._connect(name, scanner, client, scan_seconds), scan_seconds + 30)
        except OSError:
            self.close()
            raise

    async def _connect(self, name, scanner, client, scan_seconds):
        device = await scanner.find_device_by_name(name, timeout=scan_seconds)
        if device is None:
            raise OSError(f"{name} not found over Bluetooth")
        self._client = client(device, disconnected_callback=lambda _: self._lost.set())
        await self._client.connect()
        await self._client.start_notify(UART_TX, self._received)

    def _received(self, _, data):
        # A line can arrive in several pieces.
        *lines, self._buffer = (self._buffer + bytes(data)).split(b"\n")
        for line in lines:
            self._lines.put(line + b"\n")

    def _call(self, coroutine, timeout):
        future = asyncio.run_coroutine_threadsafe(coroutine, self._loop)
        try:
            return future.result(timeout)
        except OSError:
            raise
        except Exception as e:      # bleak and the Windows Bluetooth API raise many types
            future.cancel()
            reason = e.args[0] if e.args else type(e).__name__
            raise OSError(f"Bluetooth: {reason}") from e

    def readline(self):
        try:
            return self._lines.get(timeout=0.5)
        except queue.Empty:
            if self._lost.is_set():
                raise OSError("Bluetooth connection lost") from None
            return b""

    def write(self, data):
        self._call(self._client.write_gatt_char(UART_RX, data, response=True), 5)

    def close(self):
        if self._loop.is_closed():
            return
        if self._client is not None:
            try:
                self._call(self._client.disconnect(), 5)
            except OSError:
                pass
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(timeout=2)
        if not self._thread.is_alive():
            self._loop.close()


def open_ble(name, baud=None):
    return BleSerial(name)
