# Contributing to Knurl

Thanks for helping. Reports from real devices are the most valuable contribution: Knurl can only claim what has been tried on hardware.

## Reporting a device

Open an issue with the **Device report** template and include the output of:

```sh
knurl status
journalctl --user -u knurl --since "10 min ago" --no-pager | tail -50
```

Say what works, what doesn’t, and how the device is connected (Bolt, Unifying or Bluetooth).

For a full pass, work through [docs/HARDWARE_CHECKLIST.md](docs/HARDWARE_CHECKLIST.md) and paste the ticked list into the report.

## Reporting a bug

Use the **Bug report** template: what you did, what you expected, what happened, your distribution and desktop, and the log lines above.

## Changing the code

```sh
git clone https://github.com/ali-mirsalari/knurl.git
cd knurl
python -m pytest             # simulated devices, no hardware needed
tools/ui-check.sh /tmp/ui    # drives the real window in a headless KWin session, saves screenshots
```

`tools/ui-check.sh` needs `kwin_wayland`. Look at the screenshots it saves for any change to the window.

The tests also run on every push and pull request (`.github/workflows/tests.yml`). Changes to the engine, input handling or system parts should also go through the [hardware checklist](docs/HARDWARE_CHECKLIST.md) on a real device.

### Layout

| Path | What it is |
| --- | --- |
| `knurl/hidpp.py`, `knurl/device.py` | HID++ 2.0 transport and device features |
| `knurl/engine.py` | Device sessions, diverted input, gestures, scrolling |
| `knurl/actions.py` | Actions and the virtual input device (uinput) |
| `knurl/agent.py`, `knurl/client.py` | The background service and the window’s D-Bus client |
| `knurl/app.py`, `knurl/inspector.py`, `knurl/stage.py` | The GTK 4 / libadwaita window |
| `knurl/tray.py`, `knurl/traymenu.py` | Tray icon (StatusNotifierItem) and its menu (dbusmenu) |
| `knurl/firmware.py` | Firmware checks and updates through fwupd |
| `knurl/solaar.py`, `knurl/logiops.py` | Importers |
| `knurl/system.py`, `install-system.sh`, `data/` | udev rule, sleep fix and service files |
| `tests/` | Tests against a simulated mouse and keyboard |

### Rules

- **Safety first.** Knurl writes only the settings a user changes. It never writes on-board memory, never pairs or resets devices, and never flashes firmware itself (fwupd does, after the user confirms). Never write to a device while Solaar or LogiOps controls it (`engine.find_rival`).
- All HID++ requests run on the engine thread; the reader thread only delivers packets.
- Keep the window honest: show only what a device reports it supports, and explain anything disabled.
- Write interface text in plain, sentence-case English that says what happens.
- Add a test for every behaviour change. Keep commits focused and use [Conventional Commits](https://www.conventionalcommits.org/) (`feat(tray): …`, `fix(engine): …`).
- Artwork must be original. Don’t add Logitech logos, photos or icons.

By contributing you agree that your work is released under the GPL-3.0-or-later licence.
