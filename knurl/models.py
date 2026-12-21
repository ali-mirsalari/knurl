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
