# Focus Unlock

Focus Unlock is a small reminder to take movement breaks during long stretches at the computer. I built it during the 2020 COVID lockdown, when I noticed I was working too many hours without getting up. Inspired by the Pomodoro technique, I wanted a nudge to stop, move my body, and return to work refreshed.

The script watches the GNOME screensaver state. After 40 minutes of work with the screen unlocked, it sends a desktop notification every minute while you continue working. Reminders pause while the screensaver is active or the screen is locked. A continuous rest of at least five minutes resets the 40-minute timer; shorter rests pause it without resetting it. Each lock ends the recorded work session. The script saves work sessions and displays today's session durations. Earlier sessions remain in the file.

## Run it

On a Linux desktop with GNOME, install Python 3, `gnome-screensaver-command`, `gdbus` (usually provided by the `libglib2.0-bin` package), and the Python package `rich`. Then run:

```sh
python3 -m pip install rich
python3 focus_unlock.py
```

The script saves `work_done.json` in the directory where you run it. Leave it running in a terminal and press Ctrl+C to stop it. Reminders request a notification sound and also ring the terminal bell when run interactively. Sound depends on your GNOME notification settings and audio volume; the notification remains visible even when sounds are disabled. The screensaver command must report the state of your desktop session; if it cannot, the script logs an error and waits until it can read the state.

Reminders request transient notifications so they do not accumulate in notification history. Whether this is honored depends on the desktop notification server.

## Debian package

On Debian or Ubuntu, install `make` and `dpkg-dev`, then run `make package` to build `focus-unlock_0.1.0_all.deb`. Install it on your GNOME desktop with:

```sh
sudo apt install ./focus-unlock_0.1.0_all.deb
systemctl --user status focus-unlock.service
```

The package installs the Python and GNOME dependencies and enables the service for all users. It starts or restarts the service in running graphical sessions and starts it when a graphical session begins. The service runs in a GNOME session that activates `graphical-session.target`. Check it with `systemctl --user status focus-unlock.service` and `journalctl --user -u focus-unlock.service`. Stop it and prevent automatic startup for your user with `systemctl --user mask --now focus-unlock.service`; use `systemctl --user unmask focus-unlock.service` to allow it again.

### Find saved sessions

The service stores `work_done.json` in its systemd user state directory, normally `~/.local/state/focus-unlock/`. The location can differ with your systemd environment. To find the running service's actual directory, run:

```sh
readlink -f /proc/$(systemctl --user show focus-unlock.service -p MainPID --value)/cwd
```

The file is created when a work session is saved. The command requires the service to be running.

### Test notifications

To check notifications and sound before waiting 40 minutes, run:

```sh
make test-notification
```

Run this in your graphical desktop session; it calls the same reminder used by the tracker. Run `make test` for the automated tests. Alternatively, after installing the Debian package, use `python3 /usr/lib/focus-unlock/focus_unlock.py --test-notification`. A successful command means the notification was submitted, so check visually and listen to confirm it appeared and sounded. If you see the notification but hear no sound, check GNOME's notification sound settings and system volume. A desktop may ignore the requested sound. The service requires access to your graphical session and its session bus; check the journal if the screensaver query or notification fails.

The notification integration test additionally needs `dbus-run-session` and PyGObject (`python3-gi`). It uses a private session bus and is skipped when these dependencies are unavailable.
