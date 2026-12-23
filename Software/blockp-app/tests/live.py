"""The real server on a local port, for tests that talk to it the way a phone does."""
from contextlib import asynccontextmanager

from aiohttp import ClientSession, web

import server


@asynccontextmanager
async def running(host="127.0.0.1"):
    app = server.make_app()
    app.on_startup.clear()
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, host, 0)
    await site.start()
    base = f"http://{host}:{site._server.sockets[0].getsockname()[1]}"
    async with ClientSession() as http:
        try:
            yield http, base
        finally:
            await runner.cleanup()
