"""Hardware the sign controls directly: screen brightness (DDC/CI over HDMI), speaker volume
(PipeWire), and system status. Slow commands run in the background and only the latest
request is applied, so dragging a slider never queues up a backlog."""
import asyncio, os, re, shutil, socket, subprocess, time
from pathlib import Path

ENV = dict(os.environ, XDG_RUNTIME_DIR=os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{getattr(os, 'getuid', lambda: 1000)()}"),
           WAYLAND_DISPLAY=os.environ.get("WAYLAND_DISPLAY", "wayland-0"),
           LC_ALL="C.UTF-8")                         # the replies read below are always in English, and names keep their accents


async def run(*cmd, timeout=10) -> str:
    try:
        proc = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE,
                                                    stderr=asyncio.subprocess.STDOUT, env=ENV)
    except FileNotFoundError:                        # tool not installed (or a test machine): no output
        return ""
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout)
    except asyncio.TimeoutError:
        proc.kill()
        return ""
    return out.decode(errors="replace")


class Latest:
    """Runs apply(value) in the background, always with the newest value, never more than one at a time."""
    def __init__(self, apply):
        self.apply, self.value, self.event, self.task = apply, None, asyncio.Event(), None

    def set(self, value):
        self.value = value
        self.event.set()
        if not self.task:
            self.task = asyncio.create_task(self._loop())

    async def _loop(self):
        while True:
            await self.event.wait()
            self.event.clear()
            try:
                await self.apply(self.value)
            except Exception as e:                       # keep going; hardware hiccups shouldn't stop the app
                print("hardware command failed:", e, flush=True)


class Display:
    """Brightness over DDC/CI (VCP 10), and true off by switching the HDMI output off.
    The screen's own DDC power-off (D6=04) only lasted about a second before the backlight came back,
    because the live HDMI signal woke it. With HDMI off the backlight stays fully dark (confirmed by eye).
    With no display, touches can't reach the app, so watch_touch() below wakes the sign instead."""
    def __init__(self):
        self.bus, self.output = None, "HDMI-A-1"
        # _was_on starts False so the first command after startup always turns the output on: a server
        # restart during night mode would otherwise leave the screen dark
        self.brightness, self.on, self._was_on = 80, True, False
        self._setter = Latest(self._apply)

    async def find_bus(self):
        out = await run("ddcutil", "detect", "--brief", timeout=20)
        m = re.search(r"/dev/i2c-(\d+)", out)
        self.bus = m.group(1) if m else None
        outputs = [l.split()[0] for l in (await run("wlr-randr")).splitlines() if l and not l[0].isspace()]
        self.output = outputs[0] if outputs else self.output
        print("screen DDC bus:", self.bus, "| output:", self.output, flush=True)

    async def _apply(self, _):
        # One worker applies the newest wish, so power and brightness commands never overlap
        if not self.on:
            await run("wlr-randr", "--output", self.output, "--off")
            self._was_on = False
            return
        if not self._was_on:
            await run("wlr-randr", "--output", self.output, "--on")
            await run("pkill", "-HUP", "-x", "kanshi")    # re-apply the 180 degree rotation (this kanshi has no kanshictl)
            self._was_on = True
            if not self.bus:
                return
            # Waking resets the panel to its own stored brightness and ignores commands for a moment,
            # so set ours, read it back, and retry until it sticks
            for _ in range(5):
                await asyncio.sleep(1.0)
                await run("ddcutil", "--bus", self.bus, "setvcp", "10", str(self.brightness))
                out = await run("ddcutil", "--bus", self.bus, "getvcp", "10")
                m = re.search(r"current value =\s*(\d+)", out)
                if m and int(m.group(1)) == self.brightness:
                    return
            print("screen brightness didn't stick after waking", flush=True)
            return
        if self.bus:
            await run("ddcutil", "--bus", self.bus, "setvcp", "10", str(self.brightness))

    def set_brightness(self, value):
        self.brightness = max(1, min(100, int(value)))
        self._setter.set(None)

    def set_power(self, on: bool):
        self.on = bool(on)
        self._setter.set(None)


async def watch_touch(on_touch):
    """Call on_touch() whenever a finger lands on the touch screen. Reads the touch device directly,
    so it works even while the HDMI output is off (night mode), when the app can't receive touches.
    Reconnects if the USB touch cable is unplugged and plugged back in."""
    import glob, struct, threading
    EVENT = struct.Struct("llHHi")                  # struct input_event on 64-bit Linux
    EV_KEY, BTN_TOUCH = 1, 330
    loop = asyncio.get_running_loop()

    async def in_thread(fn, *args):
        # A daemon thread, not the default executor: a blocking read there would hold up server shutdown
        done = loop.create_future()
        def body():
            try:
                fn(*args)
                loop.call_soon_threadsafe(done.set_result, None)
            except Exception as e:
                loop.call_soon_threadsafe(done.set_exception, e)
        threading.Thread(target=body, daemon=True).start()
        await done

    def reader(path):
        with open(path, "rb", buffering=0) as f:
            while True:
                data = f.read(EVENT.size * 32)
                for i in range(0, len(data) - EVENT.size + 1, EVENT.size):
                    _, _, etype, code, value = EVENT.unpack_from(data, i)
                    if etype == EV_KEY and code == BTN_TOUCH and value == 1:
                        loop.call_soon_threadsafe(on_touch)

    while True:
        devices = glob.glob("/dev/input/by-id/*Waveshare*event*")
        if devices:
            try:
                await in_thread(reader, devices[0])
            except OSError as e:
                print("touch screen reader stopped:", e, flush=True)
        await asyncio.sleep(5)


class Audio:
    def __init__(self):
        self._setter = Latest(self._apply)

    async def _apply(self, v):
        volume, muted = v
        await run("wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{volume / 100:.2f}")
        await run("wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "1" if muted else "0")

    def set(self, volume, muted):
        self._setter.set((max(0, min(100, int(volume))), bool(muted)))


def ip_address() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("192.0.2.1", 9))          # no packet is sent; this just picks the outgoing interface
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return ""


def system_info() -> dict:
    def cmd(*c):
        try:
            return subprocess.run(c, capture_output=True, text=True, timeout=3).stdout.strip()
        except Exception:
            return ""
    temp = cmd("vcgencmd", "measure_temp")
    throttled = cmd("vcgencmd", "get_throttled").split("=")[-1]
    disk = shutil.disk_usage("/")
    with open("/proc/uptime") as f:
        up = float(f.read().split()[0])
    ssid = cmd("iwgetid", "-r") or cmd("sh", "-c", "nmcli -t -f active,ssid dev wifi | grep '^yes' | cut -d: -f2")
    return {
        "hostname": socket.gethostname(),
        "ip": ip_address(),
        "wifi": ssid,
        "temp_c": float(temp.split("=")[1].split("'")[0]) if "=" in temp else None,
        "throttled": throttled,
        "disk_used_gb": round(disk.used / 1e9, 1),
        "disk_total_gb": round(disk.total / 1e9, 1),
        "uptime_h": round(up / 3600, 1),
        "time": time.strftime("%Y-%m-%d %H:%M"),
        "ytdlp": cmd(os.path.join(os.path.dirname(__import__("sys").executable), "yt-dlp"), "--version"),
    }


async def power(action: str):
    if action == "reboot":
        await run("sudo", "systemctl", "reboot")
    elif action == "shutdown":
        await run("sudo", "systemctl", "poweroff")
    elif action == "restart_screen":
        await run("pkill", "-x", "chromium")          # the kiosk relaunches it within a second


# ---------- Wi-Fi (NetworkManager). A polkit rule (Pi Setup/50-blockp-network.rules) lets pi run nmcli without sudo ----------
def _fields(line):
    """Split one line of `nmcli -t` output: fields are ':'-separated, with ':' and '\\' escaped."""
    return [re.sub(r"\\(.)", r"\1", f) for f in re.findall(r"(?:^|:)((?:\\.|[^:\\])*)", line)]


DEFAULT = 100                                        # the default network's autoconnect-priority; other networks have 0


async def wifi_saved() -> list[dict]:
    """The saved networks, the default one first. NetworkManager keeps which one that is, and prefers it itself."""
    found = [f for f in map(_fields, (await run("nmcli", "-t", "-f", "NAME,UUID,TYPE,AUTOCONNECT-PRIORITY", "con", "show")).splitlines())
             if len(f) >= 4 and f[2] == "802-11-wireless" and f[0] not in (HOTSPOT, TRIAL)]
    ssids = await asyncio.gather(*(run("nmcli", "-t", "-g", "802-11-wireless.ssid", "con", "show", "uuid", f[1]) for f in found))
    saved = [{"uuid": f[1], "ssid": _fields(ssid.removesuffix("\n"))[0] or f[0], "priority": int(f[3]) if f[3].lstrip("-").isdigit() else 0}
             for f, ssid in zip(found, ssids)]
    top = max((s["priority"] for s in saved), default=0)
    default = next((s["ssid"] for s in saved if s["priority"] == top >= DEFAULT), None)
    return sorted(({**s, "default": s["ssid"] == default} for s in saved), key=lambda s: not s["default"])


async def wifi_default(ssid: str, on: bool = True) -> bool:
    """Make a saved network the one the sign prefers, or no longer. True if that's how it is afterwards."""
    async def prefer(s, priority):
        await run("nmcli", "con", "modify", "uuid", s["uuid"], "connection.autoconnect-priority", str(priority),
                  *(["connection.autoconnect", "yes"] if priority else []))
    saved = await wifi_saved()
    mine = [s for s in saved if s["ssid"] == ssid]
    for s in mine:
        await prefer(s, DEFAULT if on else 0)
    if mine and on:                                  # the old default goes last, so a power cut can't leave none
        for s in saved:
            if s["ssid"] != ssid and s["priority"] >= DEFAULT:
                await prefer(s, 0)
    return bool(mine) and any(s["ssid"] == ssid and s["default"] for s in await wifi_saved()) is on


def _band(channel: int) -> str:
    return "2.4 GHz" if channel <= 14 else "5 GHz"


async def wifi_scan(spots=None, rescan=True) -> dict:
    """spots, if given, is filled with each network's channels for wifi_setup.py, strongest first (1 to 14 are 2.4 GHz).
    Without rescan it answers at once, with what the last scan found."""
    out, saved, link = await asyncio.gather(
        run("nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY,CHAN", "dev", "wifi", "list",
            "ifname", "wlan0", "--rescan", "yes" if rescan else "no", timeout=30),
        wifi_saved(), run("nmcli", "-t", "-f", "GENERAL.HWADDR,IP4.ADDRESS,IP4.GATEWAY,IP4.DNS", "dev", "show", "wlan0"))
    # Hidden networks have no name to show. Names are strangers' text and can even hold a line break, hence the checks
    found = sorted((f for f in map(_fields, out.splitlines()) if len(f) >= 5 and f[1] and f[2].isdigit()),
                   key=lambda f: -int(f[2]))
    nets, band = {}, None
    for used, ssid, signal, security, channel, *_ in found:      # the same network on 2.4 and 5 GHz shows twice
        channel = int(channel) if channel.isdigit() else None
        if spots is not None and channel and channel not in spots.setdefault(ssid, []):
            spots[ssid].append(channel)
        n = nets.setdefault(ssid, {"ssid": ssid, "signal": int(signal), "secure": False, "security": "", "bands": [], "connected": False,
                                   "saved": any(s["ssid"] == ssid for s in saved)})
        if security not in ("", "--"):
            n["secure"], n["security"] = True, n["security"] or security
        if channel:
            n["bands"] = sorted({*n["bands"], _band(channel)})
        if used == "*":
            n["connected"], band = True, channel and _band(channel)
    if rescan and not nets:                          # the scan didn't work (they can clash): the last one is better than nothing
        return await wifi_scan(spots, False)
    networks = sorted(nets.values(), key=lambda n: (not n["connected"], -n["signal"]))
    current = next((n["ssid"] for n in networks if n["connected"]), None)
    info = {}
    for line in link.splitlines():                   # IP4.ADDRESS[1]:192.168.1.20/24
        k, _, v = line.partition(":")
        info.setdefault(k.split("[")[0], v.replace("\\:", ":"))
    return {"networks": networks, "saved": [{"ssid": x, "default": d} for x, d in {s["ssid"]: s["default"] for s in saved}.items()],
            "current": current, "link": {"ip": info.get("IP4.ADDRESS", "").split("/")[0], "router": info.get("IP4.GATEWAY", ""),
                                         "dns": info.get("IP4.DNS", ""), "mac": info.get("GENERAL.HWADDR", ""), "band": band} if current else None}


async def wifi_connect(ssid: str, password: str = "", hidden: bool = False, spot=None) -> tuple[bool, str]:
    """Join a network. Uses the saved profile if there is one and no new password was typed.
    spot: the 2.4 GHz channel to stay on, while the hotspot is there too.
    Returns (ok, message). Never logs the password."""
    saved = {s["ssid"]: s["uuid"] for s in await wifi_saved()}
    if spot or (ssid in saved and password):
        out = await _try_password(saved.get(ssid), ssid, password, hidden, spot)
    elif ssid in saved:
        out = await run("nmcli", "--wait", "40", "con", "up", "uuid", saved[ssid], timeout=50)
    else:
        cmd = ["nmcli", "--wait", "40", "dev", "wifi", "connect", ssid, "ifname", "wlan0"]
        if password:
            cmd += ["password", password]
        if hidden:
            cmd += ["hidden", "yes"]
        out = await run(*cmd, timeout=50)
    if "successfully activated" in out:
        return True, f"Connected to {ssid}"
    if ssid not in saved:                            # don't leave a profile with a wrong password behind
        await wifi_forget(ssid)
    low = out.lower()
    if "secrets were required" in low or "password" in low or "802-1x" in low:
        return False, "Wrong password. Try again."
    if "no network with ssid" in low:
        return False, f"Couldn’t find {ssid}. Move closer or check the name."
    return False, "Couldn’t connect. Try again."


async def _try_password(old, ssid, password, hidden, spot=None):
    """Try a password on a profile that's only in memory until it has worked. "dev wifi connect" can't do two
    things this can: leave the working password of a saved network (old) alone when the new one is wrong, and
    stay on one channel (its "bssid" option didn't, on the Pi)."""
    await run("nmcli", "con", "delete", "id", TRIAL)
    if old:                                          # its copy is also the default network if it was
        await run("nmcli", "con", "clone", "--temporary", "uuid", old, TRIAL)
    else:
        await run("nmcli", "con", "add", "save", "no", "type", "wifi", "ifname", "wlan0", "con-name", TRIAL, "autoconnect", "no",
                  "ssid", ssid, *(["wifi-sec.key-mgmt", "wpa-psk"] if password else []))        # WPA2 and WPA3
    changes = (["wifi-sec.psk", password] if password else []) + ["connection.autoconnect", "no"] + (["802-11-wireless.hidden", "yes"] if hidden else [])
    if spot:
        changes += ["802-11-wireless.band", "bg", "802-11-wireless.channel", str(spot)]
    out = await run("nmcli", "con", "modify", "--temporary", "id", TRIAL, *changes)
    if "Error" not in out:
        out = await run("nmcli", "--wait", "40", "con", "up", "id", TRIAL, "ifname", "wlan0", timeout=50)
    if "successfully activated" not in out:
        await run("nmcli", "con", "delete", "id", TRIAL)
        return out
    await run("nmcli", "con", "modify", "id", TRIAL, "connection.id", ssid, "connection.autoconnect", "yes",     # saves it
              *(["802-11-wireless.channel", "", "802-11-wireless.band", ""] if spot else []))
    if old:
        await run("nmcli", "con", "delete", "uuid", old)
    return out


async def wifi_active():
    """The UUID of the Wi-Fi connection in use, or None."""
    for line in (await run("nmcli", "-t", "-f", "UUID,TYPE,NAME", "con", "show", "--active")).splitlines():
        f = _fields(line)
        if len(f) >= 3 and f[1] == "802-11-wireless" and f[2] != HOTSPOT:
            return f[0]
    return None


async def wifi_up(uuid: str):
    await run("nmcli", "--wait", "40", "con", "up", "uuid", uuid, timeout=50)


async def wifi_needs_setup() -> bool:
    """True for a sign with working Wi-Fi hardware, no saved network and no network cable."""
    devs = [_fields(line) for line in (await run("nmcli", "-t", "-f", "TYPE,STATE", "dev")).splitlines()]
    wifi = any(d[0] == "wifi" and d[1:] == ["disconnected"] for d in devs)
    cable = any(d[0] == "ethernet" and d[1].startswith("connected") for d in devs if len(d) > 1)
    return wifi and not cable and not await wifi_saved()


# The temporary Wi-Fi for setup by phone (wifi_setup.py). "save no" keeps it in memory only, so it can't
# outlive a restart. It runs on a second, virtual interface, so that phones can stay on it while wlan0 tries
# their password. The Pi 4's radio only does both properly on one channel: tested there, a right password on
# another channel failed, or was even reported as wrong.
HOTSPOT, HOTSPOT_IP, HOTSPOT_IF = "blockp-setup", "10.42.0.1", "uap0"
TRIAL = "blockp-trial"                               # see _try_password


async def hotspot_start(ssid: str, password: str, channel: int = 6):
    """None if it won't start, else "beside" (wlan0 can join a network on the same channel meanwhile) or
    "alone" (it needs wlan0 itself, so it has to stop first)."""
    await hotspot_stop()
    beside = await _second_interface()
    await run("nmcli", "con", "add", "save", "no", "type", "wifi", "ifname", HOTSPOT_IF if beside else "wlan0",
              "con-name", HOTSPOT, "autoconnect", "no",
              "ssid", ssid, "mode", "ap", "802-11-wireless.band", "bg", "802-11-wireless.channel", str(channel),
              "ipv4.method", "shared", "ipv4.addresses", HOTSPOT_IP + "/24", "ipv6.method", "disabled",
              "wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.proto", "rsn", "wifi-sec.pairwise", "ccmp", "wifi-sec.group", "ccmp",
              "wifi-sec.psk", password)
    up = ("nmcli", "--wait", "25", "con", "up", "id", HOTSPOT)
    ok = "successfully activated" in await run(*up, timeout=30)
    if not ok:                                       # some Pi models need this turned off (raspberrypi/trixie-feedback 29)
        await run("nmcli", "con", "modify", "--temporary", HOTSPOT, "wifi-sec.pmf", "1")
        ok = "successfully activated" in await run(*up, timeout=30)
    await _no_forwarding()
    return ("beside" if beside else "alone") if ok else None


def _has_interface(name):
    return Path("/sys/class/net", name).exists()


async def _second_interface() -> bool:
    await run("sudo", "-n", "iw", "dev", "wlan0", "interface", "add", HOTSPOT_IF, "type", "__ap")
    if not _has_interface(HOTSPOT_IF):
        return False
    try:                                             # it needs an address of its own; +2 alone is taken by Wi-Fi Direct
        first, rest = Path("/sys/class/net/wlan0/address").read_text().strip().split(":", 1)
        await run("sudo", "-n", "ip", "link", "set", "dev", HOTSPOT_IF, "address", f"{int(first, 16) | 6:02x}:{rest}")
    except (OSError, ValueError):
        pass
    # wlan0 stays idle until there's a password to try, or it would pull the radio to another channel
    await run("nmcli", "dev", "set", "wlan0", "autoconnect", "no")
    await run("nmcli", "--wait", "10", "dev", "disconnect", "wlan0", timeout=15)
    for _ in range(20):
        if f"{HOTSPOT_IF}:disconnected" in await run("nmcli", "-t", "-f", "DEVICE,STATE", "dev"):
            return True
        await asyncio.sleep(0.25)
    await _remove_interface()
    return False


async def _remove_interface():
    await run("sudo", "-n", "iw", "dev", HOTSPOT_IF, "del")
    await run("nmcli", "dev", "set", "wlan0", "autoconnect", "yes")


async def hotspot_stop() -> bool:
    """True if there was one."""
    was = HOTSPOT in (await run("nmcli", "-t", "-f", "NAME", "con", "show")).splitlines()
    if was:
        await run("nmcli", "--wait", "10", "con", "delete", "id", HOTSPOT, timeout=15)
        await _no_forwarding()
    if _has_interface(HOTSPOT_IF):
        await _remove_interface()
        was = True
    return was


async def wifi_any():
    """Join whichever saved network is in range."""
    await run("nmcli", "--wait", "40", "dev", "connect", "wlan0", timeout=50)


async def _no_forwarding():
    """NetworkManager lets a hotspot pass traffic on to other networks, and leaves that on afterwards."""
    await run("sudo", "-n", "sysctl", "-q", "-w", "net.ipv4.ip_forward=0")


async def wifi_forget(ssid: str) -> bool:
    """True once nothing is saved for that network. Only ever removes Wi-Fi networks."""
    for s in await wifi_saved():
        if s["ssid"] == ssid:
            await run("nmcli", "con", "delete", "uuid", s["uuid"], timeout=15)
    return all(s["ssid"] != ssid for s in await wifi_saved())


async def rotate(degrees: int):
    """Flip the picture (and touch, which follows the output) between 180 (mounted) and normal (bench)."""
    await run("/usr/local/bin/blockp", "rotate", "180" if degrees == 180 else "normal")


# ---------- health: clock, power and heat, and a startup self-check ----------
async def clock_synced() -> bool:
    """True once the clock has synced over the network. The Pi has no clock battery, so until then
    the time is only what was saved at the last shutdown."""
    return (await run("timedatectl", "show", "-p", "NTPSynchronized", "--value", timeout=5)).strip() == "yes"


def decode_throttled(value: int) -> dict:
    """The Pi firmware's power and heat flags (vcgencmd get_throttled): now, and since boot."""
    return {"undervoltage": bool(value & 0x1), "throttled": bool(value & 0x4), "hot": bool(value & 0x8),
            "undervoltage_since_boot": bool(value & 0x10000), "throttled_since_boot": bool(value & 0x40000)}


async def power_and_heat() -> dict:
    """{"flags": decode_throttled(...) or None, "temp_c": float or None}"""
    flags, temp = None, None
    out = await run("vcgencmd", "get_throttled", timeout=3)
    m = re.search(r"0x([0-9a-fA-F]+)", out)
    if m:
        flags = decode_throttled(int(m.group(1), 16))
    try:
        with open("/sys/class/thermal/thermal_zone0/temp") as f:
            temp = round(int(f.read()) / 1000, 1)
    except (OSError, ValueError):
        pass
    return {"flags": flags, "temp_c": temp}


HOT_C = 80.0          # the Pi 4 starts slowing itself down at 80 °C


def alerts_from(ph: dict) -> list[str]:
    """Plain-language warnings for what's wrong right now."""
    out, f, t = [], ph.get("flags") or {}, ph.get("temp_c")
    if f.get("undervoltage"):
        out.append("Power is too low for the Pi. Check the 5V converter and its wires.")
    if f.get("hot") or f.get("throttled") or (t is not None and t >= HOT_C):
        out.append(f"The Pi is running hot ({t} °C) and slowing down. Check the airflow around the case."
                   if t is not None else "The Pi is running hot and slowing down.")
    return out


def audio_dongle() -> bool:
    try:
        with open("/proc/asound/cards") as f:
            return "USB" in f.read()
    except OSError:
        return False


def microphones(dev="/dev") -> list[str]:
    """Audio inputs a program could open. The rule in Pi Setup/no-microphone removes them all, so this
    should be empty: playback devices end in "p", inputs in "c". The rest are the old-style ones."""
    import glob
    return sorted(p for pat in ("snd/pcmC*D*c", "dsp*", "adsp*", "audio*") for p in glob.glob(f"{dev}/{pat}"))


def touch_device() -> bool:
    import glob
    return bool(glob.glob("/dev/input/by-id/*Waveshare*event*"))


def _js_engine():
    """yt-dlp needs a JavaScript engine it accepts, or YouTube throttles downloads to a crawl."""
    try:
        import deno
        return True, f"deno found ({os.path.basename(deno.find_deno_bin())})"
    except Exception:
        return False, "no JavaScript engine (deno): YouTube will download very slowly. Run deploy.py to install it"


async def self_check(display, lights) -> dict:
    """One line per part, so a missing connection after assembly shows up at once.
    Returns {name: {"ok": bool, "detail": str}}."""
    ph = await power_and_heat()
    f = ph["flags"] or {}
    synced = await clock_synced()
    mics = microphones()
    checks = {
        "LED strip": (lights.connected, "connected" if lights.connected
                      else "not connected: the LED helper (blockp-leds) isn't running, so lights are preview only"),
        "Audio": (audio_dongle(), "USB audio found" if audio_dongle() else "USB audio dongle not found"),
        "Microphones": (not mics, "none: audio input is blocked" if not mics
                        else f"an audio input is available ({', '.join(mics)}). Run deploy.py to block it"),
        "Screen brightness": (bool(display.bus), f"DDC on /dev/i2c-{display.bus}" if display.bus
                              else "no DDC bus found: brightness control won't work"),
        "Touch": (touch_device(), "touch screen found" if touch_device() else "touch screen not found (check the USB cable)"),
        "Clock": (synced, "synced" if synced else "not synced: schedules use the time saved at shutdown"),
        "Power": (ph["flags"] is not None and not f.get("undervoltage") and not f.get("undervoltage_since_boot"),
                  "no low-voltage events" if ph["flags"] and not f.get("undervoltage_since_boot")
                  else "low voltage seen since boot" if ph["flags"] else "unknown (vcgencmd missing)"),
        "YouTube downloads": _js_engine(),
        "Temperature": (ph["temp_c"] is not None and ph["temp_c"] < HOT_C,
                        f"{ph['temp_c']} °C" if ph["temp_c"] is not None else "unknown"),
    }
    return {k: {"ok": bool(ok), "detail": d} for k, (ok, d) in checks.items()}
