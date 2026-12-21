"""Names for reprogrammable controls (HID++ control ids)."""

CONTROLS = {
    0x50: "Left button", 0x51: "Right button", 0x52: "Middle button", 0x53: "Back button",
    0x56: "Forward button", 0x5B: "Wheel tilt left", 0x5D: "Wheel tilt right",
    0xC3: "Gesture button", 0xC4: "Wheel mode button", 0xD7: "Virtual gesture button",
    0xED: "DPI button", 0xFD: "DPI switch", 0x1A0: "Haptic panel",
    0x0A: "Calculator", 0x6E: "Show desktop", 0x6F: "Lock screen", 0xBF: "Lock screen",
    0xC7: "Brightness down", 0xC8: "Brightness up", 0xE2: "Backlight down", 0xE3: "Backlight up",
    0xE4: "Previous track", 0xE5: "Play / pause", 0xE6: "Next track", 0xE7: "Mute",
    0xE8: "Volume down", 0xE9: "Volume up", 0xEA: "Context menu", 0xD4: "Search",
    0xD1: "Easy-Switch 1", 0xD2: "Easy-Switch 2", 0xD3: "Easy-Switch 3",
    0x103: "Dictation", 0x108: "Emoji", 0x10A: "Screenshot", 0x11C: "Mute microphone",
    # Seen on other mice and keyboards.
    0x03: "Mute", 0x05: "Next track", 0x06: "Previous track", 0x08: "App switcher", 0x0E: "Mail",
    0x22: "Home page", 0x28: "Media player", 0x3E: "Search", 0x40: "Sleep", 0x91: "Maximize window",
    0x95: "Switch screen", 0xB7: "Fn + left click", 0xBA: "App switcher", 0xBD: "Back", 0xBE: "Insert",
    0xC0: "Fn down", 0xC1: "Fn up", 0xC2: "Lock screen", 0xD0: "Gesture button", 0xD5: "Home",
    0xD6: "Launcher", 0xDD: "Language switch", 0xE0: "Task view", 0xE1: "Notifications",
    0x100: "App switcher", 0x101: "Fn lock", 0x104: "Emoji: heart eyes", 0x105: "Emoji: crying",
    0x106: "Emoji: smile", 0x107: "Emoji: tears of joy", 0x109: "Launcher", 0x10B: "Grave accent",
    0x10C: "Tab", 0x10D: "Caps Lock", 0x10E: "Left Shift", 0x10F: "Left Ctrl", 0x110: "Left Super",
    0x111: "Left Alt", 0x112: "Right Alt", 0x113: "Right Super", 0x114: "Right Ctrl", 0x115: "Right Shift",
    0x116: "Insert", 0x117: "Delete", 0x118: "Home", 0x119: "End", 0x11A: "Page up", 0x11B: "Page down",
    0x11D: "Do not disturb", 0x11E: "Backslash", 0x11F: "Refresh", 0x120: "Close tab",
    0x121: "Language switch", 0x141: "Play / pause", 0x1A3: "Circle key", 0x1A4: "Triangle key",
    0x1A5: "Diamond key", 0x1A6: "Star key", 0x1A9: "Cut", 0x1AA: "Copy", 0x1AB: "Paste",
    0x1AC: "Camera on / off", 0x1B4: "Prompt key",
}
LEFT, RIGHT, MIDDLE, BACK, FORWARD, GESTURE, WHEEL_MODE = 0x50, 0x51, 0x52, 0x53, 0x56, 0xC3, 0xC4

# The thumb wheel is not a button, but binds like one.
WHEEL_UP, WHEEL_DOWN = "thumb_up", "thumb_down"
PSEUDO = {WHEEL_UP: "Thumb wheel forward", WHEEL_DOWN: "Thumb wheel back"}


def control_name(key):
    if key in PSEUDO:
        return PSEUDO[key]
    cid = int(key, 16) if isinstance(key, str) else key
    return CONTROLS.get(cid, f"Control 0x{cid:02X}")
