import xml.etree.ElementTree as ET

from knurl import tray


def snapshot(percent=60, charging=False, kind="mouse", shown=True):
    return {"config": {"low_battery": 15, "tray": shown}, "devices": [
        {"name": "Mouse", "kind": kind, "online": True, "state": {"battery": {"percent": percent, "charging": charging}}},
        {"name": "Keys", "kind": "keyboard", "online": True, "state": {"battery": {"percent": 90, "charging": False}}},
        {"name": "Away", "kind": "mouse", "online": False},
    ]}


def make(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    return tray.Tray(bus=None)  # not started: nothing is sent


def test_icons_are_valid_svg():
    for kind in ("mouse", "keyboard"):
        for level in (0, 50, 100):
            ET.fromstring(tray.icon_svg(kind, level, level < 20))


def test_shows_the_lowest_battery(tmp_path, monkeypatch):
    item = make(tmp_path, monkeypatch)
    item.update(snapshot(60))
    assert item.status == "Active" and item.icon == "knurl-mouse-60"
    assert (item.folder / "knurl-mouse-60.svg").exists()
    assert item.tooltip[1].splitlines() == ["Mouse: 60%", "Keys: 90%"]


def test_low_battery_needs_attention(tmp_path, monkeypatch):
    item = make(tmp_path, monkeypatch)
    item.update(snapshot(10))
    assert item.status == "NeedsAttention" and item.icon == "knurl-mouse-10-low"
    item.update(snapshot(10, charging=True))
    assert item.status == "Active" and item.icon == "knurl-mouse-10"


def test_hidden_when_turned_off_or_nothing_to_show(tmp_path, monkeypatch):
    item = make(tmp_path, monkeypatch)
    item.update(snapshot(shown=False))
    assert item.status == "Passive"
    item.update({"config": {"tray": True}, "devices": []})
    assert item.status == "Passive"


def test_menu_lists_batteries_then_actions():
    from knurl import traymenu
    rows = traymenu.entries(snapshot(40, charging=True))
    labels = [r and r[0] for r in rows]
    assert labels == ["Mouse: 40% (charging)", "Keys: 90%", "Away: not connected", None, "Open Knurl",
                      "Pause Knurl", None, "Quit Knurl"]
    assert rows[0][1]["enabled"] is False


def test_menu_clicks_reach_the_agent(tmp_path, monkeypatch):
    item = make(tmp_path, monkeypatch)
    seen = []
    item.on_action = seen.append
    item.update(snapshot())
    labels = [r and r[0] for r in item.menu.rows]
    item.menu.activate(labels.index("Pause Knurl") + 1)
    item.menu.activate(labels.index("Quit Knurl") + 1)
    item.menu.activate(1)  # a battery row does nothing
    assert seen == ["toggle", "quit"]
    assert item.menu.layout().unpack()[0] == item.menu.revision


def test_hidden_icon_offers_the_way_back():
    from knurl import traymenu
    labels = [r and r[0] for r in traymenu.entries(snapshot(shown=False))]
    assert "Always show in the panel" in labels
    assert "Always show in the panel" not in [r and r[0] for r in traymenu.entries(snapshot())]


def test_menu_marks_low_and_paused():
    from knurl import traymenu
    snap = snapshot(10)
    snap["config"]["enabled"] = False
    labels = [r and r[0] for r in traymenu.entries(snap)]
    assert "Mouse: 10% (low)" in labels and "Resume Knurl" in labels
