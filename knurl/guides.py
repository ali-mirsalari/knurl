"""Short guides for every section, opened from the help button in the header.

Each guide says what the section is for, how to use it step by step, and
gives one concrete example. Keep them short: a reader should finish one in
under a minute.
"""

GUIDES = {
    "mouse:bindings": (
        "Buttons",
        "Choose what each button, the wheels and the gesture button do. Changes apply at once.",
        ["Click a label on the drawing, or a part in the list, to select it.",
         "Pick an action in the panel beside it: a shortcut, an app, media keys, the action ring or a "
         "sequence. For the gesture button, choose Gestures to give each direction its own action.",
         "To make a button act differently in one app, choose the app in the menu at the top, then change the "
         "button there. Every other app keeps the settings for All applications."],
        "Set the gesture button to Gestures: hold it and move the mouse up for the overview, down for the "
        "desktop, left or right to switch desktops. Let go to run the action. Just press it for the tap action."),
    "keyboard:bindings": (
        "Keys",
        "Change what the special keys on the top row and around the keyboard do.",
        ["Click a key on the drawing to select it.",
         "Pick an action in the panel beside it.",
         "To change a key for one app only, choose the app in the menu at the top first."],
        "Make the dictation key open your notes app, or turn the emoji key into a screenshot key."),
    "mouse:settings": (
        "Pointer and wheels",
        "How fast the pointer moves, how the wheels scroll, and how far a gesture needs to go.",
        ["Sensitivity (DPI) sets how far the pointer moves for the same hand movement.",
         "Gesture distance sets how far you move while holding the gesture button.",
         "Ratchet makes the wheel click into notches; free spin after a flick lets it spin freely when you "
         "flick it fast.",
         "Smooth scrolling scrolls in fine steps. Scroll speed applies only with it on."],
        "For long documents: turn on smooth scrolling and set free spin to a low number, then flick the "
        "wheel to fly through pages."),
    "keyboard:settings": (
        "Keyboard",
        "The backlight, the Fn row and keys you want to switch off.",
        ["Backlight: automatic follows the room light; fixed keeps one brightness.",
         "Swap Fn chooses whether the top row does media keys or F1 to F12 without holding Fn.",
         "Switch off keys you press by accident, such as Insert or Caps Lock."],
        "If you use F5 and F2 a lot, turn on Swap Fn so they work without holding Fn."),
    "any:computers": (
        "Computers",
        "Your device can pair with up to three computers and switch between them with its Easy-Switch button.",
        ["Each card is one Easy-Switch slot and shows the computer paired to it.",
         "Click Switch to move the device to that computer. It disconnects from this one.",
         "To pair a new computer, hold the device’s Easy-Switch button for 3 seconds, then pair from that "
         "computer."],
        "Pair your work laptop to slot 2. Press the Easy-Switch button once to move between the two."),
    "any:device": (
        "Device",
        "Facts about the device, firmware updates, and a way to clear its saved settings.",
        ["Firmware shows the installed version. Check for updates asks the Linux firmware service.",
         "If an update is published for Linux, an Update button appears. Keep the device on and near until "
         "it finishes.",
         "Reset clears the pointer, wheel and keyboard settings Knurl applies. Button bindings stay."],
        "If no update is published for Linux, Logi Options+ on Windows or macOS may have one."),
    "ring": (
        "Action ring",
        "A ring of up to eight actions that opens where your pointer is. Good for things you do often but "
        "don’t want on a button of their own.",
        ["On the Buttons tab, set a button to Open action ring.",
         "Here, click a slice and choose its action.",
         "Press that button anywhere: the ring opens around the pointer. Click a slice, or press 1 to 8."],
        "Put copy, paste, screenshot, mute and your browser in the ring, on the thumb button."),
    "sequences": (
        "Sequences",
        "A sequence runs several actions in a row from one press: shortcuts, typed text, apps and pauses.",
        ["Click New sequence and give it a name.",
         "Click Add step for each step, in order: a shortcut, Type text, Open app, file or command, or Wait. "
         "Use the arrows to reorder.",
         "On a device’s Buttons or Keys tab, select a button and pick your sequence from the Sequences group "
         "in the action list. Press the button to run every step."],
        "A “Start my day” sequence: open the browser, wait 2 seconds, open the mail app, then press "
        "Meta+Left to put it on the left half of the screen."),
    "general": (
        "General",
        "Settings for Knurl itself.",
        ["Battery: when to warn you that a device is running low, and whether its battery shows in the tray.",
         "Background service: it applies your settings even with this window closed. Restart it if a device "
         "stops responding to Knurl.",
         "System parts: device access and the Bolt keyboard sleep fix. Install them once; it asks for your "
         "password.",
         "Back up before big changes. Restore brings everything back.",
         "Coming from Solaar or LogiOps? Import copies your bindings, and from LogiOps your DPI and wheel "
         "settings too."],
        "Before trying a new set of bindings, click Back up. If you don’t like them, Restore."),
}


# Guides whose list is a procedure, done in order; the others list settings and get bullets.
STEPS = {"mouse:bindings", "keyboard:bindings", "any:computers", "ring", "sequences"}


def numbered(selected, tab, kind):
    if not selected or not selected.startswith("device:"):
        return selected in STEPS
    side = "keyboard" if kind == "keyboard" else "mouse"
    return f"{side}:{tab or 'bindings'}" in STEPS or f"any:{tab or 'bindings'}" in STEPS


def guide_for(selected, tab, kind):
    """The guide for the page on screen: a tool page, or a device tab."""
    if not selected or not selected.startswith("device:"):
        return GUIDES.get(selected)
    tab = tab or "bindings"
    side = "keyboard" if kind == "keyboard" else "mouse"
    return GUIDES.get(f"{side}:{tab}") or GUIDES.get(f"any:{tab}")
