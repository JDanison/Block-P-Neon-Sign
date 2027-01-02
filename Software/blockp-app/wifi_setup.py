"""Wi-Fi setup by phone. The sign makes its own temporary Wi-Fi and shows a code for it; a phone that scans
it gets one page, where someone picks their Wi-Fi and types its password. Then the sign switches over.

  - The temporary Wi-Fi has a new random password every time, shown only on the sign's screen, and closes
    after 10 minutes. It's never saved, so a restart always ends it.
  - It only starts from a tap on the sign, or by itself on a sign that has no saved Wi-Fi at all.
  - Phones on it get the setup page and nothing else of the sign's (gate, below).
  - The phone stays connected while the sign tries the password, if that network has an access point on the
    temporary Wi-Fi's channel. Otherwise the sign has to leave the phone for a moment, and takes that
    network's channel if it comes back.
  - The phone also says which time zone it's in, and the sign's clock follows once it has joined.
  - If anything goes wrong, or nobody finishes, the sign goes back to the Wi-Fi it was on.
"""
import asyncio, ipaddress, secrets

from aiohttp import web

import guard, hw

NET = ipaddress.ip_network(hw.HOTSPOT_IP + "/24", strict=False)
PAGE = f"http://{hw.HOTSPOT_IP}/setup"
LOOKS = ("/ui/setup.js", "/ui/app.css", "/ui/icons.js", "/ui/icons/icon-192.png", "/ui/fonts/Inter-latin.woff2")
OPEN = {("GET", "/setup"), ("GET", "/api/setup/networks"), ("POST", "/api/setup/join"), *(("GET", p) for p in LOOKS)}
LETTERS = "abcdefghjkmnpqrstuvwxyz23456789"           # no l, 1, o or 0: someone may have to type it
MINUTES, HIDE_SECONDS = 10, 300
READ_SECONDS, SEE_SECONDS = 3, 12                      # for the phone to show what happens next, and that it worked


class Setup:
    def __init__(self, sign):
        self.sign, self.task, self.networks = sign, None, []
        self.ssid = self.password = None              # the temporary Wi-Fi's; only the sign's own screen may read them
        self.state = None                             # {"status", "message", "network", "phone", "stays"}, sent to every screen
        self._joins = asyncio.Queue(1)
        self._ending = False                          # already going back to normal: must not be interrupted
        self._faster = None                           # the task that goes back to 5 GHz afterwards
        self._hide = None                             # takes the last message off the screen after a while

    def active(self):
        return bool(self.task) and not self.task.done()

    async def _show(self, status, message=None, network=None, phone=None, stays=False):
        if self._hide:
            self._hide.cancel()
            self._hide = None
        self.state = {"status": status, "message": message, "network": network, "phone": phone, "stays": stays} if status else None
        await self.sign.push_state()

    async def seen(self, page):
        """A phone has joined ("joined") and then opened the page ("page"): the sign's screen says so."""
        now = "page" if page else "joined"
        if self.state and self.state["status"] == "ready" and self.state["phone"] not in (now, "page"):
            self.state = {**self.state, "phone": now}
            print("wifi setup: phone", "opened the page" if page else "connected", flush=True)
            await self.sign.push_state()

    async def start(self):
        if not self.active():
            self._joins, self._ending = asyncio.Queue(1), False
            self.task = asyncio.create_task(self._run())

    async def stop(self):
        """Give up, go back to the Wi-Fi from before, and close the page."""
        task = self.task
        if self.active():
            if not self._ending:
                self._ending = True
                task.cancel()
                if (self.state or {}).get("status") != "done":
                    await self._show("stopping")
            await asyncio.wait([task])
        if task is self.task:                         # unless it was started again meanwhile
            await self._show(None)

    async def join(self, ssid, password, hidden, zone=None) -> bool:
        """What the phone sent. False if another phone got there first. Returns once every screen says "joining"."""
        if not self.state or self.state["status"] != "ready" or self._joins.full():
            return False
        self._joins.put_nowait((ssid, password, hidden, zone))
        for _ in range(100):
            if (self.state or {}).get("status") != "ready":
                break
            await asyncio.sleep(0.01)
        return True

    async def _run(self):
        joined, before, faster, end = False, None, False, ("failed", "The sign couldn’t make its own Wi-Fi. Pick a network on the sign instead.")
        try:
            await self._show("starting")
            if self._faster:
                await asyncio.wait([self._faster])
            before = await hw.wifi_active()
            spots = {}
            self.networks = (await hw.wifi_scan(spots))["networks"][:60]     # now, because scanning can drop phones later
            self.ssid = "BlockP-" + "".join(secrets.choice(LETTERS) for _ in range(4)).upper()
            self.password = "".join(secrets.choice(LETTERS) for _ in range(12))
            # The network it was on, or else the strongest, is most likely the one they'll pick
            channel = next((c for n in self.networks for c in _shared(spots, n["ssid"])), 6)
            kind = message = phone = None
            while True:
                kind = kind or await hw.hotspot_start(self.ssid, self.password, channel)
                if not kind:
                    break
                await self._show("ready", message, phone=phone)
                try:
                    ssid, password, hidden, zone = await asyncio.wait_for(self._joins.get(), MINUTES * 60)
                except asyncio.TimeoutError:
                    end = ("expired", None)
                    break
                together = kind == "beside" and not hidden and channel in _shared(spots, ssid)
                await self._show("joining", network=ssid, stays=together)
                if together:
                    joined, message = await hw.wifi_connect(ssid, password, spot=channel)
                    if joined:
                        end, faster = ("done", message), max(spots[ssid]) > 14
                        await self._show(*end, network=ssid, stays=True)
                        await self._clock(zone)
                        await asyncio.sleep(SEE_SECONDS)
                        break
                    if message.startswith("Wrong password"):
                        phone = "page"
                        continue
                    await self._show("joining", network=ssid)     # anything else: once more, without the temporary Wi-Fi
                await asyncio.sleep(READ_SECONDS)
                await hw.hotspot_stop()
                kind = phone = None
                joined, message = await self._connect(ssid, password, hidden)
                if joined:
                    end = ("done", message)
                    await self._clock(zone)
                    break
                channel = next(iter(_shared(spots, ssid)), channel)
                await self._show("starting", message)
        except Exception as e:
            print("wifi setup failed:", type(e).__name__, flush=True)
        finally:                                      # also when it's cancelled
            self._ending, self.password = True, None
            await hw.hotspot_stop()
            if before and not joined and await hw.wifi_active() != before:
                await hw.wifi_up(before)
            if faster:
                self._faster = asyncio.create_task(self._go_faster())
        await self._show(*end)
        self._hide = asyncio.get_running_loop().call_later(HIDE_SECONDS, lambda: asyncio.ensure_future(self._show(None)))

    async def _clock(self, zone):
        """The phone's time zone, if it sent one. Never worth failing the setup for."""
        try:
            if zone and not await self.sign.use_timezone(zone):
                print("wifi setup: couldn't set the time zone", flush=True)
        except Exception as e:
            print("wifi setup: time zone failed:", type(e).__name__, flush=True)

    @staticmethod
    async def _go_faster():
        """The sign had to join on 2.4 GHz to keep the phone. Joining again lets it choose 5 GHz, which it
        wouldn't do by itself until a restart. If that fails, NetworkManager keeps trying."""
        now = await hw.wifi_active()
        if now:
            await hw.wifi_up(now)

    @staticmethod
    async def _connect(ssid, password, hidden):
        for _ in range(3):                            # the radio needs a moment to see other networks again
            ok, message = await hw.wifi_connect(ssid, password, hidden)
            if ok or not message.startswith("Couldn’t find"):
                break
            await asyncio.sleep(3)
        return ok, message

    async def at_startup(self):
        """A brand-new sign (or one that was reset) offers setup by itself."""
        if await hw.hotspot_stop() and await hw.wifi_saved():
            await hw.wifi_any()                       # the server crashed during setup: back to the usual Wi-Fi
        await asyncio.sleep(20)
        if await hw.wifi_needs_setup():
            await self.start()


def _shared(spots, ssid):
    """The network's channels that the temporary Wi-Fi can use too, strongest first."""
    return [c for c in spots.get(ssid, []) if 1 <= c <= 11]


def from_hotspot(remote) -> bool:
    try:
        ip = ipaddress.ip_address((remote or "").split("%")[0])
        return (getattr(ip, "ipv4_mapped", None) or ip) in NET
    except ValueError:
        return False


def gate(setup):
    """While the temporary Wi-Fi is on, phones on it get the setup page and nothing else. Whatever other
    address they ask for is sent there too, which is what makes phones open the page by themselves."""
    @web.middleware
    async def middleware(request, handler):
        if not (setup().active() and from_hotspot(request.remote)):
            if (request.path == "/setup" or request.path.startswith("/api/setup/")) and not guard.refuse(request):
                raise web.HTTPNotFound()
            return await handler(request)
        await setup().seen(request.path == "/api/setup/networks" and request.headers.get("Host") == hw.HOTSPOT_IP)
        if (request.method, request.path) in OPEN and request.headers.get("Host") == hw.HOTSPOT_IP:
            return await handler(request)
        if request.method in ("GET", "HEAD") and not request.path.startswith("/api/") and not request.headers.get("Upgrade"):
            return web.Response(status=302, headers={"Location": PAGE, "Cache-Control": "no-store"})
        return web.Response(status=403, text="Only the setup page is open here\n")
    return middleware


def check(body):
    """(name, password, hidden) from the phone, or None if a Wi-Fi network can't be like that."""
    ssid, password = body.get("ssid"), body.get("password") or ""
    if not isinstance(ssid, str) or not isinstance(password, str) or not ssid.strip() or len(ssid.encode()) > 32:
        return None
    if any(ord(c) < 32 or ord(c) == 127 for c in ssid + password) or (password and not 8 <= len(password.encode()) <= 64):
        return None
    return ssid, password, body.get("hidden") is True
