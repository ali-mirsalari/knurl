import struct
import copy
import os
import threading
import time
from types import SimpleNamespace

import pytest

from fake import FakeMouse
from knurl import config as cfg, device as d
from knurl.actions import Runner, char_keys
from knurl.engine import Engine, Gesture, find_rival
from knurl.hidpp import HidppError, Node, has_hidpp_reports

KEY = "01020304"
COPY = {"type": "keys", "keys": ["KEY_COPY"]}


def wait(check, seconds=3):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if check():
            return
        time.sleep(0.01)
    raise AssertionError("condition was not met in time")


class FakeOutput:
    def __init__(self):
        self.log = []

    def keys(self, names, down):
        self.log.append((tuple(names), down))

    def scroll(self, units, horizontal=False):
        self.log.append(("scroll", units, horizontal))


class Rig:
    def __init__(self, tmp_path, rival=None, mouse=None, **changes):
        self.mouse, self.out, self.rival, self.low = mouse or FakeMouse(), FakeOutput(), rival, []
        data = copy.deepcopy(cfg.EMPTY)
        data.update(changes)
        self.path = tmp_path / "config.json"
        cfg.save(self.path, cfg.validate(data))
        self.engine = Engine(
            self.path, Runner(self.out, sequences=lambda: self.engine.config["sequences"]),
            on_low_battery=lambda *a: self.low.append(a), rival=lambda: self.rival,
            nodes=lambda: [("/dev/fake", 0xC548, "Receiver", True)],
            open_node=lambda path, ev, closed: Node(path, ev, closed, fd=os.dup(self.mouse.host.fileno())))
        self.engine.start()
        wait(lambda: self.engine.sessions)
        self.sync()

    def sync(self):
        done = threading.Event()
        self.engine.submit(done.set)
        assert done.wait(5)

    @property
    def device(self):
        return next(iter(self.engine.sessions.values())).device


def profile(bindings, **extra):
    return {"id": "default", "name": "All", "match": [], "bindings": {KEY: bindings}, **extra}


@pytest.fixture
def rig(tmp_path):
    rigs = []

    def make(**kw):
        rigs.append(Rig(tmp_path, **kw))
        return rigs[-1]
    yield make
    for r in rigs:
        r.engine.stop()


def test_probe_reads_everything(rig):
    device = rig().device
    assert device.key == KEY
    assert device.info["name"] == "Simulated Mouse 3000"
    assert device.info["firmware"] == "RBM 22.02.B0009"
    assert device.info["dpi_values"][:2] == [200, 250] and device.info["dpi_values"][-1] == 8000
    assert [h["name"] for h in device.state["hosts"]] == ["laptop", "a-desktop-with-long-name", ""]
    assert device.state["backlight_level"] == 2


def test_no_settings_means_no_setting_writes(rig):
    r = rig()
    assert {w for w in r.mouse.writes if w[0] != d.REPROG} == set()


def test_rival_blocks_every_write_until_it_quits(rig):
    r = rig(rival="Solaar", profiles=[profile({"0x0053": COPY})], devices={KEY: {"settings": {"dpi": 2000}}})
    assert r.mouse.writes == [] and not r.engine.active
    r.mouse.event(d.REPROG, 0, 0, 0x53)
    r.sync()
    assert r.out.log == []
    r.rival = None
    r.engine.submit(r.engine.scan)
    wait(lambda: r.mouse.dpi == 2000 and r.mouse.divert.get(0x53, 0) & 1)


def test_rival_returning_gets_no_writes(rig):
    r = rig(profiles=[profile({"0x0053": COPY})])
    r.mouse.writes.clear()
    r.rival = "Solaar"
    r.engine.submit(r.engine.scan)
    wait(lambda: not r.engine.active)
    assert r.mouse.writes == []


def test_button_holds_and_releases(rig):
    r = rig(profiles=[profile({"0x0053": COPY})])
    r.mouse.event(d.REPROG, 0, 0, 0x53)
    wait(lambda: r.out.log == [(("KEY_COPY",), True)])
    r.mouse.event(d.REPROG, 0)
    wait(lambda: r.out.log[-1] == (("KEY_COPY",), False))


def test_unplug_releases_held_keys(rig):
    r = rig(profiles=[profile({"0x0053": COPY})])
    r.mouse.event(d.REPROG, 0, 0, 0x53)
    r.mouse.link(False)
    wait(lambda: not r.engine.sessions)
    assert r.out.log[-1] == (("KEY_COPY",), False)
    r.mouse.link(True)
    wait(lambda: r.engine.sessions)


# The first report after a press carries movement from before it, like the real mouse.
@pytest.mark.parametrize("moves,expected", [([], "KEY_T"), ([(0, 0), (200, 3), (200, 3)], "KEY_R"),
                                            ([(0, 0), (0, -200), (0, -200)], "KEY_U"),
                                            ([(-500, 0), (200, 3), (200, 3)], "KEY_R")])
def test_gestures(rig, moves, expected):
    key = lambda k: {"type": "keys", "keys": [k]}  # noqa: E731
    r = rig(profiles=[profile({"0x00c3": {"type": "gesture", "gestures": {
        "tap": key("KEY_T"), "right": key("KEY_R"), "up": key("KEY_U")}}})])
    assert r.mouse.divert[0xC3] & 0x11 == 0x11
    r.mouse.event(d.REPROG, 0, 0, 0xC3)
    for dx, dy in moves:
        r.mouse.event(d.REPROG, 1, *struct.pack("!hh", dx, dy))
    r.mouse.event(d.REPROG, 0)
    wait(lambda: len(r.out.log) == 2)
    assert r.out.log[0] == ((expected,), True)


def pressed(**kwargs):
    """A gesture after the mouse's first report, which carries movement from before the press."""
    g = Gesture(**kwargs)
    g.move(0, 0)
    return g


def test_gesture_acts_on_release_only():
    g = pressed(dpi=1000, mm=8)  # 8 mm is 315 counts
    assert g.move(-400, 20) is None
    assert g.finish() == "left" and g.finish() is None


def test_gesture_distance_follows_dpi_and_setting():
    for dpi, mm, travel, expected in [(1000, 8, 330, "down"), (4000, 8, 330, None), (4000, 8, 1300, "down"),
                                      (1000, 4, 170, "down")]:
        g = pressed(dpi=dpi, mm=mm)
        g.move(0, travel)
        assert g.finish() == expected


def test_still_hand_is_a_tap_and_drift_is_nothing():
    tap, drift = pressed(dpi=1000), pressed(dpi=1000)
    tap.move(30, -20)
    drift.move(150, 0)
    assert tap.finish() == "tap" and drift.finish() is None


def test_slanted_swipe_counts_but_true_diagonal_does_not():
    slanted, diagonal = pressed(dpi=1000), pressed(dpi=1000)
    slanted.move(-400, 250)
    diagonal.move(400, 380)
    assert slanted.finish() == "left" and diagonal.finish() is None


def test_direction_comes_from_the_farthest_point_not_the_end():
    # Left 6 mm, then the hand drifts back and up before the button is let go:
    # the end point (-20, -160) leans up, but the swipe was to the left.
    back = pressed(dpi=1000, mm=3)
    for dx, dy in [(-120, -10), (-120, -20), (110, -60), (110, -70)]:
        back.move(dx, dy)
    assert back.finish() == "left"
    # A jolt while letting go of the button does not change the direction either.
    jolt = pressed(dpi=1000, mm=3)
    for dx, dy in [(0, -90), (0, -90), (-20, 60)]:
        jolt.move(dx, dy)
    assert jolt.finish() == "up"


def test_movement_from_before_the_press_is_left_out():
    # Recorded from an MX Master 3S at 1000 DPI: the first report after the press
    # holds 11.9 mm of the hand moving left into place; the swipe itself goes right.
    g = Gesture(dpi=1000, mm=3)
    g.move(-469, -35)
    for _ in range(24):
        g.move(18, 1)
    assert g.finish() == "right"


def test_fast_flick_that_falls_short_takes_back_a_first_report_going_its_way():
    # Recorded: 2.7 mm right after a first report of 2.5 mm right, at 3 mm.
    short = Gesture(dpi=1000, mm=3)
    short.move(98, 47)
    short.move(106, -8)
    assert short.finish() == "right"
    # The same first report pointing the other way is not taken back.
    opposite = Gesture(dpi=1000, mm=3)
    opposite.move(-98, 47)
    opposite.move(106, -8)
    assert opposite.finish() is None
    # A tap stays a tap: nothing is added to a still hand.
    tap = Gesture(dpi=1000, mm=3)
    tap.move(47, -4)
    tap.move(39, 0)
    assert tap.finish() == "tap"


def test_gesture_describes_itself_in_mm():
    g = pressed(dpi=2540, mm=3)  # 100 counts per mm
    g.move(-640, 0)
    g.finish()
    line = g.describe()
    assert "peak (-6.4, +0.0) mm" in line and "-> left (left out" in line


def test_desktop_scroll_factor(tmp_path):
    from knurl.engine import desktop_scroll_factor
    rc = tmp_path / "kcminputrc"
    rc.write_text("[Libinput][1133][50504][Logitech USB Receiver Mouse]\nScrollFactor=1.5\n"
                  "[Libinput][1267][1][Touchpad]\nScrollFactor=3\n")
    assert desktop_scroll_factor(str(rc)) == 1.5
    assert desktop_scroll_factor(str(tmp_path / "missing")) == 1.0


def test_thumb_wheel_notches(rig):
    r = rig(profiles=[profile({"thumb_up": COPY})])
    assert r.mouse.thumb[0] == 1
    for _ in range(5):
        r.mouse.event(d.THUMB, 0, 0xFF, 0xFB)
    wait(lambda: len(r.out.log) == 4)  # 25 counts are two notches, down and up each


def test_smooth_scroll_is_120_per_notch(rig):
    r = rig(devices={KEY: {"settings": {"smooth": True}}})
    assert r.mouse.wheel == 3
    for _ in range(15):
        r.mouse.event(d.HIRES, 0, 0, 0, 1)
    wait(lambda: sum(x[1] for x in r.out.log) == 120)


def test_smooth_scroll_uses_the_desktop_speed(rig):
    r = rig(devices={KEY: {"settings": {"smooth": True}}})
    r.engine.scroll_factor = 1.5
    for _ in range(15):
        r.mouse.event(d.HIRES, 0, 0, 0, 1)
    wait(lambda: sum(x[1] for x in r.out.log) == 180)


def test_app_profile_switches_bindings(rig):
    r = rig(profiles=[profile({"0x0053": COPY}), {
        "id": "web", "name": "Web", "match": ["Firefox"], "bindings": {KEY: {
            "0x0053": {"type": "default"}, "0x0056": COPY}}}])
    r.engine.submit(r.engine.set_app, "firefox")
    r.sync()
    assert r.engine.profile["id"] == "web"
    assert not r.mouse.divert[0x53] & 1 and r.mouse.divert[0x56] & 1
    r.engine.submit(r.engine.set_app, "dolphin")
    r.sync()
    assert r.mouse.divert[0x53] & 1 and not r.mouse.divert[0x56] & 1


def test_stop_hands_the_mouse_back(rig):
    r = rig(profiles=[profile({"0x0053": COPY, "thumb_up": COPY})], devices={KEY: {"settings": {"smooth": True}}})
    r.engine.stop()
    assert not any(f & 1 for f in r.mouse.divert.values())
    assert r.mouse.thumb[0] == 0 and r.mouse.wheel == 0


def test_settings_reach_the_device(rig):
    r = rig()
    data = copy.deepcopy(r.engine.config)
    data["devices"][KEY]["settings"] = {
        "dpi": 1234, "ratchet": False, "smartshift": 30, "wheel_invert": True, "thumb_invert": True,
        "backlight_mode": "manual", "backlight_level": 5, "disabled_keys": ["Caps Lock", "Insert"]}
    r.engine.submit(r.engine.replace_config, data)
    r.sync()
    assert r.mouse.dpi in (1200, 1250) and r.mouse.smart == [1, 30] and r.mouse.wheel == 4
    assert r.mouse.thumb == [0, 1] and r.mouse.disabled == 0b1001
    assert r.mouse.backlight[1] >> 3 == 3 and r.mouse.backlight[5] == 5
    assert cfg.load(r.path)["devices"][KEY]["settings"]["smartshift"] == 30


def test_unpaired_host_is_refused(rig):
    r = rig()
    with pytest.raises(ValueError):
        r.engine.switch_host(KEY, 2)
    r.engine.switch_host(KEY, 1)
    assert r.mouse.switched == 1


def test_low_battery_warns_once(rig):
    r = rig()
    for _ in range(2):
        r.mouse.event(d.BATTERY, 0, 9, 1, 0)
    r.sync()
    wait(lambda: r.low == [("Simulated Mouse 3000", 9)])


def test_sequence_types_text(rig):
    r = rig(sequences=[{"id": "s", "name": "S", "steps": [{"type": "text", "text": "Hi"}, {"type": "wait", "ms": 5}]}],
            profiles=[profile({"0x0053": {"type": "sequence", "id": "s"}})])
    r.mouse.event(d.REPROG, 0, 0, 0x53)
    wait(lambda: len(r.out.log) == 4)
    assert r.out.log[0] == (("KEY_LEFTSHIFT", "KEY_H"), True) and r.out.log[2] == (("KEY_I",), True)


@pytest.mark.parametrize("change", [
    {"version": 9}, {"ring": []}, {"devices": {"x": {"settings": {"reset": 1}}}},
    {"profiles": [profile({"0x0053": {"type": "keys", "keys": ["KEY_NOPE"]}})]},
    {"profiles": [profile({"0x0053": {"type": "explode"}})]}])
def test_bad_config_is_rejected(change):
    with pytest.raises(cfg.ConfigError):
        cfg.validate({**cfg.EMPTY, **change})


def test_characters():
    assert char_keys("?") == ["KEY_LEFTSHIFT", "KEY_SLASH"] and char_keys(" ") == ["KEY_SPACE"]
    with pytest.raises(ValueError):
        char_keys("é")


def test_rival_detection(tmp_path):
    def proc(pid, *argv):
        (tmp_path / pid).mkdir()
        (tmp_path / pid / "cmdline").write_bytes(b"\0".join(a.encode() for a in argv))
    proc("10", "vim", "solaar")
    assert find_rival(tmp_path) is None
    proc("11", "/usr/bin/python", "/home/x/.local/bin/solaar-tray", "--window=hide")
    assert find_rival(tmp_path) == "Solaar"


def test_descriptor_check():
    assert has_hidpp_reports(b"\x06\x00\xff\x85\x11") and not has_hidpp_reports(b"\x05\x01\x85\x02")


def test_thumb_smooth_scroll_takes_the_wheel(rig):
    r = rig(devices={KEY: {"settings": {"thumb_smooth": True}}})
    assert r.mouse.thumb[0] == 1
    for _ in range(12):
        r.mouse.event(d.THUMB, 0, 0, 1)
    wait(lambda: sum(x[1] for x in r.out.log) == 120)


def test_mouse_missed_at_start_is_found_without_a_connect_message(tmp_path, monkeypatch):
    monkeypatch.setattr("knurl.engine.RESCAN_SECONDS", 0.1)
    mouse = FakeMouse(asleep=True)
    threading.Timer(0.5, setattr, (mouse, "asleep", False)).start()
    rig = Rig(tmp_path, mouse=mouse)  # waits until the mouse is found
    try:
        assert rig.device.key == KEY
    finally:
        rig.engine.stop()


def test_silent_device_is_asked_less_and_less_often(tmp_path, monkeypatch):
    clock, asked = [1000.0], []
    monkeypatch.setattr("knurl.engine.time.monotonic", lambda: clock[0])
    engine = Engine(tmp_path / "config.json", None, rival=lambda: None, nodes=lambda: [])
    node = SimpleNamespace(path="/dev/fake", retry={1: (0, 4), 2: (0, 4)})

    def connect(node, index, wait):
        if index == 1:  # times out; slot 2 is refused by the receiver at once
            asked.append(clock[0])
            clock[0] += wait
    engine._connect = connect
    for _ in range(100):
        engine._find_devices(node, 0.5)
        clock[0] += 4
    gaps = [b - a for a, b in zip(asked, asked[1:])]
    assert gaps == sorted(gaps) and gaps[-1] >= 60
    assert node.retry[2] == (0, 4)


def test_refused_device_is_asked_again_later_and_at_once_when_it_connects(rig, monkeypatch):
    r = rig()
    engine, node = r.engine, next(iter(r.engine.nodes.values()))
    probe = d.Device.probe

    def busy(self):
        raise HidppError(8)
    monkeypatch.setattr(d.Device, "probe", busy)
    r.mouse.link(False)
    wait(lambda: not engine.sessions)
    r.mouse.link(True)
    wait(lambda: node.retry[1][0] > time.monotonic() + 50)
    monkeypatch.setattr(d.Device, "probe", probe)
    r.mouse.link(True)
    wait(lambda: engine.sessions)


def test_replugged_receiver_is_asked_for_connect_messages(rig, monkeypatch):
    r = rig()
    asked = []
    monkeypatch.setattr(Node, "enable_notifications", lambda node: asked.append(node))
    old = r.engine.nodes["/dev/fake"]
    old.close()
    r.engine.submit(r.engine._node_gone, old)
    r.engine.submit(r.engine.scan)
    wait(lambda: asked and asked[0] is not old and r.engine.sessions)
