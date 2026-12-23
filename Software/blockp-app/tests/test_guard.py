"""Tries to get past the sign's locks: other websites, borrowed addresses, garbled, oversized and
flooding messages, and big actions without a tap on the sign. The server runs for real on a local
port. "Phone" means a connection the server is told isn't from the Pi itself."""
import asyncio, io, json, random, socket, string
from contextlib import asynccontextmanager

import pytest
from PIL import Image
from aiohttp import ClientSession, FormData, WSMsgType, WSServerHandshakeError, web

import guard, library, schedule as SCH, server, settings as S

ME = "blockp"


@pytest.mark.parametrize("host", ["blockp", "blockp.local", "BLOCKP.local", "blockp.local.", "blockp.local:80", "blockp-2.local",
                                  "blockp.lan", "blockp.home.arpa", "192.168.4.21", "192.168.4.21:8080", "127.0.0.1",
                                  "localhost:80", "[::1]", "[fe80::1]:80"])
def test_own_addresses_pass(host):
    assert guard.host_ok(host, ME)


@pytest.mark.parametrize("host", [None, "", "evil.example", "blockp.evil.example", "blockp.local.evil.example", "evil-blockp.local",
                                  "blockp-evil.local", "blockp.com", "192.168.4.21.nip.io", "127.0.0.1.evil.example", "evil@blockp.local",
                                  "blockp.local/evil", "blockp.local#", "blockp.local\\evil", "[::1", "a" * 300, "blockp..local", ".local",
                                  "xblockp.local", "blockp-2.evil.example", "blockp\n.local"])
def test_other_addresses_fail(host):
    assert not guard.host_ok(host, ME)


@pytest.mark.parametrize("origin,ok", [("http://blockp.local", True), ("HTTP://BLOCKP.local", True), ("http://evil.example", False),
                                       ("null", False), ("", False), ("http://blockp.local.evil.example", False), ("http://blockp.local:81", False),
                                       ("http://blockp.local@evil.example", False), ("file://", False), ("http://", False),
                                       ("chrome-extension://blockp.local", False), ("http://[", False), ("blockp.local", False)])
def test_origins(origin, ok):
    assert guard.origin_ok(origin, "blockp.local") is ok


def test_only_the_pi_itself_is_local():
    assert all(guard.is_local(a) for a in ("127.0.0.1", "127.5.5.5", "::1", "::ffff:127.0.0.1"))
    assert not any(guard.is_local(a) for a in ("192.168.4.30", "10.0.0.1", "::ffff:192.168.4.30", "fe80::1%wlan0", "0.0.0.0", "", None, "localhost", "x"))


@pytest.mark.parametrize("text", ["", "x", "[]", "5", "null", '"a"', "{", '{"a":NaN}', '{"a":Infinity}', '{"a":-Infinity}', '{"a":1e999}',
                                  '{"a":"\\ud800"}', "[" * 100_000, '{"a":' * 50_000, '{"a":' + "9" * 5000 + "}"])
def test_garbled_messages_are_refused(text):
    with pytest.raises(ValueError):
        guard.parse(text)


def test_rate():
    r = guard.Rate(0.0)
    assert sum(r.ok(0.0) for _ in range(1000)) == guard.BURST
    assert sum(r.ok(1.0) for _ in range(1000)) == guard.RATE
    r = guard.Rate(0.0)
    assert all(r.ok(i / 60) for i in range(60 * 60))                  # a minute of slider dragging is fine


# ---------- against a running server ----------
@pytest.fixture
def sign(monkeypatch):
    s = server.Sign()
    monkeypatch.setattr(server, "sign", s)
    monkeypatch.setattr(s, "save_soon", lambda: None)
    monkeypatch.setattr(s, "save_now", lambda: None)
    s.joined = []

    async def connect(ssid, password="", hidden=False):
        s.joined.append((ssid, password))
        return True, "ok"

    async def forget(name):
        s.joined.append(("forget", name))
    monkeypatch.setattr(server.hw, "wifi_connect", connect)
    monkeypatch.setattr(server.hw, "wifi_forget", forget)
    return s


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


@pytest.fixture
def phone(monkeypatch):
    """Every connection counts as coming from the network."""
    monkeypatch.setattr(guard, "is_local", lambda remote: False)


async def drain(ws, until, timeout=3):
    """Read messages until until(message) is true."""
    async def go():
        async for m in ws:
            if m.type == WSMsgType.TEXT and until(d := json.loads(m.data)):
                return d
    return await asyncio.wait_for(go(), timeout)


def test_every_route_refuses_other_websites_and_addresses(sign):
    async def go():
        async with running() as (http, base):
            routes = {(r.method, r.resource.canonical) for r in server.make_app().router.routes() if r.method != "HEAD"}
            assert len(routes) > 15
            for method, path in routes:
                for headers in ({"Origin": "https://evil.example"}, {"Origin": "null"}, {"Host": "evil.example"},
                                {"Host": "evil.example", "Origin": "http://evil.example"}):
                    async with http.request(method, base + path, headers=headers, data=b'{"type":"volume","value":99}' if method == "POST" else None) as r:
                        assert r.status == 403, (method, path, headers)
            assert sign.settings["audio"]["volume"] != 99
            for headers in ({"Origin": "https://evil.example"}, {"Host": "evil.example"}):
                with pytest.raises(WSServerHandshakeError):
                    await http.ws_connect(base + "/api/ws", headers=headers)
    asyncio.run(go())


def test_the_signs_own_pages_and_tools_still_work(sign):
    async def go():
        async with running() as (http, base):
            async with http.get(base + "/") as r:
                assert r.status == 200 and "frame-ancestors 'none'" in r.headers["Content-Security-Policy"]
                assert r.headers["X-Frame-Options"] == "DENY"
            async with http.post(base + "/api/cmd", data='{"type":"volume","value":41}') as r:    # like the blockp command's curl
                assert r.status == 200 and sign.settings["audio"]["volume"] == 41
            async with http.post(base + "/api/cmd", headers={"Origin": base}, json={"type": "volume", "value": 42}) as r:
                assert r.status == 200 and sign.settings["audio"]["volume"] == 42
            async with http.ws_connect(base + "/api/ws", headers={"Origin": base}) as ws:
                assert (await ws.receive_json())["type"] == "state"
    asyncio.run(go())


def test_a_command_with_no_origin_only_works_on_the_pi(sign, phone):
    async def go():
        async with running() as (http, base):
            async with http.post(base + "/api/cmd", json={"type": "volume", "value": 99}) as r:
                assert r.status == 403
            with pytest.raises(WSServerHandshakeError):
                await http.ws_connect(base + "/api/ws")
            async with http.get(base + "/api/state") as r:                # opening a page sends no Origin
                assert r.status == 200
    asyncio.run(go())


BACKUP = {"blockp_backup": 1, "settings": {"name": "Restored"}, "videos": []}


@pytest.mark.parametrize("how", ["allow", "deny", "timeout"])
@pytest.mark.parametrize("what", ["wifi", "forget", "restore", "update"])
def test_big_actions_from_a_phone_wait_for_the_sign(sign, phone, monkeypatch, how, what):
    if how == "timeout":
        monkeypatch.setattr(sign, "APPROVAL_SECONDS", 0.2)

    async def update():
        sign.joined.append("update")
    monkeypatch.setattr(sign, "update_downloader", update)

    async def go():
        async with running() as (http, base):
            o = {"Origin": base}
            async with http.ws_connect(base + "/api/ws", headers=o) as ws:
                cmds = {"wifi": {"type": "wifi_connect", "ssid": "Home", "password": "hunter2secret"},
                        "forget": {"type": "wifi_forget", "name": "Home"}, "update": {"type": "update_downloader"}}
                done = lambda: bool(sign.joined) or sign.settings["name"] == "Restored"
                if what == "restore":
                    async with http.post(base + "/api/restore", headers=o, json=BACKUP) as r:
                        assert (await r.json())["waiting"] is True
                else:
                    await ws.send_json({"type": "cmd", "cmd": cmds[what]})
                    await drain(ws, lambda m: m["type"] == "asked")
                aid = sign.approval["id"]
                assert "hunter2secret" not in json.dumps(sign.public_state())
                # The phone can't answer its own question, by either road, whatever it claims to be
                for c in ({"type": "approve", "id": aid, "ok": True}, {"type": "approve", "id": aid, "ok": True, "local": True, "screen": 1}):
                    await ws.send_json({"type": "cmd", "cmd": c})
                    async with http.post(base + "/api/cmd?screen=1", headers={**o, "X-Forwarded-For": "127.0.0.1"}, json=c) as r:
                        assert r.status == 200
                await asyncio.sleep(0.05)
                assert sign.approval and not done()
                # A second question can't take the first one's place
                await ws.send_json({"type": "cmd", "cmd": {"type": "wifi_connect", "ssid": "Evil", "password": "12345678"}})
                await asyncio.sleep(0.05)
                assert sign.approval["id"] == aid
                await sign.command({"type": "approve", "id": "wrong", "ok": True}, local=True)
                assert sign.approval and not done()
                if how == "timeout":
                    await asyncio.sleep(0.3)
                else:
                    await sign.command({"type": "approve", "id": aid, "ok": how == "allow"}, local=True)
                    await asyncio.sleep(0.05)
                assert sign.approval is None and done() is (how == "allow")
                before = list(sign.joined)
                await sign.command({"type": "approve", "id": aid, "ok": True}, local=True)     # the same tap again does nothing
                await asyncio.sleep(0.05)
                assert sign.joined == before and done() is (how == "allow")
                if how == "deny":                                                               # and no nagging right after a no
                    await ws.send_json({"type": "cmd", "cmd": cmds.get(what, cmds["wifi"])})
                    await asyncio.sleep(0.05)
                    assert sign.approval is None and not done()
    asyncio.run(go())


def test_a_real_network_connection_is_a_phone(sign):
    """No pretending here: the same request from 127.0.0.1 acts at once, and from this computer's
    network address it has to ask."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))                   # no packet is sent; this just picks the interface
            lan = s.getsockname()[0]
        except OSError:
            pytest.skip("no network")

    async def go(host):
        async with running(host) as (http, base):
            async with http.post(base + "/api/restore", headers={"Origin": base}, json=BACKUP) as r:
                waiting = (await r.json())["waiting"]
            if sign._approval_timer:
                sign._approval_timer.cancel()
            return waiting, sign.settings["name"]
    assert asyncio.run(go(lan)) == (True, "Block P")
    sign.approval = None
    assert asyncio.run(go("127.0.0.1")) == (False, "Restored")


def test_on_the_sign_itself_nothing_is_asked(sign):
    async def go():
        await sign.command({"type": "wifi_connect", "ssid": "Home", "password": "x" * 8}, local=True)
        await asyncio.sleep(0.05)
        assert sign.joined == [("Home", "x" * 8)] and sign.approval is None
    asyncio.run(go())


def test_a_failing_action_leaves_the_sign_working(sign):
    async def go():
        async def boom():
            raise RuntimeError
        await sign.ask(False, "t", "x", boom)
        await sign.answer(sign.approval["id"], True)
        assert sign.approval is None
        assert await sign.ask(False, "t", "x", boom) == "asked"
        sign._approval_timer.cancel()
    asyncio.run(go())


JUNK = [None, True, -1, 0, 10 ** 30, 1.5, "", "x", "../../settings", "\x00", "a" * 5000, "😀" * 300, [], [1], [[]], {}, {"a": 1}, "<img src=x onerror=alert(1)>"]
TYPES = ["play_video", "play_videos", "play_album", "next", "prev", "ended", "pause", "seek", "stop", "progress", "brightness", "volume",
         "mute", "lights", "settings", "led_test", "preset_save", "preset_apply", "preset_rename", "preset_delete", "event_save",
         "event_enable", "event_delete", "sleep", "edit_video", "delete_video", "video_rotation", "delete_photo", "delete_album",
         "rename_album", "rename_photo", "create_album", "wifi_connect", "wifi_forget", "clear_download", "approve", "nonsense", None, 5, []]
FIELDS = ["id", "name", "new", "value", "on", "t", "patch", "event", "title", "year", "kind", "kinds", "seasons", "index", "photo", "ok",
          "position", "duration", "mode", "color", "speed", "brightness", "ssid", "password", "test", "lights"]


@pytest.mark.parametrize("seed", range(4))
def test_thousands_of_garbled_commands(sign, phone, seed, monkeypatch, tmp_path):
    """Random junk in every field of every command. Afterwards the sign still answers, its settings
    still load, and nothing outside the library was touched."""
    lib = tmp_path / "library"
    for name in ("LIBRARY", "VIDEOS", "PHOTOS", "CACHE"):
        monkeypatch.setattr(library, name, lib if name == "LIBRARY" else lib / name.lower())
        (lib if name == "LIBRARY" else lib / name.lower()).mkdir(parents=True, exist_ok=True)
    (tmp_path / "settings.json").write_text('{"keep": 1}')
    (lib / "videos" / "v1.mp4").write_bytes(b"x")
    (lib / "videos" / "v1.json").write_text(json.dumps({"id": "v1", "title": "Show", "video": "v1.mp4", "year": 2024}))
    monkeypatch.setattr(guard, "BURST", 10 ** 9)
    rnd = random.Random(seed)

    async def go():
        async with running() as (http, base):
            async with http.ws_connect(base + "/api/ws", headers={"Origin": base}) as ws:
                for _ in range(1500):
                    c = {"type": rnd.choice(TYPES), **{f: rnd.choice(JUNK + ["v1"]) for f in rnd.sample(FIELDS, 5)}}
                    if rnd.random() < 0.3:
                        c["patch"] = {k: rnd.choice(JUNK + [{s: rnd.choice(JUNK) for s in v}] if isinstance(v, dict) else JUNK)
                                      for k, v in S.DEFAULTS.items()}
                    await ws.send_json({"type": rnd.choice(["cmd", "cmd", "cmd", "watch_lights", 7]), "cmd": c})
                    if rnd.random() < 0.05:
                        await ws.send_str("".join(rnd.choices(string.printable, k=50)))
                        await ws.send_bytes(rnd.randbytes(50))
                await ws.send_json({"type": "cmd", "cmd": {"type": "volume", "value": 33}})
                await drain(ws, lambda m: m.get("state", {}).get("settings", {}).get("audio", {}).get("volume") == 33, 30)
            async with http.get(base + "/api/state") as r:
                st = json.loads(await r.text(), parse_constant=lambda c: pytest.fail(c))
        assert S._clean_lists(S._merge(S.DEFAULTS, st["settings"])) == st["settings"]       # all of it still valid
        sign.lights.link.sock = None
        for _ in range(3):
            sign.lights.frame(1 / 30) if hasattr(sign.lights, "frame") else None
        assert sign.joined == []                                                            # no Wi-Fi change got through
        library.scan()
    asyncio.run(go())
    assert (tmp_path / "settings.json").read_text() == '{"keep": 1}'
    if sign._approval_timer:
        sign._approval_timer.cancel()


def test_oversized_messages(sign, phone):
    async def go():
        async with running() as (http, base):
            o = {"Origin": base}

            async def endless():                                          # no length announced up front
                for _ in range(200):
                    yield b" " * 65536
            for path, size in (("/api/cmd", guard.MAX_JSON), ("/api/upload/check", guard.MAX_JSON)):
                async with http.post(base + path, headers=o, data=b" " * (size + 1)) as r:
                    assert r.status == 413
                try:
                    async with http.post(base + path, headers=o, data=endless()) as r:
                        assert r.status == 413
                except (ConnectionError, OSError):                        # or it hung up first
                    pass
            async with http.post(base + "/api/restore", headers=o, data=b" " * (guard.MAX_RESTORE + 1)) as r:
                assert r.status == 400
            async with http.ws_connect(base + "/api/ws", headers=o) as ws:
                await ws.send_str(json.dumps({"type": "cmd", "cmd": {"type": "x", "pad": "a" * guard.MAX_JSON}}))
                while (await asyncio.wait_for(ws.receive(), 3)).type == WSMsgType.TEXT:
                    pass
                assert ws.closed
            async with http.get(base + "/api/state") as r:
                assert r.status == 200
    asyncio.run(go())


def test_floods_and_too_many_phones(sign, phone, monkeypatch):
    monkeypatch.setattr(guard, "MAX_CLIENTS", 5)

    async def go():
        async with running() as (http, base):
            o = {"Origin": base}
            socks = [await http.ws_connect(base + "/api/ws", headers=o) for _ in range(5)]
            with pytest.raises(WSServerHandshakeError):
                await http.ws_connect(base + "/api/ws", headers=o)
            monkeypatch.setattr(guard, "is_local", lambda remote: True)     # the sign's own screen still gets in
            screen = await http.ws_connect(base + "/api/ws")
            for _ in range(guard.BURST * 2):
                try:
                    await socks[0].send_json({"type": "cmd", "cmd": {"type": "volume", "value": 1}})
                except ConnectionError:
                    break
            while not socks[0].closed:
                await asyncio.wait_for(socks[0].receive(), 5)
            assert socks[0].close_code == 1008 and not socks[1].closed and not screen.closed
            for s in [*socks, screen]:
                await s.close()
    asyncio.run(go())


@pytest.mark.parametrize("body", ["{}", "[]", "x", '{"blockp_backup":1,"settings":[]}', '{"blockp_backup":1,"videos":{}}',
                                  '{"blockp_backup":1,"videos":[5]}', json.dumps({"blockp_backup": 1, "videos": [{}] * 1001}), "\x00\xff"])
def test_bad_backups_never_reach_the_sign(sign, phone, body):
    async def go():
        async with running() as (http, base):
            async with http.post(base + "/api/restore", headers={"Origin": base}, data=body.encode("latin-1")) as r:
                assert r.status == 400 and (await r.json())["ok"] is False
            assert sign.approval is None
    asyncio.run(go())


def test_uploads(sign, phone, monkeypatch):
    monkeypatch.setattr(guard, "MAX_PHOTO", 1000)

    async def go():
        async with running() as (http, base):
            async def up(*files, album="Guard"):
                f = FormData(quote_fields=False)               # names go out exactly as written, dots and slashes too
                f.add_field("album", album)
                for name, data in files:
                    f.add_field("files", data, filename=name)
                async with http.post(base + "/api/upload", headers={"Origin": base}, data=f) as r:
                    return r.status, await r.json() if r.status == 200 else None
            buf = io.BytesIO()
            Image.new("RGB", (8, 8), "red").save(buf, "PNG")
            pic = buf.getvalue()
            assert len(pic) < 1000
            files = (("a.png", pic), ("run.sh", pic), ("fake.png", b"<script>"), ("cut.png", pic[:10]), ("../../../escape.png", pic))
            assert await up(*files) == (200, {"saved": 2, "skipped": 3})
            assert sorted(p.name for p in (library.PHOTOS / "Guard").iterdir()) == ["a.png", "escape.png"]
            assert (await up(("big.jpg", b"x" * 1001)))[0] == 413
            assert (await up(("a.png", pic), album="../../out"))[0] == 200
            assert not (library.PHOTOS.parent / "out").exists() and (library.PHOTOS / "out").exists()
            monkeypatch.setattr(server, "MIN_FREE", 1 << 60)
            assert (await up(("b.png", pic)))[0] == 507
            async with http.post(base + "/api/upload", headers={"Origin": base}, data=b"junk") as r:
                assert r.status == 400
    asyncio.run(go())


def test_a_stalled_upload_is_dropped(sign, phone, monkeypatch):
    monkeypatch.setattr(guard, "STALL_SECONDS", 0.2)

    async def go():
        async with running() as (http, base):
            port = int(base.rsplit(":", 1)[1])
            r, w = await asyncio.open_connection("127.0.0.1", port)
            w.write(f"POST /api/cmd HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nOrigin: {base}\r\nContent-Length: 100\r\n\r\n{{".encode())
            assert b"408" in await asyncio.wait_for(r.readline(), 3)
            w.close()
    asyncio.run(go())


def test_ids_cannot_be_paths(tmp_path, monkeypatch):
    monkeypatch.setattr(library, "VIDEOS", tmp_path / "videos")
    (tmp_path / "videos").mkdir()
    (tmp_path / "settings.json").write_text("{}")
    for bad in ("../settings", "..", ".", "", "/etc/passwd", "a/b", "a\\b", "a\0", None, 5, {}):
        for f in (lambda: library.edit_video(bad, "x"), lambda: library.delete_video(bad), lambda: library.set_rotation(bad, True)):
            with pytest.raises(ValueError):
                f()
    assert (tmp_path / "settings.json").read_text() == "{}"


def test_settings_only_take_values_that_fit():
    st = S.patch(S.DEFAULTS, {"lights": {"mode": "wave", "color": "#2a7bff", "speed": 2}, "schedule": {"off": "22:15"}})
    assert st["lights"]["mode"] == "wave" and st["lights"]["speed"] == 2 and st["schedule"]["off"] == "22:15"
    bad = {"lights": 5, "display": {"brightness": 0}, "audio": {"volume": True, "muted": 1}, "schedule": {"off": "25:00", "on": "07:00\n"},
           "playback": {"startup": "x", "slide_seconds": 0}, "screen": {"rotation": 90}, "name": "", "events": {}, "presets": "x",
           "shuffle": {"kinds": [[]], "seasons": ["2024"]}}
    assert S.patch(S.DEFAULTS, bad) == S.DEFAULTS
    for junk in (None, 5, [], "x"):
        assert S.patch(S.DEFAULTS, junk) == S.DEFAULTS
    ok = {"id": "p1", "name": "Game day", "lights": dict(S.DEFAULTS["lights"], mode="march")}
    ev = {"id": "e1", "time": "18:00", "days": [5], "action": {"type": "preset", "preset": "p1"}}
    st = S.patch(S.DEFAULTS, {"presets": [ok, ok, 5, {"id": 5}, {"id": "p2"}], "events": [ev, 5, {}, {"time": "18:00", "days": 5, "action": []}]})
    assert st["presets"] == [ok] and [e["id"] for e in st["events"]] == ["e1"]
    assert SCH.clean_event(dict(ev, days=None), [ok]) is None


def test_this_computer_is_named():
    assert guard.host_ok(socket.gethostname().split(".")[0] + ".local")
