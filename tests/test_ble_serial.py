import pytest

from ai.ble_serial import UART_RX, BleSerial
from ai.esp32_link import Esp32Link
from tests.test_esp32_link import wait_for


class FakeScanner:
    found = "device"

    @classmethod
    async def find_device_by_name(cls, name, timeout):
        return cls.found


class NothingFound(FakeScanner):
    found = None


class FakeClient:
    def __init__(self, device, disconnected_callback):
        self.lost, self.sent, self.connected = disconnected_callback, [], False
        FakeClient.last = self

    async def connect(self):
        self.connected = True

    async def start_notify(self, uuid, callback):
        self.notify = lambda data: callback(None, bytearray(data))

    async def write_gatt_char(self, uuid, data, response):
        self.sent.append((uuid, data))

    async def disconnect(self):
        self.connected = False


def open_fake(name, baud=None):
    return BleSerial(name, scanner=FakeScanner, client=FakeClient)


def test_split_lines_are_joined_and_commands_sent():
    ble = open_fake("SMART-AFO")
    client = FakeClient.last
    client.notify(b"1.5,98.1,nan,nan,")
    client.notify(b"nan,nan,900\n2.0,")
    assert ble.readline() == b"1.5,98.1,nan,nan,nan,nan,900\n"
    ble.write(b"c5\n")
    assert client.sent == [(UART_RX, b"c5\n")]
    ble.close()
    assert not client.connected


def test_board_not_found():
    with pytest.raises(OSError, match="not found"):
        BleSerial("SMART-AFO", scanner=NothingFound, client=FakeClient, scan_seconds=0)


def test_link_reconnects_when_bluetooth_drops():
    link = Esp32Link("SMART-AFO", opener=open_fake)
    try:
        assert wait_for(lambda: link.connected)
        first = FakeClient.last
        first.lost(first)
        assert wait_for(lambda: FakeClient.last is not first and link.connected)
        FakeClient.last.notify(b"1,2,nan,nan,nan,nan,3\n")
        assert wait_for(lambda: len(link.frame()) == 1)
    finally:
        link.close()
