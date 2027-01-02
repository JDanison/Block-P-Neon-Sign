"""The sign's server for wifi_setup.e2e.js, with a pretend radio and two ports: a browser on the first port
looks like a phone on the sign's temporary Wi-Fi, and one on the next port up like the sign itself."""
import asyncio, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
from aiohttp import web

import hw, server

PHONE, SIGN = server.PORT, server.PORT + 1
NAMES = ["Home <img src=x onerror=alert(1)>", "O'Brien \"5G\" & Söhne 🏈", "a" * 32, "Cafe"]


def remote(request):
    port = request.transport.get_extra_info("sockname")[1] if request.transport else PHONE
    return "127.0.0.1" if port == SIGN else "10.42.0.50"


async def wifi_active():
    return None


async def wifi_scan(spots=None):
    if spots is not None:
        spots.update({NAMES[0]: [1], NAMES[1]: [1], NAMES[2]: [6]})
    return {"networks": [{"ssid": n, "signal": 90 - 20 * i, "secure": n != "Cafe", "connected": False, "saved": False}
                         for i, n in enumerate(NAMES)], "saved": [], "current": None}


async def hotspot_start(ssid, password, channel):
    return "beside"


async def hotspot_stop():
    return False


async def wifi_connect(ssid, password="", hidden=False, spot=None):
    await asyncio.sleep(1)
    if password != "right pass;\"\\" and ssid != "Cafe":
        return False, "Wrong password. Try again."
    return True, f"Connected to {ssid}"


async def set_timezone(zone):
    hw.timezone = lambda: zone
    return True


async def main():
    web.BaseRequest.remote = property(remote)
    for f in (wifi_active, wifi_scan, hotspot_start, hotspot_stop, wifi_connect, set_timezone):
        setattr(hw, f.__name__, f)
    runner = web.AppRunner(server.make_app(), shutdown_timeout=2)
    await runner.setup()
    for port in (SIGN, PHONE):
        await web.TCPSite(runner, "127.0.0.1", port).start()
    await asyncio.Event().wait()


asyncio.run(main())
