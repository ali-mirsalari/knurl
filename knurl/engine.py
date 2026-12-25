"""Connects devices, settings and actions. All HID work happens on one thread."""

import copy
import logging
import os
import queue
import threading
import time

from . import config as cfg
from .controls import PSEUDO, WHEEL_DOWN, WHEEL_UP
from .device import Device
from .hidpp import RECEIVER, SHORT, HidppError, Node, Offline, find_nodes

log = logging.getLogger(__name__)

GESTURE_MM = 5.0       # default hand travel for a swipe; the user can change it per device
TAP_SLACK_MM = 2.0     # a press that drifts further than this is not a tap
THUMB_NOTCH = 12       # thumb wheel counts per scroll notch, and per action unless set
RESCAN_SECONDS = 4
FIRST_WAIT, RETRY_WAIT = 2.5, 0.5  # seconds to wait for an answer; button events wait meanwhile
SLOW_ANSWER = 0.3  # seconds; a slot that keeps the engine waiting longer is asked less often
MAX_RETRY_SECONDS = 60
RIVALS = {"solaar": "Solaar", "solaar-tray": "Solaar", "logid": "LogiOps"}


def find_rival(proc="/proc"):
    """Name another running program that also controls Logitech devices."""
    for pid in filter(str.isdigit, os.listdir(proc)):
        try:
            with open(f"{proc}/{pid}/cmdline", "rb") as f:
                argv = f.read().split(b"\0")[:2]
        except OSError:
            continue
        for i, arg in enumerate(argv):
            name = os.path.basename(arg.decode("utf-8", "replace"))
            interpreted = i == 1 and b"python" in os.path.basename(argv[0])
            if name in RIVALS and (i == 0 or interpreted):
                return RIVALS[name]
    return None


def desktop_scroll_factor(path=None):
    """The scroll speed the desktop gives Logitech mice (KDE Plasma's per-device setting), or 1."""
    import configparser
    import os
    path = path or os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "kcminputrc")
    parser = configparser.ConfigParser(strict=False, interpolation=None)
    parser.optionxform = str
    try:
        parser.read(path, encoding="utf-8")
    except (configparser.Error, UnicodeDecodeError):
        return 1.0
    for section in parser.sections():
        # [Libinput][1133][<product>][<name> Mouse]; 1133 is Logitech's USB vendor id.
        if section.startswith("Libinput][1133]") and section.endswith("Mouse"):
            try:
                factor = float(parser[section].get("ScrollFactor", "1"))
            except ValueError:
                continue
            if 0.1 <= factor <= 10:
                return factor
    return 1.0


class Gesture:
    """Decides between a tap and a swipe while a button is held.

    Nothing happens while the hand moves: the action runs once, when the
    button is released. The direction comes from the farthest point the hand
    reached, not from where it stopped, so a hand that drifts back before
    letting go does not reverse the swipe.

    The first movement report after the press is left out. The mouse sends
    in it the movement from before the press, often many millimetres: the
    hand moving back into place before the next swipe. Counted, it reads a
    right swipe as left and an up swipe as down.
    The distance is measured on the desk, not in sensor counts, so a swipe
    feels the same at any DPI.
    """

    def __init__(self, dpi=1000, mm=GESTURE_MM):
        self.x = self.y = 0
        self.peak, self.moves, self.start = (0, 0), 0, time.monotonic()
        self.counts_per_mm = (dpi or 1000) / 25.4
        self.distance, self.fired = max(40.0, self.counts_per_mm * mm), False
        self.slack = self.distance * TAP_SLACK_MM / mm
        self.result, self.stale, self.before = None, True, (0, 0)

    def move(self, dx, dy):
        if self.stale:  # movement from before the press
            self.stale, self.before = False, (dx, dy)
            return
        self.x, self.y = self.x + dx, self.y + dy
        self.moves += 1
        if self.x * self.x + self.y * self.y > self.peak[0] ** 2 + self.peak[1] ** 2:
            self.peak = (self.x, self.y)

    def finish(self):
        """On release: the swipe if it went far enough, "tap" if the hand stayed still, else None."""
        if self.fired:
            return None
        self.fired = True
        self.result = self._decide()
        return self.result

    def _decide(self):
        result = self._read(*self.peak)
        if result is None:
            # A very fast flick is already under way when the first report is
            # sent. A swipe that falls just short takes that report back, but
            # only when it points the same way, so it can never turn a swipe.
            px, py = self.peak
            bx, by = self.before
            along = bx * px > 0 if abs(px) >= abs(py) else by * py > 0
            if along:
                result = self._read(px + bx, py + by)
        return result

    def _read(self, px, py):
        major, minor = sorted((abs(px), abs(py)), reverse=True)
        if major >= self.distance:
            if minor > major * 0.85:
                return None  # a true diagonal: neither direction was meant
            if abs(px) >= abs(py):
                return "right" if px > 0 else "left"
            return "down" if py > 0 else "up"
        return "tap" if major <= self.slack else None

    def describe(self):
        """One line for the log: the movement in mm and what it was read as."""
        mm = lambda v: v / self.counts_per_mm  # noqa: E731
        return (f"peak ({mm(self.peak[0]):+.1f}, {mm(self.peak[1]):+.1f}) mm, "
                f"end ({mm(self.x):+.1f}, {mm(self.y):+.1f}) mm, {self.moves} moves, "
                f"{(time.monotonic() - self.start) * 1000:.0f} ms, need {mm(self.distance):.1f} mm "
                f"-> {self.result or 'nothing'} (left out from before the press: "
                f"{mm(self.before[0]):+.1f}, {mm(self.before[1]):+.1f} mm)")


class Session:
    """Run-time input state of one connected device."""

    def __init__(self, device):
        self.device, self.bindings, self.settings = device, {}, {}
        self.pressed, self.held, self.gestures = set(), {}, {}
        self.thumb, self.scroll_rest, self.thumb_rest = 0, 0.0, 0.0


class Engine:
    def __init__(self, path, runner, on_change=lambda: None, on_low_battery=lambda name, pct: None,
                 rival=find_rival, nodes=find_nodes, open_node=Node, scroll_factor=1.0):
        self.path, self.runner = path, runner
        # Smooth scrolling leaves through Knurl's virtual device, which the desktop's per-mouse
        # scroll speed does not cover: Knurl applies that speed itself unless the user sets one.
        self.scroll_factor = scroll_factor
        self.on_change, self.on_low_battery = on_change, on_low_battery
        self._find_rival, self._find_nodes, self._open_node = rival, nodes, open_node
        self.config = cfg.load(path)
        self.sessions, self.nodes = {}, {}
        self.app, self.rival, self.active = "", None, False
        self.profile = self.config["profiles"][0]
        self._warned, self._failed, self._queue = set(), {}, queue.Queue()
        self._thread = threading.Thread(target=self._loop, name="engine", daemon=True)

    # --- thread control

    def start(self):
        self._thread.start()

    def stop(self):
        """Hand every device back to its normal behaviour, then stop."""
        self._queue.put(None)
        self._thread.join(8)

    def submit(self, func, *args):
        self._queue.put((func, args))

    def _loop(self):
        next_scan = 0
        while True:
            try:
                item = self._queue.get(timeout=max(0.05, next_scan - time.monotonic()))
            except queue.Empty:
                item = (self.scan, ())
            if item is None:
                break
            self._guard(item[0], *item[1])
            if time.monotonic() >= next_scan:
                self._guard(self.scan)
                next_scan = time.monotonic() + RESCAN_SECONDS
        for session in list(self.sessions.values()):
            self._guard(self._let_go, session)
        for node in list(self.nodes.values()):
            node.close()

    def _guard(self, func, *args):
        try:
            func(*args)
        except Offline:
            log.info("%s: device did not answer", func.__name__)
        except Exception:
            log.exception("%s failed", func.__name__)

    # --- finding devices

    def scan(self):
        before = (self.rival, self.active, len(self.sessions))
        self.rival = self._find_rival()
        new = []
        for path, product, name, receiver in self._find_nodes():
            if path in self.nodes:
                continue
            try:
                node = self._open_node(path, self._event, self._closed)
            except OSError as error:
                if self._failed.get(path) != str(error):
                    log.warning("Cannot open %s: %s", path, error)
                self._failed[path] = str(error)
                continue
            self._failed.pop(path, None)
            self.nodes[path] = node
            node.receiver = receiver
            node.retry = {index: (0, RESCAN_SECONDS) for index in (range(1, 7) if receiver else [RECEIVER])}
            new.append(node)
            if receiver and self.active and not self.rival:
                self._guard(node.enable_notifications)
        # While another program is in control, only look once at what is there.
        for node in new if self.rival else list(self.nodes.values()):
            self._find_devices(node, FIRST_WAIT if node in new else RETRY_WAIT)
        active = self.config["enabled"] and not self.rival
        if active != self.active:
            self.active = active
            for node in self.nodes.values():
                if active and node.receiver:
                    self._guard(node.enable_notifications)
            for session in list(self.sessions.values()):
                session.device.diverted.clear()  # the other program may have changed these
                if active:
                    self._guard(self._take_over, session)
                elif not self.rival:
                    self._guard(self._let_go, session)
        if before != (self.rival, self.active, len(self.sessions)):
            self.on_change()

    def _find_devices(self, node, wait):
        """Ask every slot without a device. A device that is already awake sends no
        connect message, so one that missed its first question must be asked again.

        A receiver answers at once for a device it cannot reach. A device that lets
        the question time out holds up the engine, so it is asked less and less often.
        """
        for index, (due, pause) in list(node.retry.items()):
            if (node.path, index) in self.sessions or time.monotonic() < due:
                continue
            start = time.monotonic()
            self._connect(node, index, wait)
            if node.retry[index][0] > start:
                continue  # refused: already put off
            now = time.monotonic()
            if (node.path, index) in self.sessions or now - start < SLOW_ANSWER:
                node.retry[index] = (0, RESCAN_SECONDS)
            else:
                node.retry[index] = (now + pause, min(pause * 2, MAX_RETRY_SECONDS))

    def _connect(self, node, index, wait=FIRST_WAIT):
        device = Device(node, index)
        try:
            if not device.ping(wait):
                return
            device.probe()
        except Offline:
            return
        except HidppError as error:
            if node.retry[index][1] < MAX_RETRY_SECONDS:  # say it once, not every minute
                log.warning("Skipping device %d on %s: %s", index, node.path, error)
            node.retry[index] = (time.monotonic() + MAX_RETRY_SECONDS, MAX_RETRY_SECONDS)
            return
        session = Session(device)
        self.sessions[(node.path, index)] = session
        entry = self.config["devices"].setdefault(device.key, {"settings": {}})
        entry.update(name=device.info["name"], kind=device.info["kind"])
        log.info("Connected: %s", device.info["name"])
        if self.active:
            self._guard(self._take_over, session)
        self._check_battery(device)
        self.on_change()

    def _disconnect(self, key):
        session = self.sessions.pop(key, None)
        if session:
            self._release_all(session)
            self.on_change()

    def _closed(self, node):
        self.submit(self._node_gone, node)

    def _node_gone(self, node):
        self.nodes.pop(node.path, None)
        for key in [k for k in self.sessions if k[0] == node.path]:
            self._disconnect(key)

    # --- applying settings

    def _take_over(self, session):
        device = session.device
        session.settings = dict(self.config["devices"].get(device.key, {}).get("settings", {}))
        for name, value in session.settings.items():
            if name in cfg.SETTING_NAMES and device.state.get(name) != value:
                try:
                    device.set(name, value)
                except HidppError as error:
                    log.warning("%s refused %s=%r: %s", device.info["name"], name, value, error)
        self._apply_bindings(session)

    def _apply_bindings(self, session):
        device = session.device
        self._release_all(session)
        session.bindings = cfg.bindings_for(self.config, self.profile, device.key)
        for control in device.controls:
            if control.divertable and not control.virtual:
                action = session.bindings.get(control.key)
                raw = bool(action and action["type"] == "gesture" and control.raw_xy)
                device.divert(control.cid, bool(action), raw)
        if "thumb_invert" in device.state:
            # Knurl takes the thumb wheel for bindings, a custom speed, or smooth sideways scrolling.
            wanted = (any(k in session.bindings for k in PSEUDO) or session.settings.get("thumb_speed", 1) != 1
                      or session.settings.get("thumb_smooth", False))
            if device.state["thumb_diverted"] != wanted:
                device.set("thumb_diverted", wanted)

    def _let_go(self, session):
        """Stop intercepting input. Plain settings such as DPI stay as they are."""
        self._release_all(session)
        device = session.device
        for control in device.controls:
            if control.divertable and not control.virtual:
                device.divert(control.cid, False)
        if device.state.get("thumb_diverted"):
            device.set("thumb_diverted", False)
        if device.state.get("smooth"):
            device.set("smooth", False)

    def _release_all(self, session):
        for keys in session.held.values():
            self.runner.release(keys)
        session.held.clear()
        session.gestures.clear()
        session.pressed.clear()

    def set_app(self, app):
        if app == self.app:
            return
        self.app = app
        profile = cfg.profile_for(self.config, app)
        if profile is not self.profile:
            self.profile = profile
            if self.active:
                for session in list(self.sessions.values()):
                    self._guard(self._apply_bindings, session)
        self.on_change()

    def replace_config(self, data):
        """Save a full config and apply what differs."""
        data = cfg.validate(data)
        cfg.save(self.path, data)
        self.config = data
        self.profile = cfg.profile_for(data, self.app)
        for session in list(self.sessions.values()):
            data["devices"].setdefault(session.device.key, {
                "settings": {}, "name": session.device.info["name"], "kind": session.device.info["kind"]})
            if self.active:
                self._guard(self._take_over, session)
        self.scan()
        self.on_change()

    def refresh(self):
        for session in list(self.sessions.values()):
            self._guard(session.device.refresh)
        self.on_change()

    def switch_host(self, device_key, index):
        for session in self.sessions.values():
            if session.device.key == device_key:
                return session.device.switch_host(index)
        raise ValueError("That device is not connected")

    def snapshot(self):
        online = {s.device.key: s.device.describe() for s in list(self.sessions.values())}
        devices = list(online.values()) + [
            {"key": k, "online": False, "name": d.get("name", "Device"), "kind": d.get("kind", "device")}
            for k, d in self.config["devices"].items() if k not in online]
        return copy.deepcopy({"devices": devices, "config": self.config, "app": self.app, "rival": self.rival, "scroll_factor": self.scroll_factor,
                              "active": self.active, "profile": self.profile["id"], "errors": self._failed})

    # --- events

    def _event(self, node, packet):
        self.submit(self._handle, node, packet)

    def _handle(self, node, packet):
        key = (node.path, packet[1])
        if packet[0] == SHORT and packet[2] == 0x41:
            node.retry[packet[1]] = (0, RESCAN_SECONDS)
            if packet[4] & 0x40:
                self._disconnect(key)
            elif key not in self.sessions:
                self._connect(node, packet[1])
            return
        session = self.sessions.get(key)
        event = session and session.device.decode(packet)
        if not event:
            return
        kind, value = event
        if kind == "battery":
            session.device.state["battery"] = value
            self._check_battery(session.device)
            self.on_change()
        elif kind == "ratchet":
            session.device.state["ratchet"] = value
            self.on_change()
        elif kind == "reconnected":
            session.device.diverted.clear()
            session.device.refresh()
            if self.active:
                self._take_over(session)
            self.on_change()
        elif self.active:
            getattr(self, f"_on_{kind}")(session, value)

    def _on_buttons(self, session, now):
        for cid in now - session.pressed:
            action = session.bindings.get(f"0x{cid:04x}")
            if not action:
                continue
            if action["type"] == "gesture":
                session.gestures[cid] = Gesture(session.device.state.get("dpi"),
                                                session.settings.get("gesture_mm", GESTURE_MM))
            else:
                session.held[cid] = self.runner.press(action, session.device)
        for cid in session.pressed - now:
            self.runner.release(session.held.pop(cid, []))
            gesture = session.gestures.pop(cid, None)
            ending = gesture and gesture.finish()
            if gesture:
                log.info("gesture 0x%04x: %s", cid, gesture.describe())
            if ending:
                self._swipe(session, cid, ending)
        session.pressed = now

    def _on_move(self, session, delta):
        for gesture in session.gestures.values():
            gesture.move(*delta)

    def _swipe(self, session, cid, direction):
        action = session.bindings.get(f"0x{cid:04x}", {}).get("gestures", {}).get(direction)
        if action:
            self.runner.tap(action, session.device)

    def _on_thumb(self, session, rotation):
        up, down = session.bindings.get(WHEEL_UP), session.bindings.get(WHEEL_DOWN)
        if not up and not down:
            speed = session.settings.get("thumb_speed", self.scroll_factor)
            units = rotation * 120 / THUMB_NOTCH * speed + session.thumb_rest
            session.thumb_rest = units - int(units)
            if int(units):
                self.runner.output.scroll(int(units), horizontal=True)
            return
        if session.thumb * rotation < 0:
            session.thumb = 0  # turning back starts a new notch
        session.thumb += rotation
        step = max(1, session.settings.get("thumb_step", THUMB_NOTCH))
        while abs(session.thumb) >= step:
            forward = session.thumb < 0  # the sensor counts backwards
            session.thumb += step if forward else -step
            action = up if forward else down
            if action:
                self.runner.tap(action, session.device)

    def _on_wheel(self, session, delta):
        multiplier = session.device.info.get("wheel_multiplier", 1)
        speed = session.settings.get("scroll_speed", self.scroll_factor)
        units = delta * 120 / multiplier * speed + session.scroll_rest
        session.scroll_rest = units - int(units)
        if int(units):
            self.runner.output.scroll(int(units))

    def _check_battery(self, device):
        battery = device.state.get("battery")
        if not battery:
            return
        if battery["charging"] or battery["percent"] > self.config["low_battery"]:
            self._warned.discard(device.key)
        elif device.key not in self._warned:
            self._warned.add(device.key)
            self.on_low_battery(device.info["name"], battery["percent"])
