<div align="center">

<img src="data/com.alimirsalari.knurl.svg" width="96" alt="Knurl icon">

# Knurl

**Logitech mice and keyboards, fully configurable on Linux.**

[![Tests](https://github.com/ali-mirsalari/knurl/actions/workflows/tests.yml/badge.svg)](https://github.com/ali-mirsalari/knurl/actions/workflows/tests.yml)

Buttons, gestures, smooth scrolling, per-app profiles, an action ring, Easy-Switch and battery levels, in a native GTK 4 app.

[Install](#install) · [Features](#features) · [Moving from Solaar or LogiOps](#moving-from-solaar-or-logiops) · [FAQ](#faq)

![Knurl showing an MX Master 3S with its gesture button selected](docs/screenshots/buttons.png)

</div>

Knurl (said “nurl”: the K is silent, as in *knob*) is the settings app Logitech never shipped for Linux. Click a part on the drawing of your mouse or keyboard, pick what it should do, and it happens right away: no config files, no daemons to restart, no reboot.

It talks to your devices directly over Logitech’s HID++ protocol, through a Bolt or Unifying receiver or over Bluetooth, and keeps working in the background with the window closed.

> Knurl is an independent project. It is not affiliated with or endorsed by Logitech. Logitech, Logi, MX Master and MX Keys are trademarks of their owners and are used here only to say which devices Knurl works with.

## Features

### Buttons and gestures
- Remap every programmable button: shortcuts, apps and commands, media keys, desktop actions, DPI cycling, switching to another computer.
- **Gesture button**: hold it and move up, down, left or right for four different actions, or just press it. The action runs when you let go, and the travel needed is adjustable.
- **Per-app profiles**: the back button can be *Back* in your browser and *Undo* in your editor. Knurl follows the focused window.

### Scrolling and pointer
- Sensitivity (DPI), wheel ratchet and **free spin after a flick** (SmartShift).
- **Smooth, high-resolution scrolling** for the main wheel and the thumb wheel, at the speed you choose.
- Natural scrolling and thumb wheel direction, per device.
- Or bind the thumb wheel to actions, such as zoom or volume.

### Keyboard
- Remap the top-row and special keys (brightness, dictation, emoji, screenshot, media and more).
- Backlight: automatic or fixed brightness.
- Swap the Fn row, and switch off keys you press by accident (Caps Lock, Insert…).

### Do more with one press
- **Action ring**: eight actions in a ring around your pointer, opened from any button.
- **Sequences**: chain shortcuts, typed text, apps and pauses, then run them from one button.

### Everything else
- **Battery levels in the system tray**, with a warning before a device runs out.
- **Easy-Switch**: see which computer is paired to each slot and switch from the app.
- **Firmware**: see the installed version and check for updates through fwupd.
- **Import** your setup from Solaar or LogiOps, and back up or restore everything.
- A short **built-in guide** on every page (the **?** button).
- Light and dark styles that follow your desktop.

<table>
<tr>
<td><img src="docs/screenshots/keyboard.png" alt="Keyboard keys"></td>
<td><img src="docs/screenshots/pointer-and-wheels.png" alt="Pointer and wheel settings"></td>
</tr>
<tr>
<td><img src="docs/screenshots/action-ring.png" alt="Action ring"></td>
<td><img src="docs/screenshots/sequences.png" alt="Sequences"></td>
</tr>
<tr>
<td><img src="docs/screenshots/easy-switch.png" alt="Easy-Switch computers"></td>
<td><img src="docs/screenshots/general.png" alt="General settings"></td>
</tr>
</table>

## Devices

Knurl works with Logitech devices that speak HID++ 2.0, which covers most mice and keyboards from the last decade. It shows only the settings a device reports it supports, so a feature your device lacks simply isn’t shown.

| | Tested on hardware | Simulated in tests from real device readouts |
| --- | --- | --- |
| Mice | MX Master 3S | MX Master 4, MX Anywhere 3, MX Vertical, Lift, MX Ergo |
| Keyboards | MX Keys S | MX Keys Mini, K780, K360 |
| Connection | Logi Bolt receiver | Unifying receiver, Bluetooth |

Other HID++ 2.0 mice and keyboards should work too: the M-series, Signature, Pop, the K-series and older MX models. Knurl understands every generation of the settings it changes, from the original Fn swap to the newest DPI feature.

**Drawings.** The MX Master 3 and 3S have their own detailed drawing. Other mice get a drawing that shows only the buttons they actually have: thumb wheel, side buttons, wheel mode, tilt, gesture button and haptic panel. Keyboards are drawn full size or compact (MX Keys Mini, Pop Keys and similar) from the key positions they report. A device whose buttons don’t fit a drawing gets a clear list instead.

**Not supported:** very old devices that use the original HID++ 1.0 protocol, and the on-board profiles of gaming mice.

If you try Knurl with another device, please [report how it went](../../issues/new?template=device-report.md), even if everything works.

## Install

### 1. Dependencies

Knurl needs Python 3.11+, GTK 4 and libadwaita 1.7 or newer.

| Distribution | Command |
| --- | --- |
| Arch, Manjaro, EndeavourOS | `sudo pacman -S --needed python-evdev python-gobject python-yaml libadwaita` |
| Fedora 42+ | `sudo dnf install python3-evdev python3-gobject python3-pyyaml libadwaita` |
| Debian 13+, Ubuntu 25.04+ | `sudo apt install python3-evdev python3-gi python3-yaml gir1.2-adw-1` |
| openSUSE Tumbleweed | `sudo zypper install python3-evdev python3-gobject python3-PyYAML typelib-1_0-Adw-1` |

### 2. Knurl

```sh
git clone https://github.com/ali-mirsalari/knurl.git
cd knurl
./install.sh
```

`install.sh` writes only to your home folder. From the next login on, Knurl starts quietly in the system tray and applies your settings; its window opens only when you click the tray icon or open Knurl from the app menu.

### 3. System parts (once)

```sh
sudo ./install-system.sh
```

This adds:

- **Device access**: a udev rule that lets you, the logged-in user, reach your Logitech devices and lets Knurl create its virtual input device.
- **Bolt keyboard sleep fix**: some keyboards on a Logi Bolt receiver (seen with the MX Keys S) wake the computer right after it suspends. The fix detaches only the receiver’s keyboard part while the computer sleeps and reattaches it on resume. It does nothing without a Bolt receiver. Skip it with `--no-sleep-fix`.

You can also do this later from **General → Background service → Install…**, which asks for your password.

Then open **Knurl** from your app menu.

### Update and remove

```sh
git pull && ./install.sh                 # update (an open window is closed and reopened)
./install.sh --uninstall                 # remove Knurl; your settings stay in ~/.config/knurl
sudo ./install-system.sh --uninstall     # remove the system parts
```

## Getting started

1. Open Knurl and select your device in the sidebar.
2. On **Buttons**, click a label on the drawing and choose an action in the panel beside it. It applies at once.
3. To make a button behave differently in one app, click **+** next to *Bindings for*, pick the app, then change the button there.
4. Set the speed and feel on **Pointer and wheels**.
5. Not sure what a page is for? Click **?** at the top right.

<img src="docs/screenshots/guide.png" alt="A built-in guide explaining Sequences" width="640">

## Moving from Solaar or LogiOps

Only one program can control a device at a time. While Solaar or LogiOps runs, Knurl shows your devices but changes nothing, and tells you so.

1. In Knurl, open **General** and click **Import** next to *Import from Solaar* or *Import from LogiOps*. Knurl copies your bindings (and from LogiOps also DPI, SmartShift, scrolling and thumb wheel settings) and tells you if anything couldn’t be carried over.
2. Quit the other program and turn off its autostart (for LogiOps: `sudo systemctl disable --now logid`).
3. Knurl takes over within a few seconds.

To go back, run `systemctl --user disable --now knurl.service` and start the other program again.

## Command line

| Command | What it does |
| --- | --- |
| `knurl` | Open the window |
| `knurl status` | Show devices, batteries and which program is in control |
| `knurl ring` | Open the action ring (bind it to a desktop shortcut) |
| `knurl import-solaar` | Import Solaar’s button bindings |

Settings live in `~/.config/knurl/config.json`. Logs: `journalctl --user -u knurl`.

## How it works

Knurl has two parts:

- **The background service** (`knurl.service`, under 100 MB) talks to your devices, applies your settings, follows the focused window for per-app profiles, and shows the tray icon and action ring. It keeps running with the window closed.
- **The window** is only for changing settings. Closing it frees its memory.

Buttons you remap are diverted to Knurl over HID++ and played back as normal input through a virtual device (uinput). Buttons you leave alone never pass through Knurl, and when Knurl is paused or quits, every device goes back to its normal behaviour.

Knurl never writes to a device’s on-board memory, never pairs or resets devices, and never flashes firmware itself: firmware updates go through fwupd, and only after you confirm.

## FAQ

**Does it work on GNOME and Wayland?**
Yes, except per-app profiles on GNOME Wayland, which doesn’t let apps see the focused window. Per-app profiles work on KDE Plasma, Hyprland, Sway and X11. The tray icon needs a system tray: built into KDE, and on GNOME through the AppIndicator extension.

**Why isn’t my device’s battery in the system battery panel?**
Over a Bolt receiver, current Linux kernels don’t report Logitech batteries to the power panel. Knurl shows them in its own tray icon instead.

**Can Knurl update my device’s firmware?**
It checks through fwupd, the Linux firmware service. Logitech publishes few updates there, so Knurl often reports none for Linux; Logi Options+ on Windows or macOS may still have one.

**What about Flow (moving between computers)?**
Not built in. Pair the device with each computer and use Easy-Switch, or use a project such as Deskflow to share one mouse and keyboard.

**Typed text in sequences comes out wrong.**
Text is typed as if on a US keyboard layout. Switch to a US layout or use shortcuts instead.

**A button does nothing.**
Check that the background service runs (**General** shows it, or run `knurl status`) and that Solaar or LogiOps isn’t running.

## Contributing

Bug reports, device reports and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

```sh
python -m pytest           # runs against simulated devices, no hardware needed
tools/ui-check.sh /tmp/ui  # drives the real window headlessly and saves screenshots
python -m knurl agent      # run the background service from the source tree
python -m knurl            # open the window from the source tree
```

## License

Knurl is free software under the [GNU General Public License v3.0 or later](LICENSE).
