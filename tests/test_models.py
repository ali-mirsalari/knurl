"""Other mice and keyboards, simulated from the features and controls their real versions report."""

import pytest

from fake import MODELS, model
from knurl import device as d
from knurl.device import parse_voltage
from test_engine import Rig


@pytest.fixture
def load(tmp_path):
    rigs = []

    def make(name, **changes):
        rigs.append(Rig(tmp_path, mouse=model(name), **changes))
        return rigs[-1]
    yield make
    for r in rigs:
        r.engine.stop()


@pytest.mark.parametrize("name", list(MODELS))
def test_every_model_loads_with_named_controls(load, name):
    r = load(name)
    info = r.device.describe()
    assert info["name"] == name
    assert info["kind"] == ("keyboard" if MODELS[name][2] == 0 else "trackball" if MODELS[name][2] == 5 else "mouse")
    assert all(not c["name"].startswith("Control 0x") for c in info["controls"])
    assert 0 < info["state"]["battery"]["percent"] <= 100
    assert {w for w in r.mouse.writes if w[0] != d.REPROG} == set()  # nothing written until the user sets it


def test_mx_master_4_offers_its_haptic_panel_and_thumb_wheel(load):
    info = load("MX Master 4").device.describe()
    names = [c["name"] for c in info["controls"]]
    assert "Haptic panel" in names and "Gesture button" in names and info["thumb_wheel"]
    assert "Virtual gesture button" not in names  # virtual controls are not shown


def test_extended_dpi_reads_pages_and_writes_both_axes(load):
    r = load("PRO X 2", devices={"01020304": {"settings": {"dpi": 3330}}})
    values = r.device.info["dpi_values"]
    assert values[:4] == [400, 800, 1200, 1600] and values[-1] == 8000 and 3300 in values
    assert r.mouse.dpi == 3300
    assert r.mouse.dpi_write[3:5] == r.mouse.dpi_write[1:3] and r.mouse.dpi_write[5] == 1  # Y follows X, lift-off kept


@pytest.mark.parametrize("name,feature", [("Wireless Multi-Device Keyboard K780", d.FN_SWAP_GLOBAL),
                                          ("Wireless Keyboard K360", d.FN_SWAP_OLD),
                                          ("MX Keys Mini", d.FN_SWAP)])
def test_every_fn_swap_generation_reads_and_writes(load, name, feature):
    r = load(name)
    assert r.device.state["fn_swap"] is False
    r.engine.submit(lambda: r.device.set("fn_swap", True))
    r.sync()
    assert r.mouse.fn == 1 and (feature, 1) in r.mouse.writes


def test_battery_from_voltage():
    assert parse_voltage(bytes((0x10, 0x5A, 0)))["percent"] == 100  # 4186 mV
    assert parse_voltage(bytes((0x0E, 0xE3, 0)))["percent"] == 50   # 3811 mV
    assert parse_voltage(bytes((0x0D, 0xAC, 0x80))) == {"percent": 0, "charging": True}  # 3500 mV


def test_battery_reports_from_older_devices_are_decoded(load):
    r = load("MX Vertical Advanced Ergonomic Mouse")
    r.mouse.event(d.BATTERY_OLD, 0, 30, 20, 0)
    r.sync()
    import time
    time.sleep(0.1)
    r.sync()
    assert r.device.state["battery"]["percent"] == 30
