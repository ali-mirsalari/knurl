"""Import bindings and settings from LogiOps (logid), usually /etc/logid.cfg.

LogiOps uses the libconfig format. Only what Knurl can do is imported:
key presses, gestures (on release), the wheel-mode toggle, thumb wheel
bindings, DPI, SmartShift, scroll direction and smooth scrolling. Anything
else is counted as skipped.
"""

import re
from pathlib import Path

from . import controls
from .actions import code

PATHS = (Path("/etc/logid.cfg"), Path.home() / ".config/logid.cfg")
TOKEN = re.compile(r"""
    \s+ | \#[^\n]* | //[^\n]* | /\*.*?\*/                  # space and comments
  | (?P<string>"(?:[^"\\]|\\.)*")
  | (?P<number>[-+]?(?:0[xX][0-9a-fA-F]+|\d+\.\d*(?:[eE][-+]?\d+)?|\d+(?:[eE][-+]?\d+)?)L{0,2})
  | (?P<name>[A-Za-z*][-A-Za-z0-9_*]*)
  | (?P<punct>[{}()\[\]=:;,])
""", re.X | re.S)


def tokens(text):
    pos, out = 0, []
    while pos < len(text):
        m = TOKEN.match(text, pos)
        if not m:
            raise ValueError(f"unexpected {text[pos:pos + 12]!r}")
        pos = m.end()
        for kind in ("string", "number", "name", "punct"):
            if m.group(kind) is not None:
                out.append((kind, m.group(kind)))
    return out


def parse(text):
    """libconfig text to dicts and lists."""
    toks, i = tokens(text), 0

    def peek():
        return toks[i] if i < len(toks) else (None, None)

    def take(expected=None):
        nonlocal i
        tok = peek()
        if expected and tok[1] != expected:
            raise ValueError(f"expected {expected}, got {tok[1]}")
        i += 1
        return tok

    def value():
        kind, text_ = take()
        if kind == "string":
            out = text_[1:-1].encode().decode("unicode_escape")
            while peek()[0] == "string":  # adjacent strings join
                out += take()[1][1:-1]
            return out
        if kind == "number":
            text_ = text_.rstrip("L")
            return int(text_, 16) if text_.lower().startswith(("0x", "-0x", "+0x")) else (
                float(text_) if any(c in text_ for c in ".eE") and not text_.lower().startswith("0x")
                else int(text_))
        if kind == "name" and text_.lower() in ("true", "false"):
            return text_.lower() == "true"
        if text_ == "{":
            return settings("}")
        if text_ in ("(", "["):
            close = ")" if text_ == "(" else "]"
            items = []
            while peek()[1] != close:
                items.append(value())
                if peek()[1] == ",":
                    take()
            take(close)
            return items
        raise ValueError(f"unexpected {text_}")

    def settings(close=None):
        out = {}
        while peek()[1] != close:
            kind, name = take()
            if kind != "name":
                raise ValueError(f"expected a name, got {name}")
            if peek()[1] in ("=", ":"):
                take()
            out[name] = value()
            if peek()[1] in (";", ","):
                take()
        if close:
            take(close)
        return out

    return settings()


def _keys(names):
    for name in names:
        code(name)  # raises ValueError for a key evdev does not know
    return list(names)


def _action(action):
    """One LogiOps action as a Knurl action, or None when Knurl has no match."""
    kind = str(action.get("type", "")).lower()
    if kind == "keypress":
        keys = action.get("keys")
        return {"type": "keys", "keys": _keys(keys if isinstance(keys, list) else [keys])}
    if kind == "togglesmartshift":
        return {"type": "ratchet"}
    if kind == "none":
        return {"type": "nothing"}
    return None


def convert(data):
    """Return ({device name: bindings}, {device name: settings}, items skipped)."""
    bindings, settings, skipped = {}, {}, 0
    for device in data.get("devices", []):
        name = device.get("name")
        if not name:
            continue
        found, values = {}, {}
        for button in device.get("buttons", []):
            try:
                action = button["action"]
                cid = f"0x{int(button['cid']):04x}"
                if str(action.get("type", "")).lower() == "gestures":
                    gestures = {}
                    for gesture in action.get("gestures", []):
                        direction = str(gesture.get("direction", "")).lower()
                        direction = "tap" if direction == "none" else direction
                        mode = str(gesture.get("mode", "OnRelease")).lower()
                        sub = _action(gesture.get("action", {}))
                        if direction in ("tap", "up", "down", "left", "right") and mode == "onrelease" and sub:
                            gestures[direction] = sub
                        else:
                            skipped += 1
                    if gestures:
                        found[cid] = {"type": "gesture", "gestures": gestures}
                else:
                    converted = _action(action)
                    if converted is None:
                        raise ValueError(action.get("type"))
                    found[cid] = converted
            except (KeyError, ValueError, TypeError, AttributeError):
                skipped += 1
        thumb = device.get("thumbwheel", {})
        for side, slot in (("right", controls.WHEEL_UP), ("left", controls.WHEEL_DOWN)):
            if side in thumb:
                try:
                    converted = _action(thumb[side].get("action", {}))
                    if converted is None:
                        raise ValueError(side)
                    found[slot] = converted
                    if "interval" in thumb[side]:
                        values["thumb_step"] = max(1, min(40, int(thumb[side]["interval"])))
                except (ValueError, TypeError, AttributeError):
                    skipped += 1
        if "invert" in thumb:
            values["thumb_invert"] = bool(thumb["invert"])
        if isinstance(device.get("dpi"), int):
            values["dpi"] = device["dpi"]
        shift = device.get("smartshift", {})
        if "on" in shift:
            values["ratchet"] = True
            values["smartshift"] = int(shift.get("threshold", 20)) if shift["on"] else 255
        scroll = device.get("hiresscroll", {})
        if "invert" in scroll:
            values["wheel_invert"] = bool(scroll["invert"])
        if "hires" in scroll:
            values["smooth"] = bool(scroll["hires"])
        if found:
            bindings[name] = found
        if values:
            settings[name] = values
    return bindings, settings, skipped


def find():
    return next((p for p in PATHS if p.exists()), None)


def load(path=None):
    path = Path(path) if path else find()
    if path is None:
        raise FileNotFoundError("logid.cfg")
    return convert(parse(path.read_text()))


def merge(config, bindings, settings):
    """Add imported bindings to the default profile and settings to matching known devices."""
    count = 0
    for key, device in config["devices"].items():
        name = device.get("name", "").lower()
        found = next((v for k, v in bindings.items() if k.lower() == name), None)
        if found:
            config["profiles"][0]["bindings"].setdefault(key, {}).update(found)
            count += len(found)
        values = next((v for k, v in settings.items() if k.lower() == name), None)
        if values:
            device.setdefault("settings", {}).update(values)
    return count
