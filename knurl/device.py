"""One HID++ 2.0 device: what it supports, its state, and changes to it."""

import struct
from dataclasses import dataclass

from .controls import control_name
from .hidpp import HidppError, Offline

ROOT, FEATURE_SET, FIRMWARE, NAME, FRIENDLY_NAME = 0x0000, 0x0001, 0x0003, 0x0005, 0x0007
BATTERY_OLD, BATTERY_VOLTAGE, BATTERY = 0x1000, 0x1001, 0x1004
CHANGE_HOST, HOSTS, BACKLIGHT, REPROG, RECONNECT = 0x1814, 0x1815, 0x1982, 0x1B04, 0x1D4B
SMART_SHIFT, SMART_SHIFT_2, HIRES, THUMB = 0x2110, 0x2111, 0x2121, 0x2150
DPI, DPI_EXT, DISABLE_KEYS = 0x2201, 0x2202, 0x4521
# Three generations of the Fn row swap: per host (newest), global, and the original.
FN_SWAP, FN_SWAP_GLOBAL, FN_SWAP_OLD = 0x40A3, 0x40A2, 0x40A0

USED = (FIRMWARE, NAME, FRIENDLY_NAME, BATTERY_OLD, BATTERY_VOLTAGE, BATTERY, CHANGE_HOST, HOSTS, BACKLIGHT,
        REPROG, RECONNECT, SMART_SHIFT, SMART_SHIFT_2, HIRES, THUMB, DPI, DPI_EXT, FN_SWAP, FN_SWAP_GLOBAL,
        FN_SWAP_OLD, DISABLE_KEYS)
LOCK_KEYS = ("Caps Lock", "Num Lock", "Scroll Lock", "Insert", "Super")
KINDS = {0: "keyboard", 1: "remote", 2: "numpad", 3: "mouse", 4: "touchpad", 5: "trackball"}


@dataclass
class Control:
    cid: int
    divertable: bool
    raw_xy: bool
    is_fn: bool
    virtual: bool
    position: int = 0  # 1-12 for the F-key row, 0 for elsewhere

    @property
    def key(self):
        return f"0x{self.cid:04x}"


def parse_dpi_list(data):
    """Decode a DPI list: plain values, or `low, 0xE000|step, high` ranges."""
    values = []
    words = struct.unpack(f"!{len(data) // 2}H", data[: len(data) // 2 * 2])
    i = 0
    while i < len(words) and words[i]:
        if words[i] >> 13 == 0b111 and values and i + 1 < len(words):
            step, high = words[i] & 0x1FFF, words[i + 1]
            values.extend(range(values[-1] + step, high + 1, step) if step else [high])
            i += 1
        else:
            values.append(words[i])
        i += 1
    return values


def parse_battery(data):
    percent, level, status = data[0], data[1], data[2]
    if not percent:  # some devices report only a coarse level
        percent = next((p for bit, p in ((8, 100), (4, 50), (2, 20), (1, 5)) if level & bit), 0)
    return {"percent": percent, "charging": status in (1, 2, 3)}


# Rechargeable lithium cell: millivolts to percent, between these points.
VOLTAGE_CURVE = ((4186, 100), (4067, 90), (3989, 80), (3922, 70), (3859, 60), (3811, 50), (3778, 40),
                 (3751, 30), (3717, 20), (3671, 10), (3646, 5), (3579, 2), (3500, 0))


def parse_voltage(data):
    millivolts, flags = struct.unpack("!HB", bytes(data[:3]))
    percent = 0
    if millivolts >= VOLTAGE_CURVE[0][0]:
        percent = 100
    else:
        for (high, p_high), (low, p_low) in zip(VOLTAGE_CURVE, VOLTAGE_CURVE[1:]):
            if low <= millivolts <= high:
                percent = round(p_low + (p_high - p_low) * (millivolts - low) / (high - low))
                break
    return {"percent": percent, "charging": bool(flags & 0x80)}


def parse_old_battery(data):
    return {"percent": data[0], "charging": data[2] in (1, 2, 3, 4)}


class Device:
    def __init__(self, node, index):
        self.node, self.index = node, index
        self.features, self.controls, self.info, self.state = {}, [], {}, {}
        self.key = None
        self.diverted = {}  # cid -> (diverted, raw_xy) as last written by us
        self._dpi_extra = (False, 0)  # extended DPI: separate Y axis, lift-off distance

    # --- requests

    def call(self, feature, function=0, *params):
        if feature != ROOT and feature not in self.features:
            raise HidppError(6)
        return self.node.request(self.index, self.features.get(feature, 0), function, bytes(params))

    def has(self, *features):
        return any(f in self.features for f in features)

    def ping(self, timeout=2.5):
        reply = self.node.request(self.index, 0, 1, b"\0\0\x5a", timeout=timeout)
        return reply[0] >= 2

    # --- discovery

    def probe(self):
        for feature in USED:
            index = self.call(ROOT, 0, feature >> 8, feature & 0xFF)[0]
            if index:
                self.features[feature] = index
        name = self._read_name()
        kind = KINDS.get(self.call(NAME, 2)[0], "device") if self.has(NAME) else "device"
        unit, firmware = "", ""
        if self.has(FIRMWARE):
            reply = self.call(FIRMWARE, 0)
            unit = reply[1:5].hex()
            for i in range(reply[0]):
                fw = self.call(FIRMWARE, 1, i)
                if fw[0] & 0x0F == 0:
                    prefix = fw[1:4].decode("ascii", "replace").strip("\0 ")
                    firmware = f"{prefix} {fw[4]:02X}.{fw[5]:02X}.B{fw[6]:02X}{fw[7]:02X}"
        self.key = unit if unit.strip("0") else name.lower().replace(" ", "-")
        self.info = {"name": name, "kind": kind, "firmware": firmware}
        if self.has(REPROG):
            for i in range(self.call(REPROG, 0)[0]):
                r = self.call(REPROG, 1, i)
                flags, extra = r[4], r[8]
                self.controls.append(Control(
                    cid=r[0] << 8 | r[1], divertable=bool(flags & 0x20), raw_xy=bool(extra & 1),
                    is_fn=bool(flags & 0x02), virtual=bool(flags & 0x80), position=r[5]))
        if self.has(DPI_EXT):
            self.info["dpi_values"] = self._extended_dpi_list()
        elif self.has(DPI):
            self.info["dpi_values"] = parse_dpi_list(self.call(DPI, 1, 0)[1:])
        if self.has(HIRES):
            self.info["wheel_multiplier"] = self.call(HIRES, 0)[0] or 1
        if self.has(BACKLIGHT):
            self.info["backlight_levels"] = self.call(BACKLIGHT, 2)[0] or 8
        if self.has(DISABLE_KEYS):
            mask = self.call(DISABLE_KEYS, 0)[0]
            self.info["lock_keys"] = [k for i, k in enumerate(LOCK_KEYS) if mask >> i & 1]
        self.refresh()

    def _extended_dpi_list(self):
        """The X-axis DPI list of the extended DPI feature, read a page at a time."""
        data = b""
        for page in range(16):
            data += bytes(self.call(DPI_EXT, 2, 0, 0, page)[3:])
            if data[-2:] == b"\0\0":
                break
        return parse_dpi_list(data)

    def _read_name(self):
        if not self.has(NAME):
            return "Logitech device"
        length, name = self.call(NAME, 0)[0], b""
        while len(name) < length:
            chunk = self.call(NAME, 1, len(name))
            name += chunk[:min(16, length - len(name))]
        return name.decode("utf-8", "replace")

    # --- reading state

    def refresh(self):
        s = {}
        if self.has(BATTERY):
            s["battery"] = parse_battery(self.call(BATTERY, 1))
        elif self.has(BATTERY_OLD):
            s["battery"] = parse_old_battery(self.call(BATTERY_OLD, 0))
        elif self.has(BATTERY_VOLTAGE):
            s["battery"] = parse_voltage(self.call(BATTERY_VOLTAGE, 0))
        if self.has(DPI_EXT):
            r = self.call(DPI_EXT, 5, 0)
            s["dpi"] = r[1] << 8 | r[2]
            self._dpi_extra = (bool(self.call(DPI_EXT, 1, 0)[2] & 1), r[9])  # separate Y axis, lift-off distance
        elif self.has(DPI):
            r = self.call(DPI, 2, 0)
            s["dpi"] = r[1] << 8 | r[2]
        if self.has(SMART_SHIFT_2, SMART_SHIFT):
            r = self.call(SMART_SHIFT_2, 1) if self.has(SMART_SHIFT_2) else self.call(SMART_SHIFT, 0)
            s["ratchet"], s["smartshift"] = r[0] == 2, r[1]
        if self.has(HIRES):
            mode = self.call(HIRES, 1)[0]
            s["wheel_invert"], s["smooth"] = bool(mode & 4), mode & 3 == 3
        if self.has(THUMB):
            r = self.call(THUMB, 1)
            s["thumb_diverted"], s["thumb_invert"] = bool(r[0]), bool(r[1] & 1)
        if self.has(BACKLIGHT):
            r = struct.unpack("<BBBHBHHH", self.call(BACKLIGHT, 0)[:12])
            s["backlight_mode"] = ("off" if not r[0] else "manual" if r[1] >> 3 & 3 == 3 else "auto")
            s["backlight_level"] = r[4]
        if self.has(FN_SWAP):
            s["fn_swap"] = bool(self.call(FN_SWAP, 0, self._host())[1])
        elif self.has(FN_SWAP_GLOBAL, FN_SWAP_OLD):
            s["fn_swap"] = bool(self.call(self._fn_feature(), 0)[0] & 1)
        if self.has(DISABLE_KEYS):
            mask = self.call(DISABLE_KEYS, 1)[0]
            s["disabled_keys"] = [k for i, k in enumerate(LOCK_KEYS) if mask >> i & 1]
        if self.has(HOSTS):
            s["hosts"] = self._read_hosts()
        elif self.has(CHANGE_HOST):
            r = self.call(CHANGE_HOST, 0)
            s["hosts"] = [{"name": "", "paired": True, "current": i == r[1]} for i in range(r[0])]
        self.state = s

    def _host(self):
        return self.call(HOSTS, 0)[3] if self.has(HOSTS) else 0xFF

    def _read_hosts(self):
        r = self.call(HOSTS, 0)
        hosts = []
        for i in range(r[2]):
            name, paired = b"", True
            if r[0] & 1:
                h = self.call(HOSTS, 1, i)
                paired, length = bool(h[1]), h[4]
                while paired and len(name) < length:
                    name += self.call(HOSTS, 3, i, len(name))[2:][:length - len(name)]
            hosts.append({"name": name.decode("utf-8", "replace"), "paired": paired, "current": i == r[3]})
        return hosts

    # --- writing. Only these volatile settings are ever written: no firmware,
    # pairing, reset or on-board memory features are used anywhere in Knurl.

    def set(self, name, value):
        getattr(self, f"_set_{name}")(value)

    def _set_dpi(self, value):
        values = self.info.get("dpi_values") or [value]
        value = min(values, key=lambda v: abs(v - value))
        if self.has(DPI_EXT):
            y_axis, lift_off = self._dpi_extra
            y = (value >> 8, value & 0xFF) if y_axis else (0, 0)
            self.call(DPI_EXT, 6, 0, value >> 8, value & 0xFF, *y, lift_off)
        else:
            self.call(DPI, 3, 0, value >> 8, value & 0xFF)
        self.state["dpi"] = value

    def _smart(self, mode, threshold):
        if self.has(SMART_SHIFT_2):
            self.call(SMART_SHIFT_2, 2, mode, threshold, 0)
        else:
            self.call(SMART_SHIFT, 1, mode, threshold, 0)

    def _set_ratchet(self, on):
        self._smart(2 if on else 1, 0)
        self.state["ratchet"] = bool(on)

    def _set_smartshift(self, threshold):
        """1-50 releases the ratchet at that speed, 255 never does."""
        threshold = 255 if threshold >= 255 else max(1, min(50, int(threshold)))
        self._smart(0, threshold)
        self.state["smartshift"] = threshold

    def _wheel(self, smooth, invert):
        # Smooth mode diverts high-resolution events to us; otherwise plain HID.
        self.call(HIRES, 2, (3 if smooth else 0) | (4 if invert else 0))
        self.state.update(smooth=bool(smooth), wheel_invert=bool(invert))

    def _set_smooth(self, on):
        self._wheel(on, self.state.get("wheel_invert"))

    def _set_wheel_invert(self, on):
        self._wheel(self.state.get("smooth"), on)

    def _thumb(self, divert, invert):
        self.call(THUMB, 2, int(bool(divert)), int(bool(invert)))
        self.state.update(thumb_diverted=bool(divert), thumb_invert=bool(invert))

    def _set_thumb_diverted(self, on):
        self._thumb(on, self.state.get("thumb_invert"))

    def _set_thumb_invert(self, on):
        self._thumb(self.state.get("thumb_diverted"), on)

    def _backlight(self, mode, level):
        r = struct.unpack("<BBBHBHHH", self.call(BACKLIGHT, 0)[:12])
        bits = 3 if mode == "manual" else 1
        level = max(0, min(int(level), self.info.get("backlight_levels", 8) - 1))
        data = struct.pack("<BBBBHHH", int(mode != "off"), (r[1] & 7) | bits << 3, 0xFF,
                           level if mode == "manual" else 0, *r[5:8])
        self.call(BACKLIGHT, 1, *data)
        self.state.update(backlight_mode=mode, backlight_level=level)

    def _set_backlight_mode(self, mode):
        self._backlight(mode, self.state.get("backlight_level", 0))

    def _set_backlight_level(self, level):
        self._backlight(self.state.get("backlight_mode", "manual"), level)

    def _fn_feature(self):
        return FN_SWAP_GLOBAL if self.has(FN_SWAP_GLOBAL) else FN_SWAP_OLD

    def _set_fn_swap(self, on):
        if self.has(FN_SWAP):
            self.call(FN_SWAP, 1, self._host(), int(bool(on)))
        else:
            self.call(self._fn_feature(), 1, int(bool(on)))
        self.state["fn_swap"] = bool(on)

    def _set_disabled_keys(self, names):
        allowed = self.info.get("lock_keys", [])
        names = [n for n in names if n in allowed]
        self.call(DISABLE_KEYS, 2, sum(1 << LOCK_KEYS.index(n) for n in names))
        self.state["disabled_keys"] = names

    def switch_host(self, index):
        hosts = self.state.get("hosts", [])
        if not 0 <= index < len(hosts) or not hosts[index]["paired"]:
            raise ValueError("That Easy-Switch slot is not paired")
        try:
            self.call(CHANGE_HOST, 1, index)
        except Offline:
            pass  # it leaves before it can answer

    def divert(self, cid, on, raw_xy=False):
        if self.diverted.get(cid, (None, None)) == (on, raw_xy):
            return
        flags = 0x02 | 0x20 | (0x01 if on else 0) | (0x10 if raw_xy else 0)
        self.call(REPROG, 3, cid >> 8, cid & 0xFF, flags)
        self.diverted[cid] = (on, raw_xy)

    def is_diverted(self, cid):
        return bool(self.call(REPROG, 2, cid >> 8, cid & 0xFF)[2] & 1)

    # --- events

    def decode(self, packet):
        """Turn a notification into (kind, value), or None."""
        feature = next((f for f, i in self.features.items() if i == packet[2]), None)
        event, p = packet[3] >> 4, packet[4:]
        if feature == REPROG and event == 0:
            return "buttons", {c for c in struct.unpack("!4H", p[:8]) if c}
        if feature == REPROG and event == 1:
            return "move", struct.unpack("!hh", p[:4])
        if feature == THUMB and event == 0:
            return "thumb", struct.unpack("!h", p[:2])[0]
        if feature == HIRES and event == 0:
            return "wheel", struct.unpack("!h", p[1:3])[0]
        if feature == HIRES and event == 1:
            return "ratchet", bool(p[0] & 1)
        if feature == BATTERY and event == 0:
            return "battery", parse_battery(p)
        if feature == BATTERY_OLD and event == 0:
            return "battery", parse_old_battery(p)
        if feature == BATTERY_VOLTAGE and event == 0:
            return "battery", parse_voltage(p)
        if feature == RECONNECT:
            return "reconnected", None
        return None

    def describe(self):
        return {
            "key": self.key, "online": True, **self.info, "state": self.state,
            "controls": [{"key": c.key, "name": control_name(c.cid), "raw_xy": c.raw_xy, "position": c.position}
                         for c in self.controls if c.divertable and not c.virtual],
            "thumb_wheel": self.has(THUMB),
        }
