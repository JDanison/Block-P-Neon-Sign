"""The sign's server for lockdown.e2e.js, on two ports so one computer can play both parts: a browser on
the first port looks like a phone on the network, and one on the next port up like the sign itself."""
import asyncio, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
from aiohttp import web

import server

PHONE, SIGN = server.PORT, server.PORT + 1


def remote(request):
    port = request.transport.get_extra_info("sockname")[1] if request.transport else PHONE
    return "127.0.0.1" if port == SIGN else "192.168.4.30"


async def main():
    web.BaseRequest.remote = property(remote)
    runner = web.AppRunner(server.make_app(), shutdown_timeout=2)
    await runner.setup()
    for port in (SIGN, PHONE):
        await web.TCPSite(runner, "127.0.0.1", port).start()
    await asyncio.Event().wait()


asyncio.run(main())
