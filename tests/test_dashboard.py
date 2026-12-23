"""Runs the real dashboard script with a fake ESP32 behind it."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import ai.esp32_link as esp32_link
from tests.test_esp32_link import FakeSerial, wait_for

APP = str(Path(__file__).resolve().parents[1] / "dashboard" / "app.py")


class FakePort:
    device, description = "COMX", "Fake ESP32 (COMX)"


def button(at, label):
    return next(b for b in at.button if b.label == label)


def metrics(at):
    return {m.label: m.value for m in at.metric}


def test_simulated_mode():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert metrics(at)["Target force"] == "196.2 N"
    assert metrics(at)["EMG RMS"] != "Not fitted"


@pytest.fixture
def board(monkeypatch):
    fake = FakeSerial()
    monkeypatch.setattr("serial.tools.list_ports.comports", lambda: [FakePort])
    monkeypatch.setattr(esp32_link.Esp32Link.__init__, "__defaults__",
                        (115200, lambda p, b: fake, 20000))
    return fake


def test_live_mode(board):
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.radio[0].set_value("ESP32 USB (Serial)").run()
    button(at, "Connect").click().run()
    try:
        # Not calibrated: raw signal shown, no made-up force.
        board.lines.put(b"1.0,nan,nan,nan,nan,nan,84213\n")
        assert wait_for(board.lines.empty)
        at.run()
        assert not at.exception
        assert metrics(at)["Raw reading"] == "84,213"
        assert "Force now" not in metrics(at)

        button(at, "Set zero").click().run()
        button(at, "Calibrate").click().run()
        assert board.sent == [b"t\n", b"c5\n"]

        # 98.1 N = 10 kg = 50% of the 196.2 N target; over 50 cm2 = 19.62 kPa.
        for i in range(10):
            board.lines.put(f"{2 + i / 10},98.1,nan,nan,nan,nan,90000\n".encode())
        assert wait_for(board.lines.empty)
        at.run()
        assert not at.exception
        m = metrics(at)
        assert (m["Force now"], m["Load now"], m["Pressure now"], m["Of target"]) == (
            "98.1 N", "10.00 kg", "19.6 kPa", "50%")
    finally:
        button(at, "Disconnect").click().run()
    assert board.closed


def test_idle_noise_does_not_fill_the_graph(board):
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.radio[0].set_value("ESP32 USB (Serial)").run()
    button(at, "Connect").click().run()
    try:
        for i in range(10):
            board.lines.put(f"{i / 10},nan,nan,nan,nan,nan,{-237328 + (-1) ** i * 100}\n".encode())
        assert wait_for(board.lines.empty)
        at.run()
        assert not at.exception
        import json
        low, high = json.loads(at.get("plotly_chart")[0].proto.spec)["layout"]["yaxis"]["range"]
        assert low < -237428 and high > -237228 and high - low >= 20_000
    finally:
        button(at, "Disconnect").click().run()
