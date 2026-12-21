"""Original drawings of low-profile keyboards, and the icon set for their keys.

Full size is laid out like the MX Keys S: Esc, F1-F12 and Volume up across the
top, Easy-Switch keys above the arrow block, four app keys above the number pad.
Compact (MX Keys Mini, K380, Pop Keys and similar) has no number pad or
navigation block: up to fourteen keys follow Esc, and the arrows sit in the
bottom right corner."""

import math
import re

# Key slots that programmable controls can occupy.
F_KEYS = 13      # F1-F12, then the key right of F12
PAD_KEYS = 4     # above the number pad
SWITCH_KEYS = 3  # Easy-Switch, above the arrow block

COMPACT_KEYS = 14  # keys right of Esc on a compact keyboard
COMPACT = re.compile(r"\bmini\b|\bK3[789]0\b|\bK480\b|pop keys|keys-to-go", re.I)

MAIN_W, NAV_X, PAD_X, WIDTH_U = 15.0, 15.3, 18.6, 22.6
WIDTHS = {"full": WIDTH_U, "compact": MAIN_W}
TOP_H, ROW_Y = 0.86, 1.0  # the function row is shorter than the rest
HEIGHT_U = ROW_Y + 5 + 0.1

ICONS = {
    "0x00c7": "sun-low", "0x00c8": "sun-high", "0x00e2": "backlight-down", "0x00e3": "backlight-up",
    "0x0103": "dictation", "0x0108": "emoji", "0x011c": "mic-off", "0x00e4": "previous", "0x00e5": "play",
    "0x00e6": "next", "0x00e7": "mute", "0x00e8": "volume-down", "0x00e9": "volume-up",
    "0x000a": "calculator", "0x010a": "screenshot", "0x00ea": "menu", "0x006f": "lock",
    "0x00d1": "computer", "0x00d2": "computer", "0x00d3": "computer", "0x00c2": "lock",
    "0x0005": "next", "0x0006": "previous", "0x0003": "mute", "0x00bf": "screenshot",
}


def layout_for(name):
    return "compact" if COMPACT.search(name or "") else "full"


def slots_for(controls, layout="full"):
    """Where each programmable key is: ('f', 1-14) or ('pad', 0-3).

    Full size: the keyboard reports F-row positions 1-12 itself. Of the others,
    the last four are the keys above the number pad and any before them follow
    F12. Compact: every key along the top reports its position, 1-14; keys
    without one have no place on the drawing."""
    if layout == "compact":
        return {c["key"]: ("f", c["position"]) for c in controls if 1 <= c.get("position", 0) <= COMPACT_KEYS}
    slots, rest = {}, []
    for c in controls:
        if 1 <= c.get("position", 0) <= 12:
            slots[c["key"]] = ("f", c["position"])
        else:
            rest.append(c["key"])
    pad, after = rest[-PAD_KEYS:], rest[:-PAD_KEYS]
    for i, key in enumerate(after[:F_KEYS - 12]):
        slots[key] = ("f", 13 + i)
    for i, key in enumerate(pad):
        slots[key] = ("pad", PAD_KEYS - len(pad) + i)
    return slots


def keys(layout="full"):
    """Every key as (x, y, w, h, legend, slot), in key units."""
    if layout == "compact":
        return _compact_keys()
    out = [(0, 0, 1.5, TOP_H, "esc", None)]
    step = (MAIN_W - 1.5) / F_KEYS
    out += [(1.5 + i * step, 0, step, TOP_H, "", ("f", i + 1)) for i in range(F_KEYS)]
    out += [(NAV_X + i, 0, 1, TOP_H, str(i + 1), ("switch", i)) for i in range(SWITCH_KEYS)]
    out += [(PAD_X + i, 0, 1, TOP_H, "", ("pad", i)) for i in range(PAD_KEYS)]
    rows = [
        [("~", 1)] + [(c, 1) for c in "1234567890-="] + [("backspace", 2)],
        [("tab", 1.5)] + [(c, 1) for c in "QWERTYUIOP[]"] + [("\\", 1.5)],
        [("caps lock", 1.75)] + [(c, 1) for c in "ASDFGHJKL;'"] + [("enter", 2.25)],
        [("shift", 2.25)] + [(c, 1) for c in "ZXCVBNM,./"] + [("shift", 2.75)],
        [("ctrl", 1.35), ("super", 1.35), ("alt", 1.35), ("", 6.9), ("alt", 1.35), ("fn", 1.35), ("ctrl", 1.35)],
    ]
    for r, row in enumerate(rows):
        x = 0
        for legend, width in row:
            out.append((x, ROW_Y + r, width, 1, legend, None))
            x += width
    for r, row in enumerate((["insert", "home", "pg up"], ["delete", "end", "pg dn"])):
        out += [(NAV_X + i, ROW_Y + r, 1, 1, legend, None) for i, legend in enumerate(row)]
    out.append((NAV_X + 1, ROW_Y + 3, 1, 1, "@up", None))
    out += [(NAV_X + i, ROW_Y + 4, 1, 1, "@" + d, None) for i, d in enumerate(("left", "down", "right"))]
    pad = [(0, 0, 1, 1, "clear"), (1, 0, 1, 1, "/"), (2, 0, 1, 1, "*"), (3, 0, 1, 1, "−"),
           (0, 1, 1, 1, "7"), (1, 1, 1, 1, "8"), (2, 1, 1, 1, "9"), (3, 1, 1, 2, "+"),
           (0, 2, 1, 1, "4"), (1, 2, 1, 1, "5"), (2, 2, 1, 1, "6"),
           (0, 3, 1, 1, "1"), (1, 3, 1, 1, "2"), (2, 3, 1, 1, "3"), (3, 3, 1, 2, "enter"),
           (0, 4, 2, 1, "0"), (2, 4, 1, 1, ".")]
    out += [(PAD_X + x, ROW_Y + y, w, h, legend, None) for x, y, w, h, legend in pad]
    return out


def _compact_keys():
    step = (MAIN_W - 1.0) / COMPACT_KEYS
    out = [(0, 0, 1.0, TOP_H, "esc", None)]
    out += [(1.0 + i * step, 0, step, TOP_H, "", ("f", i + 1)) for i in range(COMPACT_KEYS)]
    rows = [
        [("~", 1)] + [(c, 1) for c in "1234567890-="] + [("backspace", 2)],
        [("tab", 1.5)] + [(c, 1) for c in "QWERTYUIOP[]"] + [("\\", 1.5)],
        [("caps lock", 1.75)] + [(c, 1) for c in "ASDFGHJKL;'"] + [("enter", 2.25)],
        [("shift", 2.25)] + [(c, 1) for c in "ZXCVBNM,./"] + [("shift", 2.75)],
        [("fn", 1), ("ctrl", 1), ("super", 1), ("alt", 1.25), ("", 5.5), ("alt", 1.25), ("ctrl", 1)],
    ]
    for r, row in enumerate(rows):
        x = 0
        for legend, width in row:
            out.append((x, ROW_Y + r, width, 1, legend, None))
            x += width
    arrows = MAIN_W - 3  # left, up over down, right: the last three columns of the bottom row
    out.append((arrows, ROW_Y + 4, 1, 1, "@left", None))
    out.append((arrows + 1, ROW_Y + 4, 1, 0.5, "@up", None))
    out.append((arrows + 1, ROW_Y + 4.5, 1, 0.5, "@down", None))
    out.append((arrows + 2, ROW_Y + 4, 1, 1, "@right", None))
    return out


# --- icons: simple line drawings on a square of side `s` centred on (cx, cy)

def _speaker(ctx, cx, cy, s):
    ctx.move_to(cx - 0.42 * s, cy - 0.12 * s)
    ctx.line_to(cx - 0.26 * s, cy - 0.12 * s)
    ctx.line_to(cx - 0.06 * s, cy - 0.3 * s)
    ctx.line_to(cx - 0.06 * s, cy + 0.3 * s)
    ctx.line_to(cx - 0.26 * s, cy + 0.12 * s)
    ctx.line_to(cx - 0.42 * s, cy + 0.12 * s)
    ctx.close_path()
    ctx.fill()


def _waves(ctx, cx, cy, s, count):
    for i in range(count):
        r = (0.2 + 0.16 * i) * s
        ctx.new_sub_path()
        ctx.arc(cx - 0.06 * s, cy, r, -0.85, 0.85)
        ctx.stroke()


def _sun(ctx, cx, cy, s, ray):
    ctx.arc(cx, cy, 0.17 * s, 0, math.tau)
    ctx.stroke()
    for i in range(8):
        a = i * math.tau / 8
        ctx.move_to(cx + math.cos(a) * 0.29 * s, cy + math.sin(a) * 0.29 * s)
        ctx.line_to(cx + math.cos(a) * (0.29 + ray) * s, cy + math.sin(a) * (0.29 + ray) * s)
    ctx.stroke()


def _mic(ctx, cx, cy, s):
    ctx.new_sub_path()
    ctx.arc(cx, cy - 0.17 * s, 0.11 * s, math.pi, 0)
    ctx.line_to(cx + 0.11 * s, cy + 0.03 * s)
    ctx.arc(cx, cy + 0.03 * s, 0.11 * s, 0, math.pi)
    ctx.close_path()
    ctx.stroke()
    ctx.new_sub_path()
    ctx.arc(cx, cy + 0.02 * s, 0.2 * s, 0.15, math.pi - 0.15)
    ctx.move_to(cx, cy + 0.22 * s)
    ctx.line_to(cx, cy + 0.36 * s)
    ctx.stroke()


def _triangle(ctx, x, cy, s, direction):
    ctx.move_to(x, cy - 0.2 * s)
    ctx.line_to(x + direction * 0.26 * s, cy)
    ctx.line_to(x, cy + 0.2 * s)
    ctx.close_path()
    ctx.fill()


def _cross(ctx, x, y, r):
    ctx.move_to(x - r, y - r)
    ctx.line_to(x + r, y + r)
    ctx.move_to(x + r, y - r)
    ctx.line_to(x - r, y + r)
    ctx.stroke()


def _rounded(ctx, x, y, w, h, r):
    ctx.new_sub_path()
    for cx, cy, start in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0),
                          (x + r, y + h - r, 90), (x + r, y + r, 180)):
        ctx.arc(cx, cy, r, math.radians(start), math.radians(start + 90))
    ctx.close_path()


def draw_icon(ctx, name, cx, cy, s):
    """Draw one key icon in the current colour, about `s` pixels across."""
    ctx.save()
    ctx.set_line_width(max(1.0, s * 0.065))
    ctx.set_line_cap(1)  # round
    ctx.set_line_join(1)
    if name in ("sun-low", "sun-high"):
        _sun(ctx, cx, cy, s, 0.07 if name == "sun-low" else 0.15)
    elif name in ("backlight-down", "backlight-up"):
        # A flat line with light rising from it.
        base = cy + 0.16 * s
        ctx.move_to(cx - 0.34 * s, base)
        ctx.line_to(cx + 0.34 * s, base)
        length = 0.1 if name == "backlight-down" else 0.2
        for degrees in (-160, -125, -90, -55, -20):
            a = math.radians(degrees)
            ctx.move_to(cx + math.cos(a) * 0.14 * s, base - 0.06 * s + math.sin(a) * 0.14 * s)
            ctx.line_to(cx + math.cos(a) * (0.14 + length) * s, base - 0.06 * s + math.sin(a) * (0.14 + length) * s)
        ctx.stroke()
    elif name == "dictation":
        # A speaking person: head and shoulders, with sound waves.
        hx = cx - 0.12 * s
        ctx.arc(hx, cy - 0.1 * s, 0.11 * s, 0, math.tau)
        ctx.stroke()
        ctx.new_sub_path()
        ctx.arc(hx, cy + 0.32 * s, 0.22 * s, math.pi + 0.35, -0.35)
        ctx.stroke()
        for r in (0.14, 0.25):
            ctx.new_sub_path()
            ctx.arc(cx + 0.04 * s, cy - 0.08 * s, r * s, -0.75, 0.75)
            ctx.stroke()
    elif name == "mic-off":
        _mic(ctx, cx - 0.1 * s, cy, s)
        _cross(ctx, cx + 0.25 * s, cy + 0.06 * s, 0.07 * s)
    elif name == "emoji":
        ctx.arc(cx, cy, 0.34 * s, 0, math.tau)
        ctx.stroke()
        for dx in (-0.12, 0.12):
            ctx.arc(cx + dx * s, cy - 0.08 * s, 0.035 * s, 0, math.tau)
            ctx.fill()
        ctx.arc(cx, cy + 0.02 * s, 0.18 * s, 0.5, math.pi - 0.5)
        ctx.stroke()
    elif name in ("previous", "next"):
        d = -1 if name == "previous" else 1
        _triangle(ctx, cx - d * 0.24 * s, cy, s, d)
        _triangle(ctx, cx + d * 0.02 * s, cy, s, d)
    elif name == "play":
        _triangle(ctx, cx - 0.3 * s, cy, s, 1)
        for x in (0.08, 0.22):
            ctx.rectangle(cx + x * s, cy - 0.2 * s, 0.08 * s, 0.4 * s)
        ctx.fill()
    elif name in ("mute", "volume-down", "volume-up"):
        _speaker(ctx, cx - 0.04 * s, cy, s)
        if name == "mute":
            _cross(ctx, cx + 0.24 * s, cy, 0.08 * s)
        else:
            _waves(ctx, cx + 0.04 * s, cy, s, 1 if name == "volume-down" else 2)
    elif name == "calculator":
        _rounded(ctx, cx - 0.25 * s, cy - 0.34 * s, 0.5 * s, 0.68 * s, 0.07 * s)
        ctx.stroke()
        ctx.rectangle(cx - 0.15 * s, cy - 0.24 * s, 0.3 * s, 0.12 * s)
        ctx.fill()
        for row in range(3):
            for col in range(3):
                ctx.arc(cx + (col - 1) * 0.12 * s, cy + (0.02 + row * 0.11) * s, 0.03 * s, 0, math.tau)
                ctx.fill()
    elif name == "screenshot":
        # A camera inside a selection frame, with a plus at its corner.
        for sx, sy in ((-1, -1), (1, 1), (-1, 1)):
            ctx.move_to(cx + sx * 0.34 * s, cy + sy * 0.14 * s)
            ctx.line_to(cx + sx * 0.34 * s, cy + sy * 0.28 * s)
            ctx.line_to(cx + sx * 0.2 * s, cy + sy * 0.28 * s)
        ctx.move_to(cx + 0.34 * s, cy + 0.0 * s)
        ctx.line_to(cx + 0.34 * s, cy - 0.06 * s)
        ctx.stroke()
        ctx.move_to(cx + 0.28 * s, cy - 0.3 * s)
        ctx.line_to(cx + 0.42 * s, cy - 0.3 * s)
        ctx.move_to(cx + 0.35 * s, cy - 0.37 * s)
        ctx.line_to(cx + 0.35 * s, cy - 0.23 * s)
        ctx.stroke()
        _rounded(ctx, cx - 0.17 * s, cy - 0.06 * s, 0.32 * s, 0.22 * s, 0.03 * s)
        ctx.fill()
        ctx.rectangle(cx - 0.07 * s, cy - 0.12 * s, 0.12 * s, 0.07 * s)
        ctx.fill()
    elif name == "menu":
        _rounded(ctx, cx - 0.3 * s, cy - 0.28 * s, 0.6 * s, 0.56 * s, 0.08 * s)
        ctx.stroke()
        for dy in (-0.1, 0.02, 0.14):
            ctx.move_to(cx - 0.16 * s, cy + dy * s)
            ctx.line_to(cx + 0.16 * s, cy + dy * s)
        ctx.stroke()
    elif name == "lock":
        _rounded(ctx, cx - 0.22 * s, cy - 0.04 * s, 0.44 * s, 0.36 * s, 0.06 * s)
        ctx.fill()
        ctx.new_sub_path()
        ctx.arc(cx, cy - 0.12 * s, 0.14 * s, math.pi, 0)
        ctx.line_to(cx + 0.14 * s, cy - 0.04 * s)
        ctx.move_to(cx - 0.14 * s, cy - 0.12 * s)
        ctx.line_to(cx - 0.14 * s, cy - 0.04 * s)
        ctx.stroke()
    elif name in ("up", "down", "left", "right"):
        dx, dy = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}[name]
        px, py = -dy, dx
        ctx.move_to(cx + dx * 0.16 * s, cy + dy * 0.16 * s)
        ctx.line_to(cx - dx * 0.1 * s + px * 0.16 * s, cy - dy * 0.1 * s + py * 0.16 * s)
        ctx.line_to(cx - dx * 0.1 * s - px * 0.16 * s, cy - dy * 0.1 * s - py * 0.16 * s)
        ctx.close_path()
        ctx.fill()
    elif name == "computer":
        # Easy-Switch: a laptop and a phone.
        ctx.rectangle(cx - 0.24 * s, cy - 0.2 * s, 0.32 * s, 0.24 * s)
        ctx.move_to(cx - 0.32 * s, cy + 0.1 * s)
        ctx.line_to(cx + 0.14 * s, cy + 0.1 * s)
        _rounded(ctx, cx + 0.2 * s, cy - 0.18 * s, 0.12 * s, 0.24 * s, 0.03 * s)
        ctx.stroke()
    elif name == "dot":  # a programmable key with no icon of its own
        ctx.arc(cx, cy, 0.09 * s, 0, math.tau)
        ctx.fill()
    ctx.restore()
