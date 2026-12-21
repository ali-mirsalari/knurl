"""What a button can do, and the code that does it."""

import logging
import os
import subprocess
import threading
import time

from evdev import UInput, ecodes as e

log = logging.getLogger(__name__)

# id: (label, group, KWin shortcut or None, fallback keys)
PRESETS = {
    "copy": ("Copy", "Editing", None, ["KEY_LEFTCTRL", "KEY_C"]),
    "paste": ("Paste", "Editing", None, ["KEY_LEFTCTRL", "KEY_V"]),
    "cut": ("Cut", "Editing", None, ["KEY_LEFTCTRL", "KEY_X"]),
    "undo": ("Undo", "Editing", None, ["KEY_LEFTCTRL", "KEY_Z"]),
    "redo": ("Redo", "Editing", None, ["KEY_LEFTCTRL", "KEY_LEFTSHIFT", "KEY_Z"]),
    "back": ("Back", "Browsing", None, ["BTN_SIDE"]),
    "forward": ("Forward", "Browsing", None, ["BTN_EXTRA"]),
    "new_tab": ("New tab", "Browsing", None, ["KEY_LEFTCTRL", "KEY_T"]),
    "close_tab": ("Close tab", "Browsing", None, ["KEY_LEFTCTRL", "KEY_W"]),
    "reopen_tab": ("Reopen tab", "Browsing", None, ["KEY_LEFTCTRL", "KEY_LEFTSHIFT", "KEY_T"]),
    "next_tab": ("Next tab", "Browsing", None, ["KEY_LEFTCTRL", "KEY_TAB"]),
    "prev_tab": ("Previous tab", "Browsing", None, ["KEY_LEFTCTRL", "KEY_LEFTSHIFT", "KEY_TAB"]),
    "zoom_in": ("Zoom in", "Browsing", None, ["KEY_LEFTCTRL", "KEY_EQUAL"]),
    "zoom_out": ("Zoom out", "Browsing", None, ["KEY_LEFTCTRL", "KEY_MINUS"]),
    "play": ("Play / pause", "Media", None, ["KEY_PLAYPAUSE"]),
    "next": ("Next track", "Media", None, ["KEY_NEXTSONG"]),
    "previous": ("Previous track", "Media", None, ["KEY_PREVIOUSSONG"]),
    "volume_up": ("Volume up", "Media", None, ["KEY_VOLUMEUP"]),
    "volume_down": ("Volume down", "Media", None, ["KEY_VOLUMEDOWN"]),
    "mute": ("Mute", "Media", None, ["KEY_MUTE"]),
    "mic_mute": ("Mute microphone", "Media", None, ["KEY_MICMUTE"]),
    "brightness_up": ("Brightness up", "Media", None, ["KEY_BRIGHTNESSUP"]),
    "brightness_down": ("Brightness down", "Media", None, ["KEY_BRIGHTNESSDOWN"]),
    "overview": ("Window overview", "Desktop", "Overview", ["KEY_LEFTMETA", "KEY_W"]),
    "show_desktop": ("Show desktop", "Desktop", "Show Desktop", ["KEY_LEFTMETA", "KEY_D"]),
    "desktop_next": ("Desktop to the right", "Desktop", "Switch One Desktop to the Right",
                     ["KEY_LEFTMETA", "KEY_LEFTCTRL", "KEY_RIGHT"]),
    "desktop_prev": ("Desktop to the left", "Desktop", "Switch One Desktop to the Left",
                     ["KEY_LEFTMETA", "KEY_LEFTCTRL", "KEY_LEFT"]),
    "maximize": ("Maximize window", "Desktop", "Window Maximize", ["KEY_LEFTMETA", "KEY_PAGEUP"]),
    "minimize": ("Minimize window", "Desktop", "Window Minimize", ["KEY_LEFTMETA", "KEY_PAGEDOWN"]),
    "close_window": ("Close window", "Desktop", "Window Close", ["KEY_LEFTALT", "KEY_F4"]),
    "launcher": ("App launcher", "Desktop", None, ["KEY_LEFTMETA"]),
    "switch_window": ("Switch window", "Desktop", None, ["KEY_LEFTALT", "KEY_TAB"]),
    "screenshot": ("Screenshot", "Desktop", None, ["KEY_SYSRQ"]),
    "lock": ("Lock screen", "Desktop", None, ["KEY_LEFTMETA", "KEY_L"]),
    "middle_click": ("Middle click", "Mouse", None, ["BTN_MIDDLE"]),
    "left_click": ("Left click", "Mouse", None, ["BTN_LEFT"]),
    "right_click": ("Right click", "Mouse", None, ["BTN_RIGHT"]),
}
DIRECTIONS = ("tap", "up", "down", "left", "right")
SIMPLE = {"default": "Device default", "nothing": "Do nothing", "ring": "Open action ring",
          "ratchet": "Toggle wheel ratchet"}
KEY_HOLD = 0.012  # seconds a tapped shortcut stays down


def code(name):
    value = e.ecodes.get(name) if isinstance(name, str) else None
    if not isinstance(value, int) or not name.startswith(("KEY_", "BTN_")):
        raise ValueError(f"unknown key {name!r}")
    return value


def validate_action(action, in_sequence=False, nested=False):
    kind = action["type"]
    if kind == "preset":
        if action["id"] not in PRESETS:
            raise ValueError(f"unknown preset {action['id']!r}")
    elif kind == "keys":
        if not action["keys"]:
            raise ValueError("a shortcut needs at least one key")
        for key in action["keys"]:
            code(key)
    elif kind == "launch":
        if not isinstance(action["command"], str) or not action["command"].strip():
            raise ValueError("a launch action needs a command")
    elif kind == "dpi":
        if not action["values"] or not all(isinstance(v, int) and v > 0 for v in action["values"]):
            raise ValueError("a DPI action needs values")
    elif kind == "host":
        if not isinstance(action["index"], int):
            raise ValueError("a host action needs a slot number")
    elif kind == "sequence" and not in_sequence:
        str(action["id"])
    elif kind == "text" and in_sequence:
        for char in action["text"]:
            char_keys(char)
    elif kind == "wait" and in_sequence:
        if not 0 <= action["ms"] <= 60000:
            raise ValueError("a wait must be 0 to 60000 ms")
    elif kind == "gesture" and not in_sequence and not nested:
        for direction, sub in action["gestures"].items():
            if direction not in DIRECTIONS:
                raise ValueError(f"unknown direction {direction!r}")
            validate_action(sub, nested=True)
    elif kind not in SIMPLE:
        raise ValueError(f"action {kind!r} is not allowed here")


def key_label(name):
    special = {"KEY_LEFTMETA": "Super", "KEY_LEFTCTRL": "Ctrl", "KEY_LEFTSHIFT": "Shift",
               "KEY_LEFTALT": "Alt", "KEY_RIGHTALT": "AltGr", "KEY_EQUAL": "=", "KEY_MINUS": "-",
               "KEY_SYSRQ": "Print"}
    return special.get(name, name.split("_", 1)[1].capitalize())


def describe(action, sequences=()):
    kind = (action or {}).get("type", "default")
    if kind == "preset":
        return PRESETS[action["id"]][0]
    if kind == "keys":
        return " + ".join(key_label(k) for k in action["keys"])
    if kind == "launch":
        return f"Run {action['command']}"
    if kind == "dpi":
        return "Cycle DPI " + " / ".join(map(str, action["values"]))
    if kind == "host":
        return f"Switch to computer {action['index'] + 1}"
    if kind == "sequence":
        return next((s["name"] for s in sequences if s["id"] == action["id"]), "Missing sequence")
    if kind == "gesture":
        return "Gestures"
    if kind == "text":
        return f"Type “{action['text']}”"
    if kind == "wait":
        return f"Wait {action['ms']} ms"
    return SIMPLE.get(kind, kind)


_PLAIN = dict(zip("-=[];'`\\,./ \n\t", "MINUS EQUAL LEFTBRACE RIGHTBRACE SEMICOLON APOSTROPHE GRAVE "
                  "BACKSLASH COMMA DOT SLASH SPACE ENTER TAB".split()))
_SHIFTED = dict(zip('!@#$%^&*()_+{}:"~|<>?', "1234567890-=[];'`\\,./"))


def char_keys(char):
    """Keys that type one character on a US layout."""
    shift = char.isupper() or char in _SHIFTED
    base = _SHIFTED.get(char, char.lower())
    name = f"KEY_{_PLAIN.get(base, base.upper())}"
    if name not in e.ecodes or not char.isascii():
        raise ValueError(f"cannot type {char!r}: only US-layout characters work")
    return (["KEY_LEFTSHIFT"] if shift else []) + [name]


class Output:
    """Virtual keyboard and mouse."""

    def __init__(self):
        keys = [v for k, v in e.ecodes.items() if isinstance(v, int) and k.startswith("KEY_")
                and 0 < v < 0x2E0 and k not in ("KEY_MAX", "KEY_CNT")]
        buttons = [e.BTN_LEFT, e.BTN_RIGHT, e.BTN_MIDDLE, e.BTN_SIDE, e.BTN_EXTRA]
        wheel = [e.REL_X, e.REL_Y, e.REL_WHEEL, e.REL_HWHEEL, e.REL_WHEEL_HI_RES, e.REL_HWHEEL_HI_RES]
        self._ui = UInput({e.EV_KEY: sorted(set(keys + buttons)), e.EV_REL: wheel}, name="Knurl virtual input")
        self._lock = threading.Lock()
        self._rest = {False: 0, True: 0}

    def keys(self, names, down):
        with self._lock:
            for name in names if down else reversed(names):
                self._ui.write(e.EV_KEY, code(name), int(down))
                self._ui.syn()

    def scroll(self, units, horizontal=False):
        """Scroll by 1/120ths of a notch, keeping legacy whole-notch events in step."""
        fine, coarse = ((e.REL_HWHEEL_HI_RES, e.REL_HWHEEL) if horizontal
                        else (e.REL_WHEEL_HI_RES, e.REL_WHEEL))
        with self._lock:
            self._ui.write(e.EV_REL, fine, units)
            self._rest[horizontal] += units
            notches = int(self._rest[horizontal] / 120)
            if notches:
                self._rest[horizontal] -= notches * 120
                self._ui.write(e.EV_REL, coarse, notches)
            self._ui.syn()

    def close(self):
        self._ui.close()


def child_environment():
    return {k: v for k, v in os.environ.items() if k not in ("INVOCATION_ID", "NOTIFY_SOCKET", "JOURNAL_STREAM")}


def launch(command):
    """Run a command the user configured, detached from the agent."""
    subprocess.Popen(["systemd-run", "--user", "--quiet", "--collect", "--", "sh", "-c", command]
                     if os.path.exists("/usr/bin/systemd-run") else ["sh", "-c", command],
                     env=child_environment(), start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class Runner:
    """Performs actions. `desktop(shortcut)` returns True if the desktop handled it."""

    def __init__(self, output, desktop=lambda name: False, show_ring=lambda: None, sequences=lambda: []):
        self.output, self.desktop, self.show_ring, self.sequences = output, desktop, show_ring, sequences
        self._sequence = threading.Lock()

    def press(self, action, device):
        """Start an action. Returns the keys now held, to pass to `release`."""
        kind = action["type"]
        if kind == "preset":
            _label, _group, shortcut, keys = PRESETS[action["id"]]
            if shortcut and self.desktop(shortcut):
                return []
            self.output.keys(keys, True)
            return keys
        if kind == "keys":
            self.output.keys(action["keys"], True)
            return action["keys"]
        if kind == "launch":
            launch(action["command"])
        elif kind == "ring":
            self.show_ring()
        elif kind == "sequence":
            threading.Thread(target=self._run_sequence, args=(action["id"], device), daemon=True).start()
        elif device and kind == "ratchet":
            device.set("ratchet", not device.state.get("ratchet"))
        elif device and kind == "dpi":
            values, now = action["values"], device.state.get("dpi")
            device.set("dpi", values[(values.index(now) + 1) % len(values)] if now in values else values[0])
        elif device and kind == "host":
            device.switch_host(action["index"])
        return []

    def release(self, keys):
        if keys:
            self.output.keys(keys, False)

    def tap(self, action, device):
        held = self.press(action, device)
        if held:
            # A real keystroke lasts a few milliseconds. Releasing in the same instant can make
            # the desktop miss a shortcut, or read Meta+key as a lone Meta and open the launcher.
            time.sleep(KEY_HOLD)
        self.release(held)

    def _run_sequence(self, sequence_id, device):
        if not self._sequence.acquire(blocking=False):
            return  # one at a time, so a repeated press cannot interleave keys
        try:
            for step in next((s["steps"] for s in self.sequences() if s["id"] == sequence_id), []):
                if step["type"] == "wait":
                    time.sleep(step["ms"] / 1000)
                elif step["type"] == "text":
                    for char in step["text"]:
                        self.tap({"type": "keys", "keys": char_keys(char)}, device)
                        time.sleep(0.004)
                else:
                    self.tap(step, device)
                    time.sleep(0.03)
        except Exception:
            log.exception("Sequence %s stopped", sequence_id)
        finally:
            self._sequence.release()
