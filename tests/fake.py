"""A simulated MX-style mouse speaking HID++ over a socket pair."""

import socket
import struct
import threading

from knurl import device as d

FEATURES = [d.ROOT, d.FIRMWARE, d.NAME, d.BATTERY, d.CHANGE_HOST, d.HOSTS, d.REPROG, d.DPI,
            d.SMART_SHIFT, d.HIRES, d.THUMB, d.RECONNECT, d.BACKLIGHT, d.DISABLE_KEYS]
CIDS = [(0x50, 0x01, 0), (0x53, 0x31, 1), (0x56, 0x31, 1), (0xC3, 0x31, 1)]
NAME = b"Simulated Mouse 3000"


class FakeMouse:
    def __init__(self):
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
            elif p[1] != 1:  # nothing paired in this slot
                self._send(bytes((0x10, p[1], 0x8F, p[2], p[3], 0x08, 0)))
            else:
                reply = self._reply(FEATURES[p[2]] if p[2] < len(FEATURES) else None, p[3] >> 4, p[4:])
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
        self._send(bytes((0x11, 1, FEATURES.index(feature), number << 4, *params)).ljust(20, b"\0"))

    def link(self, up):
        self._send(bytes((0x10, 1, 0x41, 0x10, 0 if up else 0x40, 0, 0)))

    def _reply(self, f, fn, p):
        if f == d.ROOT:
            wanted = p[0] << 8 | p[1]
            return (FEATURES.index(wanted) if wanted in FEATURES else 0, 0) if fn == 0 else (4, 5, p[2])
        if f == d.FIRMWARE:
            return (1, 1, 2, 3, 4) if fn == 0 else (0, *b"RBM", 0x22, 0x02, 0, 9)
        if f == d.NAME:
            return {0: (len(NAME),), 1: NAME[p[0]:p[0] + 16], 2: (3,)}[fn]
        if f == d.BATTERY:
            return 80, 8, 0
        if f == d.HOSTS:
            names = [b"laptop", b"a-desktop-with-long-name", b""]
            return {0: (1, 0, 3, 0), 1: (p[0], bool(names[p[0]]), 0, 0, len(names[p[0]]), 30),
                    3: (p[0], p[1], *names[p[0]][p[1]:p[1] + 14])}[fn]
        self.writes += [(f, fn)] if (f, fn) not in self.reads() else []
        if f == d.CHANGE_HOST:
            self.switched = p[0]
            return ()
        if f == d.REPROG:
            if fn == 0:
                return (len(CIDS),)
            if fn == 1:
                cid, flags, raw = CIDS[p[0]]
                return 0, cid, 0, 0, flags, 0, 0, 0, raw
            if fn == 3:
                self.divert[p[0] << 8 | p[1]] = p[2]
            return p[0], p[1], self.divert.get(p[0] << 8 | p[1], 0)
        if f == d.DPI:
            if fn == 1:
                return struct.pack("!B3H", 0, 200, 0xE000 | 50, 8000)
            if fn == 3:
                self.dpi = p[1] << 8 | p[2]
            return struct.pack("!BHH", 0, self.dpi, 1000)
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
                (d.HIRES, 0), (d.HIRES, 1), (d.THUMB, 1), (d.BACKLIGHT, 0), (d.BACKLIGHT, 2),
                (d.DISABLE_KEYS, 0), (d.DISABLE_KEYS, 1)}
