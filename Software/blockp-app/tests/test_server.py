import asyncio
from datetime import datetime

import pytest

import server


class FakeWS:
    def __init__(self, delay=0.0, fail=False):
        self.delay, self.fail, self.got, self.closed = delay, fail, [], False

    async def send_str(self, data):
        if self.fail:
            raise ConnectionResetError
        await asyncio.sleep(self.delay)
        self.got.append(data)

    async def close(self):
        self.closed = True


@pytest.fixture
def sign(monkeypatch):
    s = server.Sign()
    monkeypatch.setattr(s, "save_soon", lambda: None)
    return s


def test_state_patch_sends_only_changes(sign):
    first = sign.state_patch()
    assert set(first) >= {"player", "settings"} and "events" in first["settings"]
    assert sign.state_patch() == {}
    sign.settings["lights"]["brightness"] = 12
    assert sign.state_patch() == {"settings": {"lights": sign.settings["lights"]}}
    assert sign.state_patch(force=("audio",)) == {"settings": {"audio": sign.settings["audio"]}}


def test_parallel_send_and_dropping_dead_screens(sign):
    async def go():
        slow, fast, dead = FakeWS(delay=0.3), FakeWS(), FakeWS(fail=True)
        sign.clients |= {slow, fast, dead}
        t0 = asyncio.get_running_loop().time()
        task = asyncio.ensure_future(sign.send({"type": "toast", "text": "hi"}))
        await asyncio.sleep(0.05)
        assert fast.got and not slow.got                          # the fast screen didn't wait
        await task
        assert slow.got and dead not in sign.clients
        assert asyncio.get_running_loop().time() - t0 < 0.5
    asyncio.run(go())


def test_settings_command_echoes_turned_down_changes(sign):
    async def go():
        ws = FakeWS()
        sign.clients.add(ws)
        sign.state_patch()
        await sign.command({"type": "settings", "patch": {"audio": {"nope": 1}}})
        assert '"audio"' in ws.got[-1]                            # sent back even though nothing changed
    asyncio.run(go())


def test_led_test_command(sign):
    async def go():
        await sign.command({"type": "led_test", "test": "sections"})
        assert sign.public_state()["led_test"]["kind"] == "sections"
        await sign.command({"type": "led_test", "test": None})
        assert sign.public_state()["led_test"] is None
    asyncio.run(go())


@pytest.mark.parametrize("now,asleep", [(datetime(2026, 12, 12, 2, 0), True), (datetime(2026, 12, 12, 12, 0), False)])
def test_restart_inside_night_window_goes_back_to_sleep(sign, monkeypatch, now, asleep):
    class FakeDT(datetime):
        @classmethod
        def now(cls, tz=None):
            return now

    async def synced():
        return True
    monkeypatch.setattr(server, "datetime", FakeDT)
    monkeypatch.setattr(server.hw, "clock_synced", synced)
    monkeypatch.setattr(sign.display, "set_power", lambda on: None)
    sign.settings["schedule"] = {"enabled": True, "off": "23:00", "on": "07:00"}
    asyncio.run(sign.apply_night_window())
    assert sign.sleeping is asleep


def test_health_endpoint_and_font_caching():
    async def go():
        from aiohttp import ClientSession, web
        app = server.make_app()
        app.on_startup.clear()                                    # no screen, strip or touch here
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        try:
            async with ClientSession() as http:
                async with http.get(f"http://127.0.0.1:{port}/api/health") as r:
                    h = await r.json()
                assert "LED strip" in h["checks"] and h["lights"]["budget_amps"] == 4.0
                async with http.get(f"http://127.0.0.1:{port}/api/health?format=test") as r:
                    assert await r.text() == "done"
                async with http.get(f"http://127.0.0.1:{port}/ui/fonts/Inter-latin.woff2") as r:
                    assert r.status == 200 and "immutable" in r.headers["Cache-Control"]
                async with http.get(f"http://127.0.0.1:{port}/ui/core.js") as r:
                    assert r.headers["Cache-Control"] == "no-cache"
        finally:
            await runner.cleanup()
    asyncio.run(go())


def _vid(i, kind, year, rotation=True):
    return {"id": f"v{i}", "url": f"/v/{i}.mp4", "title": f"Show {i}", "kind": kind, "year": year, "rotation": rotation}


def test_shuffle_uses_and_remembers_the_mix(sign):
    sign.lib = {"videos": [_vid(1, "halftime", 2024), _vid(2, "pregame", 2024), _vid(3, "other", 2023),
                           _vid(4, "halftime", 2023), _vid(5, "halftime", 2022, rotation=False)], "albums": []}

    async def go():
        ids = lambda: sorted(i["id"] for i in sign.player["queue"])
        await sign.command({"type": "play_videos", "shuffle": True})
        assert ids() == ["v1", "v2", "v3", "v4"]                  # default mix: everything in rotation
        await sign.command({"type": "play_videos", "shuffle": True, "kinds": ["halftime"], "seasons": []})
        assert ids() == ["v1", "v4"] and sign.settings["shuffle"]["kinds"] == ["halftime"]
        await sign.command({"type": "play_videos", "shuffle": True, "kinds": ["halftime", "other"], "seasons": [2023]})
        assert ids() == ["v3", "v4"]
        await sign.command({"type": "play_videos", "shuffle": True})           # no picks sent: the saved mix
        assert ids() == ["v3", "v4"]
        await sign.command({"type": "play_videos"})                            # Play all ignores the mix
        assert ids() == ["v1", "v2", "v3", "v4"]
        await sign.command({"type": "play_videos", "shuffle": True, "kinds": ["pregame"], "seasons": [2023]})
        assert ids() == ["v1", "v2", "v3", "v4"]                  # nothing matched: kept playing what it was
        await sign.command({"type": "play_videos", "shuffle": True, "kinds": []})
        assert sign.settings["shuffle"]["kinds"] == ["halftime", "pregame", "other"]   # never an empty mix
    asyncio.run(go())


def test_tapping_a_photo_shows_it_first(sign):
    photo = lambda i: {"id": f"A/{i}.jpg", "url": f"/p/{i}", "thumb_url": f"/t/{i}"}
    sign.lib = {"videos": [], "albums": [{"name": "A", "photos": [photo(i) for i in range(5)]},
                                         {"name": "B", "photos": [photo(9)]}]}

    async def go():
        await sign.command({"type": "play_album", "name": "A", "photo": "A/3.jpg", "shuffle": True})
        p = sign.player
        assert p["queue"][p["index"]]["id"] == "A/3.jpg" and len(p["queue"]) == 5 and p["loop"]
        assert [i["id"] for i in p["queue"]] == [f"A/{i}.jpg" for i in range(5)]   # the album in order after it
    asyncio.run(go())


def test_deleting_what_plays_moves_on_or_goes_idle(sign):
    photo = lambda i: {"id": f"A/{i}.jpg", "url": f"/p/{i}", "thumb_url": f"/t/{i}"}
    album = lambda ids: {"videos": [], "albums": [{"name": "A", "photos": [photo(i) for i in ids]}]}
    sign.lib = album(range(4))

    async def go():
        await sign.command({"type": "play_album", "name": "A", "photo": "A/2.jpg"})
        serial = sign.player["serial"]
        sign.lib = album([0, 1, 3])                               # the photo on screen was deleted
        await sign.prune_queue()
        p = sign.player
        assert [i["id"] for i in p["queue"]] == ["A/0.jpg", "A/1.jpg", "A/3.jpg"]
        assert p["queue"][p["index"]]["id"] == "A/3.jpg" and p["serial"] == serial + 1
        sign.lib = album([3])                                     # another one went: the screen stays put
        await sign.prune_queue()
        assert sign.player["queue"][sign.player["index"]]["id"] == "A/3.jpg" and sign.player["serial"] == serial + 1
        sign.lib = album([])                                      # the whole album went
        await sign.prune_queue()
        assert sign.player["mode"] == "idle"
    asyncio.run(go())


def test_a_queue_where_nothing_plays_stops(sign):
    sign.lib = {"videos": [{"id": f"v{i}", "url": "", "title": "x", "kind": "other"} for i in range(3)], "albums": []}

    async def go():
        await sign.command({"type": "play_videos"})
        for _ in range(2):
            await sign.command({"type": "ended", "index": sign.player["index"], "error": True})
        assert sign.player["mode"] == "playing"
        await sign.command({"type": "ended", "index": sign.player["index"]})            # one played fine
        await sign.command({"type": "ended", "index": sign.player["index"], "error": True})
        assert sign.player["mode"] == "playing"
        for _ in range(2):
            await sign.command({"type": "ended", "index": sign.player["index"], "error": True})
        assert sign.player["mode"] == "idle"
    asyncio.run(go())
