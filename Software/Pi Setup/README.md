# Pi kiosk setup

These files make the Pi boot straight into the sign app (`../blockp-app`), fullscreen, with the screen rotated 180 degrees to match how it's mounted in the sign. The app is covered in its own README.

## Where each file goes on the Pi

| File | Goes to | What it does |
|---|---|---|
| `blockp-session` | `/usr/local/bin/` | Starts labwc with only the Block P config, so the desktop panel and file manager never load |
| `blockp-kiosk.desktop` | `/usr/share/wayland-sessions/` | Adds the Block P kiosk as a login session |
| `autostart` | `~/.config/blockp-labwc/` | Starts kanshi and the app's `kiosk.sh`. Copy `environment` from `~/.config/labwc/` into the same folder |
| `rc.xml` | `~/.config/blockp-labwc/` | Maps touch to the screen with `mouseEmulation="no"`, so Chromium gets real finger input. With emulation on, touches arrive as mouse clicks: no finger scrolling, and a little lag |
| `kanshi-config` | `~/.config/kanshi/config` | Rotates the screen 180 degrees. Touch is mapped to the screen in `rc.xml`, so it rotates too (tested: taps land where you touch) |
| `idle.mp4`, `idle.png` | `~/blockp/` | The idle screen: option 5, "bright cinematic". The animated loop comes from `Idle Options/animate_idle.py`, the still from `bright_cinematic()` in `Idle Options/blends.py` |
| `blockp` | `/usr/local/bin/` | The commands below |
| `50-blockp-network.rules` | `/etc/polkit-1/rules.d/` | Lets the sign's account change Wi-Fi without sudo, for the Wi-Fi page in Settings. Without sudo, Wi-Fi passwords never land in sudo's command log |
| `no-microphone/` | see **No microphone input** below | Takes away every audio input. `python deploy.py` installs it by itself |
| `Idle Options/` | (not copied to the Pi) | The scripts that made the idle screen. `blends.py` makes `idle.png` and `animate_idle.py` makes `idle.mp4`. `builtin.py` makes the other built-in idle screens, which ship inside the app. The other scripts made the earlier options and still supply shared pieces |

To use the kiosk session, set `autologin-session=blockp-kiosk` in `/etc/lightdm/lightdm.conf`. To switch off screen blanking, run `sudo raspi-config nonint do_blanking 1`.

## Power-cut protection and reliability (set up November 15, 2026)

- **Logs:** kept in RAM (`/etc/systemd/journald.conf.d/blockp.conf`)
- **Watchdog:** the hardware watchdog reboots the Pi if it ever freezes (`/etc/systemd/system.conf.d/blockp-watchdog.conf`, 15 s)
- **Updates:** the update timers are off (`apt-daily`, `apt-daily-upgrade`, `man-db`), so the sign never updates itself mid-use
- **Saved files:** settings, downloads and uploads are written to a temporary file and then renamed, so a power cut leaves the old or the new copy, never a broken one
- **Browser:** Chromium's profile lives in RAM, so the browser writes nothing to the SD card
- **Already in Pi OS:** `noatime` mounts, a filesystem check and repair at every boot, and swap that's compressed in RAM

A fully read-only system would need a separate data partition on the SD card. Setting that up is easiest when the card is reflashed.

## No microphone input

The USB audio dongle has two microphones built in, and the sign never uses them. `no-microphone/install.sh` takes away every audio input and leaves playback alone. `deploy.py` runs it on each deploy, so a newly set up sign gets it too, and it changes nothing when it's already in place. `blockp status` and **Settings → System** say whether any input is available.

| File | Goes to | What it does |
|---|---|---|
| `72-blockp-no-microphone.rules` | `/etc/udev/rules.d/` | Removes each recording device as it appears, at boot or when something is plugged in, on any sound card. No program can open one |
| `90-blockp-no-microphone.conf` | `/etc/wireplumber/wireplumber.conf.d/` | A second lock: the sound server never offers an audio input, and Bluetooth headset microphones are off |
| `blockp-no-microphone.json` | `/etc/chromium/policies/managed/` | A third: the sign's browser refuses microphone and camera requests from any page |

- **While nothing records, the dongle sends no microphone sound to the Pi at all.** The block costs nothing while the sign runs, because it only acts when a device appears.
- **Its limit:** the microphones are still on the dongle's board, so someone with full control (root) of the Pi could undo this. Only covering or removing them on the board rules that out.
- **To test it:** `../blockp-app/tests/system/no_microphone.sh` attacks the block on a throwaway virtual machine: recording as root, plugging in 25 times, a recording already running, and a restart.
- **To undo it:** delete the three files and restart. The next deploy puts them back.

## Commands on the Pi

```
blockp status               screen rotation, kiosk, server, LED helper, browser, videos, and the self-check
blockp rotate 180|normal    flip the picture and touch (use normal on the bench)
blockp kiosk on|off         sign app at boot, or the normal Pi desktop
blockp restart              reload the screen
blockp restart-server       restart the sign server
blockp add <link> [--title T] [--year Y]   download a video to the sign
blockp logs                 recent server messages
blockp ledtest sections     light the 12 strip sections one at a time (first LED of each in white)
blockp ledtest white        full white for 60 s, showing the estimated current to compare with a meter
blockp ledtest off          stop a strip test
```

`blockp ledtest` and `blockp status` need the newer server, which `python deploy.py` installs along with this command.

The Pi's name is `blockp`, so it's at `blockp.local` on the home network.
