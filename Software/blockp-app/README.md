# Block P sign app

The software that runs the sign: playback, the touch-screen menu, lights, brightness, volume, settings and downloads. The same page runs on the sign's screen and on phones and PCs, and all of them stay in sync.

- **On the sign:** Chromium shows `http://127.0.0.1/?screen=1` fullscreen. It plays media, and a frosted-glass menu drops down when you touch the screen.
- **On a phone or PC:** open `http://blockp.local`, or scan the code under **Phone** in the menu. It's the same controls, used as a remote.

## Files

| File | What it does |
|---|---|
| `server.py` | The sign's server (aiohttp, port 80). It holds all state and pushes every change to every screen over a WebSocket |
| `hw.py` | Screen brightness over HDMI (DDC/CI, `ddcutil`), volume (`wpctl`), system info, restart and shutdown |
| `guard.py` | Who may talk to the sign: turns away other websites, borrowed addresses, and garbled or oversized messages (see **Security**) |
| `lights.py` | The 200-LED outline and its 10 effects. Speed, brightness and on/off ease smoothly, and effects and colors crossfade. Sends frames at 60 fps to the LED helper once it's running; until then it runs at 30 fps as a live preview. Also the strip tests |
| `lightshow.py` | What the **Sound** and **Match screen** lights follow: keeps time with the video, reads its light maps, and has missing ones made while no video is playing |
| `lightmap.py` | Works out one video's light map (loudness, or the colors along the picture's edge), run by `lightshow.py` as a separate program |
| `ledd.py` | The LED helper: the only part that runs as root (`blockp-leds.service`). It takes frames from the server over a local socket, dithers them and drives GPIO 18 |
| `blockp-leds.service` | Starts the LED helper at boot (`/etc/systemd/system/`) |
| `tests/` | Tests that run on any computer: `python -m pytest -q tests`. GitHub runs them on every push |
| `idle.py` | Idle screens: the built-in ones, and turning uploaded photos and videos into screen-sized copies in `~/blockp/idle` |
| `wifi_setup.py` | Wi-Fi setup by phone: the sign's temporary Wi-Fi, and the only page phones can reach on it (`ui/setup.html`, `ui/setup.js`) |
| `dnsmasq-setup.conf` | Makes phones on that temporary Wi-Fi open the setup page by themselves. `deploy.py` puts it in `/etc/NetworkManager/dnsmasq-shared.d/` |
| `picture.py` | Converts one uploaded photo, run by `idle.py` as a separate program so a harmful file can't reach the server |
| `library.py` | Videos, photo albums and resized photo copies in `~/blockp/library` |
| `downloader.py` | Saves a video from a link (yt-dlp) as H.264 720p at 30 fps, so it plays without the internet. Also reads a link's details for the Add page |
| `meta.py` | Guesses a video's season and kind (halftime, pregame, other) from its title and upload date |
| `settings.py` | Saved settings in `~/blockp/settings.json`, written atomically so a power cut can't corrupt them |
| `ui/` | The interface: `index.html`, `app.css`, the scripts split by page (`core.js`, `playback.js`, `menu.js`, `pages-home.js`, `pages-lights.js`, `pages-settings.js`, `controls.js`), bundled icons and the Inter font (a 160 KB Latin subset, rebuilt by `tools/make_font.sh`). Nothing loads from the internet |
| `kiosk.sh` | Starts Chromium fullscreen on the sign (run by the kiosk session) |
| `blockp.service` | Starts the server at boot (`/etc/systemd/system/`) |

## Measured on the Pi 4

- **Video format:** 720p at 30 fps plays with no dropped frames under the frosted menu. 1080p60 dropped over half its frames, so the downloader converts everything to 720p30, once, after download. The screen is 1280×800, so nothing visible is lost.
- **LED preview:** frames go out as 600 raw bytes, not JSON. Phones and PCs get 30 fps; the sign's own screen gets 15, with the small preview in the control center redrawn at about 4 fps. Each LED's glow is drawn once per color and reused, which halves the drawing time. Sending runs in the background, so a slow phone can't hold up the strip.
- **Menu blur:** to keep video smooth under the menu, the blur is 28 px. The layer behind the menu has no tint. Hidden glass elements switch their blur off. Tiles sit on their own compositing layers, and the small LED preview redraws at about 4 fps. Each of these was measured. Together, video drops under 1% of frames with the menu open, and none on the Settings page.

- **Lights that follow the video** (December 25, 2026, 60 s runs of a 720p30 show): Sound and Match screen dropped no frames in 8 runs. A light frame takes 0.27 ms for Sound and 0.39 ms for Match screen, against 0.20 for Solid and 1.06 for Rainbow. The server uses 4 to 7% of one core, against about 8% for Rainbow. One Solid run dropped 5 of about 1,800 frames, shortly after the USB speaker was plugged back in; 8 repeats dropped none.
- **Video starts:** a few frames drop in the first 3 s, with or without the light maps: 2.0 on average before they were added, 2.5 after (12 starts each, ranging from 0 to 5).
- **Making light maps:** 5 to 8 s for a show's sound and 65 to 95 s for its colors. It freezes 25 to 110 ms after a video starts and then uses no CPU. The Pi reached 63.7 °C meanwhile, with no throttling.

## Install or update on the Pi

From your computer, in the `Software` folder:

```
python deploy.py               # runs the tests, copies the app, restarts, checks it, reloads the screen
python deploy.py --rollback    # puts back the version that was running before
```

It keeps the last 5 versions on the Pi in `~/blockp/backups`, and puts the old one back by itself if the new one doesn't start. By hand, it's:

```
~/blockp/venv/bin/pip install -r requirements.txt     # once
sudo cp blockp.service /etc/systemd/system/ && sudo systemctl enable --now blockp
sudo systemctl restart blockp                          # after changing Python files
blockp restart                                         # after changing ui/ files (reloads the screen)
```

The kiosk session itself, including screen rotation, auto-login and the `blockp` command, is set up by the files in `../Pi Setup`.

## LED strip (when it's connected)

- **Wiring:** data comes from GPIO18 (PWM) through the SN74AHCT125 level shifter and a 330 Ω resistor. Strip power comes from the 5V converter, not the Pi, at both ends, with a 1000 µF capacitor.
- **Driver and pin:** the strip stays on **GPIO 18 (header pin 12)**. The `rpi_ws281x` driver needs root for the PWM and DMA hardware, so it runs in a small separate helper, `ledd.py` (`blockp-leds.service`), and the sign server stays an ordinary user. The server sends it each frame over `/run/blockp/leds.sock` and never waits on it; if the helper isn't running, the app shows "Preview only". This also takes the 6 ms strip send off the server, so taps and phones never wait on the strip.
- **Setup, once, when the strip is wired:**
  1. Turn off the Pi's built-in audio, which shares GPIO 18's PWM (sound already goes through the USB dongle): add `dtparam=audio=off` to `/boot/firmware/config.txt` (replace `dtparam=audio=on` if it's there) and reboot.
  2. `~/blockp/venv/bin/pip install rpi_ws281x`
  3. Run `python deploy.py` from your computer (or `sudo cp blockp-leds.service /etc/systemd/system/ && sudo systemctl enable --now blockp-leds`).
  4. `blockp status` should show `leds: active` and `ok LED strip: connected`. Then run `blockp ledtest sections` and `blockp ledtest white`.
- **Strip tests:** `blockp ledtest sections` lights each of the 12 runs between corners in turn, 1.5 s each, with its first LED white, so a bad corner jumper or a section wired backwards shows at once. Compare it with the preview on the Lights page, which shows the same test. `blockp ledtest white` shows full white for 60 s and prints the estimated current: if your meter reads higher, raise `MA_PER_CHANNEL` in `lights.py`. Both are also on the Lights page under **Strip test**.
- **Fades and brightness:** LEDs are linear, so half the power looks much brighter than half. The strip gets each LED's level raised to the power 2.2 (`GAMMA` in `lights.py`), so fades and the brightness slider look on the strip the way they look in the preview. Full brightness is unchanged, so the tuned gold stays exactly as tuned. Lower settings now look dimmer and draw less current than before. Temporal dithering (in the helper) keeps slow, dim fades smooth instead of stepping. While the lights are off, the strip gets one dark frame a second instead of 60.
- **Speed:** every effect moves by its own clock, which advances by time × speed, so moving the speed slider changes the pace from that moment on without jumping.
- **Gold:** the "Gold" color is the one you tuned on the real strip in the old `goldshimmer.py`, 195:65:0, scaled to full. That file's shimmer became the **Shimmer** effect.

## Lights that follow the video

Two effects on the Lights page follow what's playing. There's no microphone, and nothing listens to or looks at the video while it plays.

- **Sound:** the P gets brighter with the sound and flashes on drum hits. It starts at the speakers in the foot and runs up both sides. **Speed** sets how fast it runs, and the color is the one you pick.
- **Match screen:** each part of the P takes the color of the nearest edge of the picture. Black bars in a video are skipped. It works for photos and the idle screen too, which hold still. **Speed** sets how quickly it changes.
- **Nothing to follow** (paused, no sound, or a video that isn't ready): Sound rests at a low glow in your color. Match screen keeps the paused picture's colors, or rests the same way.
- **Muted:** the lights still follow the video's sound.
- **How it works:** each video gets two small files, its light maps, made once by ffmpeg: loudness and drum hits 100 times a second, and 36 edge colors 10 times a second. A 10-minute video needs about 0.8 MB, next to 150 to 200 MB for the video. While it plays, the lights look up the entry for the current moment. The sign's screen already told the server where the video is once a second; now it also does when the video starts, stops or jumps, and the server keeps time in between.
- **When maps are made:** only while no video is playing, nobody has the sign's menu open, nothing is downloading, and there's no power or heat warning. It uses one core at the lowest priority, and is frozen the moment a video starts. Loudness comes first because it's quick. The Lights page says how many videos are ready.
- **Where they are:** `~/blockp/library/cache/lights`. If they're deleted or damaged, the sign makes them again. They aren't in backups.
- **Tests:** `tests/test_lightshow.py`, and `tests/e2e/lights.e2e.js`, which checks in a real browser that the lights change with the picture and the sound.

## Library, updates and backup

- **Library → Edit:** reorder each season with the arrows. **Play all** switches each video in or out of Play all and startup playback; tapping a video still plays it either way. Tapping an album opens it to play, rename (on a phone or PC), delete the album, or delete single photos.
- **Settings → Downloader → Update:** installs the newest yt-dlp and restarts the server (under a second). Use it when YouTube downloads start failing; automatic updates are off on purpose.
- **Settings → Backup** (on a phone or PC): **Download backup** saves your settings and the video list with source links. **Restore** puts them back and re-downloads missing videos, one at a time. **Download photos** zips every album.

## Wi-Fi

Go to **Settings**, then **Wi-Fi**. The page shows the current network, then saved ones, then others nearby. Tap a network to join it, or the **i** beside it for its signal, band, security and, for the current one, its addresses. New passwords are typed on the on-screen keyboard, and hidden networks are under **Other network**. **Forget this network** is on the details page and asks first. The sign uses NetworkManager through `nmcli`, which needs `../Pi Setup/50-blockp-network.rules` installed.

**The default network** is a switch on a saved network's details page. Without one, the sign joins whichever it used last.

- **It wins whenever the sign has to choose**, such as after a restart. NetworkManager stores it as `connection.autoconnect-priority` 100, so there's no second copy to go stale.
- **The sign goes back to it** if it ended up on another network by itself (`keep_default` in `server.py`). It looks after 3 minutes, then less and less often, up to once an hour. It doesn't do this during a download, if the signal is under 35%, or for a default that hides its name.
- **A network someone picks by hand stays** until it drops out or the sign restarts. Choosing a default never moves the sign by itself.

**Set up with a phone** (on the same page, only on the sign's screen) saves typing the password on the sign:

1. The sign leaves its Wi-Fi, makes its own temporary one and shows a code. Scanning it with a phone's camera joins it.
2. The setup page opens by itself. If it doesn't, **Page not loading?** on the sign shows a second code that opens it. Pick the home Wi-Fi there and type its password.
3. The sign tries the password. Both screens say when it's connected, or that the password was wrong, and then the phone asks for it again.

- **The phone stays connected meanwhile** if the sign's temporary Wi-Fi is on the same 2.4 GHz channel as the home Wi-Fi, because the Pi's radio can only be on one. The sign picks the channel of the Wi-Fi it was on, or else the strongest one nearby. For any other network, or a hidden one, it has to leave the phone to try the password, and says so. If the password was wrong, it comes back on that network's channel, so the next try keeps the phone.
- **Back to 5 GHz:** once the phone has seen that it worked, the sign joins again without that limit, which takes a few seconds, so downloads aren't slowed.
- **It starts by itself** only on a sign with no saved Wi-Fi and no network cable, about 20 seconds after starting.
- **It closes** after 10 minutes without an answer, or with **Cancel**, and the sign goes back to the Wi-Fi it was on. It's never saved, so a restart or power cut ends it too.
- **Its password** is random, new each time and shown only on the sign's screen. Phones on it get the setup page and nothing else of the sign's page, and no internet through it.
- **It can't join** Wi-Fi that needs a username or a sign-in page, such as most campus and hotel networks.

Without Wi-Fi, everything on the sign keeps working, because the page loads only from the Pi. Phones can't reach the sign, new videos can't download, and the clock can't sync. The Pi 4 has no battery-backed clock.

## Add videos

- **From a phone:** open the menu, then **Phone**, then **Add**, and paste a YouTube link. The title, season and kind (halftime, pregame or other) fill in by themselves from the video's details, and you can change any of them before downloading.
- **From the Pi's terminal:** `blockp add <link> --title "2023 Halftime" --year 2023 --kind halftime` (all optional; left out, they're guessed the same way)
- **Seasons** are named by the year they start: 2022 is the 2022-2023 season. A year in the title wins; otherwise videos from July to December go in that year's season, and January to June in the one that started the year before (a spring concert in 2023 is 2022-2023). The rules are in `meta.py`.
- **Order:** each season lists its newest video first, by YouTube upload date, so the end of the season is at the top. Videos saved before dates were kept get theirs looked up once, in the background, a minute or so after the sign starts.
- **Storage:** Settings → Storage shows free space, what videos and photos use (with counts), and roughly how many more videos fit at your average size. Each video and album shows its size in the Library too.
- **Filters:** the Videos page has Halftime, Pregame and Other chips. Videos added before this get their kind guessed from the title, and **Edit** (the pencil on a video, on a phone or PC) changes it.

Converting a 60 fps video takes about 2.5 times its length, once, after it downloads.

## Idle screens

**Settings → Idle screen** sets what shows when nothing is playing:

- **Animated, Still or Off.** Off is plain black, with the time if **Show the time** is on, and the **Match screen** lights rest in their own color. Animated is grayed out for a picture with no moving version.
- **Choose picture** picks the band formation, four other built-in pictures, or your own. Picking or adding one turns the idle screen back on if it was off.

- **Add your own** from a phone or computer: a JPEG, PNG or WebP photo up to 60 MB, or an MP4, MOV, WebM or MKV video up to 500 MB. The sign keeps 12.
- **Photos** fill the screen if that hides no more than a quarter of them. Otherwise the whole photo shows over a dim, blurred copy.
- **Videos** show their first 30 seconds, without sound, converted to 30 fps H.264 at the screen's size. Upright ones get black bars at the sides. That can take a few minutes on the Pi, at the lowest priority, and the phone can leave meanwhile. HDR videos can look a little pale.
- **Privacy and safety:** what you upload is decoded and saved again as a new file, so location, camera details and anything hidden in it are dropped. The file's first bytes decide what it is, not its name, and ffmpeg is told the format, can only open that one file, and has limits on time and memory.
- **If one won't play** or is deleted, the band formation shows. A power cut during an upload leaves nothing behind.
- **Backups** hold which screen is picked, not the uploaded files.
- **Built-in pictures** are made by `../Pi Setup/Idle Options/builtin.py`. To add one, put it in `ui/idle/` with its `.thumb.jpg` and add a line to `BUILTIN` in `idle.py`.

## Security

- **Only the sign's own page can control it.** Every request must be addressed to the sign (its IP, `blockp.local`, or that name with a router's ending such as `.lan`), and commands must come from the sign's own page. A website open on a phone at home can't send commands, read settings or show the sign inside its own page. The checks are in `guard.py`.
- **Big actions need a tap on the sign.** Changing or forgetting Wi-Fi, choosing the default network, restoring a backup and updating the downloader from a phone or computer put a question on the sign's screen, with **Allow** and **Don't allow**. It goes away after 2 minutes. Done on the sign itself, they happen at once.
- **"The sign itself" means a connection from inside the Pi** (127.0.0.1): the touch screen, or the `blockp` command over SSH. Opening `/?screen=1` elsewhere shows the layout but can't allow anything.
- **Everyday controls stay open** to anyone on the same Wi-Fi: playback, lights, volume, the library, restart and shutdown. So does downloading a backup or the photos.
- **Settings only accept values that fit** (`RULES` in `settings.py`), so a garbled message or a hand-edited backup can't save something the app would crash on at every start. A new setting with a fixed set of choices needs a line there.
- **A script on another computer** that posts to `/api/cmd` has to send an `Origin` header with the sign's address, such as `Origin: http://blockp.local`. Programs on the Pi don't.
- **No microphone input:** the USB audio dongle has microphones, and every audio input is taken away on the Pi, so no program can record. `deploy.py` installs this; see **No microphone input** in `../Pi Setup/README.md`.
- **Tests:** `tests/test_guard.py` and `tests/e2e/lockdown.e2e.js` attack a running server, including from a real browser.

## Health and self-check

- **At startup** the server logs one line per part: LED strip, USB audio, microphones (there should be none), screen brightness control, touch, clock sync, power and temperature. `blockp status` shows the same list, and so does **Settings → System**, so a loose cable after assembly shows up at once.
- **While running** it checks the Pi's power and heat flags every 30 s. Low voltage (a weak 5V converter or thin wires) or overheating shows a warning on every screen and in the log.
- **Night schedule after a restart:** if the sign starts inside the night window (say a power blip at 2 AM), it turns the screen back off. It waits up to 2 minutes for the clock to sync first, since the Pi has no clock battery.
- **Settings backup:** each start keeps a copy of the last settings file that loaded cleanly (`settings.json.bak`). If `settings.json` is ever damaged, the sign moves it to `settings.json.bad` and uses the copy.

## How screens stay in sync

A screen gets the full state when it connects, then only the parts that change: settings section by section (lights, schedule, events...), so dragging a slider on a phone sends a few hundred bytes instead of every preset and event. Messages go to all screens at once, and a screen that doesn't take a message within 5 s is dropped (it reconnects by itself), so one phone on weak Wi-Fi can't hold up the others.
