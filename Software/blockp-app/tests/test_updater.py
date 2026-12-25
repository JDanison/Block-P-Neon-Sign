"""Changes sent as a file (updater.py): files that shouldn't get in, installs that go wrong, and power
cuts at every step. The install tests run the real server from the swapped folders."""
import json, os, shutil, socket, struct, subprocess, sys, tarfile, time, urllib.request
from pathlib import Path

import pytest

import updater as U
from change_files import SMALL, signers, tar

APP = Path(U.__file__).resolve().parent
linux = pytest.mark.skipif(sys.platform != "linux", reason="installs only happen on the Pi")


# ---------- files that shouldn't get in ----------
def test_a_good_file_is_read(m):
    d, start = m.read(m.make())
    assert d["title"] == "Gold" and start > 0
    assert m.read(m.make(key="spare"))[0]["number"] == 100


def test_who_signed_it(m):
    m.refused(m.make(key="stranger"), "made for this sign")
    m.refused(m.make(namespace="file"), "made for this sign")         # signed by John, but as something else
    good = m.make()
    n = len(U.MAGIC)
    size = struct.unpack(">I", good[n:n + 4])[0]
    for fake in (b"", b"x", b"-----BEGIN SSH SIGNATURE-----\n", b"-----BEGIN SSH SIGNATURE-----\nAAAA\n-----END SSH SIGNATURE-----\n"):
        m.refused(good[:n] + struct.pack(">I", len(fake)) + fake + good[n + 4 + size:])


def test_a_signature_from_another_file_doesnt_fit(m):
    a, b = m.make(title="One"), m.make(title="Two")
    n = len(U.MAGIC)

    def split(x):
        s = struct.unpack(">I", x[n:n + 4])[0]
        return x[:n + 4 + s], x[n + 4 + s:]
    m.refused(split(a)[0] + split(b)[1])


def test_every_part_is_protected_from_a_changed_byte(m):
    good = m.make()
    n = len(U.MAGIC) + 4
    end = n + struct.unpack(">I", good[n - 4:n])[0]                   # the signature is from n to end
    # Everything that decides what gets installed: the description and the app, and both lengths
    for i in [*range(0, n), *range(end, end + 4), *range(end + 4, len(good), 7), len(good) - 1]:
        bad = bytearray(good)
        bad[i] ^= 1
        m.refused(bytes(bad))
    # In the signature, line breaks may differ (ssh-keygen skips spaces of any kind) but no letter may
    for i in range(n + 32, end - 32, 5):
        if not good[i:i + 1].isspace():
            bad = bytearray(good)
            bad[i] = ord("A") if good[i] != ord("A") else ord("B")
            m.refused(bytes(bad))


def test_cut_off_or_added_to(m):
    good = m.make()
    for n in {0, 1, 15, 16, 17, 20, 60, len(good) // 2, len(good) - 1}:
        m.refused(good[:n])
    m.refused(good + b"\0")


def test_sizes_that_lie(m):
    for size in (0, 0xFFFFFFFF, U.MAX_SIGNATURE + 1):
        m.refused(U.MAGIC + struct.pack(">I", size) + b"x" * 5000)
    m.refused(m.make(size=5))
    m.refused(m.make(sha256="0" * 64))


def test_other_signs_and_old_changes(m):
    m.refused(m.make(sign="aaaa-bbbb"), "different sign")
    state = lambda **k: U.write(m.places.state, json.dumps(k).encode())
    state(status="installed", number=100, again=False)
    m.refused(m.make(number=99), "already has")
    m.refused(m.make(number=100), "already has")
    assert m.read(m.make(number=101))
    state(status="failed", number=100, again=True)                    # it can be tried again, an older one can't
    assert m.read(m.make(number=100))
    m.refused(m.make(number=99), "already has")


@pytest.mark.parametrize("bad", [
    dict(format=2), dict(sign="../etc"), dict(sign=None), dict(number=0), dict(number=-5), dict(number=True), dict(number=1.5),
    dict(number=2 ** 60), dict(title=""), dict(title="x" * 61), dict(title="a\nb"), dict(title=["x"]), dict(title="\u202egnp"),
    dict(text=""), dict(text="x" * 501), dict(features="gold"), dict(features=["Bad Name"]), dict(features=["../x"]),
    dict(features=[1]), dict(size="5"), dict(sha256="G" * 64)])
def test_descriptions_that_dont_fit(m, bad):
    m.refused(m.make(**bad))


@pytest.mark.parametrize("raw", [b"[]", b"null", b"{", b"\xff\xfe", b"[" * 9000, b'{"format":1}'])
def test_signed_but_not_a_description(m, raw):
    m.refused(m.make(raw=raw))


def test_a_sign_that_isnt_set_up(m):
    good = m.make()
    m.places.keys.unlink()
    m.refused(good, "isn’t set up")
    assert U.about(m.places)["ready"] is False


def test_only_the_spare_key_changes_the_keys(m):
    new = signers(m.keys["main2"], m.keys["spare"])
    m.refused(m.make(signers=new), "spare key")
    assert m.read(m.make(signers=new, key="spare"))
    line = new.splitlines()
    for bad in ("", line[0], line[1] + "\n" + line[0], new + line[0], new.replace(U.NAMESPACE, "x"), 5, None,
                new.replace(U.MAIN + " ", "* ", 1), line[0] + "\n" + line[0].replace(U.MAIN + " ", U.SPARE + " ", 1)):
        m.refused(m.make(signers=bad, key="spare"), "spare key")


@pytest.mark.skipif(sys.platform == "win32", reason="needs links")
def test_a_link_isnt_followed(m):
    (m.tmp / "real").write_bytes(m.make())
    (m.tmp / "link").symlink_to(m.tmp / "real")
    with pytest.raises(OSError):
        U.read_change(m.tmp / "link", m.places)


# ---------- unpacking ----------
def _special(name, kind, link=""):
    t = tarfile.TarInfo(name)
    t.type, t.linkname = kind, link
    return t


@pytest.mark.parametrize("name", ["../x", "/etc/x", "a/../../x", "a//b", "./x", "a/./b", "", ".hidden", "a\\b", "C:x", "x\n", "a" * 200,
                                  "/".join("abcdefghij"), "-rf"])
def test_names_that_reach_outside(tmp_path, name):
    f = tmp_path / "f"
    f.write_bytes(tar({**SMALL, name: b"x"}))
    with pytest.raises(U.Refused):
        U.unpack(f, 0, tmp_path / "out" )
    assert not (tmp_path / "x").exists()


@pytest.mark.parametrize("t", [_special("l", tarfile.SYMTYPE, "/etc/passwd"), _special("l", tarfile.LNKTYPE, "server.py"),
                               _special("d", tarfile.DIRTYPE), _special("f", tarfile.FIFOTYPE), _special("c", tarfile.CHRTYPE)])
def test_only_plain_files(tmp_path, t):
    f = tmp_path / "f"
    f.write_bytes(tar(SMALL, [t]))
    with pytest.raises(U.Refused):
        U.unpack(f, 0, tmp_path / "out")


def test_too_much_and_too_little(tmp_path, monkeypatch):
    def refused(data):
        shutil.rmtree(tmp_path / "out", ignore_errors=True)
        (tmp_path / "f").write_bytes(data)
        with pytest.raises(U.Refused):
            U.unpack(tmp_path / "f", 0, tmp_path / "out")
    refused(b"")
    refused(b"not a tar")
    refused(tar({**SMALL, "big": os.urandom(5000)})[:4000])
    refused(tar({k: v for k, v in SMALL.items() if k != "kiosk.sh"}))
    refused(tar({**SMALL, "ui": b"a file where a folder goes"}))
    monkeypatch.setattr(U, "MAX_UNPACKED", 1000)
    refused(tar({**SMALL, "big": b"\0" * 1001}))                       # packs down to almost nothing
    monkeypatch.setattr(U, "MAX_FILES", 5)
    refused(tar({**SMALL, "one": b"more"}))


# ---------- installing, with the real server ----------
class PowerCut(BaseException):
    """Not an Exception, so nothing in the installer can catch it and tidy up, as in a real power cut."""


class FakePi(U.Pi):
    """Runs the real server.py from the app folder in place of systemd, with a pretend screen."""
    def __init__(self, places):
        super().__init__(places)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.proc, self.lights, self.screen, self.units = None, True, False, 0
        self.packages = True

    def run(self, *cmd, timeout=60):
        assert cmd[0] == sys.executable, cmd                          # nothing else may touch this computer
        return super().run(*cmd, timeout=timeout)

    def stop(self):
        if self.proc:
            self.proc.terminate()
            self.proc.wait(10)
        self.proc = None

    def start(self):
        self.stop()
        env = dict(os.environ, BLOCKP_DATA=str(self.places.home), BLOCKP_LIBRARY=str(self.places.home / "library"),
                   BLOCKP_ROOT=str(self.places.root), BLOCKP_PORT=str(self.port), BLOCKP_LED_SOCK=str(self.places.home / "no.sock"))
        self.proc = subprocess.Popen([sys.executable, "server.py"], cwd=self.places.app, env=env,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def reload_units(self):
        self.units += 1

    def pid(self):
        return str(self.proc.pid) if self.proc and self.proc.poll() is None else "0"

    def lights_running(self):
        return self.lights

    def screen_running(self):
        return self.screen

    def reload_screen(self):
        pass

    def packages_ok(self, app):
        return self.packages

    def ask(self, path):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=3) as r:
                return json.loads(r.read())
        except (OSError, ValueError):
            return None

    def up(self):
        """The sign's state, once it has noticed that the installer finished."""
        for _ in range(100):
            if (s := self.ask("/api/state")) and s["change"]["status"] != "installing":
                return s
            time.sleep(0.1)


def real_app():
    skip = {"tests", "tools", "__pycache__", ".pytest_cache", "idle", "icons-src"}
    files = {p.relative_to(APP).as_posix(): p.read_bytes() for p in sorted(APP.rglob("*"))
             if p.is_file() and not skip & set(p.relative_to(APP).parts)}
    return files


REAL = real_app()


def version(n, **more):
    files = {**REAL, "server.py": REAL["server.py"].replace(b'VERSION = "0.1"', b'VERSION = "%d"' % n)}
    files.update({k.replace("__", "."): v for k, v in more.items()})
    return files


@pytest.fixture
def home(m, monkeypatch):
    for k, v in dict(START_SECONDS=8, SCREEN_SECONDS=4, WATCH_SECONDS=1.5).items():
        monkeypatch.setattr(U, k, v)
    p = m.places
    U.unpack(_file(m, tar(version(1))), 0, m.tmp / "first")
    p.app.rmdir()
    (m.tmp / "first").rename(p.app)
    (p.home / "library" / "videos").mkdir(parents=True)
    (p.home / "library" / "videos" / "keep.mp4").write_bytes(b"video")
    p.settings.write_text(json.dumps({"name": "Sam’s sign"}), encoding="utf-8")
    p.saved.mkdir(parents=True, exist_ok=True)
    m.pi = FakePi(p)
    m.pi.start()
    yield m
    m.pi.stop()


def _file(m, data):
    (m.tmp / "tar").write_bytes(data)
    return m.tmp / "tar"


def go(m, what="install", data=None):
    if data is not None:
        m.places.file.write_bytes(data)
    m.places.request.write_text(what)
    U.Installer(m.places, m.pi).run()


def running(m):
    s = m.pi.up()
    assert s, "the server isn't answering"
    return s["version"]


def clean(m, old=False):
    p = m.places
    left = sorted(x.name for x in p.home.glob("app*"))
    assert left == (["app", "app.previous"] if old else ["app"])
    assert not p.request.exists() and not p.file.exists() and not (p.saved / "change.blockp").exists()
    assert (p.home / "library" / "videos" / "keep.mp4").read_bytes() == b"video"
    assert json.loads(p.settings.read_text(encoding="utf-8"))["name"] == "Sam’s sign"


@linux
def test_install_then_undo_then_install_again(home):
    m = home
    mics = m.places.root / "etc/udev/rules.d/72-blockp-no-microphone.rules"
    U.write(mics, b"no microphones")                                  # set up by deploy.py; changes must never undo it
    good = m.make(tar(version(2, new_file__txt=b"x")), features=["gold_button"])
    go(m, data=good)
    s = m.pi.up()
    assert s["version"] == "2" and s["change"]["status"] == "installed" and s["change"]["undo"]
    assert s["change"]["features"] == ["gold_button"] and s["change"]["title"] == "Gold"
    clean(m, old=True)
    assert (m.places.root / "usr/local/lib/blockp/updater.py").read_bytes() == REAL["updater.py"]
    m.refused(good, "already has")
    go(m, "undo")
    s = m.pi.up()
    assert s["version"] == "1" and s["change"]["status"] == "undone" and not s["change"]["undo"] and s["change"]["features"] == []
    clean(m)
    go(m, data=good)
    assert running(m) == "2"
    go(m, data=m.make(tar(version(3)), number=200))
    assert running(m) == "3"
    clean(m, old=True)
    go(m, "undo")
    assert running(m) == "2"
    go(m, "undo")                                                     # only one step back is kept
    assert running(m) == "2" and U.about(m.places)["message"] == "There’s nothing to undo"
    assert mics.read_bytes() == b"no microphones"


BROKEN = {
    "stops at once": b"raise SystemExit(1)\n",
    "never answers": b"import time\ntime.sleep(99)\n",
    "stops after a while": REAL["server.py"].replace(
        b"async def on_startup(app):", b"async def on_startup(app):\n    asyncio.get_running_loop().call_later(1.5, os._exit, 1)"),
    "wrecks the settings first": b"import os, pathlib\npathlib.Path(os.environ['BLOCKP_DATA'], 'settings.json').write_text('{}')\n",
    "doesn't parse": b"def (:\n",
}


@linux
@pytest.mark.parametrize("how", BROKEN)
def test_a_version_that_doesnt_work_goes_back(home, monkeypatch, how):
    monkeypatch.setattr(U, "START_SECONDS", 3)
    m = home
    bad = m.make(tar(version(2, server__py=BROKEN[how])))
    go(m, data=bad)
    note = U.about(m.places)                                          # one that doesn't parse never restarts the server
    assert running(m) == "1" and note["status"] == "failed" and note["message"] and not note["undo"]
    clean(m)
    assert m.read(m.make(number=101))                                 # a corrected one is welcome


@linux
def test_a_page_that_doesnt_open_on_the_sign_goes_back(home):
    m = home
    m.pi.screen = True                                                # a screen is on, but never says it's ready
    go(m, data=m.make(tar(version(2, ui__core__js=b"syntax error("))))
    assert running(m) == "1" and U.about(m.places)["status"] == "failed"
    clean(m)


@linux
def test_lights_that_stop_go_back(home, monkeypatch):
    m = home
    answers = iter([True])
    monkeypatch.setattr(m.pi, "lights_running", lambda: next(answers, False))
    go(m, data=m.make(tar(version(2))))
    assert running(m) == "1"


@linux
def test_a_failed_change_keeps_the_undo_from_the_one_before(home):
    m = home
    go(m, data=m.make(tar(version(2))))
    go(m, data=m.make(tar(version(3, server__py=BROKEN["stops at once"])), number=101))
    s = m.pi.up()
    assert s["version"] == "2" and s["change"]["undo"]
    clean(m, old=True)
    go(m, "undo")
    assert running(m) == "1"


@linux
def test_missing_packages_and_a_full_card(home, monkeypatch):
    m = home
    before = m.pi.pid()
    m.pi.packages = False
    go(m, data=m.make(tar(version(2))))
    assert "needs a part" in U.about(m.places)["message"]
    m.pi.packages = True
    monkeypatch.setattr(U, "MIN_FREE", 1 << 60)
    go(m, data=m.make(tar(version(2))))
    assert "space" in U.about(m.places)["message"]
    assert m.pi.pid() == before                                       # the sign never even restarted
    clean(m)


@linux
def test_requests_the_server_shouldnt_be_able_to_make(home):
    m = home
    before = m.pi.pid()
    for what, data in [("install", None), ("install", b"junk"), ("install", m.make(key="stranger")), ("undo", None),
                       ("rm -rf /", None), ("", None)]:
        go(m, what, data)
        assert m.pi.pid() == before
        clean(m)
    secret = m.tmp / "secret"
    secret.write_text("secret")
    m.places.file.symlink_to(secret)                                  # a link to a file only root can read
    go(m)
    assert m.pi.pid() == before and secret.read_text() == "secret"
    os.mkfifo(m.places.file)                                          # and one that would hang it
    go(m)
    assert m.pi.pid() == before


@linux
def test_a_server_that_keeps_stopping_isnt_waited_for(home, monkeypatch):
    m, n = home, iter(range(1, 999))
    monkeypatch.setattr(U, "START_SECONDS", 60)
    monkeypatch.setattr(m.pi, "pid", lambda: str(next(n)))            # systemd starts it again each time
    begin = time.monotonic()
    go(m, data=m.make(tar(version(2, server__py=BROKEN["stops at once"]))))
    assert running(m) == "1" and time.monotonic() - begin < 20


@linux
def test_killed_then_run_again_with_no_request(home, monkeypatch):
    """systemd starts the installer again if it was killed along with its recovery step."""
    m = home
    with monkeypatch.context() as mp:
        mp.setattr(U.Installer, "_watch", lambda *a: (_ for _ in ()).throw(PowerCut()))
        with pytest.raises(PowerCut):
            go(m, data=m.make(tar(version(2))))
    assert U.about(m.places)["status"] == "installing"
    U.Installer(m.places, m.pi).run()
    assert running(m) == "1" and U.about(m.places)["status"] == "failed"
    clean(m)


@linux
def test_an_installer_that_cant_run_never_replaces_the_one_that_works(home):
    m = home
    own = m.places.root / "usr/local/lib/blockp/updater.py"
    U.write(own, b"works")
    broken = REAL["updater.py"].replace(b'return print("yes")', b"raise SystemExit(3)")
    go(m, data=m.make(tar(version(2, updater__py=broken))))
    assert running(m) == "2" and own.read_bytes() == b"works"


@linux
def test_the_spare_key_replaces_a_stolen_one(home):
    m = home
    new = signers(m.keys["main2"], m.keys["spare"])
    go(m, data=m.make(tar(version(2)), key="spare", signers=new))
    assert running(m) == "2"
    m.refused(m.make(number=500), "made for this sign")
    assert m.read(m.make(number=500, key="main2"))


# ----- power cuts -----
CUTTABLE = ["os.rename", "os.replace", "os.sync", "exchange", "shutil.rmtree"]


def _cut_after(monkeypatch, n):
    """The power goes out just before the nth step that changes anything on the card."""
    left = [n]

    def wrap(real):
        def step(*a, **k):
            left[0] -= 1
            if left[0] < 0:
                raise PowerCut()
            return real(*a, **k)
        return step
    for name in CUTTABLE:
        mod, _, attr = name.rpartition(".")
        where = getattr(U, mod) if mod else U
        monkeypatch.setattr(where, attr, wrap(getattr(where, attr)))
    return left


def _cuts(m, monkeypatch, request, good, before, after):
    """Cut the power before every step of a request in turn, then once more during the recovery."""
    n, was = 0, U.about(m.places)["status"]
    while True:
        kept = m.tmp / "kept"
        shutil.rmtree(kept, ignore_errors=True)
        m.pi.stop()
        shutil.copytree(m.places.home, kept / "home", symlinks=True)
        shutil.copytree(m.places.saved, kept / "saved", symlinks=True)
        m.pi.start()
        m.pi.up()
        finished = False
        with monkeypatch.context() as mp:
            _cut_after(mp, n)
            try:
                go(m, request, good)
                finished = True
            except PowerCut:
                pass
        m.pi.stop()
        for again in range(3):                                        # cut during recovery too, then let it finish
            with monkeypatch.context() as mp:
                if again < 2:
                    _cut_after(mp, again * 2)
                try:
                    U.Installer(m.places, m.pi).recover(starting=True)
                except PowerCut:
                    pass
        assert (m.places.app / "server.py").is_file(), n              # there's always an app to start
        m.pi.start()
        v = running(m)
        assert not (m.places.saved / "change.blockp").exists(), n
        s = U.about(m.places)
        # The version running has to be the one the note says: an unproven one never stays by accident
        assert v == (after if s["status"] in ("installed", "undone") and s["status"] != was else before), (n, v, s)
        assert s["status"] != "installing" and not (m.places.home / "app.incoming").exists() and not (m.places.home / "app.update").exists()
        assert json.loads(m.places.settings.read_text(encoding="utf-8"))["name"] == "Sam’s sign"
        if finished:
            assert v == after
            return n
        m.pi.stop()
        for d, name in ((m.places.home, "home"), (m.places.saved, "saved")):
            shutil.rmtree(d)
            shutil.copytree(kept / name, d, symlinks=True)
        m.pi.start()
        n += 1


@linux
def test_power_cut_at_every_step_of_an_install(home, monkeypatch):
    monkeypatch.setattr(U, "WATCH_SECONDS", 0.2)
    assert _cuts(home, monkeypatch, "install", home.make(tar(version(2))), "1", "2") > 12


@linux
def test_power_cut_at_every_step_of_an_undo(home, monkeypatch):
    monkeypatch.setattr(U, "WATCH_SECONDS", 0.2)
    go(home, data=home.make(tar(version(2))))
    assert _cuts(home, monkeypatch, "undo", None, "2", "1") > 8


@linux
def test_a_tap_from_before_a_power_cut_doesnt_count(home):
    m = home
    m.places.file.write_bytes(m.make(tar(version(2))))
    m.places.request.write_text("install")
    U.Installer(m.places, m.pi).recover(starting=True)
    assert not m.places.request.exists() and running(m) == "1"
