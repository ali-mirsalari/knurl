"""HID++ transport over hidraw.

One `Node` owns one hidraw file. A reader thread matches replies to the request
that is waiting and passes everything else to a notification callback.
"""

import glob
import logging
import os
import select
import threading

log = logging.getLogger(__name__)

SHORT, LONG = 0x10, 0x11
LENGTHS = {SHORT: 7, LONG: 20}
SOFTWARE_ID = 0x05  # marks our requests, so replies to other programs are ignored
RECEIVER = 0xFF

ERRORS = {1: "unknown", 2: "invalid argument", 3: "out of range", 4: "hardware error",
          5: "internal", 6: "invalid feature", 7: "invalid function", 8: "busy", 9: "unsupported"}


class HidppError(Exception):
    """The device answered with an error."""

    def __init__(self, code, legacy=False):
        self.code, self.legacy = code, legacy
        super().__init__(f"HID++ error {code} ({'receiver' if legacy else ERRORS.get(code, '?')})")


class Offline(HidppError):
    """No answer: asleep, switched to another computer, or unplugged."""

    def __init__(self):
        Exception.__init__(self, "device did not answer")
        self.code, self.legacy = 0, False


def encode(device, feature_index, function, params=b""):
    if len(params) > 16:
        raise ValueError("HID++ long reports carry at most 16 parameter bytes")
    head = bytes((LONG, device, feature_index, (function << 4) | SOFTWARE_ID))
    return head + bytes(params).ljust(16, b"\0")


def encode_register(sub_id, address, params=b""):
    return bytes((SHORT, RECEIVER, sub_id, address)) + bytes(params[:3]).ljust(3, b"\0")


def has_hidpp_reports(descriptor):
    """True if a report descriptor declares the HID++ long report (id 0x11)."""
    return b"\x85\x11" in descriptor


def find_nodes():
    """Return [(path, product_id, name, is_receiver)] for usable Logitech nodes."""
    found = []
    for sysfs in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        try:
            with open(f"{sysfs}/device/uevent") as f:
                info = dict(line.strip().split("=", 1) for line in f if "=" in line)
            _bus, vendor, product = (int(x, 16) for x in info["HID_ID"].split(":"))
            if vendor != 0x046D:
                continue
            with open(f"{sysfs}/device/report_descriptor", "rb") as f:
                if not has_hidpp_reports(f.read()):
                    continue
        except (OSError, KeyError, ValueError):
            continue
        receiver = product == 0xC548 or 0xC52B <= product <= 0xC547
        found.append((f"/dev/{os.path.basename(sysfs)}", product, info.get("HID_NAME", "Logitech"), receiver))
    return found


class Node:
    def __init__(self, path, on_event, on_closed=None, fd=None):
        self.path, self.on_event, self.on_closed = path, on_event, on_closed
        self.fd = os.open(path, os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC) if fd is None else fd
        self._request_lock = threading.Lock()
        self._cond = threading.Condition()
        self._waiting = None
        self._reply = None
        self._wake_r, self._wake_w = os.pipe()
        self.closed = False
        self._thread = threading.Thread(target=self._read_loop, name=f"hid {path}", daemon=True)
        self._thread.start()

    def close(self):
        if not self.closed:
            self.closed = True
            os.write(self._wake_w, b"x")
            if threading.current_thread() is not self._thread:
                self._thread.join(1)

    def _read_loop(self):
        lost = False
        while not self.closed:
            ready, _, _ = select.select([self.fd, self._wake_r], [], [])
            if self._wake_r in ready:
                break
            try:
                data = os.read(self.fd, 64)
            except BlockingIOError:
                continue
            except OSError:
                data = b""
            if not data:
                lost = True
                break
            if data[0] in LENGTHS and len(data) >= LENGTHS[data[0]]:
                self._handle(data)
        self.closed = True
        for fd in (self.fd, self._wake_r, self._wake_w):
            os.close(fd)
        with self._cond:
            self._cond.notify_all()
        if lost and self.on_closed:
            self.on_closed(self)

    def _handle(self, data):
        with self._cond:
            if self._waiting:
                dev, sub, func = self._waiting
                if data[1] == dev:
                    if data[2] == sub and data[3] == func:
                        self._reply = bytes(data[4:])
                    elif data[2] in (0xFF, 0x8F) and data[3] == sub and data[4] == func:
                        self._reply = HidppError(data[5], legacy=data[2] == 0x8F)
                    if self._reply is not None:
                        self._waiting = None
                        self._cond.notify_all()
                        return
        # Software id 0 means the device sent this itself. Sub ids 0x40-0x7F are
        # receiver notifications, whose fourth byte is not a software id.
        if data[2] < 0x80 and (data[3] & 0x0F == 0 or (data[0] == SHORT and data[2] >= 0x40)):
            self.on_event(self, bytes(data))

    def _transact(self, packet, timeout):
        with self._request_lock:
            if self.closed:
                raise Offline()
            with self._cond:
                self._reply, self._waiting = None, (packet[1], packet[2], packet[3])
            try:
                os.write(self.fd, packet)
            except OSError as error:
                with self._cond:
                    self._waiting = None
                raise Offline() from error
            with self._cond:
                self._cond.wait_for(lambda: self._reply is not None or self.closed, timeout)
                reply, self._reply, self._waiting = self._reply, None, None
        if reply is None:
            raise Offline()
        if isinstance(reply, HidppError):
            if reply.legacy:  # the receiver answers for a device it cannot reach
                raise Offline()
            raise reply
        return reply

    def request(self, device, feature_index, function, params=b"", timeout=3):
        return self._transact(encode(device, feature_index, function, params), timeout)

    def enable_notifications(self):
        """Ask a receiver to report devices that connect and disconnect."""
        return self._transact(encode_register(0x80, 0x00, b"\x00\x09\x00"), 1)
