"""Simulated Logitech devices speaking HID++ over a socket pair."""

import socket
import struct
import threading

from knurl import device as d

FEATURES = [d.ROOT, d.FIRMWARE, d.NAME, d.BATTERY, d.CHANGE_HOST, d.HOSTS, d.REPROG, d.DPI,
            d.SMART_SHIFT, d.HIRES, d.THUMB, d.RECONNECT, d.BACKLIGHT, d.DISABLE_KEYS]
CIDS = [(0x50, 0x01, 0), (0x53, 0x31, 1), (0x56, 0x31, 1), (0xC3, 0x31, 1)]
NAME = b"Simulated Mouse 3000"


class FakeMouse:
    def __init__(self, features=None, cids=None, name=NAME, kind=3, battery_mv=3900, asleep=False):
        self.asleep = asleep
        self.features, self.cids, self.name, self.kind = features or FEATURES, cids or CIDS, name, kind
        self.battery_mv, self.fn = battery_mv, 0
        self.host, self.dev = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        self.host.setblocking(False)
        self.dpi, self.smart, self.wheel, self.thumb = 1000, [2, 20], 0, [0, 0]
        self.divert, self.backlight = {}, bytearray(struct.pack("<BBBHBHHH", 1, 8, 0x38, 0, 2, 10, 10, 60))
        self.disabled, self.switched, self.writes = 0, None, []
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        while True:
            try:
                p = self.dev.recv(64)
            except OSError:
                return
            if not p:
                return
            if p[1] == 0xFF:
                self._send(bytes((0x10,)) + p[1:7])
            elif p[1] != 1 or self.asleep:  # nothing the receiver can reach in this slot
                self._send(bytes((0x10, p[1], 0x8F, p[2], p[3], 0x08, 0)))
            else:
                reply = self._reply(self.features[p[2]] if p[2] < len(self.features) else None, p[3] >> 4, p[4:])
                if reply is None:
                    self._send((bytes((0x11, 1, 0xFF, p[2], p[3], 2))).ljust(20, b"\0"))
                else:
                    self._send((p[:4] + bytes(reply)).ljust(20, b"\0"))

    def _send(self, data):
        try:
            self.dev.send(data)
        except OSError:
            pass

    def event(self, feature, number, *params):
        self._send(bytes((0x11, 1, self.features.index(feature), number << 4, *params)).ljust(20, b"\0"))

    def link(self, up):
        self._send(bytes((0x10, 1, 0x41, 0x10, 0 if up else 0x40, 0, 0)))

    def _reply(self, f, fn, p):
        if f == d.ROOT:
            wanted = p[0] << 8 | p[1]
            return (self.features.index(wanted) if wanted in self.features else 0, 0) if fn == 0 else (4, 5, p[2])
        if f == d.FIRMWARE:
            return (1, 1, 2, 3, 4) if fn == 0 else (0, *b"RBM", 0x22, 0x02, 0, 9)
        if f == d.NAME:
            return {0: (len(self.name),), 1: self.name[p[0]:p[0] + 16], 2: (self.kind,)}[fn]
        if f == d.BATTERY:
            return 80, 8, 0
        if f == d.BATTERY_OLD:
            return 50, 20, 0
        if f == d.BATTERY_VOLTAGE:
            return struct.pack("!HB", self.battery_mv, 0)
        if f == d.HOSTS:
            names = [b"laptop", b"a-desktop-with-long-name", b""]
            return {0: (1, 0, 3, 0), 1: (p[0], bool(names[p[0]]), 0, 0, len(names[p[0]]), 30),
                    3: (p[0], p[1], *names[p[0]][p[1]:p[1] + 14])}[fn]
        if f == d.CHANGE_HOST and fn == 0:
            return 3, 0  # three slots, the first is current
        self.writes += [(f, fn)] if (f, fn) not in self.reads() else []
        if f == d.CHANGE_HOST:
            self.switched = p[0]
            return ()
        if f == d.REPROG:
            if fn == 0:
                return (len(self.cids),)
            if fn == 1:
                cid, flags, raw, *position = self.cids[p[0]]
                return cid >> 8, cid & 0xFF, 0, 0, flags, position[0] if position else 0, 0, 0, raw
            if fn == 3:
                self.divert[p[0] << 8 | p[1]] = p[2]
            return p[0], p[1], self.divert.get(p[0] << 8 | p[1], 0)
        if f == d.DPI:
            if fn == 1:
                return struct.pack("!B3H", 0, 200, 0xE000 | 50, 8000)
            if fn == 3:
                self.dpi = p[1] << 8 | p[2]
            return struct.pack("!BHH", 0, self.dpi, 1000)
        if f == d.DPI_EXT:
            if fn == 1:
                return 0, 0, 1  # one sensor with a separate Y axis
            if fn == 2:  # 13 list bytes a page, so this list takes two pages and splits a value
                listed = struct.pack("!10H", 400, 800, 1200, 1600, 2000, 2400, 3200, 0xE000 | 100, 8000, 0)
                return (0, 0, p[2], *listed[13 * p[2]:13 * p[2] + 13])
            if fn == 6:
                self.dpi = p[1] << 8 | p[2]
                self.dpi_write = bytes(p[:6])
            return struct.pack("!BHHHHB", 0, self.dpi, 1000, self.dpi, 1000, 1)
        if f in (d.FN_SWAP_GLOBAL, d.FN_SWAP_OLD):
            if fn == 1:
                self.fn = p[0]
            return (self.fn,)
        if f == d.FN_SWAP:
            if fn == 1:
                self.fn = p[1]
            return p[0], self.fn
        if f == d.SMART_SHIFT_2:
            if fn == 2:
                self.smart = [p[0] or self.smart[0], p[1] or self.smart[1]]
            return self.smart if fn == 1 else (1, 1)
        if f == d.SMART_SHIFT:
            if fn == 1:
                self.smart = [p[0] or self.smart[0], p[1] or self.smart[1]]
            return self.smart
        if f == d.HIRES:
            if fn == 2:
                self.wheel = p[0]
            return (15, 12) if fn == 0 else (self.wheel,)
        if f == d.THUMB:
            if fn == 2:
                self.thumb = list(p[:2])
            return self.thumb
        if f == d.BACKLIGHT:
            if fn == 1:
                self.backlight[0:2], self.backlight[5:] = p[0:2], p[3:10]
            return (8,) if fn == 2 else self.backlight
        if f == d.DISABLE_KEYS:
            if fn == 2:
                self.disabled = p[0]
            return (0x1F if fn == 0 else self.disabled,)
        return None

    @staticmethod
    def reads():
        return {(d.REPROG, 0), (d.REPROG, 1), (d.REPROG, 2), (d.DPI, 1), (d.DPI, 2), (d.SMART_SHIFT, 0),
                (d.SMART_SHIFT_2, 0), (d.SMART_SHIFT_2, 1), (d.DPI_EXT, 1), (d.DPI_EXT, 2), (d.DPI_EXT, 5),
                (d.FN_SWAP, 0), (d.FN_SWAP_GLOBAL, 0), (d.FN_SWAP_OLD, 0),
                (d.HIRES, 0), (d.HIRES, 1), (d.THUMB, 1), (d.BACKLIGHT, 0), (d.BACKLIGHT, 2),
                (d.DISABLE_KEYS, 0), (d.DISABLE_KEYS, 1)}


# Other models, from published feature readouts of real devices: (features, controls, name, kind).
# Controls are (cid, flags, raw_xy[, F-row position]); flags 0x31 divertable, 0xA0 virtual.
BASE = [d.ROOT, d.FIRMWARE, d.NAME]
MOUSE_BUTTONS = [(0x50, 0x01, 0), (0x51, 0x01, 0), (0x52, 0x31, 1), (0x53, 0x31, 1), (0x56, 0x31, 1)]
VIRTUAL = (0xD7, 0xA0, 1)
MODELS = {
    "MX Master 4": (BASE + [d.BATTERY, d.REPROG, d.CHANGE_HOST, d.HOSTS, d.SMART_SHIFT_2, d.HIRES, d.THUMB, d.DPI],
                    MOUSE_BUTTONS + [(0xC3, 0x31, 1), (0xC4, 0x31, 1), (0x1A0, 0x31, 1), VIRTUAL], 3),
    "MX Anywhere 3": (BASE + [d.BATTERY, d.REPROG, d.CHANGE_HOST, d.DPI, d.SMART_SHIFT_2, d.HIRES],
                      MOUSE_BUTTONS + [(0xC4, 0x31, 1), VIRTUAL], 3),
    "MX Vertical Advanced Ergonomic Mouse": (BASE + [d.BATTERY_OLD, d.REPROG, d.CHANGE_HOST, d.HOSTS, d.DPI],
                                             MOUSE_BUTTONS + [(0xFD, 0x31, 1), VIRTUAL], 3),
    "LIFT VERTICAL ERGONOMIC MOUSE": (BASE + [d.BATTERY, d.REPROG, d.CHANGE_HOST, d.HOSTS, d.DPI],
                                      MOUSE_BUTTONS + [(0xFD, 0x31, 1), VIRTUAL], 3),
    "MX Ergo Multi-Device Trackball": (BASE + [d.BATTERY_OLD, d.REPROG, d.CHANGE_HOST, d.HOSTS],
                                       MOUSE_BUTTONS + [(0xED, 0x31, 1), (0x5B, 0x31, 0), (0x5D, 0x31, 0), VIRTUAL], 5),
    "PRO X 2": (BASE + [d.BATTERY_VOLTAGE, d.DPI_EXT], [], 3),
    "MX Keys Mini": (BASE + [d.BATTERY, d.REPROG, d.CHANGE_HOST, d.HOSTS, d.BACKLIGHT, d.FN_SWAP, d.DISABLE_KEYS],
                     [(0xD1, 0x31, 0), (0xD2, 0x31, 0), (0xD3, 0x31, 0), (0xE2, 0x31, 0, 1), (0xE3, 0x31, 0, 2),
                      (0x103, 0x31, 0, 3), (0x108, 0x31, 0, 4), (0x10A, 0x31, 0, 5), (0x11C, 0x31, 0, 6),
                      (0xE5, 0x31, 0, 7), (0xE7, 0x31, 0, 8), (0xE8, 0x31, 0, 9), (0xE9, 0x31, 0, 10)], 0),
    "Wireless Multi-Device Keyboard K780": (BASE + [d.BATTERY_OLD, d.REPROG, d.CHANGE_HOST, d.HOSTS, d.FN_SWAP_GLOBAL],
                                            [(0xD1, 0x31, 0), (0xD2, 0x31, 0), (0xD3, 0x31, 0), (0x6E, 0x31, 0, 4)], 0),
    "Wireless Keyboard K360": (BASE + [d.BATTERY_OLD, d.FN_SWAP_OLD], [], 0),
}


def model(name):
    features, cids, kind = MODELS[name]
    return FakeMouse(features=features, cids=cids, name=name.encode(), kind=kind)
