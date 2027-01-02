# Block P Sign: Progress

Last updated: December 23, 2026

## Get back to everything

- **Everything in one link:** https://claude.ai/artifact/7JiZs627D4oxsy8ad2iG6d
  - Seven pages: **Sign** (the glowing render), **Screen** (the sign's own touchscreen app, with sample shows and the light outline following it), **Explore** (click any part, layers, cutaway), **Build** (11 steps in 3D), **Print**, **Buy** and **Wiring**. Add `#screen`, `#screen-wifi`, `#print`, `#build-4` or `#part-P7` to the link to open one directly. Ticks on the lists are saved with the page, so every device shows the same ones.
  - Its source is `Design Process/page`. The print list, shopping list and sizes to check are in `content.js`. Part names and build steps are in `model-data.js`.
  - Rebuild it after changing those files or the CAD viewer: `python "Design Process/build_combined.py"` writes `Design Process/block-p-sign.html` and `Design Process/screen.html`. Republish both together, as `index.html` and `screen.html`. Keep the page's database setting when you do, because the ticks are stored in its `ticks` collection. When a part's shape changes, raise its `rev` in `content.js` so the page asks for it again.
  - The Screen page is the real app from `Software/blockp-app/ui`, put together by `Design Process/build_screen.py` with a stand-in for the sign from `Design Process/page/screen`. Rebuild after changing the app, too. Everything in it is a sample: no real videos, photos, Wi-Fi names or addresses. Check it with `python -m pytest "Design Process/tests"`.
- **Older pages:** the [renders and wiring page](https://claude.ai/artifact/UUrsDX5AFSufHLUw4droVF) and [CAD viewer](https://claude.ai/artifact/BhFKYkZ5V4AmjUNsZYKAa3) still open, but their text no longer feeds the page above. Their saved copies are `Design Process/Renders/block-p-renders.html` and `Hardware/CAD/block_p_viewer.html`. The page above takes its 3D model from the second one, so keep it.
- **CAD files:** `Hardware/CAD`, with print files in `Hardware/CAD/print/Option A` (John chose option A; `Option B` is an unused backup)
- **Parts list:** `Hardware/BOM.md`
- **This file:** `PROGRESS.md`, in the project's top folder

## Project goal

A wall-mounted, 3D-printed keepsake of four years in the Purdue All-American Marching Band, shaped like the band's Block P. It plays show videos and photos, has a thin gold LED outline, and is controlled from a computer or phone on the home network. One power cord runs down the wall.

## Decisions

| Item | Decision |
|---|---|
| Shape | Locked. Taken from the drill chart, then adjusted by hand |
| Screen location | Fills the opening of the P |
| Screen | Waveshare 8DP-CAPLCD, 8", 1280 x 800, 194 x 119 x 5 mm (11 mm with its board). Mounted rotated 180 degrees with 4 corner clips, and rotated back in software |
| Sign size | About 14.8 x 12.4 x 2.2 in (376.5 x 315 x 55 mm). It was 322.7 mm wide until December 23, 2026, 2.7 mm more than the printer takes |
| Print | Black body, translucent white LED diffuser |
| Speakers | Your QCCAN 8 ohm 5W speakers (about 100 x 45 x 21 mm, holes 92 x 36 mm), mounted under the screen and firing down |
| Printer | Bambu H2C, with the sign printed in two main sections. 320 mm is the most that fits, so the widest parts are 315 mm to leave room for supports |
| LEDs | FCOB WS2812B, 5 mm wide, 160 LEDs/m: 200 LEDs in 12 sections with 11 soldered corner jumpers (26 AWG, 28 AWG at the tight corner). Mostly solid gold or off |
| Power | 12V 5A adapter into a 10A 5V converter, with separate 5V branches for the Pi, screen and LEDs |
| Fuses | No 12V fuse. A 5A fuse on the LED branch is optional and recommended |
| Software | One Python service on the Pi that runs the LEDs, plays media with `mpv` and serves a React control page |
| Access | Home network only, at `blockp.local` |

## Locked shape

Proportions come from the band's formation, counted in people. One person is 13.94 mm of visible black, a size set by the 315 mm width limit. The screen opening is 183.5 x 113 mm. `Hardware/CAD/block_p.py` checks these on every rebuild.

- **Stem:** 3 people wide
- **Base:** 7 people wide by 3 people tall, so it sticks out 2 people on each side of the stem
- **Top-left block:** 3 people tall, and 2 people past the stem, lined up with the left edge of the base
- **Screen border:** 3 people on the top, bottom, left and right

## Status

| Area | Status |
|---|---|
| Design and renders | Done |
| Parts list | Done, nothing ordered that I know of |
| Pi | Set up November 15, 2026. It's named `blockp` (`blockp.local`), uses SSH keys only, and passed a power test. The old school project is backed up and removed. The address is in `Software/RPi IP Address.txt`, which is kept out of git |
| LED code | Done in `Software/blockp-app/lights.py`, with 8 effects, your tested gold color, and 200 LEDs for the 5 mm FCOB strip. A current limiter caps the strip at 4 A, using the strip's 12 W/m rating. It shows a live preview until the strip is connected, then needs the `rpi_ws281x` driver installed. Updated November 20, 2026: the off button works, speed changes glide instead of jumping, effects and colors crossfade, and the strip will run at 60 fps with gamma correction. Not yet copied to the Pi |
| Screen setup | Done November 15, 2026. The 8" screen and touch work, rotated 180 degrees for mounting. Brightness control over HDMI works. The screen needs its own USB-C power: powered from the Pi alone, it overloads the Pi's USB ports |
| Kiosk | Done November 15, 2026. The Pi boots in about 20 seconds straight into the sign app, with no desktop. On the Pi, run `blockp` to see the commands |
| Touch app | First version done November 15, 2026 (`Software/blockp-app`). Touching the screen drops down a frosted-glass control center with now playing, brightness, volume, lights, video and photo library, night mode, a phone QR code, and settings. Phones and PCs get the same controls at `blockp.local` |
| Audio | Your speakers work with the USB audio board. Its two microphones are blocked, along with any other audio input, since December 25, 2026 (`Software/Pi Setup/README.md`, **No microphone input**). Tested on the Pi: nothing can record, sound still plays, and the block holds after a restart |
| Control software | Done. The touch screen, plus phone, tablet and desktop layouts with Add to Home Screen. There's also library editing, a downloader update button, and backup and restore |
| Video and photo player | Done. It plays videos and photo slideshows with slow pan and zoom, and shows an animated idle screen. The downloader saves YouTube links as 720p30, the format measured to play smoothly under the frosted menu |
| Enclosure CAD | Current design done in build123d for the Bambu H2C. Automated checks cover collisions, the front face, wire bend radius, wire clashes and zip-tie clips. Assembly is planned as mount electronics to the back cover, connect, then fold closed, with detailed speaker, USB dongle, Pi and P122 case models. Some sizes are still estimates. Updated November 19, 2026: a 9 mm channel for the 5 mm strip, a DC jack pocket and strap on the lower cover, the level shifter's 5V lead, and a side-angle touch cable. Every check passes. Updated December 23, 2026: the whole sign is resized to 315 mm wide with the same marcher grid, the electronics moved to match, and the speaker and USB dongle wires have new routes. Every check still passes December 23, 2026, snap-on diffuser: the diffuser's lip is now 2 mm thick and 6 mm long, and clicks onto a thicker shell rim with 26 beads and 17 keys, so no glue is needed. The LED strip now rests on the channel floor. Every check passes again. December 24, 2026: every pilot hole is 2.8 mm, from the printed test piece. The snap fit worked in print, and the diffuser's front edge now sits closer to the body (0.05 mm instead of 0.15). December 30, 2026: the N300 case sold out, so the upper back cover now fits the Geekworm P122, at its expected size until it is measured, and the measured USB dongle. January 2, 2027: the lower back cover fits the DC jack John has, measured from photos, and the upper back cover fits the measured Pi case, converter and level shifter board. The stem seam moved up 21 mm, in line with the bottom of the P, with a hidden lip, a centering wedge, a plate that pulls it shut and a sloped white overlap. The printed test joint worked, so both shells, both diffusers and the stem splice are rebuilt and need printing again. Every check passes. |
| Boot and reliability | Done November 15, 2026. Logs are kept in RAM, the hardware watchdog is on, automatic updates are off, saved files survive power cuts, and the Pi is renamed to `blockp` |

## Software prep for the strip (December 12, 2026)

Done in software and tested on a computer; not yet on the Pi, and not yet tried with real hardware:

- The strip stays on GPIO 18. A small root helper (`blockp-leds`) drives it, so the sign server doesn't need root
- `blockp ledtest sections|white` and a **Strip test** on the Lights page, to check corner jumpers and measure the real current
- `python deploy.py` updates the Pi in one command, with automatic rollback
- A startup self-check, power and heat warnings, a settings backup copy, and the night schedule now holds after a restart
- Faster syncing between screens, a font 80% smaller, tests that run on GitHub, and the app's script split by page

## Locking down the sign (December 23, 2026)

Step 1 of the plan for signs given as gifts. Installed on the Pi and attacked there from a laptop; nothing got past it, and speed is unchanged:

- Other websites can't control the sign or read from it
- Changing Wi-Fi, restoring a backup or updating the downloader from a phone needs a tap on the sign's screen
- Garbled, oversized or flooding messages can't crash it or save bad settings
- Still to do, with the gift setup: lock the light helper's code and limit `sudo` on gift signs

## Idle screens (December 23, 2026)

Step 2 of the plan for signs given as gifts. Tested on a computer and on the Pi, where a 30-second video takes about 22 s to convert and then plays smoothly:

- Five built-in idle screens to pick from, on the sign or a phone
- Upload your own photo or a video of up to 30 seconds from a phone or computer
- Broken, huge or fake files are turned away, and the band formation always stays as the fallback
- January 2, 2027: Animated, Still and Off sit right on the Settings page, and **Choose picture** replaces **Change**. Still works for your own videos too. Installed and tested on the Pi the same night: Off and Still use 2 to 3% of one core for the screen, Animated 37%

## Wi-Fi setup by phone (December 23, 2026)

Step 3 of the plan for signs given as gifts. Tested on a computer with a pretend radio, and on the Pi with a real phone, which stayed connected through a wrong and then the right password:

- Scan a code on the sign, pick the Wi-Fi on the phone and type its password there
- The sign's temporary Wi-Fi has a new password each time, closes after 10 minutes and opens only the setup page
- A sign with no saved Wi-Fi offers it by itself
- Goes back to 5 GHz after setup, since the sign has to join on 2.4 GHz to keep the phone connected. Tested on the Pi December 24, 2026: back on 5 GHz in about 5 seconds, also when setup is started again right away

## Wi-Fi page (January 2, 2027)

A clearer Wi-Fi page, laid out like a phone's. Tested on a computer with a pretend NetworkManager, and the default network's commands on a real one; not on the Pi yet:

- The current network, saved ones and others nearby are apart, each with a details page
- A saved network can be the default: the sign prefers it after a restart, and goes back to it if it ended up on another one by itself
- Forgetting a network says what will happen and asks first

## Changes sent as a file: put away (January 1, 2027)

Step 4 of the plan for signs given as gifts: a signed file that changes a friend's sign after it's been given away. It was built and passed its tests on the Pi, then taken out because no sign is being given away yet. Gift mode (step 5) waits too. To bring it back, revert the commit that removed it; the finished version is in the history at `4669d83` (PR 24).

## Lights that follow the video (December 25, 2026)

Two new light effects, tested on a computer and measured on the Pi, but not yet seen on the real strip:

- **Sound** follows the video's sound with no microphone, and **Match screen** takes the colors along the edge of the picture
- Each video is worked out once, while no video is playing. During playback the lights only look the answers up, which costs less than the Rainbow effect
- In a real browser, the lights changed within about 0.03 s of the picture and the sound in most checks (0.07 s at worst)
- On the Pi, 8 one-minute runs in the two modes dropped no video frames, and both take less work than Rainbow

## Next steps

1. Send the YouTube show links by year, plus any photos. They're tracked in `Software/show-links.md`.
2. Print the new diffuser corner in `Hardware/CAD/print/Option A/test_pieces` and snap it on the body corner that's already printed. The snap worked on December 24, 2026; this version has a smaller gap at the face, which John likes and is keeping. Still to check: that it glows evenly over the strip. The screw hole piece is done: John found 2.8 mm fits best on December 24, 2026, and every pilot hole in the CAD now uses it.
3. Print `BLACK_speaker_mounts_A.stl` and try it on a speaker before printing the upper shell. Measure the USB dongle, then update the CAD model. The screen board and speaker tabs are done, from ruler photos.
   Also run `python Software/deploy.py` so the Pi has the 200-LED layout before the strip is wired.
4. Order the remaining parts in `Hardware/BOM.md`.
5. Wire the LED strip and install its driver.
6. Test everything together on the bench, including a heat test inside the closed enclosure, before printing the full sign.

## Open questions

- Does the Lithophane White PLA diffuse the strip well enough? Test this with a small print.
- Do you want the LED branch fuse?
