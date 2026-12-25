"""Tries changes sent as a file on a real sign: python3 changes.py run, then reboot, then after, then clean.
Run it on the Pi as pi, after deploy.py. It uses throwaway keys, and `clean` leaves the sign as it was.

It refuses to start if the sign already trusts real keys, so it can't be used on a sign that's been set up."""
import hashlib, io, json, subprocess, sys, tarfile, time, urllib.error, urllib.request
from pathlib import Path

sys.path.insert(0, "/usr/local/lib/blockp")              # the installer's own copy, as deploy.py put it there
import updater as U

P, WORK = U.Places("/", "/home/pi/blockp"), Path("/home/pi/blockp-change-test")
KEYS = WORK / "key", WORK / "spare", WORK / "stranger"


def sh(*cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def ask(path, data=None):
    try:
        with urllib.request.urlopen(urllib.request.Request("http://127.0.0.1" + path, data=data), timeout=30) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read() or b"{}")
    except (OSError, ValueError):
        return None


def say(name, ok, info=""):
    print(f"{'ok  ' if ok else 'FAIL'} {name}  {info}", flush=True)
    with open(WORK / "results", "a") as f:
        f.write(f"{'ok' if ok else 'FAIL'} {name}\n")


def tree():
    """What the app's folder holds, apart from what Python and a change add to it."""
    h = hashlib.sha256()
    for p in sorted(P.app.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts and p.name != "change.json":
            h.update(f"{p.relative_to(P.app)} {hashlib.sha256(p.read_bytes()).hexdigest()} {p.stat().st_mode}\n".encode())
    return h.hexdigest()


def microphones():
    return sorted(str(p) for p in Path("/dev/snd").glob("pcmC*c")) if Path("/dev/snd").is_dir() else []


def change(version, edit=None, key=KEYS[0], sign=None):
    files = {p.relative_to(P.app).as_posix(): p.read_bytes() for p in sorted(P.app.rglob("*"))
             if p.is_file() and "__pycache__" not in p.parts and p.name != "change.json"}
    files["server.py"] = files["server.py"].replace(b'VERSION = "0.1"', b'VERSION = "%s"' % version.encode())
    for name, fn in (edit or {}).items():
        files[name] = fn(files[name])
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:xz") as t:
        for name, data in files.items():
            m = tarfile.TarInfo(name)
            m.size = len(data)
            t.addfile(m, io.BytesIO(data))
    app = buf.getvalue()
    raw = json.dumps({"format": 1, "sign": sign or P.sign_id.read_text().strip(), "number": time.time_ns() // 1000, "title": version,
                      "text": "A test.", "features": [], "size": len(app), "sha256": hashlib.sha256(app).hexdigest()}).encode()
    f = WORK / "description"
    f.write_bytes(raw)
    (WORK / "description.sig").unlink(missing_ok=True)
    subprocess.run(["ssh-keygen", "-q", "-Y", "sign", "-f", str(key), "-n", U.NAMESPACE, str(f)], check=True, capture_output=True)
    return U.pack(raw, (WORK / "description.sig").read_bytes(), app)


def follow(until=("installed", "failed", "undone"), limit=420):
    """Wait for the installer. Returns how it ended, the version running, and the longest time with no answer."""
    begin, gap, last, seen = time.monotonic(), 0, time.monotonic(), False
    while time.monotonic() - begin < limit:
        s = ask("/api/state")
        now = time.monotonic()
        if s:
            gap, last = max(gap, now - last), now
        status = U.read_json(P.state).get("status")
        seen = seen or status == "installing"
        if s and seen and status in until and s["change"]["status"] == status:
            return status, s["version"], f"{now - begin:.0f} s, longest silence {gap:.1f} s, {U.read_json(P.state).get('message') or ''}"
        time.sleep(0.25)
    return "timeout", None, f"state {U.read_json(P.state)}"


def base():
    return json.loads((WORK / "base").read_text())


def as_before(name):
    b, s = base(), ask("/api/state") or {}
    now = {"tree": tree(), "settings": s.get("settings"), "version": s.get("version"), "mics": microphones(),
           "videos": len(list((P.home / "library/videos").glob("*.mp4"))), "wifi": sh("/usr/sbin/iwgetid", "-r").stdout.strip()}
    wrong = [k for k in now if now[k] != b[k]]
    left = [p.name for p in P.home.glob("app.*")]
    say(f"{name}: the sign is as it was", not wrong and not left, f"different: {wrong}, left over: {left}")


def run():
    if P.keys.exists():
        sys.exit("This sign already trusts keys, so this test won't touch it.")
    WORK.mkdir()
    s = ask("/api/state")
    (WORK / "base").write_text(json.dumps({"tree": tree(), "settings": s["settings"], "version": s["version"], "mics": microphones(),
                                           "videos": len(list((P.home / "library/videos").glob("*.mp4"))),
                                           "wifi": sh("/usr/sbin/iwgetid", "-r").stdout.strip()}))
    say("no change is accepted before keys are set up", "set up" in (ask("/api/change", b"x") or {}).get("error", ""))
    for k in KEYS:
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(k)], check=True)
    (WORK / "signers").write_text("".join(f'{w} namespaces="{U.NAMESPACE}" {" ".join(k.with_suffix(".pub").read_text().split()[:2])}\n'
                                          for w, k in ((U.MAIN, KEYS[0]), (U.SPARE, KEYS[1]))))
    sh("sudo", "install", "-m", "644", str(WORK / "signers"), str(P.keys))
    say("the screen says it's showing", (ask("/api/update") or {}).get("screen") is True)

    for name, data in (("forged", change("forged", key=KEYS[2])), ("for another sign", change("other", sign="aaaa-bbbb")),
                       ("cut off", change("cut")[:-100])):
        r = ask("/api/change", data) or {}
        say(f"{name}: refused", r.get("ok") is False and not P.request.exists(), r.get("error"))
    as_before("after those")

    good = change("test-2")
    ask("/api/change", good)
    end = follow()
    say("a good change installs", end[:2] == ("installed", "test-2"), end)
    say("its screen came back, and still no microphone", (ask("/api/update") or {}).get("screen") is True and microphones() == base()["mics"])
    say("the same file again: refused", (ask("/api/change", good) or {}).get("ok") is False)
    ask("/api/cmd", b'{"type":"undo_change"}')
    end = follow()
    say("undo", end[:2] == ("undone", "0.1"), end)
    as_before("after undo")

    late = lambda s: s.replace(b"async def on_startup(app):", b"async def on_startup(app):\n    asyncio.get_running_loop().call_later(45, os._exit, 1)")
    for name, edit in (("crashes at once", {"server.py": lambda s: b"raise SystemExit(1)\n"}), ("crashes after 45 s", {"server.py": late}),
                       ("page that doesn't open", {"ui/core.js": lambda s: b"syntax error("})):
        ask("/api/change", change("bad", edit))
        end = follow()
        say(f"{name}: goes back", end[:2] == ("failed", "0.1"), end)
        as_before(name)

    ask("/api/change", change("test-3"))
    swapped()
    sh("sudo", "systemctl", "kill", "-s", "KILL", "blockp-update.service")   # its recovery step dies with it
    end = follow()
    say("installer killed partway: goes back", end[:2] == ("failed", "0.1"), end)
    as_before("installer killed")


def swapped():
    """Wait until a new version is in place but hasn't proved itself."""
    for _ in range(600):
        s = ask("/api/state")
        if U.read_json(P.state).get("status") == "installing" and s and s["version"].startswith("test"):
            return time.sleep(5)
        time.sleep(0.2)
    sys.exit("It never got that far.")


def reboot():
    ask("/api/change", change("test-4"))
    swapped()
    say("restarting partway through an install", True)
    subprocess.run(["sudo", "systemctl", "reboot", "--force"])   # stops nothing properly, but does write out the card


def after():
    for _ in range(240):
        s = ask("/api/state")
        if s and s["change"]["status"] != "installing" and (ask("/api/update") or {}).get("screen"):
            break
        time.sleep(0.5)
    st = U.read_json(P.state)
    say("went back by itself after the restart", st.get("status") == "failed" and s and s["version"] == "0.1", st.get("message"))
    say("the screen is showing", (ask("/api/update") or {}).get("screen") is True)
    as_before("after the restart")
    print(sh("systemctl", "status", "--no-pager", "-n", "8", "blockp-update-boot").stdout)


def clean():
    """Take away the throwaway keys and every note the tests left. The sign's ID stays."""
    failed = [x for x in (WORK / "results").read_text().splitlines() if x.startswith("FAIL")]
    sh("sudo", "rm", "-f", str(P.keys), str(P.state))
    for p in (P.settings_before, *P.inbox.glob("*")):
        p.unlink(missing_ok=True)
    for p in sorted(WORK.iterdir()):
        p.unlink()
    WORK.rmdir()
    sh("sudo", "systemctl", "restart", "blockp")
    sh("pkill", "-x", "chromium")                            # the page only says it's showing when it loads
    time.sleep(15)
    print("Cleaned up. Failed checks:", failed or "none", "| page says:", (ask("/api/state") or {}).get("change"))


if __name__ == "__main__":
    {"run": run, "reboot": reboot, "after": after, "clean": clean}[sys.argv[1]]()
