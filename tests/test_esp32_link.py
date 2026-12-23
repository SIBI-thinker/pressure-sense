import math
import queue
import time

import serial

from ai.esp32_link import COLUMNS, Esp32Link, parse_line


class FakeSerial:
    def __init__(self):
        self.lines, self.sent, self.closed = queue.Queue(), [], False

    def readline(self):
        try:
            item = self.lines.get(timeout=0.05)
        except queue.Empty:
            return b""
        if isinstance(item, Exception):
            raise item
        return item

    def write(self, data):
        self.sent.append(data)

    def close(self):
        self.closed = True


def wait_for(check, timeout=5):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if check():
            return True
        time.sleep(0.02)
    return False


def test_parse_firmware_line():
    kind, v = parse_line("1.234,49.05,nan,nan,nan,nan,123456\r\n")
    assert kind == "sample" and v[:2] == [1.234, 49.05] and v[6] == 123456
    assert math.isnan(v[2])


def test_parse_older_six_column_line():
    kind, v = parse_line("1.234,205.40,0.4312,0.0230,0.0110,1.0200")
    assert kind == "sample" and len(v) == len(COLUMNS) and math.isnan(v[6])


def test_parse_message_and_noise():
    assert parse_line("# OK zero saved") == ("message", "OK zero saved")
    for noise in ("", "ets Jul 29 2019", "1,2,3", "a,b,c,d,e,f,g", "nan,1,2,3,4,5,6"):
        assert parse_line(noise) is None


def test_link_reads_records_and_sends(tmp_path):
    fake = FakeSerial()
    link = Esp32Link("COMX", opener=lambda p, b: fake)
    try:
        assert wait_for(lambda: link.connected)
        link.start_recording(tmp_path / "s.csv")
        fake.lines.put(b"# INFO hello\n")
        for i in range(5):
            fake.lines.put(f"{i},{i * 10},nan,nan,nan,nan,{i}\n".encode())
        assert wait_for(lambda: len(link.frame()) == 5)
        assert link.receiving and [m[1] for m in link.messages] == ["INFO hello"]
        assert len(link.frame(seconds=2)) == 3
        assert link.send("c5") and fake.sent == [b"c5\n"]
        path = link.stop_recording()
        assert len(path.read_text().splitlines()) == 6
    finally:
        link.close()
    assert fake.closed


def test_restart_clears_old_samples():
    fake = FakeSerial()
    link = Esp32Link("COMX", opener=lambda p, b: fake)
    try:
        for t in (100, 101, 0.5):
            fake.lines.put(f"{t},1,nan,nan,nan,nan,1\n".encode())
        assert wait_for(lambda: list(link.frame().time_s) == [0.5])
    finally:
        link.close()


def test_reconnects_after_unplug():
    fakes = [FakeSerial(), FakeSerial()]
    opened = []

    def opener(p, b):
        opened.append(fakes[len(opened)])
        return opened[-1]

    link = Esp32Link("COMX", opener=opener)
    try:
        fakes[0].lines.put(serial.SerialException("unplugged"))
        assert wait_for(lambda: len(opened) == 2 and link.connected and link.error is None)
        assert fakes[0].closed
    finally:
        link.close()
