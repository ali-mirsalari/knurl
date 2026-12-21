"""Built-in drawings of known device models, and where their controls are."""

import re
from importlib.resources import files

from .controls import WHEEL_DOWN, WHEEL_UP

ART = files("knurl") / "art"

# Spots are fractions of the picture: (x, y, side of the picture for the label).
MOUSE_MODELS = [
    (re.compile(r"\bMX Master 3", re.I), "mx-master-3.svg", {
        WHEEL_UP: (0.2846, 0.4385, "left"),
        WHEEL_DOWN: (0.2846, 0.5026, "left"),
        "0x0056": (0.2884, 0.5718, "left"),
        "0x0053": (0.2884, 0.6282, "left"),
        "0x00c3": (0.1536, 0.6795, "left"),
        "0x0052": (0.6105, 0.2026, "right"),
        "0x00c4": (0.6124, 0.3821, "right"),
    }),
]


def mouse_model(name):
    """(path to drawing, spots) for a known mouse, else None."""
    for pattern, art, spots in MOUSE_MODELS:
        if pattern.search(name):
            return str(ART / art), spots
    return None


def side_of(x):
    return "left" if x < 0.5 else "right"


# --- a drawing for any other mouse, built from the parts it reports

GENERIC_SIZE = (520, 760)
# Where each part sits on the generic drawing, in drawing coordinates, and which side its label takes.
GENERIC_SPOTS = {
    "0x0050": (196, 215, "left"), "0x0051": (324, 215, "right"),
    "0x0052": (260, 196, "right"),                                    # wheel
    "0x00c4": (260, 274, "right"), "0x00fd": (260, 274, "right"),     # mode or DPI button behind the wheel
    "0x00ed": (260, 274, "right"),
    "0x005b": (229, 196, "left"), "0x005d": (291, 196, "right"),      # wheel tilt
    WHEEL_UP: (112, 318, "left"), WHEEL_DOWN: (112, 350, "left"),     # thumb wheel
    "0x0056": (113, 404, "left"), "0x0053": (114, 466, "left"),       # side buttons
    "0x01a0": (162, 528, "left"),                                     # haptic panel on the thumb rest
    "0x00c3": (156, 600, "left"),                                     # gesture button under the thumb
}
BODY = ("M260 92 C338 92 382 150 394 252 C406 362 414 470 404 562 C392 652 334 692 260 692 "
        "C186 692 128 652 116 562 C106 470 114 362 126 252 C138 150 182 92 260 92 Z")


def generic_mouse(keys, thumb_wheel=False):
    """An original top-view drawing of a mouse, showing only the parts in `keys`.

    Returns (SVG text, spots as fractions of the picture)."""
    keys = set(keys) | ({WHEEL_UP, WHEEL_DOWN} if thumb_wheel else set())
    w, h = GENERIC_SIZE
    parts = []
    if keys & {"0x00c4", "0x00fd", "0x00ed"}:
        parts.append('<rect x="249" y="258" width="22" height="32" rx="9" fill="url(#g-key)" stroke="#141518" '
                     'stroke-width="1.5"/><rect x="252" y="261" width="16" height="6" rx="3" fill="#fff" opacity="0.08"/>')
    if keys & {"0x005b", "0x005d"}:
        parts.append('<path d="M230 186 L223 196 L230 206 M290 186 L297 196 L290 206" fill="none" stroke="#9a9da4" '
                     'stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" opacity="0.7"/>')
    if thumb_wheel:
        parts.append('<rect x="101" y="304" width="20" height="62" rx="9" fill="#141518"/>'
                     '<rect x="104" y="308" width="14" height="54" rx="7" fill="url(#g-steel-v)"/>'
                     '<rect x="104" y="308" width="14" height="54" rx="7" fill="url(#p-grooves-v)"/>')
    side = [(k, y) for k, y in (("0x0056", 380), ("0x0053", 442)) if k in keys]
    for _k, y in side:
        parts.append(f'<rect x="102" y="{y}" width="24" height="50" rx="11" fill="url(#g-key)" stroke="#141518" '
                     f'stroke-width="1.5"/><rect x="106" y="{y + 5}" width="5" height="40" rx="2.5" fill="#fff" '
                     'opacity="0.07"/>')
    if "0x01a0" in keys:
        parts.append('<rect x="140" y="500" width="44" height="56" rx="18" fill="#fff" opacity="0.05" '
                     'stroke="#fff" stroke-opacity="0.12" stroke-width="1.5"/>')
    if "0x00c3" in keys:
        parts.append('<ellipse cx="156" cy="600" rx="15" ry="11" fill="#141518" opacity="0.55"/>'
                     '<ellipse cx="156" cy="599" rx="12" ry="8" fill="url(#g-key)"/>')
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
  <defs>
    <path id="body" d="{BODY}"/>
    <clipPath id="c-top"><use href="#body" transform="translate(14 8) scale(0.946)"/></clipPath>
    <linearGradient id="g-wall" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#34363b"/><stop offset="0.6" stop-color="#4b4d53"/><stop offset="1" stop-color="#5e6066"/>
    </linearGradient>
    <linearGradient id="g-top" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#3b3d42"/><stop offset="0.45" stop-color="#2b2c30"/><stop offset="1" stop-color="#1f2023"/>
    </linearGradient>
    <linearGradient id="g-steel" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0" stop-color="#5d6067"/><stop offset="0.35" stop-color="#f0f1f4"/><stop offset="0.6" stop-color="#b9bcc2"/><stop offset="1" stop-color="#43464c"/>
    </linearGradient>
    <linearGradient id="g-steel-v" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0" stop-color="#43464c"/><stop offset="0.5" stop-color="#d9dbe0"/><stop offset="1" stop-color="#5d6067"/>
    </linearGradient>
    <linearGradient id="g-key" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#3a3d43"/><stop offset="1" stop-color="#222327"/>
    </linearGradient>
    <pattern id="p-grooves" width="40" height="4.5" patternUnits="userSpaceOnUse"><rect width="40" height="1.6" fill="#000" opacity="0.36"/></pattern>
    <pattern id="p-grooves-v" width="20" height="4" patternUnits="userSpaceOnUse"><rect width="20" height="1.4" fill="#000" opacity="0.4"/></pattern>
    <filter id="b10" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="10"/></filter>
    <filter id="b22" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="22"/></filter>
  </defs>
  <use href="#body" transform="translate(4 14)" fill="#000" opacity="0.3" filter="url(#b22)"/>
  <use href="#body" fill="url(#g-wall)"/>
  <use href="#body" fill="none" stroke="#18191c" stroke-width="2"/>
  <g clip-path="url(#c-top)">
    <rect width="{w}" height="{h}" fill="url(#g-top)"/>
    <ellipse cx="330" cy="520" rx="90" ry="200" fill="#fff" opacity="0.06" filter="url(#b22)"/>
    <ellipse cx="260" cy="150" rx="120" ry="40" fill="#fff" opacity="0.06" filter="url(#b10)"/>
    <path d="M110 332 C190 352 330 352 410 332" fill="none" stroke="#141518" stroke-width="2.5"/>
    <path d="M260 96 L260 140 M260 238 L260 {256 if keys & {"0x00c4", "0x00fd", "0x00ed"} else 340}" stroke="#141518" stroke-width="2.5"/>
  </g>
  <rect x="238" y="140" width="44" height="100" rx="20" fill="#141518"/>
  <rect x="246" y="150" width="28" height="80" rx="11" fill="url(#g-steel)"/>
  <rect x="246" y="150" width="28" height="80" rx="11" fill="url(#p-grooves)"/>
  {"".join(parts)}
</svg>'''
    spots = {k: (x / w, y / h, s) for k, (x, y, s) in GENERIC_SPOTS.items() if k in keys}
    return svg, spots


def mouse_drawing(device):
    """(path or SVG text, spots) for a mouse: its own drawing if Knurl has one, else the generic one.

    None when a part has no place on either, or for a keyboard or trackball."""
    if device.get("kind") != "mouse":
        return None
    keys = [c["key"] for c in device.get("controls", [])] + \
        ([WHEEL_UP, WHEEL_DOWN] if device.get("thumb_wheel") else [])
    model = mouse_model(device.get("name", ""))
    if model and all(k in model[1] for k in keys):
        return model
    if all(k in GENERIC_SPOTS for k in keys):
        return generic_mouse(keys, device.get("thumb_wheel"))
    return None
