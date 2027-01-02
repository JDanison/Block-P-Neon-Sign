"""The sign's server for wifi.e2e.js, on a pretend NetworkManager (see fake_nm.py) and two ports: a browser on the
first port looks like a phone on the network, and one on the next port up like the sign itself."""
import asyncio, sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[n]) for n in (1, 2)]
from aiohttp import web

import hw, server
from fake_nm import FakeNM

PHONE, SIGN = server.PORT, server.PORT + 1
NASTY = "<img src=x onerror=alert(1)>"


def remote(request):
    port = request.transport.get_extra_info("sockname")[1] if request.transport else PHONE
    return "127.0.0.1" if port == SIGN else "192.0.2.30"


async def main():
    nm = FakeNM()
    for ssid, password, signal, channels, saved in [("Home", "home-pass", 82, (44, 6), 1), ("Home 2.4", "home-pass", 61, (6,), 1), ("Grandma's house", "x", 0, (), 1),
                                                    (NASTY, "nasty-pass", 58, (11,), 0), ("Coffee shop guest", "", 24, (1,), 0), ("W" * 32, "wide-pass", 40, (6,), 0)]:
        if channels:
            nm.on_air(ssid, password, signal, channels)
        if saved:
            nm.save(ssid, password)
    nm.up("uuid-1")
    nm.delay = 0.15
    hw.run = nm.run

    async def settle():
        while True:
            await asyncio.sleep(0.5)
            nm.settle()
    web.BaseRequest.remote = property(remote)
    runner = web.AppRunner(server.make_app(), shutdown_timeout=2)
    await runner.setup()
    for port in (SIGN, PHONE):
        await web.TCPSite(runner, "127.0.0.1", port).start()
    await settle()


asyncio.run(main())
