"""Settings on disk: one JSON file holding devices, profiles, sequences and the ring."""

import copy
import json
import os
import tempfile
from pathlib import Path

from .actions import validate_action

VERSION = 1
RING_SIZE = 8
SETTING_NAMES = {
    "dpi", "ratchet", "smartshift", "smooth", "wheel_invert", "thumb_invert",
    "backlight_mode", "backlight_level", "fn_swap", "disabled_keys",
}  # written to the device
LOCAL_NAMES = {"scroll_speed", "thumb_speed", "thumb_step", "gesture_mm", "thumb_smooth"}  # applied by Knurl itself

EMPTY = {
    "version": VERSION,
    "enabled": True,
    "low_battery": 15,
    "tray": True,
    "devices": {},
    "profiles": [{"id": "default", "name": "All applications", "match": [], "bindings": {}}],
    "sequences": [],
    "ring": [
        {"type": "preset", "id": "play"}, {"type": "preset", "id": "volume_up"},
        {"type": "preset", "id": "screenshot"}, {"type": "preset", "id": "desktop_next"},
        {"type": "preset", "id": "overview"}, {"type": "preset", "id": "volume_down"},
        {"type": "preset", "id": "mute"}, {"type": "preset", "id": "desktop_prev"},
    ],
}


class ConfigError(ValueError):
    pass


def default_path():
    base = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(base) / "knurl" / "config.json"


def validate(data):
    """Check a config (it may be an imported file) and fill in missing sections."""
    if not isinstance(data, dict) or data.get("version") != VERSION:
        raise ConfigError("This is not a Knurl settings file, or it is from another version")
    out = copy.deepcopy(EMPTY)
    out.update({k: copy.deepcopy(v) for k, v in data.items() if k in EMPTY})
    try:
        for device in out["devices"].values():
            device.setdefault("settings", {})
            unknown = set(device["settings"]) - SETTING_NAMES - LOCAL_NAMES
            if unknown:
                raise ConfigError(f"Unknown device setting: {sorted(unknown)[0]}")
        if not out["profiles"] or out["profiles"][0]["id"] != "default":
            raise ConfigError("The first profile must be the default one")
        ids = [p["id"] for p in out["profiles"]]
        if len(set(ids)) != len(ids):
            raise ConfigError("Two profiles share an id")
        for profile in out["profiles"]:
            profile["match"] = [str(m).lower() for m in profile.get("match", [])]
            for controls in profile.setdefault("bindings", {}).values():
                for action in controls.values():
                    validate_action(action)
        for sequence in out["sequences"]:
            str(sequence["id"]), str(sequence["name"])
            for step in sequence["steps"]:
                validate_action(step, in_sequence=True)
        if len(out["ring"]) != RING_SIZE:
            raise ConfigError(f"The ring needs {RING_SIZE} entries")
        for action in out["ring"]:
            validate_action(action)
    except ConfigError:
        raise
    except (KeyError, TypeError, AttributeError, ValueError) as error:
        raise ConfigError(f"Invalid settings: {error}") from error
    return out


def load(path):
    try:
        return validate(json.loads(Path(path).read_text()))
    except FileNotFoundError:
        return copy.deepcopy(EMPTY)
    except json.JSONDecodeError as error:
        raise ConfigError(f"Settings file is not valid JSON: {error}") from error


def save(path, data):
    """Write atomically, so a crash cannot leave half a file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".config-")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.write("\n")
        os.replace(temp, path)
    except BaseException:
        os.unlink(temp)
        raise


def profile_for(config, app):
    """The first application profile whose match equals the window class."""
    app = (app or "").lower()
    if app:
        for profile in config["profiles"][1:]:
            if app in profile["match"]:
                return profile
    return config["profiles"][0]


def bindings_for(config, profile, device_key):
    """Default bindings, overlaid with those of the application profile."""
    merged = dict(config["profiles"][0]["bindings"].get(device_key, {}))
    if profile is not config["profiles"][0]:
        merged.update(profile["bindings"].get(device_key, {}))
    return {k: a for k, a in merged.items() if a.get("type") != "default"}
