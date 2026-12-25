"""Block P sign server: one source of truth for playback, library, lights, brightness, volume and
settings. The touch screen (Chromium kiosk, /?screen=1) and any phone or PC (/) connect over a
WebSocket and stay in sync. Run: python server.py  (port 80 under systemd, BLOCKP_PORT to change)."""
import asyncio, io, json, os, random, secrets, shutil, socket, sys, time, zipfile
from pathlib import Path

import qrcode, qrcode.image.svg
from aiohttp import web, WSMsgType

import downloader, guard, hw, idle, library, lights as L, lightshow, meta as META, schedule as SCH, settings as S, updater, wifi_setup
from datetime import datetime

HERE = Path(__file__).resolve().parent
UI = HERE / "ui"
BASE = Path(os.environ.get("BLOCKP_DATA", Path.home() / "blockp"))
PORT = int(os.environ.get("BLOCKP_PORT", "80"))
VERSION = "0.1"
CHANGES = updater.Places(home=BASE)              # changes sent as a file (updater.py)


class Sign:
    def __init__(self):
        self.settings = S.load()
        self.player = {"mode": "idle", "queue": [], "index": 0, "paused": False, "loop": False,
                       "position": 0, "duration": 0, "serial": 0}
        self.sleeping = False
        self._failed = 0                         # files in a row that wouldn't play
        self.wifi = {"status": "idle", "ssid": None, "message": None}
        self.downloads = {}
        self.updater = {"status": "idle", "message": None}
        self._dl_lock = None                     # one download at a time (restores can queue many)
        self.lib = {"videos": [], "albums": []}
        self.idle = idle.screens()
        self.idle_job = None                     # an idle screen being added, or why the last one failed
        self._idle_task = None
        self.setup = wifi_setup.Setup(self)
        self.change = updater.about(CHANGES)     # the last change someone sent for this sign, and how it went
        self.screen_ready = False                # the sign's own page has loaded and is showing
        self._change_task = None
        self.clients = set()
        self.light_watchers = {}                 # websocket -> True if it gets the throttled preview rate
        self.display, self.audio = hw.Display(), hw.Audio()
        self.show = lightshow.Show()             # what the sound and screen lights follow
        self._show_key, self._show_serial = None, None
        self.maker = lightshow.Maker(lambda: [v["id"] for v in self.lib["videos"] if library.is_plain(v["id"])],
                                     self.keep_clear, self.map_made)
        self.menus = set()                       # the sign's own screen, while its menu is open
        self.lights = L.Lights(lambda: self.settings["lights"], self.send_frame, show=self.show,
                               on_status=lambda: asyncio.ensure_future(self.push_state()))
        self.health = {"checks": {}, "alerts": []}  # startup self-check and live power/heat warnings
        self._sent = {}                          # last state sent to every screen, by part, as JSON
        self._save_handle = None
        self.approval = None                     # a big action waiting for a tap on the sign (see ask)
        self._approval_run = self._approval_timer = None
        self._approval_quiet = 0.0               # after "Don't allow", no new questions until this time
        self._preview_due = {True: 0.0, False: 0.0}
        self._preview_task = None

    # ---------- sending ----------
    def public_state(self):
        return {"player": self.player, "settings": self.settings, "sleeping": self.sleeping, "wifi": self.wifi,
                "downloads": list(self.downloads.values()), "version": VERSION,
                "lights_connected": self.lights.connected, "led_test": self.lights.test_status(),
                "alerts": self.health["alerts"], "updater": self.updater, "approval": self.approval,
                "idle_screens": self.idle, "idle_job": self.idle_job, "light_maps": self.maker.status(),
                "wifi_setup": self.setup.state, "change": self.change}

    SEND_TIMEOUT = 5                             # seconds a screen gets to take a message before it's dropped

    async def send(self, msg, to=None):
        """Send to every screen at once, so a phone on weak Wi-Fi can't hold up the others."""
        data = json.dumps(msg)
        targets = list(to if to is not None else self.clients)

        async def one(ws):
            try:
                await asyncio.wait_for(ws.send_str(data), self.SEND_TIMEOUT)
            except Exception:
                self.clients.discard(ws)
                self.light_watchers.pop(ws, None)
                if not ws.closed:
                    asyncio.ensure_future(ws.close())
        if len(targets) == 1:
            await one(targets[0])
        elif targets:
            await asyncio.gather(*(one(ws) for ws in targets))

    def state_patch(self, force=()):
        """The parts of the state that changed since the last push. Settings are compared section by
        section (lights, schedule, events...), so a slider drag sends a few bytes, not every preset and
        event. `force` names settings sections to send anyway: a screen may have shown a change early
        that the server then turned down, and this puts it back."""
        st, out = self.public_state(), {}
        for k, v in st.items():
            parts = v.items() if k == "settings" else [(None, v)]
            for sub, val in parts:
                key, js = (k, sub), json.dumps(val, sort_keys=True)
                if self._sent.get(key) != js or (sub is not None and sub in force):
                    self._sent[key] = js
                    if sub is None:
                        out[k] = val
                    else:
                        out.setdefault("settings", {})[sub] = val
        return out

    async def push_state(self, force=()):
        self.sync_show()
        self.maker.poke()
        patch = self.state_patch(force)
        if patch:
            await self.send({"type": "patch", "state": patch})

    async def push_library(self):
        await self.send({"type": "library", "library": self.lib})

    async def toast(self, text):
        await self.send({"type": "toast", "text": text})

    # Preview rates: phones and PCs get 30 fps for a smooth preview. The sign's own screen gets 15
    # while a video plays, because each redraw under the frosted menu costs video frames there
    # (measured); with no video showing it asks for "fast" and gets 30 like everyone else.
    # light_watchers maps each websocket to True when it should get the throttled rate.
    PREVIEW_FPS = {False: 30, True: 15}

    async def send_frame(self, frame):
        """Called by the LED loop each frame. Sending runs in the background, so a phone on slow
        Wi-Fi can never hold up the strip; if the last send hasn't finished, this frame is skipped."""
        if self.light_watchers and (self._preview_task is None or self._preview_task.done()):
            self._preview_task = asyncio.create_task(self._send_preview(frame))

    async def _send_preview(self, frame):
        now, data = time.monotonic(), None
        for screen, fps in self.PREVIEW_FPS.items():
            if now < self._preview_due[screen] - 0.01:   # 10 ms slack: a frame a hair early still counts
                continue
            to = [ws for ws, s in self.light_watchers.items() if s == screen]
            if not to:
                continue
            self._preview_due[screen] = max(self._preview_due[screen] + 1 / fps, now - 0.5 / fps)
            data = data or bytes(c for px in frame for c in px)   # binary: r, g, b per LED, 600 bytes
            for ws in to:
                try:
                    await ws.send_bytes(data)
                except Exception:
                    self.clients.discard(ws)
                    self.light_watchers.pop(ws, None)

    def save_soon(self):
        if self._save_handle:
            self._save_handle.cancel()
        self._save_handle = asyncio.get_running_loop().call_later(1.0, S.save, self.settings)

    # ---------- library ----------
    async def rescan(self):
        loop = asyncio.get_running_loop()
        self.lib = await loop.run_in_executor(None, library.scan)
        await loop.run_in_executor(None, self.maker.scan)
        self.maker.poke()
        await self.push_library()
        await self.prune_queue()

    async def prune_queue(self):
        """Drop anything deleted (or moved by an album rename) from what's playing. If the item on
        screen went, the next one left takes its place; if nothing is left, the sign goes idle."""
        p = self.player
        if p["mode"] != "playing":
            return
        have = {v["id"] for v in self.lib["videos"]} | {ph["id"] for a in self.lib["albums"] for ph in a["photos"]}
        keep = [i for i in p["queue"] if i["id"] in have]
        if len(keep) == len(p["queue"]):
            return
        if not keep:
            return await self.stop()
        cur = p["queue"][p["index"]]
        if cur["id"] in have:
            index, serial = keep.index(cur), p["serial"]
        else:
            index, serial = sum(1 for i in p["queue"][:p["index"]] if i["id"] in have) % len(keep), p["serial"] + 1
            p.update(position=0, duration=0, paused=False)
        p.update(queue=keep, index=index, serial=serial)
        await self.push_state()

    def video_item(self, v):
        return {"kind": "video", "id": v["id"], "url": v["url"], "title": v["title"], "year": v.get("year"),
                "thumb_url": v.get("thumb_url")}

    def rotation_items(self):
        """Videos switched on for "Play all" and startup (Library, Edit mode)."""
        return [self.video_item(v) for v in self.lib["videos"] if v.get("rotation", True)]

    def shuffle_items(self):
        """Rotation videos in the saved Shuffle mix (kinds of performance, and seasons if any are picked)."""
        mix = self.settings["shuffle"]
        kinds, seasons = set(mix.get("kinds") or META.KINDS), set(mix.get("seasons") or [])
        return [self.video_item(v) for v in self.lib["videos"] if v.get("rotation", True)
                and (v.get("kind") or "other") in kinds and (not seasons or v.get("year") in seasons)]

    def set_shuffle_mix(self, kinds=None, seasons=None):
        mix = self.settings["shuffle"]
        if kinds is not None:
            mix["kinds"] = [k for k in META.KINDS if k in kinds] or list(META.KINDS)
        if seasons is not None:
            mix["seasons"] = sorted({int(y) for y in seasons if str(y).isdigit()}, reverse=True)

    def photo_items(self, albums):
        return [{"kind": "photo", "id": p["id"], "url": p["url"], "title": a["name"], "thumb_url": p["thumb_url"]}
                for a in albums for p in a["photos"]]

    # ---------- lights that follow the video ----------
    def keep_clear(self):
        """True while making light maps could take anything away from what people see: a video playing,
        a finger in the menu, a video being converted, or a sign that's already hot or short of power."""
        p = self.player
        video = p["mode"] == "playing" and not p["paused"] and p["queue"][p["index"]]["kind"] == "video"
        return bool((video and not self.sleeping) or self.menus or self.idle_busy() or self.health["alerts"]
                    or any(d["status"] != "failed" for d in self.downloads.values()))

    def sync_show(self):
        """Give the sound and screen lights the map for what's on the screen now. Does nothing in the
        other effects, and nothing when it's already right, so it can run on every change."""
        p = self.player
        if p["serial"] != self._show_serial:
            self._show_serial = p["serial"]
            self.show.playback.reset()
        mode, item = self.settings["lights"]["mode"], p["queue"][p["index"]] if p["mode"] == "playing" else None
        if mode not in L.FOLLOW:
            key = None
        elif item:
            key = (mode, item["kind"], item["id"], item["url"])
        else:
            key = (mode, "idle", self.settings["playback"]["idle_screen"], None)
        if key != self._show_key:
            self._show_key = key
            if key:
                asyncio.ensure_future(self.load_show(key))
            else:
                self.show.sound = self.show.screen = self.show.still = None

    async def load_show(self, key):
        """Read off the main loop, so a slow card can't hold up the lights."""
        mode, kind, i, url = key

        def read():
            if kind == "video":
                return lightshow.read_map(lightshow.map_file(i, mode), mode) if lightshow.is_ready(i, mode) else None
            if mode == "screen":
                return lightshow.picture_edges(idle.picture(i) if kind == "idle"
                                               else library.CACHE / url.removeprefix("/media/cache/"))
        try:
            got = await asyncio.get_running_loop().run_in_executor(None, read)
        except Exception as e:                           # damaged or just deleted: the lights rest
            print("light map not read:", type(e).__name__, flush=True)
            got = None
            if kind == "video":
                lightshow.map_file(i, mode).unlink(missing_ok=True)
        if got is None and kind == "video":              # have it made (again), if it isn't on the list already
            await asyncio.get_running_loop().run_in_executor(None, self.maker.scan)
            self.maker.poke()
        if key == self._show_key:                        # not if something else came on meanwhile
            video = kind == "video"
            self.show.sound = got if mode == "sound" else None
            self.show.screen = got if mode == "screen" and video else None
            self.show.still = got if mode == "screen" and not video else None

    def map_made(self, vid, kind):
        if self._show_key and self._show_key[:3] == (kind, "video", vid):
            self._show_key = None                        # it's on the screen now: start following it
        asyncio.ensure_future(self.push_state())

    # ---------- idle screens ----------
    def idle_busy(self):
        return bool(self.idle_job) and self.idle_job["status"] != "failed"

    async def add_idle(self, path, what):
        """Turn an upload into an idle screen and show it. A video takes a few minutes on the Pi, so
        this carries on after the phone that sent it has gone, and reports to every screen."""
        self.idle_job = {"status": "converting", "progress": 0, "message": None}
        await self.push_state()
        last = 0.0

        def progress(done):
            nonlocal last
            if time.monotonic() - last > 1:
                last = time.monotonic()
                self.idle_job = {**self.idle_job, "progress": round(done, 2)}
                asyncio.ensure_future(self.push_state())
        try:
            new = await idle.save(path, what, progress)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            if not isinstance(e, idle.Refused):
                print("idle upload failed:", type(e).__name__, flush=True)
            why = str(e) if isinstance(e, idle.Refused) else "Something went wrong"
            self.idle_job = {"status": "failed", "progress": 0, "message": why}
            await self.push_state()
            await self.toast(why)
            return None
        self.idle_job, self.idle = None, idle.screens()
        self.settings["playback"]["idle_screen"] = new
        self.save_soon()
        await self.push_state()
        await self.toast("Your idle screen is ready")
        return new

    # ---------- playback ----------
    async def play(self, items, start=0, loop=False, shuffle=False):
        items = list(items)
        if shuffle:
            random.shuffle(items)
        if not items:
            await self.toast("Nothing to play yet")
            return
        self.player.update(mode="playing", queue=items, index=start % len(items), paused=False, loop=loop,
                           position=0, duration=0, serial=self.player["serial"] + 1)
        await self.push_state()

    async def stop(self):
        self.player.update(mode="idle", queue=[], index=0, paused=False, position=0, duration=0,
                           serial=self.player["serial"] + 1)
        await self.push_state()

    async def step(self, delta):
        p = self.player
        if p["mode"] != "playing":
            return
        i = p["index"] + delta
        if i >= len(p["queue"]):
            if not p["loop"]:
                return await self.stop()
            i = 0
        p.update(index=max(0, i), paused=False, position=0, duration=0, serial=p["serial"] + 1)
        await self.push_state()

    async def startup_playback(self):
        how = self.settings["playback"]["startup"]
        vids = self.rotation_items()
        if how == "videos" and vids:
            await self.play(vids, loop=True)
        elif how == "shuffle_videos" and vids:
            await self.play(self.shuffle_items() or vids, loop=True, shuffle=True)
        elif how == "photos" and self.lib["albums"]:
            await self.play(self.photo_items(self.lib["albums"]), loop=True, shuffle=True)

    # ---------- sleep ----------
    async def set_sleep(self, on):
        if on == self.sleeping:
            return
        self.sleeping = on
        self.display.set_power(not on)               # true off: panel and backlight dark
        await self.push_state()

    async def schedule_loop(self):
        """Once a minute: the night schedule, then any scheduled events due this minute. An event due
        while the sign was off is skipped, not run late.

        At startup the night schedule is checked against the whole window, not just its start and end
        minutes, so a restart at 2 AM goes back to sleep instead of staying on until morning. The Pi
        has no clock battery, so this waits (up to 2 minutes) for the time to sync first."""
        await self.apply_night_window()
        last = None
        while True:
            now = datetime.now()
            minute = now.strftime("%Y-%m-%d %H:%M")
            if minute != last:
                last = minute
                sch = self.settings["schedule"]
                if sch["enabled"]:
                    if now.strftime("%H:%M") == sch["off"]:
                        await self.set_sleep(True)
                    elif now.strftime("%H:%M") == sch["on"]:
                        await self.set_sleep(False)
                for e in SCH.due(self.settings["events"], now):
                    try:
                        await self.run_action(e["action"])
                    except Exception as ex:                  # one bad event must not stop the loop
                        print("scheduled event failed:", e, ex, flush=True)
                    if e.get("date"):                        # one-date events are done once run
                        self.settings["events"] = [x for x in self.settings["events"] if x["id"] != e["id"]]
                        self.save_soon()
                        await self.push_state()
            await asyncio.sleep(20)

    async def apply_night_window(self, wait=120):
        sch = self.settings["schedule"]
        if not sch["enabled"]:
            return
        for _ in range(wait // 5):
            if await hw.clock_synced():
                break
            await asyncio.sleep(5)
        else:
            print("clock not synced; using the Pi's saved time for the night schedule", flush=True)
        if SCH.in_night(datetime.now(), sch["off"], sch["on"]):
            print("started inside the night schedule: screen off", flush=True)
            await self.set_sleep(True)

    # ---------- health ----------
    async def run_self_check(self, log=False):
        self.health["checks"] = await hw.self_check(self.display, self.lights)
        if log:
            for name, c in self.health["checks"].items():
                print(f"self-check: {'ok  ' if c['ok'] else 'FAIL'} {name}: {c['detail']}", flush=True)
        return self.health["checks"]

    async def health_loop(self):
        """Every 30 s: power and heat. A new warning shows on every screen and in the log, so a weak
        5V converter or a hot enclosure is caught before it causes crashes."""
        while True:
            ph = await hw.power_and_heat()
            self.health["power"] = ph
            alerts = hw.alerts_from(ph)
            if alerts != self.health["alerts"]:
                for a in alerts:
                    if a not in self.health["alerts"]:
                        print("warning:", a, flush=True)
                        await self.toast(a)
                self.health["alerts"] = alerts
                await self.push_state()
            await asyncio.sleep(30)

    async def run_action(self, a):
        """A scheduled event's action. Anything that shows something wakes the sign from night mode first."""
        t, st = a["type"], self.settings
        if t not in ("sleep", "lights_off"):
            await self.set_sleep(False)
        if t == "preset":
            p = next((p for p in st["presets"] if p["id"] == a.get("preset")), None)
            if p:
                st["lights"].update(p["lights"])
        elif t in ("lights_on", "lights_off"):
            st["lights"]["on"] = t == "lights_on"
        elif t == "sleep":
            await self.set_sleep(True)
        elif t in ("videos", "shuffle"):
            await self.play(self.shuffle_items() if t == "shuffle" else self.rotation_items(), loop=True,
                            shuffle=t == "shuffle")
        elif t == "photos":
            await self.play(self.photo_items(self.lib["albums"]), loop=True, shuffle=True)
        elif t == "idle":
            await self.stop()
        self.save_soon()
        await self.push_state()

    # ---------- downloads ----------
    async def start_download(self, url, title=None, year=None, kind=None):
        # These are saved with the video and read at every start, so they have to be the right type
        title = str(title)[:120] if title else None
        try:
            year = library.clean_year(year)
        except (ValueError, TypeError):
            year = None
        key = SCH.new_id("dl")                       # unique: a restore starts many in the same moment
        self.downloads[key] = {"key": key, "url": url, "title": title or url, "progress": 0.0,
                               "status": "waiting", "error": None}
        await self.push_state()
        loop = asyncio.get_running_loop()
        last = [0.0]

        def progress(frac, status):
            def apply():
                d = self.downloads.get(key)
                if d:
                    d.update(progress=round(frac, 3), status=status)
                    if time.monotonic() - last[0] > 0.5:
                        last[0] = time.monotonic()
                        asyncio.ensure_future(self.push_state())
            loop.call_soon_threadsafe(apply)

        try:
            self._dl_lock = self._dl_lock or asyncio.Lock()
            async with self._dl_lock:
                self.downloads[key]["status"] = "downloading"
                entry = await loop.run_in_executor(None, lambda: downloader.download(url, title, year, None, progress, kind))
            self.downloads.pop(key, None)
            await self.rescan()
            await self.toast(f"Added “{entry['title']}”")
        except Exception as e:
            self.downloads[key].update(status="failed", error=str(e)[:200])
        await self.push_state()

    # ---------- downloader update ----------
    async def backfill_dates(self):
        """Once per start: look up the YouTube upload date of any video saved without one (videos
        added before dates were kept), one at a time, so every season sorts newest first."""
        await asyncio.sleep(30)                      # let the screen and the rest start first
        todo = [v for v in self.lib["videos"] if not v.get("upload_date") and str(v.get("source") or "").startswith("http")]
        loop, done = asyncio.get_running_loop(), 0
        for v in todo:
            try:
                info = await asyncio.wait_for(loop.run_in_executor(None, downloader.lookup, v["source"]), 60)
            except Exception as e:
                print(f"date lookup failed for {v['id']}: {type(e).__name__}", flush=True)
                continue
            if info.get("upload_date"):
                library.set_upload_date(v["id"], info["upload_date"])
                done += 1
        if done:
            print(f"filled in upload dates for {done} video(s)", flush=True)
            await self.rescan()

    async def update_downloader(self):
        """Install the newest yt-dlp (YouTube changes often and breaks old versions), then restart the
        server so the new version loads. Automatic updates are off, so this is the update path."""
        if self.updater["status"] == "running":
            return
        self.updater = {"status": "running", "message": "Checking for a newer downloader…"}
        await self.push_state()
        ytdlp = str(Path(sys.executable).parent / "yt-dlp")
        before = (await hw.run(ytdlp, "--version")).strip()
        out = await hw.run(sys.executable, "-m", "pip", "install", "--quiet", "--upgrade", "yt-dlp[default]", timeout=600)
        after = (await hw.run(ytdlp, "--version")).strip()
        if after and after != before:
            self.updater = {"status": "done", "message": f"Updated from {before} to {after}. Restarting…"}
            await self.push_state()
            self.save_now()
            asyncio.get_running_loop().call_later(2, os._exit, 0)   # systemd restarts the server in under a second
        elif after and "error" not in out.lower():
            self.updater = {"status": "done", "message": f"Already up to date ({after})"}
        else:
            self.updater = {"status": "failed", "message": "Couldn’t update. Check the sign’s internet connection."}
        await self.push_state()

    # ---------- backup ----------
    def backup(self):
        return {"blockp_backup": 1, "created": time.strftime("%Y-%m-%d %H:%M"), "settings": self.settings,
                "videos": [{k: v.get(k) for k in ("id", "title", "year", "kind", "upload_date", "source", "order", "rotation")}
                           for v in self.lib["videos"]],
                "albums": [a["name"] for a in self.lib["albums"]]}

    MAX_RESTORE_VIDEOS = 1000

    @classmethod
    def check_backup(cls, data):
        """Raise ValueError unless this is a Block P backup the sign can use."""
        vids = data.get("videos", [])
        if (data.get("blockp_backup") != 1 or not isinstance(data.get("settings", {}), dict)
                or not isinstance(vids, list) or len(vids) > cls.MAX_RESTORE_VIDEOS
                or not all(isinstance(v, dict) for v in vids)):
            raise ValueError("not a Block P backup")

    async def restore(self, data):
        self.check_backup(data)
        self.settings = S.patch(self.settings, data.get("settings", {}))
        self.save_now()
        have = {v["id"] for v in self.lib["videos"]}
        missing = 0
        for v in data.get("videos", []):
            if isinstance(v.get("id"), str) and v["id"] in have:
                try:
                    library.edit_video(v["id"], v.get("title"), v.get("year") if v.get("year") is not None else "",
                                       order=v.get("order"), kind=v.get("kind"))
                    library.set_rotation(v["id"], v.get("rotation", True))
                except (ValueError, TypeError, OSError) as e:      # one bad entry doesn't stop the rest
                    print("restore skipped a video's details:", type(e).__name__, flush=True)
            elif str(v.get("source") or "").startswith("http"):
                missing += 1
                asyncio.create_task(self.start_download(v["source"], v.get("title"), v.get("year"), v.get("kind")))
        await self.rescan()
        self.display.set_brightness(self.settings["display"]["brightness"])
        self.audio.set(self.settings["audio"]["volume"], self.settings["audio"]["muted"])
        await self.push_state()
        return missing

    # ---------- Wi-Fi ----------
    async def join_wifi(self, ssid, password, hidden):
        self.wifi = {"status": "connecting", "ssid": ssid, "message": None}
        await self.push_state()
        try:
            ok, msg = await hw.wifi_connect(ssid, password, hidden)
        except Exception as e:
            ok, msg = False, "Couldn’t connect. Try again."
            print("wifi connect error:", type(e).__name__, flush=True)
        self.wifi = {"status": "connected" if ok else "failed", "ssid": ssid, "message": msg}
        await self.push_state()
        await self.toast(msg)
        if not ok:                                   # don't leave an old error on the Wi-Fi page forever
            await asyncio.sleep(60)
            if self.wifi["status"] == "failed":
                self.wifi = {"status": "idle", "ssid": None, "message": None}
                await self.push_state()

    # ---------- big actions need a tap on the sign ----------
    APPROVAL_SECONDS, APPROVAL_QUIET = 120, 20

    async def ask(self, local, title, text, run, ws=None):
        """Do run() now if the request came from the sign itself; otherwise ask on the sign's screen
        first, so being on the Wi-Fi isn't enough. One question at a time: a second one can't replace
        the first under someone's finger. Returns "done", "asked" or "busy"."""
        if local:
            await run()
            return "done"
        if self.approval or time.monotonic() < self._approval_quiet:
            await self.toast("The sign is already asking about something. Try again in a moment")
            return "busy"
        self.approval = {"id": SCH.new_id("a"), "title": title, "text": text}   # goes to every screen: no secrets here
        self._approval_run = run
        self._approval_timer = asyncio.get_running_loop().call_later(
            self.APPROVAL_SECONDS, lambda i=self.approval["id"]: asyncio.ensure_future(self.answer(i, None)))
        await self.push_state()
        if ws is not None:
            await self.send({"type": "asked"}, to=[ws])
        return "asked"

    async def answer(self, aid, allow):
        """The tap on the sign (True or False), or None when nobody answered in time."""
        if not self.approval or aid != self.approval["id"]:
            return                                   # an old question: it's gone, and never carries over
        run, title = self._approval_run, self.approval["title"]
        self._approval_timer.cancel()
        self.approval = self._approval_run = self._approval_timer = None
        if allow is False:
            self._approval_quiet = time.monotonic() + self.APPROVAL_QUIET
        await self.push_state()
        if allow is True:
            print("allowed on the sign:", title, flush=True)
            try:
                await run()
            except Exception as e:
                print("allowed action failed:", type(e).__name__, flush=True)
                await self.toast("Something went wrong")
        else:
            await self.toast("Not allowed on the sign" if allow is False else "Nobody tapped Allow on the sign, so nothing changed")

    # ---------- changes sent as a file (updater.py does the work, as root and outside this app) ----------
    def change_busy(self):
        """Why a change can't go in right now, or None. Installing restarts the sign's app."""
        if self.change["status"] == "installing":
            return "The sign is already installing a change"
        if self.setup.active():
            return "Finish the Wi-Fi setup on the sign first"
        if any(d["status"] != "failed" for d in self.downloads.values()) or self.idle_busy() or self.updater["status"] == "running":
            return "The sign is still downloading or converting something. Try again when it’s done"
        return None

    async def request_change(self, what, file=None):
        """After the tap on the sign: leave a note for the installer, and follow how it goes."""
        why = self.change_busy()
        if why:
            return await self.toast(why)
        self.save_now()
        CHANGES.inbox.mkdir(parents=True, exist_ok=True)
        if file:
            os.replace(file, CHANGES.file)
        before = updater.read_json(CHANGES.state)
        self.change = {**self.change, "status": "installing", "message": None}
        note = CHANGES.inbox / "request.new"             # appears whole, so it's never read half-written
        note.write_text(what, encoding="ascii")
        os.replace(note, CHANGES.request)
        self._change_task = asyncio.create_task(self.follow_change(before))
        await self.push_state()

    CHANGE_POLL, CHANGE_WAIT = 1, 60

    async def follow_change(self, before=None):
        """Watch the installer's notes until it's finished. Usually this app is stopped partway, and the
        next one to start (the new version, or the old one again) carries on from here."""
        end = time.monotonic() + self.CHANGE_WAIT
        while True:
            now = updater.read_json(CHANGES.state)
            started = now != before or not CHANGES.request.exists()
            if now.get("status") != "installing" and now != before:
                break
            if not started and time.monotonic() > end:       # nothing picked it up
                CHANGES.request.unlink(missing_ok=True)
                self.change = {**updater.about(CHANGES), "status": "failed", "message": "The sign couldn’t start the install"}
                return await self.push_state()
            await asyncio.sleep(self.CHANGE_POLL)
        self.change = updater.about(CHANGES)
        await self.push_state()
        await self.toast({"installed": f"Installed: {self.change['title']}", "undone": "The last change was undone"}
                         .get(self.change["status"]) or self.change["message"] or "That didn’t work")

    # ---------- commands (from the touch screen, phone or PC) ----------
    async def command(self, c, local=False, ws=None):
        """`local` is True only for the sign's own screen and programs on the Pi (guard.is_local)."""
        t = c.get("type")
        st = self.settings
        if t == "play_video":
            vids = [self.video_item(v) for v in self.lib["videos"]]
            idx = next((i for i, v in enumerate(vids) if v["id"] == c.get("id")), None)
            if idx is not None:
                await self.play(vids, start=idx, loop=bool(c.get("continue", False)))
        elif t == "play_videos":
            if not c.get("shuffle"):
                await self.play(self.rotation_items(), loop=True)
            else:
                if "kinds" in c or "seasons" in c:          # the Shuffle box sends its picks; remember them
                    self.set_shuffle_mix(c.get("kinds"), c.get("seasons"))
                    self.save_soon()
                if not self.shuffle_items():
                    return await self.toast("No videos match that shuffle")
                await self.play(self.shuffle_items(), loop=True, shuffle=True)
        elif t == "play_album":
            albums = [a for a in self.lib["albums"] if a["name"] == c.get("name")] if c.get("name") else self.lib["albums"]
            items = self.photo_items(albums)
            start = next((i for i, p in enumerate(items) if p["id"] == c.get("photo")), 0)   # a tapped photo shows first
            await self.play(items, start=start, loop=True, shuffle=c.get("shuffle", False) and not c.get("photo"))
        elif t == "next":
            await self.step(1)
        elif t == "prev":
            await self.step(-1)
        elif t == "ended":
            if self.player["mode"] == "playing" and c.get("index") == self.player["index"]:
                # A file that won't play skips to the next one; if nothing in the queue plays, stop
                # instead of skipping round forever
                self._failed = self._failed + 1 if c.get("error") else 0
                if self._failed >= len(self.player["queue"]):
                    self._failed = 0
                    await self.stop()
                    return await self.toast("None of these could be played")
                await self.step(1)
        elif t in ("pause", "resume", "toggle"):
            p = self.player
            p["paused"] = (t == "pause") or (t == "toggle" and not p["paused"])
            await self.push_state()
        elif t == "seek":
            await self.send({"type": "seek", "t": float(c.get("t", 0))})
        elif t == "stop":
            await self.stop()
        elif t == "progress":
            self.player["position"], self.player["duration"] = float(c.get("position") or 0), float(c.get("duration") or 0)
            if local and c.get("serial", self.player["serial"]) == self.player["serial"]:
                self.show.playback.report(self.player["position"], c.get("moving", not self.player["paused"]) is True)
            await self.send({"type": "progress", "position": self.player["position"],
                             "duration": self.player["duration"]})
            return
        elif t == "brightness":
            st["display"]["brightness"] = max(1, min(100, int(c["value"])))
            if not self.sleeping:
                self.display.set_brightness(st["display"]["brightness"])
        elif t == "volume":
            st["audio"]["volume"] = max(0, min(100, int(c["value"])))
            st["audio"]["muted"] = False
            self.audio.set(st["audio"]["volume"], False)
        elif t == "mute":
            st["audio"]["muted"] = bool(c.get("on", not st["audio"]["muted"]))
            self.audio.set(st["audio"]["volume"], st["audio"]["muted"])
        elif t == "lights":
            st["lights"].update(S.check("lights", {k: c[k] for k in SCH.LIGHT_KEYS if k in c}, st["lights"]))
        elif t == "settings":
            self.settings = st = S.patch(st, c.get("patch", {}))
            self.save_soon()
            return await self.push_state(force=tuple(c.get("patch") or {}))
        elif t == "led_test":
            self.lights.start_test(c.get("test"))
            if self.lights.test:
                await self.toast("LED test: " + ("one section at a time" if self.lights.test["kind"] == "sections"
                                                 else "full white"))
            await self.push_state()
            return
        elif t == "preset_save":
            if len(st["presets"]) >= SCH.MAX_PRESETS:
                return await self.toast("That’s the most presets the sign can keep")
            st["presets"].append(SCH.make_preset(st["presets"], st["lights"], c.get("name")))
            await self.toast(f"Saved as {st['presets'][-1]['name']}")
        elif t == "preset_apply":
            p = next((p for p in st["presets"] if p["id"] == c.get("id")), None)
            if p:
                st["lights"].update(p["lights"])
        elif t == "preset_rename":
            for p in st["presets"]:
                if p["id"] == c.get("id"):
                    p["name"] = SCH.clean_name(c.get("name"), p["name"])
        elif t == "preset_delete":                      # events that applied it go with it
            st["presets"] = [p for p in st["presets"] if p["id"] != c.get("id")]
            st["events"] = [e for e in st["events"] if e["action"].get("preset") != c.get("id")]
        elif t == "event_save":
            e = SCH.clean_event(c.get("event") or {}, st["presets"])
            if not e:
                return await self.toast("That event isn’t complete")
            i = next((i for i, x in enumerate(st["events"]) if x["id"] == e["id"]), None)
            if i is not None:
                st["events"][i] = e
            elif len(st["events"]) >= SCH.MAX_EVENTS:
                return await self.toast("That’s the most events the sign can keep")
            else:
                st["events"].append(e)
        elif t == "event_enable":
            for e in st["events"]:
                if e["id"] == c.get("id"):
                    e["enabled"] = bool(c.get("on"))
        elif t == "event_delete":
            st["events"] = [e for e in st["events"] if e["id"] != c.get("id")]
        elif t == "sleep":
            await self.set_sleep(bool(c.get("on", not self.sleeping)))
        elif t == "rotate":
            st["screen"]["rotation"] = 180 if int(c.get("degrees", 180)) == 180 else 0
            await hw.rotate(st["screen"]["rotation"])
        elif t == "power":
            self.save_now()
            await hw.power(c.get("action", ""))
            return
        elif t == "edit_video":
            library.edit_video(c["id"], c.get("title"), c.get("year"), kind=c.get("kind"))
            await self.rescan()
        elif t == "delete_video":
            library.delete_video(c["id"])
            await self.rescan()
        elif t == "video_rotation":
            library.set_rotation(c["id"], bool(c.get("on")))
            await self.rescan()
        elif t in ("delete_photo", "delete_album", "rename_album", "rename_photo", "create_album"):
            try:
                if t == "delete_photo":
                    library.delete_photo(c["id"])
                elif t == "rename_photo":
                    library.rename_photo(c["id"], c.get("new", ""))
                elif t == "create_album":
                    library.create_album(c.get("name", ""))
                elif t == "delete_album":
                    library.delete_album(c["name"])
                else:
                    library.rename_album(c["name"], c.get("new", ""))
            except (ValueError, OSError):
                await self.toast("That couldn’t be changed")
            await self.rescan()
        elif t == "idle_delete":
            try:
                idle.delete(c.get("id"))
            except (ValueError, OSError):
                return await self.toast("That couldn’t be deleted")
            self.idle = idle.screens()
            if st["playback"]["idle_screen"] == c["id"]:
                st["playback"]["idle_screen"] = idle.DEFAULT
        elif t == "download":
            url = str(c.get("url") or "").strip()
            if len(self.downloads) >= 200:
                return await self.toast("There are too many downloads waiting. Try again later")
            if url.startswith(("http://", "https://")) and len(url) < 2000:
                asyncio.create_task(self.start_download(url, c.get("title") or None, c.get("year") or None,
                                                        c.get("kind") or None))
                await self.toast("Download started")
            return
        elif t == "wifi_setup":                          # phones can't start it: it takes the sign off their Wi-Fi
            if not local:
                return await self.toast("Start this on the sign itself")
            if c.get("on"):
                await self.set_sleep(False)
                await self.setup.start()
            else:
                asyncio.create_task(self.setup.stop())
            return
        elif t in ("wifi_connect", "wifi_forget") and self.setup.active():
            return await self.toast("Finish the Wi-Fi setup on the sign first")
        elif t == "wifi_connect":
            ssid, password, hidden = str(c.get("ssid") or "").strip(), str(c.get("password") or ""), bool(c.get("hidden"))
            if not ssid or len(ssid.encode()) > 32 or len(password) > 128:       # 32 bytes is Wi-Fi's own limit
                return await self.toast("That network name or password can’t be right")

            async def join():
                if self.wifi["status"] != "connecting":
                    asyncio.create_task(self.join_wifi(ssid, password, hidden))
            await self.ask(local, "Change the Wi-Fi?", f"A phone or computer wants the sign to join “{ssid}”.", join, ws)
            return
        elif t == "wifi_forget":
            name = str(c.get("name") or "")

            async def forget():
                await hw.wifi_forget(name)
                await self.toast("Network forgotten")
            if name:
                await self.ask(local, "Forget a Wi-Fi network?",
                               f"A phone or computer wants the sign to forget “{name[:60]}”.", forget, ws)
            return
        elif t == "update_downloader":
            async def update():
                asyncio.create_task(self.update_downloader())
            await self.ask(local, "Update the video downloader?",
                           "A phone or computer wants to install the newest version. The sign restarts its app after.", update, ws)
            return
        elif t == "undo_change":
            if not self.change["undo"]:
                return await self.toast("There’s nothing to undo")
            await self.ask(local, "Undo the last change?", "A phone or computer wants the sign to go back to the version "
                           "from before it. Videos, photos and settings stay.", lambda: self.request_change("undo"), ws)
            return
        elif t == "approve":
            if not local:
                return await self.toast("Only a tap on the sign itself can allow that")
            await self.answer(c.get("id"), c.get("ok") is True)
            return
        elif t == "clear_download":
            self.downloads.pop(c.get("key"), None)
        elif t == "rescan":
            await self.rescan()
            return
        else:
            return
        self.save_soon()
        await self.push_state()

    def save_now(self):
        if self._save_handle:
            self._save_handle.cancel()
        S.save(self.settings)


sign = Sign()


# ---------- HTTP ----------
async def index(request):
    return web.FileResponse(UI / "index.html", headers={"Cache-Control": "no-cache"})


async def ws_handler(request):
    local = guard.is_local(request.remote)
    if not local and len(sign.clients) >= guard.MAX_CLIENTS:
        raise web.HTTPServiceUnavailable(text="Too many phones and computers are connected to the sign\n")
    ws = web.WebSocketResponse(heartbeat=20, max_msg_size=guard.MAX_JSON)
    await ws.prepare(request)
    sign.clients.add(ws)
    rate = guard.Rate(time.monotonic())
    try:
        await ws.send_str(json.dumps({"type": "state", "state": sign.public_state()}))
        await ws.send_str(json.dumps({"type": "library", "library": sign.lib}))
        async for msg in ws:
            if not local and not rate.ok(time.monotonic()):
                await ws.close(code=1008, message=b"too many messages")
                break
            if msg.type != WSMsgType.TEXT:
                continue
            try:
                m = guard.parse(msg.data)
            except ValueError:
                continue                             # not from our page: nothing to answer
            if m.get("type") == "ready":
                sign.screen_ready = sign.screen_ready or local
            elif m.get("type") == "menu" and local:
                (sign.menus.add if m.get("open") is True else sign.menus.discard)(ws)
                sign.maker.poke()
            elif m.get("type") == "watch_lights":
                if m.get("on"):
                    sign.light_watchers[ws] = bool(m.get("screen")) and not m.get("fast")
                else:
                    sign.light_watchers.pop(ws, None)
            elif m.get("type") == "cmd" and isinstance(m.get("cmd"), dict):
                try:
                    await sign.command(m["cmd"], local, ws)
                except Exception as e:
                    # The type only: the message can hold a Wi-Fi password, or be very long
                    print("command failed:", ascii(m["cmd"].get("type"))[:60], type(e).__name__, flush=True)
                    if not ws.closed:
                        await ws.send_str(json.dumps({"type": "toast", "text": "Something went wrong"}))
    except ConnectionError:                          # the phone left mid-message
        pass
    finally:
        sign.clients.discard(ws)
        sign.light_watchers.pop(ws, None)
        if ws in sign.menus:
            sign.menus.discard(ws)
            sign.maker.poke()
    return ws


async def api_cmd(request):
    c = await guard.read_json(request)
    try:
        await sign.command(c, guard.is_local(request.remote))
    except Exception as e:
        print("command failed:", ascii(c.get("type"))[:60], type(e).__name__, flush=True)
        return web.json_response({"ok": False}, status=400)
    return web.json_response({"ok": True})


async def api_state(request):
    return web.json_response(sign.public_state())


async def api_system(request):
    info = await asyncio.get_running_loop().run_in_executor(None, hw.system_info)
    info["videos"], info["albums"] = len(sign.lib["videos"]), len(sign.lib["albums"])
    info["storage"] = await asyncio.get_running_loop().run_in_executor(None, library.storage, sign.lib)
    info["checks"] = await sign.run_self_check()
    return web.json_response(info)


async def api_health(request):
    """For "blockp status" and "blockp ledtest": the self-check, warnings, and the light engine's
    live numbers (estimated strip current, test progress). ?format=text is the self-check as lines,
    and ?format=test one progress line for a running strip test ("done" when none is running)."""
    lt = sign.lights
    fmt = request.query.get("format")
    if fmt == "test":
        t = lt.test_status()
        if not t:
            return web.Response(text="done")
        what = (f"section {t['section']} of {L.SECTION_COUNT}" if "section" in t
                else f"estimated {lt.amps:.2f} A (limit {L.LED_BUDGET_A:g} A)")
        return web.Response(text=f"{what}, {t['left']:.0f} s left" +
                            ("" if lt.connected else "  [strip not connected: preview only]"))
    checks = await sign.run_self_check()
    if fmt == "text":
        lines = [f"  {'ok  ' if c['ok'] else 'FAIL'} {k}: {c['detail']}" for k, c in checks.items()]
        lines += [f"  WARNING {a}" for a in sign.health["alerts"]]
        return web.Response(text="\n".join(lines) + "\n")
    return web.json_response({"checks": checks, "alerts": sign.health["alerts"],
                              "lights": {"connected": lt.connected, "amps": round(lt.amps, 2),
                                         "budget_amps": L.LED_BUDGET_A, "test": lt.test_status()}})


async def api_backup(request):
    body = json.dumps(sign.backup(), indent=2)
    name = f"blockp-backup-{time.strftime('%Y-%m-%d')}.json"
    return web.Response(text=body, content_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})


async def api_restore(request):
    try:
        data = await guard.read_json(request, guard.MAX_RESTORE)
        sign.check_backup(data)
    except (ValueError, web.HTTPBadRequest, web.HTTPRequestEntityTooLarge):
        return web.json_response({"ok": False, "error": "That file isn’t a Block P backup."}, status=400)
    missing = 0

    async def run():
        nonlocal missing
        missing = await sign.restore(data)
        await sign.toast("Backup restored" + (f", downloading {missing} video{'s' if missing != 1 else ''}" if missing else ""))
    how = await sign.ask(guard.is_local(request.remote), "Restore a backup?",
                         "A phone or computer wants to replace this sign’s settings with a backup. "
                         "Missing videos download again.", run)
    if how == "busy":
        return web.json_response({"ok": False, "error": "The sign is already asking about something. Try again in a moment."}, status=409)
    return web.json_response({"ok": True, "downloading": missing, "waiting": how == "asked"})


async def api_photos_zip(request):
    """All photo albums as one zip (originals). Built on the SD card, not in RAM, since it can be large."""
    out = library.CACHE / "photos-backup.zip"
    def build():
        with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:          # photos are already compressed
            for f in sorted(library.PHOTOS.rglob("*")):
                if f.is_file():
                    z.write(f, f.relative_to(library.PHOTOS))
    await asyncio.get_running_loop().run_in_executor(None, build)
    return web.FileResponse(out, headers={"Content-Disposition":
                                          f'attachment; filename="blockp-photos-{time.strftime("%Y-%m-%d")}.zip"'})


async def api_video_info(request):
    """Title, season and kind for a link, so the Add page can fill them in before downloading."""
    url = (request.query.get("url") or "").strip()
    if not url.startswith("http"):
        return web.json_response({"ok": False, "error": "Not a link"}, status=400)
    try:
        info = await asyncio.wait_for(asyncio.get_running_loop().run_in_executor(None, downloader.lookup, url), 30)
    except Exception as e:
        print("video lookup failed:", type(e).__name__, str(e)[:200], flush=True)
        return web.json_response({"ok": False, "error": "Couldn’t read that link"}, status=502)
    have = next((v for v in sign.lib["videos"] if v["id"] == info.get("id")), None)
    info["existing"] = {"title": have["title"], "year": have.get("year")} if have else None
    return web.json_response({"ok": True, **info})


async def setup_page(request):
    return web.FileResponse(UI / "setup.html", headers={"Cache-Control": "no-store"})


async def api_setup(request):
    """For the sign's own screen: the temporary Wi-Fi's name and password, and both codes as pictures."""
    if not guard.is_local(request.remote) or not sign.setup.password:
        raise web.HTTPNotFound()
    s, which = sign.setup, request.query.get("code")
    if which:
        return qr_svg(f"WIFI:T:WPA;S:{s.ssid};P:{s.password};;" if which == "wifi" else wifi_setup.PAGE)
    return web.json_response({"ssid": s.ssid, "password": s.password, "page": wifi_setup.PAGE}, headers={"Cache-Control": "no-store"})


async def api_setup_networks(request):
    state = sign.setup.state or {}
    return web.json_response({"networks": [{k: n[k] for k in ("ssid", "signal", "secure")} for n in sign.setup.networks],
                              **{k: state.get(k) for k in ("status", "message", "network", "stays")}}, headers={"Cache-Control": "no-store"})


async def api_setup_join(request):
    wanted = wifi_setup.check(await guard.read_json(request))
    if not wanted:
        return web.json_response({"ok": False, "error": "That name or password can’t be right."}, status=400)
    if not await sign.setup.join(*wanted):
        return web.json_response({"ok": False, "error": "The sign is busy with another phone."}, status=409)
    return web.json_response({"ok": True, "stays": (sign.setup.state or {}).get("stays")})


async def api_wifi(request):
    if sign.setup.active():                              # a scan now could drop the phone that's setting it up
        return web.json_response({"networks": sign.setup.networks, "saved": [], "current": None})
    return web.json_response(await hw.wifi_scan())


async def api_qr(request):
    return qr_svg(request.query.get("u") or f"http://{socket.gethostname()}.local/")


def qr_svg(url):
    img = qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=2)
    buf = io.BytesIO()
    img.save(buf)
    return web.Response(body=buf.getvalue(), content_type="image/svg+xml", headers={"Cache-Control": "no-store"})


MAPS_AFTER = float(os.environ.get("BLOCKP_MAPS_AFTER", "30"))   # seconds: let the screen and the rest start first
MIN_FREE = 300 * 1024 * 1024          # uploads stop here, so the card never fills up completely
change_lock = asyncio.Lock()
upload_slots = asyncio.Semaphore(2)   # each photo is held in memory while it arrives, so only a few at once


async def api_upload(request):
    if not request.content_type.startswith("multipart/"):
        raise web.HTTPBadRequest(text="Not an upload\n")
    album, saved, skipped = "Photos", 0, 0
    try:
        async with upload_slots:
            reader = await request.multipart()
            while (part := await reader.next()) is not None:
                if not hasattr(part, "read_chunk"):      # a multipart inside a multipart: not from our page
                    raise web.HTTPBadRequest(text="Not an upload\n")
                if part.name == "album":
                    album = (await guard.read_limited(part, 1000)).decode("utf-8", "replace").strip()[:80] or album
                elif part.filename:
                    data = await guard.read_limited(part, guard.MAX_PHOTO)
                    if shutil.disk_usage(library.LIBRARY).free < MIN_FREE + len(data):
                        raise web.HTTPInsufficientStorage(text="The sign is out of space\n")
                    try:
                        if not library.is_photo(data):
                            raise ValueError("not a photo")
                        library.save_upload(album, part.filename, data)
                        saved += 1
                    except (ValueError, OSError):        # not a photo, or a name the card can't store
                        skipped += 1
    finally:
        if saved:
            await sign.rescan()                          # keep what arrived, even if the rest didn't
    await sign.toast(f"Added {saved} photo{'s' if saved != 1 else ''}" + (f", skipped {skipped}" if skipped else ""))
    return web.json_response({"saved": saved, "skipped": skipped})


async def api_idle(request):
    """A photo or short video to use as an idle screen: the file itself is the whole request."""
    def no(message, status):
        return web.json_response({"ok": False, "error": message}, status=status)
    if sign.idle_busy():
        return no("The sign is still working on another idle screen. Try again in a moment.", 409)
    if sum(s["own"] for s in sign.idle) >= idle.MAX_OWN:
        return no(f"The sign keeps {idle.MAX_OWN} of your own idle screens. Delete one first.", 409)
    sign.idle_job = {"status": "receiving", "progress": 0, "message": None}
    try:
        await sign.push_state()
        path, what = await idle.receive(request.content, request.content_length, MIN_FREE)
    except idle.Refused as e:
        return no(str(e), e.status)
    except OSError as e:                                 # the card is full or failing, or the phone left
        print("idle upload stopped:", type(e).__name__, flush=True)
        return no("The upload stopped partway. Try again", 507)
    else:
        sign._idle_task = asyncio.create_task(sign.add_idle(path, what))
        sign.idle_job = {"status": "converting", "progress": 0, "message": None}
    finally:
        if sign.idle_job and sign.idle_job["status"] == "receiving":
            sign.idle_job = None
        await sign.push_state()
    if what != "photo":                                  # the page follows the rest in the sign's state
        return web.json_response({"ok": True, "converting": True}, status=202)
    if not await asyncio.shield(sign._idle_task):
        return no(sign.idle_job["message"] if sign.idle_job else "Something went wrong", 415)
    return web.json_response({"ok": True, "converting": False})


async def api_change(request):
    """A signed file with a change for this sign (updater.py). Checked here so a wrong one is turned away
    with a reason, then again by the installer, which doesn't trust this app."""
    def no(message, status=400):
        return web.json_response({"ok": False, "error": message}, status=status)
    why = sign.change_busy() or (sign.approval and "The sign is already asking about something. Try again in a moment")
    if why or change_lock.locked():
        return no(why or "Another phone is sending a change. Try again in a moment", 409)
    if (request.content_length or 0) > updater.MAX_FILE:
        return no("That isn’t a file made for this sign", 413)
    loop = asyncio.get_running_loop()
    async with change_lock:
        path = CHANGES.inbox / f"{secrets.token_hex(6)}.part"
        kept = False
        try:
            CHANGES.inbox.mkdir(parents=True, exist_ok=True)
            for old in CHANGES.inbox.glob("*.part"):         # one that was never allowed
                old.unlink()
            if shutil.disk_usage(CHANGES.inbox).free < MIN_FREE + updater.MAX_FILE:
                return no("The sign is almost out of space. Delete a video or two first", 507)
            size = 0
            with open(path, "xb") as f:
                while True:
                    try:
                        chunk = await asyncio.wait_for(request.content.read(65536), guard.STALL_SECONDS)
                    except asyncio.TimeoutError:
                        return no("The file stopped arriving. Try again", 408)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > updater.MAX_FILE:
                        return no("That isn’t a file made for this sign", 413)
                    f.write(chunk)
            try:
                d, _ = await loop.run_in_executor(None, updater.read_change, path, CHANGES)
            except updater.Refused as e:
                return no(str(e))
            how = await sign.ask(guard.is_local(request.remote), f"Install “{d['title']}”?",
                                 f"{d['text']} The sign restarts its app and checks that everything still works.",
                                 lambda: sign.request_change("install", path))
            if how == "busy":
                return no("The sign is already asking about something. Try again in a moment", 409)
            kept = True
        except OSError as e:
            print("change upload failed:", type(e).__name__, flush=True)
            return no("The sign couldn’t save that. Try again", 507)
        finally:
            if not kept:
                path.unlink(missing_ok=True)
    return web.json_response({"ok": True, "waiting": how == "asked", "title": d["title"], "text": d["text"]})


async def api_update(request):
    """For the installer, which watches a new version prove itself."""
    if not guard.is_local(request.remote):
        raise web.HTTPNotFound()
    return web.json_response({"screen": sign.screen_ready})


async def api_upload_check(request):
    """Before uploading photos: which are already in the album, so the page can ask first."""
    body = await guard.read_json(request)
    files = body.get("files")
    files = [f for f in files if isinstance(f, dict)][:2000] if isinstance(files, list) else []
    try:
        return web.json_response(library.check_uploads(str(body.get("album") or "Photos"), files))
    except (ValueError, TypeError, OSError):
        raise web.HTTPBadRequest(text="Not a list of photos\n")


async def lights_layout(request):
    return web.json_response({"positions": L.POSITIONS, "outline": L.OUTLINE_NORM, "screen": L.SCREEN_NORM,
                              "aspect": L.SIZE[0] / L.SIZE[1], "modes": L.MODES,
                              "colors": {k: "#%02x%02x%02x" % v for k, v in L.COLORS.items()}})


def idle_file(name):
    async def h(request):
        p = BASE / name
        if not p.exists():
            raise web.HTTPNotFound()
        return web.FileResponse(p)
    return h


async def on_startup(app):
    await sign.rescan()
    asyncio.create_task(sign.lights.run(lambda: sign.sleeping))
    asyncio.create_task(sign.schedule_loop())
    asyncio.create_task(sign.setup.at_startup())
    asyncio.create_task(sign.health_loop())
    if sign.change["status"] == "installing":            # this is the new version, being tried out
        sign._change_task = asyncio.create_task(sign.follow_change())
    asyncio.create_task(sign.backfill_dates())
    asyncio.get_running_loop().call_later(MAPS_AFTER, sign.maker.start)

    def touched():                                   # any touch wakes the sign from night mode
        if sign.sleeping:
            asyncio.create_task(sign.set_sleep(False))
    asyncio.create_task(hw.watch_touch(touched))

    async def hardware():
        await sign.display.find_bus()
        sign.display.set_brightness(sign.settings["display"]["brightness"])
        sign.audio.set(sign.settings["audio"]["volume"], sign.settings["audio"]["muted"])
        await asyncio.sleep(5)                       # give the LED helper and the clock a moment
        await sign.run_self_check(log=True)
    asyncio.create_task(hardware())
    await sign.startup_playback()


async def on_shutdown(app):
    sign.save_now()
    await sign.maker.stop()
    if sign._idle_task:
        sign._idle_task.cancel()                     # stops ffmpeg too
    if sign.setup.active():
        await sign.setup.stop()                      # back to the normal Wi-Fi
    for ws in list(sign.clients):                    # close live connections so shutdown doesn't wait on them
        await ws.close(code=1001, message=b"server restarting")


@web.middleware
async def revalidate_ui(request, handler):
    """Make browsers check for a newer app (CSS, JS) on every load. Without this, phones and the screen
    kept running an old cached version after updates. On the home network the check costs almost nothing."""
    resp = await handler(request)
    if request.path.startswith("/ui/fonts/"):
        # The font never changes in place (a new one gets a new file name), so phones keep it for a
        # year instead of asking again on every visit
        resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        if request.path.endswith(".woff2"):
            resp.headers["Content-Type"] = "font/woff2"   # not in every system's MIME list
    elif request.path.startswith("/ui/") or request.path == "/":
        resp.headers["Cache-Control"] = "no-cache"
    return resp


def make_app():
    app = web.Application(client_max_size=300 * 1024 * 1024, 
                          middlewares=[wifi_setup.gate(lambda: sign.setup), guard.middleware, revalidate_ui])
    app.router.add_get("/", index)
    app.router.add_get("/api/ws", ws_handler)
    app.router.add_post("/api/cmd", api_cmd)
    app.router.add_get("/api/state", api_state)
    app.router.add_get("/api/system", api_system)
    app.router.add_get("/api/health", api_health)
    app.router.add_get("/api/qr.svg", api_qr)
    app.router.add_get("/api/wifi", api_wifi)
    app.router.add_get("/setup", setup_page)
    app.router.add_get("/api/setup", api_setup)
    app.router.add_get("/api/setup/networks", api_setup_networks)
    app.router.add_post("/api/setup/join", api_setup_join)
    app.router.add_get("/api/video_info", api_video_info)
    app.router.add_post("/api/upload", api_upload)
    app.router.add_post("/api/upload/check", api_upload_check)
    app.router.add_get("/api/backup", api_backup)
    app.router.add_post("/api/restore", api_restore)
    app.router.add_get("/api/photos.zip", api_photos_zip)
    app.router.add_get("/api/lights/layout", lights_layout)
    app.router.add_post("/api/idle", api_idle)
    app.router.add_post("/api/change", api_change)
    app.router.add_get("/api/update", api_update)
    app.router.add_get("/idle.mp4", idle_file("idle.mp4"))
    app.router.add_get("/idle.png", idle_file("idle.png"))
    library.VIDEOS.mkdir(parents=True, exist_ok=True)
    library.CACHE.mkdir(parents=True, exist_ok=True)
    app.router.add_static("/media/videos", library.VIDEOS)
    app.router.add_static("/media/cache", library.CACHE)
    idle.start()
    sign.idle = idle.screens()
    app.router.add_static("/media/idle", idle.IDLE)
    app.router.add_static("/ui", UI)
    app.on_startup.append(on_startup)
    app.on_shutdown.append(on_shutdown)
    return app


if __name__ == "__main__":
    web.run_app(make_app(), port=PORT, shutdown_timeout=2,
                print=lambda *a: print(f"Block P server on port {PORT}", flush=True))
