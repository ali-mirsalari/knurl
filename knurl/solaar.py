"""Import button bindings from Solaar's rules.yaml."""

from pathlib import Path

from . import controls
from .actions import code

KEYSYMS = {
    "super_l": "KEY_LEFTMETA", "super_r": "KEY_RIGHTMETA", "control_l": "KEY_LEFTCTRL",
    "control_r": "KEY_RIGHTCTRL", "shift_l": "KEY_LEFTSHIFT", "shift_r": "KEY_RIGHTSHIFT",
    "alt_l": "KEY_LEFTALT", "alt_r": "KEY_RIGHTALT", "return": "KEY_ENTER", "escape": "KEY_ESC",
    "prior": "KEY_PAGEUP", "next": "KEY_PAGEDOWN", "print": "KEY_SYSRQ", "period": "KEY_DOT",
    "xf86_copy": "KEY_COPY", "xf86_paste": "KEY_PASTE", "xf86_cut": "KEY_CUT",
    "xf86_audioplay": "KEY_PLAYPAUSE", "xf86_audiomute": "KEY_MUTE", "xf86_audionext": "KEY_NEXTSONG",
    "xf86_audioprev": "KEY_PREVIOUSSONG", "xf86_audioraisevolume": "KEY_VOLUMEUP",
    "xf86_audiolowervolume": "KEY_VOLUMEDOWN",
}
BUTTONS = {"Mouse Gesture Button": controls.GESTURE, "Back Button": controls.BACK,
           "Forward Button": controls.FORWARD, "Middle Button": controls.MIDDLE, "Smart Shift": controls.WHEEL_MODE}
WHEEL = {"thumb_wheel_up": controls.WHEEL_UP, "thumb_wheel_down": controls.WHEEL_DOWN}


def key_name(keysym):
    name = KEYSYMS.get(str(keysym).lower(), f"KEY_{str(keysym).upper()}")
    code(name)  # raises ValueError if evdev does not know it
    return name


def convert(documents):
    """Return ({device: bindings}, {device: thumb wheel counts per action}, rules skipped)."""
    result, steps, skipped = {}, {}, 0
    for rule in documents:
        if not rule:
            continue
        try:
            parts = {}
            for item in rule:
                (name, value), = item.items()
                if name in parts or name not in ("Device", "MouseGesture", "KeyPress", "Feature", "Key", "Test"):
                    raise ValueError(name)
                parts[name] = value
            keys = parts["KeyPress"] if isinstance(parts["KeyPress"], list) else [parts["KeyPress"]]
            action = {"type": "keys", "keys": [key_name(k) for k in keys]}
            bindings = result.setdefault(parts["Device"], {})
            if "MouseGesture" in parts:
                gesture = parts["MouseGesture"]
                button, *moves = [gesture] if isinstance(gesture, str) else gesture
                if len(moves) > 1:
                    raise ValueError("multi-step gesture")
                direction = moves[0].removeprefix("Mouse ").lower() if moves else "tap"
                if direction not in ("tap", "up", "down", "left", "right"):
                    raise ValueError(direction)
                slot = bindings.setdefault(f"0x{BUTTONS[button]:04x}", {"type": "gesture", "gestures": {}})
                slot["gestures"][direction] = action
            elif "Key" in parts:
                button, state = parts["Key"]
                if state != "pressed":
                    raise ValueError(state)
                bindings[f"0x{BUTTONS[button]:04x}"] = action
            else:
                test = parts["Test"]
                name, step = test if isinstance(test, list) else (test, None)
                bindings[WHEEL[name]] = action
                if step:
                    steps[parts["Device"]] = int(step)
        except (KeyError, ValueError, TypeError, AttributeError):
            skipped += 1
    return {k: v for k, v in result.items() if v}, steps, skipped


def load(path=None):
    import yaml
    path = Path(path or Path.home() / ".config/solaar/rules.yaml")
    with path.open() as f:
        return convert(list(yaml.safe_load_all(f)))


def merge(config, imported, steps):
    """Add imported bindings to the default profile of matching known devices."""
    count = 0
    for key, device in config["devices"].items():
        bindings = imported.get(device.get("name"))
        if bindings:
            config["profiles"][0]["bindings"].setdefault(key, {}).update(bindings)
            count += len(bindings)
            if device["name"] in steps:
                device.setdefault("settings", {})["thumb_step"] = steps[device["name"]]
    return count
