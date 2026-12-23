import sys
from datetime import datetime
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.append(str(ROOT))

import numpy as np
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from ai.processing import calculate_threshold, emg_rms, gait_metrics, status

try:
    import serial.tools.list_ports
    from ai.ble_serial import BLE_NAME, open_ble
    from ai.esp32_link import Esp32Link
    SERIAL_AVAILABLE = True
except ImportError:
    SERIAL_AVAILABLE = False

G = 9.81
RAW_MIN_SPAN = 20_000   # counts; keeps idle sensor noise (about 200) from filling the graph
SIMULATED, WIRELESS, USB, UPLOAD = ("Simulated sensors", "ESP32 wireless (Bluetooth)",
                                    "ESP32 USB (Serial)", "Upload CSV")

st.set_page_config(page_title="SMART AFO AI V2", layout="wide")
st.title("SMART AFO – AI Rehabilitation Dashboard V2")
st.caption("Force + EMG + Gait monitoring with personalized weight-bearing threshold")


@st.cache_resource
def link_holder():
    """One USB link for the whole app: a COM port can only be opened once."""
    return {"link": None}


def disconnect():
    link = link_holder()["link"]
    link_holder()["link"] = None
    if link:
        link.close()


def kpa(force_n, area_cm2):
    return force_n / (area_cm2 / 10_000) / 1000


def wide_range(values, low, high):
    """Axis range that always covers low..high, so small noise is not zoomed in on."""
    low, high = min(low, values.min()), max(high, values.max())
    margin = (high - low) * 0.05
    return [low - margin, high + margin]


def force_chart(df, threshold, title, key):
    fig = go.Figure(go.Scatter(x=df.time_s, y=df.force_n, name="Force (N)"))
    fig.add_hline(y=threshold, line_dash="dash", annotation_text="Target")
    fig.update_layout(title=title, xaxis_title="Time (s)", yaxis_title="Force (N)",
                      yaxis_range=wide_range(df.force_n.dropna(), 0, threshold * 1.15))
    st.plotly_chart(fig, width="stretch", key=key)


def render_analysis(df, threshold, area_cm2, key):
    """AI monitoring, charts and gait for one recorded or simulated session."""
    df = df.dropna(subset=["force_n"])
    if df.empty:
        st.warning("This session has no calibrated force values.")
        return
    has_emg = bool(df.emg.notna().any())
    mean_force = float(df.force_n.mean())
    peak = float(df.force_n.max())
    rms = emg_rms(df.emg.dropna()) if has_emg else 0.0
    gait = gait_metrics(df.time_s, df.force_n)
    compliance = float(((df.force_n >= .75*threshold) &
                        (df.force_n <= 1.10*threshold)).mean()*100)
    ai_state = status(mean_force, threshold, rms, gait["step_time_s"])

    st.subheader("AI Monitoring")
    a, b, c = st.columns(3)
    a.metric("Mean force", f"{mean_force:.1f} N")
    b.metric("Peak force", f"{peak:.1f} N")
    c.metric("Peak pressure", f"{kpa(peak, area_cm2):.1f} kPa")
    d, e, _ = st.columns(3)
    d.metric("Compliance", f"{compliance:.1f}%")
    e.metric("EMG RMS", f"{rms:.3f}" if has_emg else "Not fitted")
    st.metric("AI Rehabilitation Status", ai_state)

    if has_emg:
        l, r = st.columns(2)
        with r:
            fig = go.Figure(go.Scatter(x=df.time_s, y=df.emg, name="EMG"))
            fig.update_layout(title="EMG Muscle Activity",
                              xaxis_title="Time (s)", yaxis_title="EMG amplitude")
            st.plotly_chart(fig, width="stretch", key=f"{key}-emg")
    else:
        l = st.container()
    with l:
        force_chart(df, threshold, "Weight-Bearing / Force", f"{key}-force")

    st.subheader("Gait Analysis")
    a, b, c = st.columns(3)
    a.metric("Detected steps", gait["steps"])
    b.metric("Step time", f"{gait['step_time_s']:.2f} s")
    c.metric("Gait cycle", f"{gait['gait_cycle_s']:.2f} s")


@st.fragment(run_every=0.5)
def live_view(link, threshold, area_cm2, window_s):
    if link.error:
        hint = ("Check that the ESP32 has power, is within a few metres, and that Bluetooth is on "
                "on this PC." if link.port == BLE_NAME else
                "Close the Arduino IDE Serial Monitor if it is open, and check the USB cable.")
        st.error(f"Cannot use {link.port}: {link.error.rstrip('.')}. {hint} Retrying…")
    elif not link.connected:
        st.info(f"Connecting to {link.port}…")
    elif not link.receiving:
        st.warning("Connected, but no readings are arriving. See the board messages below.")

    df = link.frame(seconds=window_s)
    if not df.empty:
        now = df.iloc[-1]
        # Average of the last half second: steadier than one reading, still quick.
        force = df[df.time_s >= now.time_s - 0.5].force_n.mean()
        a, b, c, d = st.columns(4)
        if pd.notna(force):
            a.metric("Force now", f"{force:.1f} N")
            b.metric("Load now", f"{force / G:.2f} kg")
            c.metric("Pressure now", f"{kpa(force, area_cm2):.1f} kPa")
            d.metric("Of target", f"{force / threshold * 100:.0f}%")
            if force > 1.10 * threshold:
                st.error("OVERLOADING – more than 110% of the target force")
            force_chart(df, threshold, f"Live force, last {window_s} s", "live-force")
        else:
            st.warning("Not calibrated yet. Open **Zero and calibrate** below. "
                       "The raw signal should move when you press on the cells.")
            st.metric("Raw reading", f"{now.raw:,.0f}" if pd.notna(now.raw) else "–")
            fig = go.Figure(go.Scatter(x=df.time_s, y=df.raw, name="Raw"))
            fig.update_layout(title="Raw load cell signal", xaxis_title="Time (s)",
                              yaxis_title="HX711 counts")
            raw = df.raw.dropna()
            if not raw.empty:
                middle = raw.median()
                fig.update_yaxes(range=wide_range(raw, middle - RAW_MIN_SPAN / 2,
                                                  middle + RAW_MIN_SPAN / 2))
            st.plotly_chart(fig, width="stretch", key="live-raw")

    if link.recording_path:
        st.caption(f"● Recording to dataset/{link.recording_path.name}")
    if link.messages:
        st.caption("Board: " + "  |  ".join(f"{at} {text}" for at, text in link.messages[-3:]))


def live_page(threshold, area_cm2, port, baud, window_s):
    holder = link_holder()
    link = holder["link"]
    if link is None:
        if st.button("Connect", type="primary", disabled=port is None):
            holder["link"] = (Esp32Link(port, opener=open_ble) if port == BLE_NAME
                              else Esp32Link(port, int(baud)))
            st.rerun()
        st.info("Power the ESP32 from a battery or power bank, then connect." if port == BLE_NAME
                else "Select the ESP32 COM port in the sidebar, then connect.")
        return
    if (link.port == BLE_NAME) != (port == BLE_NAME):
        st.warning(f"Still connected through {link.port}. Press Disconnect to switch.")

    a, b, _ = st.columns([2, 2, 3])
    if a.button("Disconnect"):
        disconnect()
        st.rerun()
    if link.recording_path is None:
        if b.button("Start recording", type="primary"):
            link.start_recording(ROOT / "dataset" / f"session_{datetime.now():%Y%m%d_%H%M%S}.csv")
            st.rerun()
    elif b.button("Stop recording", type="primary"):
        st.session_state["last_recording"] = link.stop_recording()
        st.rerun()

    live_view(link, threshold, area_cm2, window_s)

    with st.expander("Zero and calibrate"):
        st.write("1. Leave the cells empty and press **Set zero**. "
                 "2. Put a known weight on **both** cells together. "
                 "3. Enter its weight and press **Calibrate**. The board remembers it.")
        a, b, c = st.columns(3, vertical_alignment="bottom")
        known = b.number_input("Known weight (kg)", 0.1, 200.0, 5.0, 0.1)
        if a.button("Set zero") and not link.send("t"):
            st.error("Could not send to the board. Is it connected?")
        if c.button("Calibrate") and not link.send(f"c{known:g}"):
            st.error("Could not send to the board. Is it connected?")

    last = st.session_state.get("last_recording")
    if last and last.exists():
        st.divider()
        st.write(f"Last recording: `dataset/{last.name}`")
        render_analysis(pd.read_csv(last), threshold, area_cm2, "recording")


with st.sidebar:
    st.header("Patient / Rehabilitation")
    body_weight = st.number_input("Body weight (kg)", 1.0, 250.0, 80.0, 1.0)
    permitted = st.slider("Permitted weight-bearing (%)", 5, 100, 25, 5)
    threshold = calculate_threshold(body_weight, permitted)
    st.info(f"Threshold = {body_weight:.1f} × {permitted}% × 9.81 = {threshold:.1f} N")
    area_cm2 = st.number_input("Contact area (cm²)", 1.0, 500.0, 50.0, 1.0,
                               help="Total area pressing on both load cells. "
                                    "Pressure = force ÷ this area, so measure it.")

    st.header("Sensor Source")
    mode = st.radio("Input mode", [SIMULATED, WIRELESS, USB, UPLOAD])

    port, baud, window_s, uploaded = None, 115200, 30, None
    if mode == WIRELESS and SERIAL_AVAILABLE:
        port = BLE_NAME
        window_s = st.slider("Chart window (s)", 10, 120, 30, 10)
    elif mode == USB:
        if not SERIAL_AVAILABLE:
            st.error("pyserial is not installed. Run: uv sync")
        else:
            ports = {p.device: p.description for p in serial.tools.list_ports.comports()}
            if ports:
                port = st.selectbox("ESP32 COM port", list(ports), format_func=lambda d: ports[d])
            else:
                st.warning("No serial/COM port detected. Connect the ESP32 by USB.")
        baud = st.number_input("Baud rate", min_value=9600, max_value=921600, value=115200, step=9600)
        window_s = st.slider("Chart window (s)", 10, 120, 30, 10)
    elif mode == UPLOAD:
        uploaded = st.file_uploader("CSV: time_s, force_n, emg, ax, ay, az", type="csv")

st.subheader("Personalized Threshold")
a, b, c = st.columns(3)
a.metric("Body weight", f"{body_weight:.1f} kg")
b.metric("Permitted WB", f"{permitted}%")
c.metric("Target force", f"{threshold:.1f} N")

if mode in (WIRELESS, USB):
    if SERIAL_AVAILABLE:
        live_page(threshold, area_cm2, port, baud, window_s)
    else:
        st.error("Live packages are not installed. Run: uv sync")

elif mode == UPLOAD:
    if uploaded is None:
        st.info("Upload a CSV to analyze a recorded sensor session.")
        st.stop()
    df = pd.read_csv(uploaded)
    if any(col not in df.columns for col in ["time_s", "force_n", "emg"]):
        st.error("CSV must contain: time_s, force_n, emg")
        st.stop()
    render_analysis(df, threshold, area_cm2, "upload")

else:
    rng = np.random.default_rng(42)
    t = np.arange(0, 30, .02)
    gait = (np.sin(2*np.pi*1.2*t) + 1) / 2
    force = threshold * (.85 + .25*gait) + rng.normal(0, max(threshold*.04, 1), len(t))
    force = np.clip(force, 0, None)
    emg = np.abs(.35 + .25*np.sin(2*np.pi*1.2*t+.5) + rng.normal(0,.08,len(t)))
    df = pd.DataFrame({"time_s":t, "force_n":force, "emg":emg})
    render_analysis(df, threshold, area_cm2, "simulated")

st.caption("Prototype only: calibrate the real load cell and validate EMG/gait processing before clinical use.")
