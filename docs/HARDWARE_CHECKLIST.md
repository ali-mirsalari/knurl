# Hardware checklist

The automated tests run against simulated devices. This list covers what only a real
device can confirm. Run it before a release, and after changes to the engine, input
handling or system parts.

Write down the device, the connection (Bolt, Unifying or Bluetooth), the desktop and the
Knurl version or commit. Tick each item, or note what happened instead. Results that fail
are worth an issue with `knurl` logs (`journalctl --user -u knurl.service -b`).

Before you start: Solaar and LogiOps are closed, `knurl.service` is running, and the window
shows the devices as connected.

## Install and system parts

- [ ] `./install.sh` finishes, Knurl opens from the app launcher, and after logging in again
      `knurl.service` is running, the tray icon is in the panel and no window opens.
- [ ] With the system parts not installed (`sudo ./install-system.sh --uninstall`), General >
      Background service > System parts > Install… opens the desktop's password dialog and
      installs them. The row hides once nothing is missing.
- [ ] `sudo ./install-system.sh` (after `--uninstall` again) also finishes without errors.
- [ ] After a replug or reboot, Knurl reaches the receiver without root: General >
      Background service shows Device access and Bolt keyboard sleep fix as "Installed".
- [ ] General > Background service > Restart restarts the service and the window reconnects.

## Mouse

- [ ] **Button diversion.** Buttons: give the back, forward and gesture buttons new
      actions. Each runs its action, and the button no longer does its old job.
- [ ] **Gestures.** Give the gesture button swipe actions. A swipe of about the gesture
      distance in each direction runs its action once, on release. A short tap runs the tap
      action. A diagonal swipe does nothing.
- [ ] **Gesture distance.** Pointer and wheels > Gesture distance: at 3 mm and at 15 mm the
      swipe needed changes to match.
- [ ] **Thumb wheel direction.** Pointer and wheels > Thumb wheel: change the direction.
      Scrolling with the thumb wheel follows the new direction. With actions bound to the
      thumb wheel, each direction runs the right action.
- [ ] **Thumb wheel smooth scrolling.** Turn it on with no thumb wheel actions bound.
      Sideways scrolling is smooth, not in steps.
- [ ] **Smooth scrolling.** Pointer and wheels > Smooth scrolling on: the main wheel
      scrolls smoothly. On Plasma it matches the speed set in the desktop's mouse settings;
      elsewhere it starts at 1×. Scroll speed changes it.
- [ ] **Writes.** Sensitivity, Ratchet and Free spin after a flick take effect at once and
      stay after the mouse sleeps and wakes.

## Keyboard

- [ ] **Backlight.** Keyboard > Backlight: switching between automatic, fixed and off works.
      A fixed brightness level takes effect at once.
- [ ] **Keys.** A key given a new action runs it. A key turned off under Keyboard > Keys
      does nothing.
- [ ] **Fn keys.** Keyboard > Keys > Swap Fn swaps the top row between media and F1–F12.
- [ ] **Drawing.** The keyboard picture matches the real keys, especially the top-right ones.

## Connections and other models

- [ ] Repeat the Mouse, Keyboard and Sleep and reconnect sections over Bluetooth and over
      Unifying, where the device supports it.
- [ ] On any other Logitech mouse or keyboard: the picture, control names, battery,
      Sensitivity and Swap Fn are correct.

## Profiles and computers

- [ ] **App profiles.** Make a profile for one app with a different button action. Focusing
      that app switches to it, and focusing another app switches back.
      Repeat on each desktop you can test: Plasma, GNOME, Hyprland, Sway, X11.
- [ ] **Easy-Switch.** Computers: switching to another computer and pressing the device's
      Easy-Switch button to come back works. Knurl shows the device again and its
      settings are still applied.

## Sleep and reconnect

- [ ] After suspend and resume, both devices reconnect within a few seconds and their
      settings (DPI, bindings, backlight) are still applied.
- [ ] With the Bolt sleep fix installed, the laptop stays asleep after suspend and does not
      wake right away.
- [ ] Note whether a keystroke can still wake the laptop while it is suspended.
- [ ] After the device is off for a minute and turned on again, Knurl picks it up again
      without a restart.

## Tray

- [ ] The tray icon appears in the panel, shows the lowest battery and follows the panel's
      light or dark colour. It turns red below the "Warn below" level.
- [ ] Its tooltip lists every device that reports a battery.
- [ ] Left click opens Knurl. With the window already open, the window comes to the front
      (not only a taskbar highlight).
- [ ] Right click shows the menu: Pause Knurl and Resume Knurl work, and Quit Knurl closes
      the window and stops the service.
- [ ] General > Show in the system tray off hides the icon. On again shows it.

## Firmware

- [ ] Device > About this device > Firmware > Check for updates gives an answer for each
      device: an update offered, or no update for Linux.
