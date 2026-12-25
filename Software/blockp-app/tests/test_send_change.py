"""send_change.py, which makes the files on the person's own computer, and the sign's side of receiving
one over the network (what's inside the files is test_updater.py's job)."""
import asyncio, json, subprocess, sys
from pathlib import Path

import pytest
from aiohttp.test_utils import TestClient, TestServer

import updater as U
from change_files import SIGN, signers

sys.path.insert(0, str(Path(U.__file__).resolve().parent.parent))
import send_change as T


@pytest.fixture
def desk(tmp_path, keys, monkeypatch):
    """A computer with keys (without passphrases, so nothing asks) and one sign added."""
    home = tmp_path / "dot"
    home.mkdir()
    for name, value in dict(HOME=home, OUT=tmp_path / "out", KEY=keys["main"], SPARE_KEY=keys["spare"],
                            SIGNERS=home / "signers", SIGNS=home / "signs.json").items():
        monkeypatch.setattr(T, name, value)
    (home / "signers").write_text(signers(keys["main"], keys["spare"]), newline="\n")
    monkeypatch.setattr(T, "app_files", lambda: lambda rel: True)      # the real one needs a clean checkout
    T.add("Sam", SIGN.upper() + " ")
    return tmp_path


def test_what_it_makes_the_sign_accepts(desk, m, capsys):
    out = T.make("Sam", "Game day", "Gold “lights” before é games.", key=T.KEY, tests=False)
    d, start = U.read_change(out, m.places)
    assert d["text"] == "Gold “lights” before é games." and d["sign"] == SIGN
    U.unpack(out, start, desk / "app")
    app = Path(U.__file__).resolve().parent
    assert (desk / "app" / "server.py").read_bytes() == (app / "server.py").read_bytes()
    assert (desk / "app" / "pi-setup" / "blockp").is_file() and not (desk / "app" / "tests").exists()
    assert b"\r" not in (desk / "app" / "kiosk.sh").read_bytes() + (desk / "app" / "blockp-update.path").read_bytes()
    second = T.make("Sam", "Again", "More.", key=T.KEY, tests=False)   # made in the same second: still newer
    assert U.read_change(second, m.places)[0]["number"] > d["number"]
    T.check(second)
    assert "for Sam" in capsys.readouterr().out
    data = bytearray(second.read_bytes())
    data[-5] ^= 1
    second.write_bytes(bytes(data))
    with pytest.raises(SystemExit):
        T.check(second)


def test_mistakes_stop_it_before_a_file_is_made(desk, keys):
    for name, title, text, more in [("Alex", "T", "x", {}), ("Sam", "", "x", {}), ("Sam", "x" * 61, "x", {}), ("Sam", "T", "", {}),
                                    ("Sam", "T", "two\nlines", {}), ("Sam", "T", "x", dict(features=["no_such_feature"])),
                                    ("Sam", "T", "x", dict(features=["Bad'"])), ("Sam", "T", "x", dict(key=keys["stranger"]))]:
        with pytest.raises(SystemExit):
            T.make(name, title, text, **{"key": T.KEY, "tests": False, **more})
    assert not T.OUT.exists() and T.signs()["Sam"]["number"] == 0
    for bad in ("7k2m", "7k2m-9qx1", "7k2m_9qxp", ""):
        with pytest.raises(SystemExit):
            T.add("Alex", bad)
    with pytest.raises(SystemExit):
        T.add("Sam", "aaaa-bbbb")                                      # would send Sam's changes to another sign


def test_features_add_up_and_can_be_dropped(desk, m):
    read = lambda f: U.read_change(f, m.places)[0]["features"]
    assert read(T.make("Sam", "T", "x", features=["volume"], key=T.KEY, tests=False)) == ["volume"]      # any quoted word will do here
    assert read(T.make("Sam", "T", "x", features=["idle"], key=T.KEY, tests=False)) == ["idle", "volume"]
    assert read(T.make("Sam", "T", "x", drop=["volume"], key=T.KEY, tests=False)) == ["idle"]


def test_only_committed_files_go_in(tmp_path, monkeypatch):
    git = lambda *a: subprocess.run(["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@example.com", *a],
                                    check=True, capture_output=True)
    (tmp_path / "blockp-app").mkdir()
    (tmp_path / "blockp-app" / "server.py").write_text("a")
    monkeypatch.setattr(T, "HERE", tmp_path)
    with pytest.raises(SystemExit):
        T.app_files()                                                  # not a repository at all
    git("init", "-q")
    git("add", "."), git("commit", "-q", "-m", "x")
    keep = T.app_files()
    assert keep("server.py") and not keep("notes about Sam.txt")
    for change in ("blockp-app/notes about Sam.txt", "blockp-app/server.py"):
        (tmp_path / change).write_text("private")
        with pytest.raises(SystemExit):
            T.app_files()
        git("stash", "-u")


@pytest.mark.skipif(sys.platform == "win32", reason="answers ssh-keygen's questions with a shell script")
def test_keys_need_a_passphrase(tmp_path, monkeypatch):
    home = tmp_path / "keys"
    for name, value in dict(HOME=home, KEY=home / "key", SPARE_KEY=home / "spare-key", SIGNERS=home / "signers").items():
        monkeypatch.setattr(T, name, value)
    ask = tmp_path / "ask"
    monkeypatch.setenv("SSH_ASKPASS", str(ask))
    monkeypatch.setenv("SSH_ASKPASS_REQUIRE", "force")

    def answer(text):
        ask.write_text(f"#!/bin/sh\necho '{text}'\n")
        ask.chmod(0o755)
    answer("")
    with pytest.raises(SystemExit):
        T.make_keys()
    assert not list(home.iterdir())
    answer("correct horse")
    T.make_keys()
    assert U.check_signers((home / "signers").read_text()) and (home / "key").stat().st_mode & 0o077 == 0
    raw = b"{}"
    assert U.signed_by(raw, T.sign_bytes(raw, home / "key"), home / "signers") == U.MAIN
    assert U.signed_by(raw, T.sign_bytes(raw, home / "spare-key"), home / "signers") == U.SPARE
    answer("wrong")
    with pytest.raises(SystemExit):
        T.sign_bytes(raw, home / "key")
    before = (home / "key").read_bytes()
    with pytest.raises(SystemExit):
        T.make_keys()                                                  # never replaces keys that signs already trust
    assert (home / "key").read_bytes() == before


# ---------- the sign's side ----------
@pytest.fixture
def web(live_sign, m, monkeypatch):
    """run(test) with the server up; `phone` makes requests look like they come from the network."""
    import server
    from aiohttp import web as aioweb
    monkeypatch.setattr(server, "CHANGES", m.places)
    monkeypatch.setattr(server, "change_lock", asyncio.Lock())
    live_sign.change = U.about(m.places)
    monkeypatch.setattr(aioweb.BaseRequest, "remote", "192.168.4.30")
    monkeypatch.setattr(live_sign, "CHANGE_POLL", 0.02)

    def run(test):
        async def main():
            app = aioweb.Application(client_max_size=300 * 1024 * 1024, middlewares=[server.guard.middleware])
            app.router.add_post("/api/change", server.api_change)
            app.router.add_get("/api/update", server.api_update)
            async with TestClient(TestServer(app)) as c:
                me = {"Origin": f"http://{c.host}:{c.port}"}
                await test(lambda data, headers=me: c.post("/api/change", data=data, headers=headers), c)
        asyncio.run(main())
    run.sign, run.m, run.server = live_sign, m, server
    return run


def test_upload_waits_for_a_tap_then_asks_the_installer(web):
    p, sign = web.m.places, web.sign

    async def go(post, c):
        r = await (await post(web.m.make())).json()
        assert r["ok"] and r["waiting"] and "Gold" in sign.approval["title"]
        assert not p.request.exists() and not p.file.exists()          # nothing happens before the tap
        assert (await post(web.m.make())).status == 409                 # and a second file can't slip in under it
        await sign.answer(sign.approval["id"], True)
        assert p.request.read_text() == "install" and p.file.read_bytes().startswith(U.MAGIC)
        assert sign.change["status"] == "installing"
        assert (await post(web.m.make())).status == 409
        p.request.unlink()
        U.write(p.state, json.dumps({"status": "failed", "message": "No luck", "at": 1}).encode())
        await asyncio.wait_for(sign._change_task, 2)
        assert sign.change["message"] == "No luck"
    web(go)


def test_not_allowed_or_not_answered(web):
    async def go(post, c):
        await post(web.m.make())
        await web.sign.answer(web.sign.approval["id"], False)
        assert not web.m.places.request.exists()
        web.sign._approval_quiet = 0
        await post(web.m.make())
        await web.sign.answer(web.sign.approval["id"], None)
        assert not web.m.places.request.exists() and web.sign.change["status"] is None
        assert len(list(web.m.places.inbox.iterdir())) <= 1            # leftovers don't pile up
    web(go)


def test_uploads_that_shouldnt_get_in(web, monkeypatch):
    async def go(post, c):
        assert (await post(web.m.make(), {"Origin": "http://evil.example"})).status == 403
        assert (await post(web.m.make(), {})).status == 403
        for data in (b"", b"junk", b"\0" * 100000, web.m.make(key="stranger"), web.m.make(sign="aaaa-bbbb")):
            r = await post(data)
            assert r.status == 400 and (await r.json())["error"]
        monkeypatch.setattr(U, "MAX_FILE", 1000)
        assert (await post(b"x" * 2000)).status == 413

        async def endless():                                           # no length given up front
            while True:
                yield b"x" * 500
        try:
            assert (await post(endless())).status == 413
        except (OSError, RuntimeError, web.server.web.HTTPException):
            pass                                                        # the sign hung up on it, which is fine too
        assert web.sign.approval is None and not list(web.m.places.inbox.iterdir())
        assert (await c.get("/api/update")).status == 404               # only for programs on the Pi
    web(go)


def test_not_while_the_sign_is_busy(web):
    async def go(post, c):
        web.sign.downloads["x"] = {"status": "downloading"}
        assert (await post(web.m.make())).status == 409
        web.sign.downloads["x"]["status"] = "failed"
        assert (await post(web.m.make())).status == 200
        web.sign.downloads["y"] = {"status": "waiting"}                 # started between the upload and the tap
        await web.sign.answer(web.sign.approval["id"], True)
        assert not web.m.places.request.exists()
    web(go)


def test_undo_needs_something_to_undo_and_a_tap(web):
    async def go(post, c):
        await web.sign.command({"type": "undo_change"})
        assert web.sign.approval is None
        web.m.places.old.mkdir()
        web.sign.change = U.about(web.m.places)
        await web.sign.command({"type": "undo_change"})
        assert not web.m.places.request.exists()
        await web.sign.answer(web.sign.approval["id"], True)
        assert web.m.places.request.read_text() == "undo"
    web(go)


def test_no_installer_on_this_sign(web, monkeypatch):
    monkeypatch.setattr(web.sign, "CHANGE_WAIT", 0.1)

    async def go(post, c):
        await post(web.m.make())
        await web.sign.answer(web.sign.approval["id"], True)
        await asyncio.wait_for(web.sign._change_task, 2)
        assert web.sign.change["status"] == "failed" and not web.m.places.request.exists()   # it can't run hours later
    web(go)


def test_state_works_on_a_sign_with_nothing_set_up(live_sign):
    assert live_sign.public_state()["change"]["ready"] is False
