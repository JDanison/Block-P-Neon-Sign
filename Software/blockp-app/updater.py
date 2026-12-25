#!/usr/bin/env python3
"""Installs a change sent as a file, and puts the old version back if anything goes wrong.

The person who made the sign builds the file with send_change.py on their own computer and signs it
with a key only they have. Every sign holds just the matching public keys, which can check a file but
not make one. The file names the one sign it's for and carries a number that only goes up, so it can't
be used on another sign or to bring back an old version. The sign never looks for changes by itself.

This module has two users:
  server.py          reads a file someone uploaded, to refuse a bad one and say what a good one does.
  blockp-update      runs it as root (systemd), from its own copy in /usr/local/lib/blockp, after a
                     tap on the sign. It trusts nothing the server said and checks the file again.
It runs outside the sign's app because an app that won't start can't undo itself. Standard library
only: it has to work whatever happened to the app's own packages.

How an install survives a power cut: the new version is unpacked beside the old one, a note of what's
about to happen is saved, and then the two folders swap names in one step that either happened or
didn't. Until the new version has proved itself, that note says so, and the next start swaps back.

The file: MAGIC, then the signature and the description (each with its length in front), then the app
as a .tar.xz. The signature covers the description, and the description holds the app's SHA-256, so
nothing is unpacked or even read as JSON until the signature is right."""
import ctypes, hashlib, json, lzma, os, re, shutil, stat, struct, subprocess, sys, tarfile, tempfile, time, urllib.request
from pathlib import Path, PurePosixPath

MAGIC = b"BLOCKP CHANGE 1\n"
NAMESPACE = "blockp-update"                      # a signature made for anything else doesn't count
MAIN, SPARE = "blockp", "blockp-spare"           # the two keys a sign trusts
MAX_FILE = 60 * 1024 * 1024
MAX_SIGNATURE, MAX_DESCRIPTION = 4096, 16384
MAX_FILES, MAX_UNPACKED = 3000, 200 * 1024 * 1024
MIN_FREE = 300 * 1024 * 1024                     # never fill the card
MUST_HAVE = ("server.py", "updater.py", "requirements.txt", "kiosk.sh", "ui/index.html")
EXECUTABLE = ("kiosk.sh", "pi-setup/blockp")

START_SECONDS, SCREEN_SECONDS, WATCH_SECONDS = 60, 90, 90   # what a new version gets to prove itself

SIGNER = re.compile(rf'({MAIN}|{SPARE}) namespaces="{NAMESPACE}" ssh-ed25519 [A-Za-z0-9+/=]{{60,80}}')
FEATURE = re.compile(r"[a-z][a-z0-9_]{0,39}")
SIGN_ID = re.compile(r"[a-z2-9]{4}-[a-z2-9]{4}")
PART = re.compile(r"[A-Za-z0-9_][A-Za-z0-9 _.+-]{0,99}")     # one folder or file name

# Files that live outside the app's folder. Only ever added or replaced, never removed, so going back
# to an older version can't take away something the sign relies on.
SYSTEM_FILES = {
    "blockp.service": "etc/systemd/system/blockp.service",
    "blockp-leds.service": "etc/systemd/system/blockp-leds.service",
    "dnsmasq-setup.conf": "etc/NetworkManager/dnsmasq-shared.d/blockp.conf",
    "pi-setup/blockp": "usr/local/bin/blockp",
}
# The installer itself, replaced only once the version that brought it has proved itself
OWN_FILES = {
    "blockp-update.service": "etc/systemd/system/blockp-update.service",
    "blockp-update.path": "etc/systemd/system/blockp-update.path",
    "blockp-update-boot.service": "etc/systemd/system/blockp-update-boot.service",
    "updater.py": "usr/local/lib/blockp/updater.py",
}


class Refused(Exception):
    """Why a file can't be used, in words for the person who chose it."""


class Broken(Exception):
    """A new version that didn't prove itself."""


# ---------- where things are ----------
class Places:
    """`root` and `home` differ only in tests."""
    def __init__(self, root=None, home=None):
        self.root = Path(root or os.environ.get("BLOCKP_ROOT", "/"))
        self.home = Path(home or os.environ.get("BLOCKP_DATA", "/home/pi/blockp"))
        self.keys, self.sign_id = self.root / "etc/blockp/signers", self.root / "etc/blockp/sign-id"
        self.saved = self.root / "var/lib/blockp"            # the installer's own notes, root only
        self.state = self.saved / "update.json"
        self.app = self.home / "app"
        self.unpack, self.new, self.old = (self.home / f"app.{n}" for n in ("incoming", "update", "previous"))
        self.inbox = self.home / "updates"                   # where the server leaves a file and a request
        self.file, self.request = self.inbox / "ready.blockp", self.inbox / "request"
        self.settings = self.home / "settings.json"
        self.settings_before = self.home / "settings.json.before-change"


def write(path, data, mode=0o644):
    """Replace a file so that a power cut leaves either the old one or the new one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".new-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except OSError:
        Path(tmp).unlink(missing_ok=True)
        raise


def read_json(path) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def about(places) -> dict:
    """What the sign's page shows. Readable by the server, which can't change any of it."""
    s, now = read_json(places.state), read_json(places.app / "change.json")
    try:
        sign = places.sign_id.read_text(encoding="ascii").strip()
    except (OSError, ValueError):
        sign = None
    status = s.get("status")
    return {"sign": sign, "ready": bool(sign) and places.keys.is_file(), "status": status, "message": s.get("message"),
            "title": now.get("title"), "undo": status != "installing" and places.old.is_dir(),
            "features": [f for f in now.get("features") or [] if isinstance(f, str)]}


# ---------- the file ----------
def pack(description: bytes, signature: bytes, app: bytes) -> bytes:
    return b"".join([MAGIC, struct.pack(">I", len(signature)), signature, struct.pack(">I", len(description)), description, app])


def signed_by(description: bytes, signature: bytes, keys: Path):
    """Which of the sign's keys made this signature, or None. OpenSSH does the checking."""
    if not signature.startswith(b"-----BEGIN SSH SIGNATURE-----"):
        return None
    with tempfile.TemporaryDirectory(prefix="blockp-") as d:
        sig = Path(d) / "sig"
        sig.write_bytes(signature)
        for who in (MAIN, SPARE):
            r = subprocess.run(["ssh-keygen", "-Y", "verify", "-f", str(keys), "-I", who, "-n", NAMESPACE, "-s", str(sig)],
                               input=description, capture_output=True, timeout=20)
            if r.returncode == 0:
                return who
    return None


def _words(value, limit) -> bool:
    return isinstance(value, str) and 0 < len(value.strip()) and len(value) <= limit and value.isprintable()


def check_description(d) -> bool:
    return (isinstance(d, dict) and d.get("format") == 1
            and isinstance(d.get("sign"), str) and SIGN_ID.fullmatch(d["sign"]) is not None
            and type(d.get("number")) is int and 0 < d["number"] < 2 ** 53
            and _words(d.get("title"), 60) and _words(d.get("text"), 500)
            and isinstance(d.get("features"), list) and len(d["features"]) <= 50
            and all(isinstance(f, str) and FEATURE.fullmatch(f) for f in d["features"])
            and type(d.get("size")) is int and 0 < d["size"] <= MAX_FILE
            and isinstance(d.get("sha256"), str) and re.fullmatch(r"[0-9a-f]{64}", d["sha256"]) is not None)


def check_signers(text) -> bool:
    """A new list of keys has to hold one main key and one spare, and they can't be the same key."""
    lines = text.splitlines() if isinstance(text, str) else []
    return (len(lines) == 2 and all(SIGNER.fullmatch(x) for x in lines)
            and [x.split()[0] for x in lines] == [MAIN, SPARE] and lines[0].split()[-1] != lines[1].split()[-1])


def read_change(path, places) -> tuple[dict, int]:
    """The description of a signed file, and where the app starts in it. Raises Refused."""
    not_ours = Refused("That isn’t a file made for this sign, or it was damaged on the way. Ask for it again")
    try:
        sign = places.sign_id.read_text(encoding="ascii").strip()
        places.keys.stat()
    except (OSError, ValueError):
        raise Refused("This sign isn’t set up to take changes yet")
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0))
    with os.fdopen(fd, "rb") as f:
        info = os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_FILE or f.read(len(MAGIC)) != MAGIC:
            raise not_ours

        def block(limit):
            head = f.read(4)
            size = struct.unpack(">I", head)[0] if len(head) == 4 else 0
            data = f.read(size) if 0 < size <= limit else b""
            if not data or len(data) != size:
                raise not_ours
            return data
        signature, description = block(MAX_SIGNATURE), block(MAX_DESCRIPTION)
        who = signed_by(description, signature, places.keys)
        if not who:
            raise not_ours
        try:
            d = json.loads(description)
        except (ValueError, RecursionError):
            raise not_ours
        if not check_description(d):
            raise Refused("This file is newer than the sign can read. Ask for one made for this sign")
        start, digest = f.tell(), hashlib.sha256()
        if info.st_size - start != d["size"]:
            raise not_ours
        while chunk := f.read(1 << 20):
            digest.update(chunk)
        if digest.hexdigest() != d["sha256"]:
            raise not_ours
    if d["sign"] != sign:
        raise Refused("That file is for a different sign")
    if "signers" in d and (who != SPARE or not check_signers(d["signers"])):
        raise Refused("Only the spare key can change which keys the sign trusts")
    state = read_json(places.state)
    last = state.get("number", 0)
    # A change that failed or was undone can be tried again, but nothing older than the newest one
    if d["number"] < last or (d["number"] == last and not state.get("again")):
        raise Refused("This sign already has that change, or a newer one")
    return d, start


def unpack(path, start, dest: Path, owner=None):
    """Unpack the app into a new folder. The file is signed, but a mistake while making one mustn't be
    able to write outside this folder or fill the card either."""
    bad = Refused("That file is damaged inside. Ask for it again")
    dest.mkdir(mode=0o755)
    count = total = 0
    try:
        with open(path, "rb") as f:
            f.seek(start)
            with tarfile.open(fileobj=f, mode="r|xz") as tar:
                for m in tar:
                    parts = PurePosixPath(m.name).parts
                    count, total = count + 1, total + m.size
                    if (not m.isreg() or count > MAX_FILES or total > MAX_UNPACKED or not 0 < len(parts) <= 8
                            or m.name != "/".join(parts) or not all(PART.fullmatch(p) for p in parts)):
                        raise bad
                    to = dest.joinpath(*parts)
                    if to.exists():                        # the same name twice, or a file where a folder is
                        raise bad
                    to.parent.mkdir(parents=True, exist_ok=True)
                    with open(to, "xb") as out:
                        shutil.copyfileobj(tar.extractfile(m), out)
                    os.chmod(to, 0o755 if m.name in EXECUTABLE else 0o644)
    except (tarfile.TarError, lzma.LZMAError, EOFError, ValueError, FileExistsError, NotADirectoryError, IsADirectoryError) as e:
        raise bad from e
    if any(not (dest / n).is_file() for n in MUST_HAVE):
        raise bad
    if owner is not None:
        for p in [dest, *dest.rglob("*")]:
            os.chown(p, owner, owner, follow_symlinks=False)


# ---------- the Pi ----------
def exchange(a: Path, b: Path):
    """Swap two folders in a single step (Linux renameat2), so there's never a moment with no app."""
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.renameat2(-100, os.fsencode(a), -100, os.fsencode(b), 2) != 0:
        n = ctypes.get_errno()
        raise OSError(n, os.strerror(n), str(a))


class Pi:
    """What the installer asks of the system. Tests swap in one that starts the real server."""
    def __init__(self, places):
        self.places = places
        self.owner = places.home.stat().st_uid

    def run(self, *cmd, timeout=60):
        try:
            return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return subprocess.CompletedProcess(cmd, 1, "", "timed out")

    def stop(self):
        self.run("systemctl", "stop", "blockp")

    def start(self):
        self.run("systemctl", "reset-failed", "blockp", "blockp-leds")
        self.run("systemctl", "try-restart", "blockp-leds")
        self.run("systemctl", "start", "blockp")

    def reload_units(self):
        self.run("systemctl", "daemon-reload")

    def pid(self):
        return self.run("systemctl", "show", "-p", "MainPID", "--value", "blockp").stdout.strip()

    def lights_running(self):
        return self.run("systemctl", "is-active", "--quiet", "blockp-leds").returncode == 0

    def screen_running(self):
        return self.run("pgrep", "-x", "chromium").returncode == 0

    def reload_screen(self):
        self.run("pkill", "-x", "chromium")               # the kiosk opens it again within a second

    def ask(self, path):
        """An answer from the sign's own server as a dict, or None."""
        try:
            with urllib.request.urlopen("http://127.0.0.1" + path, timeout=5) as r:
                data = json.loads(r.read(4 << 20))
            return data if isinstance(data, dict) else None
        except (OSError, ValueError):
            return None

    def packages_ok(self, app: Path) -> bool:
        """True if the sign already has every Python package this version needs. Runs as the app's own
        account, because that account could have changed the Python it runs."""
        import pwd                                           # not on Windows, where the tests also run
        r = self.run("runuser", "-u", pwd.getpwuid(self.owner).pw_name, "--",
                     str(self.places.home / "venv/bin/python"), "-m", "pip", "install", "--quiet", "--no-index",
                     "--disable-pip-version-check", "--dry-run", "-r", str(app / "requirements.txt"), timeout=120)
        return r.returncode == 0

    def compiles(self, app: Path) -> bool:
        """Every Python file has to parse. Nothing in it runs."""
        for p in app.rglob("*.py"):
            try:
                compile(p.read_bytes(), str(p), "exec")
            except (SyntaxError, ValueError):
                return False
        return True


class Installer:
    def __init__(self, places, pi):
        self.p, self.pi = places, pi

    def save(self, **changes):
        s = {**read_json(self.p.state), **changes, "at": time.time()}
        write(self.p.state, json.dumps(s, ensure_ascii=False).encode())
        os.sync()

    # ----- the request the server leaves after a tap on the sign -----
    def run(self):
        """One request: "install" or "undo". It's removed first, so it can never run twice."""
        try:
            want = self.p.request.read_text(encoding="ascii")[:20].strip()
        except (OSError, ValueError):
            want = ""
        self.p.request.unlink(missing_ok=True)
        self.recover()
        try:
            if want == "install":
                self.install()
            elif want == "undo":
                self.undo()
        except Refused as e:
            self.save(status="failed", message=str(e))
        finally:
            self.p.file.unlink(missing_ok=True)
            (self.p.saved / "change.blockp").unlink(missing_ok=True)
            self.tidy()

    def install(self):
        mine = self.p.saved / "change.blockp"
        self._take(self.p.file, mine)
        d, start = read_change(mine, self.p)
        print(f"installing change {d['number']}: {d['title']}", flush=True)
        try:
            self._remove(self.p.unpack)
            if shutil.disk_usage(self.p.home).free < MIN_FREE + 4 * d["size"]:
                raise Refused("The sign is almost out of space, so nothing was changed. Delete a video or two first")
            unpack(mine, start, self.p.unpack, self.pi.owner)
            write(self.p.unpack / "change.json", json.dumps({k: d[k] for k in ("number", "title", "features")}).encode())
            if not self.pi.compiles(self.p.unpack):
                raise Refused("That change has a mistake in it, so nothing was changed. Ask for a new one")
            if not self.pi.packages_ok(self.p.unpack):
                raise Refused("That change needs a part this sign doesn’t have, so nothing was changed. Ask for a new one")
        except OSError as e:
            print("couldn't unpack:", e, flush=True)
            raise Refused("The sign couldn’t save that. It may be out of space, and nothing was changed") from e
        self.save(status="installing", message=None, number=d["number"], again=False, what="install",
                  inode=self.p.unpack.stat().st_ino)
        self._remove(self.p.new)
        os.rename(self.p.unpack, self.p.new)
        if self.try_it(self.p.new):
            if "signers" in d:
                write(self.p.keys, d["signers"].encode())
            self._own_files()
            self.save(status="installed", message=None)
            print("installed", flush=True)

    def undo(self):
        if not self.p.old.is_dir():
            raise Refused("There’s nothing to undo")
        self.save(status="installing", message=None, what="undo", inode=self.p.old.stat().st_ino)
        if self.try_it(self.p.old):
            self.save(status="undone", message=None, again=True)
            print("undone", flush=True)

    # ----- swapping versions -----
    def try_it(self, other: Path) -> bool:
        """Swap `other` in and watch it. True if it works; otherwise everything is back as it was."""
        lights, screen = self.pi.lights_running(), self.pi.screen_running()
        try:
            self.pi.stop()                                   # it saves the settings as it stops
            self._copy(self.p.settings, self.p.settings_before)
            os.sync()
            exchange(self.p.app, other)
            os.sync()
            self._system_files()
            self.pi.start()
            self._watch(lights, screen)
            return True
        except Exception as e:                               # whatever went wrong, the answer is the same
            print("going back:", type(e).__name__, e, flush=True)
            self.recover("It didn’t work properly, so the sign went back to how it was")
            return False

    def _watch(self, lights, screen):
        begin, pids = time.monotonic(), set()
        while not self.pi.ask("/api/state"):
            pids.add(self.pi.pid())
            if len(pids - {"0", ""}) > 3:                    # systemd keeps starting it and it keeps stopping
                raise Broken("the server stopped as soon as it started")
            if time.monotonic() - begin > START_SECONDS:
                raise Broken("the server didn't answer")
            time.sleep(0.5)
        pid, begin, missed, reloaded = self.pi.pid(), time.monotonic(), 0, False
        # The screen has to say it's showing the new page: a sign with a dead screen couldn't be undone.
        # A version from before the page could say so is taken on its server alone.
        waiting = screen and "screen" in (self.pi.ask("/api/update") or {})
        while True:
            if screen and not reloaded:
                self.pi.reload_screen()
                reloaded = True
            took = time.monotonic() - begin
            if waiting and (self.pi.ask("/api/update") or {}).get("screen"):
                waiting = False
            if waiting and took > SCREEN_SECONDS:
                raise Broken("the screen didn't come back")
            missed = 0 if self.pi.ask("/api/state") else missed + 1
            if missed >= 3 or self.pi.pid() != pid:
                raise Broken("the server stopped")
            if took >= WATCH_SECONDS and not waiting:
                break
            time.sleep(min(2, WATCH_SECONDS / 5))
        if lights and not self.pi.lights_running():
            raise Broken("the light helper stopped")

    def recover(self, why=None, starting=False):
        """If an install or undo was cut short, put back the version from before it. Safe to repeat, and to
        be cut short itself. `starting` is at power-on, before the sign's app has started."""
        s = read_json(self.p.state)
        if s.get("status") == "installing":
            other = self.p.old if s.get("what") == "undo" else self.p.new
            swapped = self.p.app.is_dir() and self.p.app.stat().st_ino == s.get("inode")
            if not starting:
                self.pi.stop()
            if swapped and other.is_dir():
                exchange(self.p.app, other)
                self._copy(self.p.settings_before, self.p.settings)
                os.sync()
            self._system_files()
            why = why or "The power went out partway, so the sign went back to how it was"
            self.save(status="failed", message=why, again=s.get("what") != "undo")
            print("went back to the version from before", flush=True)
            if not starting:
                self.pi.start()
                self.pi.reload_screen()
        if starting:
            self.p.request.unlink(missing_ok=True)           # a tap from before the power went out doesn't count now
        self.tidy()

    def tidy(self):
        """Finish or clear up whatever an earlier run left, going by what the note says happened."""
        s = read_json(self.p.state).get("status")
        if s == "installing":
            return
        self._remove(self.p.unpack)
        if s == "installed" and self.p.new.is_dir():         # the version from before the change
            self._remove(self.p.old)
            os.rename(self.p.new, self.p.old)
        self._remove(self.p.new)
        if s == "undone":
            self._remove(self.p.old)

    # ----- files -----
    def _take(self, src, dest):
        """Move the server's file to where only root can change it."""
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(src, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except OSError:
            raise Refused("The file went missing. Send it to the sign again")
        with os.fdopen(fd, "rb") as f:
            if not stat.S_ISREG(os.fstat(f.fileno()).st_mode) or os.fstat(f.fileno()).st_size > MAX_FILE:
                raise Refused("That isn’t a file made for this sign")
            if shutil.disk_usage(dest.parent).free < MIN_FREE:
                raise Refused("The sign is almost out of space, so nothing was changed. Delete a video or two first")
            write(dest, f.read(MAX_FILE + 1), 0o600)

    def _copy(self, src, dest):
        try:
            data = src.read_bytes()
        except FileNotFoundError:
            return
        write(dest, data)
        os.chown(dest, self.pi.owner, self.pi.owner)

    def _remove(self, path):
        if path.is_symlink() or path.is_file():
            path.unlink()
        elif path.exists():
            shutil.rmtree(path)

    def _put(self, files) -> bool:
        changed = False
        for name, to in files.items():
            src, dest = self.p.app / name, self.p.root / to
            if src.is_symlink() or not src.is_file():
                continue
            data = src.read_bytes()
            if not dest.is_file() or dest.read_bytes() != data:
                write(dest, data, 0o755 if to.startswith("usr/") else 0o644)
                changed = True
        return changed

    def _system_files(self):
        if self._put(SYSTEM_FILES):
            self.pi.reload_units()

    def _own_files(self):
        new = self.p.app / "updater.py"
        r = self.pi.run(sys.executable, "-I", str(new), "works")
        if r.returncode == 0 and r.stdout.strip() == "yes":   # never swap in an installer that can't run
            if self._put(OWN_FILES):
                self.pi.reload_units()


def main(what):
    if what == "works":
        return print("yes")
    places = Places()
    places.saved.mkdir(parents=True, exist_ok=True)
    installer = Installer(places, Pi(places))
    if what == "run":
        installer.run()
    elif what == "recover":                                  # after `run`, in case it was stopped partway
        installer.recover("The install was interrupted, so the sign went back to how it was")
    elif what == "boot":
        installer.recover(starting=True)
    else:
        sys.exit("usage: updater.py run|recover|boot|works")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "")
