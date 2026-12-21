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
