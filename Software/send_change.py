#!/usr/bin/env python3
"""Make a file that changes a friend's sign (needs Python 3, Git and ssh-keygen, which Windows 10 and
later include). Only someone with your key can make one, and it works on one sign.

    python send_change.py keys                     once: make your two keys, each with a passphrase
    python send_change.py add Sam 7k2m-9qxp        remember a sign by its ID (its Settings page shows it)
    python send_change.py make Sam "Game day look" "Adds a button that turns the lights gold."
    python send_change.py make Sam "..." "..." --feature game_day      switch on a feature made for Sam
    python send_change.py check file.blockp        what a file says, and whether your key signed it
    python send_change.py list                     the signs you've added

The app that goes in the file is the one in this folder, so try it on your own sign first (deploy.py).
Then email the file. Your friend opens the sign's page, goes to Settings, then Changes, chooses it, and
taps Allow on the sign. The sign goes back by itself if the change doesn't work.

Your keys and your friends' names stay in the .blockp folder in your user folder, and the files go in
"Block P changes" next to it. None of it belongs in this repository, which is public."""
import argparse, hashlib, json, os, re, subprocess, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "blockp-app")]
import deploy, updater

HOME = Path(os.environ.get("BLOCKP_KEYS", Path.home() / ".blockp"))
OUT = Path(os.environ.get("BLOCKP_OUT", Path.home() / "Block P changes"))
KEY, SPARE_KEY, SIGNERS, SIGNS = HOME / "key", HOME / "spare-key", HOME / "signers", HOME / "signs.json"


def run(*cmd, **kw):
    try:
        return subprocess.run([str(c) for c in cmd], **kw)
    except FileNotFoundError:
        sys.exit(f"{cmd[0]} isn't installed on this computer.")


def no_passphrase(key) -> bool:
    return run("ssh-keygen", "-y", "-P", "", "-f", key, capture_output=True).returncode == 0


def make_keys():
    if KEY.exists() or SPARE_KEY.exists() or SIGNERS.exists():
        sys.exit(f"You already have keys in {HOME}. Signs you've set up trust only those, so they're left alone.")
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        for key, what in ((KEY, "everyday"), (SPARE_KEY, "spare")):
            print(f"\nChoose a passphrase for your {what} key. Nothing shows as you type it.")
            if run("ssh-keygen", "-q", "-t", "ed25519", "-a", "100", "-C", f"Block P {what} key", "-f", key).returncode:
                raise SystemExit("No key was made.")
            if no_passphrase(key):
                raise SystemExit("A key without a passphrase would let anyone who copies it change your friends' signs. Start again.")
        lines = [f'{who} namespaces="{updater.NAMESPACE}" {" ".join(key.with_suffix(".pub").read_text().split()[:2])}'
                 for who, key in ((updater.MAIN, KEY), (updater.SPARE, SPARE_KEY))]
        text = "\n".join(lines) + "\n"
        if not updater.check_signers(text):
            raise SystemExit("Those keys can't be used. Start again.")
        SIGNERS.write_text(text, newline="\n")
    except (SystemExit, KeyboardInterrupt):
        for k in (KEY, SPARE_KEY):                        # half a set of keys is no use, and nothing trusts it yet
            k.unlink(missing_ok=True)
            k.with_suffix(".pub").unlink(missing_ok=True)
        raise
    print(f"""
Done. Now:
  1. Copy the whole folder {HOME} to a USB stick and keep it somewhere safe.
  2. Then delete "spare-key" from this computer. It's only for when the everyday key is lost or stolen.
  3. Run deploy.py, which puts the public halves on your own sign.
Without these keys and passphrases nobody, including you, can change a sign you've given away.""")


def signs() -> dict:
    return updater.read_json(SIGNS)


def add(name, sign):
    sign = sign.strip().lower()
    if not updater.SIGN_ID.fullmatch(sign):
        sys.exit("A sign ID looks like 7k2m-9qxp. The sign shows it in Settings, under Changes.")
    all_ = signs()
    if name in all_ and all_[name]["id"] != sign:
        sys.exit(f"{name} already has the sign {all_[name]['id']}. Use another name.")
    all_[name] = {"number": 0, "features": [], **all_.get(name, {}), "id": sign}
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    updater.write(SIGNS, json.dumps(all_, indent=2, ensure_ascii=False).encode(), 0o600)
    print(f"Added {name} ({sign}).")


def app_files():
    """The app as committed. Anything else in the folder could be private or half-finished."""
    git = lambda *a: run("git", "-C", HERE, *a, capture_output=True, text=True)
    changed = git("status", "--porcelain", "--", "blockp-app", "Pi Setup")
    if changed.returncode:
        sys.exit("This has to run from your copy of the repository.")
    if changed.stdout.strip():
        sys.exit("The app has changes that aren't committed, so they haven't been checked:\n" + changed.stdout)
    known = set(git("-c", "core.quotepath=off", "ls-files", "--", "blockp-app").stdout.splitlines())
    return lambda rel: f"blockp-app/{rel}" in known


def sign_bytes(data: bytes, key: Path) -> bytes:
    with tempfile.TemporaryDirectory(prefix="blockp-") as d:
        f = Path(d) / "description"
        f.write_bytes(data)
        if run("ssh-keygen", "-Y", "sign", "-f", key, "-n", updater.NAMESPACE, f, stdout=subprocess.DEVNULL).returncode:
            sys.exit("Not signed, so no file was made. Was the passphrase right?")
        return f.with_name("description.sig").read_bytes()


def make(name, title, text, features=(), drop=(), key=KEY, signers=None, tests=True):
    all_ = signs()
    if name not in all_:
        sys.exit(f"There's no sign called {name}. Add it first: python send_change.py add {name} <sign ID>")
    if not Path(key).exists():
        sys.exit("Make your keys first: python send_change.py keys")
    keep = app_files()
    if tests:
        print("Running tests...")
        if run(sys.executable, "-m", "pytest", "-q", "tests", cwd=deploy.APP).returncode:
            sys.exit("Tests failed, so no file was made.")
    who = all_[name]
    wanted = sorted((set(who["features"]) | set(features)) - set(drop))
    code = "\n".join(p.read_text(encoding="utf-8") for p in deploy.APP.rglob("*") if p.suffix in (".py", ".js")
                     and "tests" not in p.parts)
    for f in wanted:
        if not updater.FEATURE.fullmatch(f) or not re.search(rf"['\"]{f}['\"]", code):
            sys.exit(f"Nothing in the app is called {f!r}, so switching it on would do nothing.")
    app = deploy.archive("xz", keep)
    d = {"format": 1, "sign": who["id"], "number": max(int(time.time()), who["number"] + 1), "title": title.strip(),
         "text": text.strip(), "features": wanted, "size": len(app), "sha256": hashlib.sha256(app).hexdigest()}
    if signers:
        d["signers"] = Path(signers).read_text(encoding="ascii")
        if not updater.check_signers(d["signers"]):
            sys.exit("That isn't a list with one everyday key and one spare.")
    if not updater.check_description(d):
        sys.exit("The title can be 60 characters and the description 500, on one line, and neither can be empty.")
    raw = json.dumps(d, separators=(",", ":")).encode("ascii")
    signature = sign_bytes(raw, Path(key))
    if not updater.signed_by(raw, signature, SIGNERS):
        sys.exit(f"The signature doesn't match {SIGNERS}, so signs would refuse it. No file was made.")
    data = updater.pack(raw, signature, app)
    if len(data) > updater.MAX_FILE:
        sys.exit(f"The app is too big to send ({len(data) // 1048576} MB).")
    who.update(number=d["number"], features=wanted)
    updater.write(SIGNS, json.dumps(all_, indent=2, ensure_ascii=False).encode(), 0o600)
    OUT.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9]+", "-", f"{name} {title}").strip("-").lower()[:60] or "change"
    out = OUT / f"{safe}-{d['number']}.blockp"
    updater.write(out, data)
    print(f"Made {out} ({len(data) / 1048576:.1f} MB). It works only on {name}'s sign ({who['id']}).")
    return out


def check(path):
    try:
        with open(path, "rb") as f:
            data = f.read(updater.MAX_FILE + 1)
    except OSError as e:
        sys.exit(f"Can't read that: {e.strerror}")
    try:
        with tempfile.TemporaryDirectory(prefix="blockp-") as d:       # stand in for the sign it names
            p = updater.Places(d, d)
            updater.write(p.keys, SIGNERS.read_bytes())
            n = len(updater.MAGIC)
            s = int.from_bytes(data[n:n + 4], "big")
            m = int.from_bytes(data[n + 4 + s:n + 8 + s], "big")
            told = json.loads(data[n + 8 + s:n + 8 + s + m])
            updater.write(p.sign_id, told["sign"].encode())
            got, _ = updater.read_change(path, p)
    except updater.Refused as e:
        sys.exit(f"Not a good file: {e}")
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        sys.exit("Not a good file.")
    name = next((n for n, v in signs().items() if v["id"] == got["sign"]), "a sign you haven't added")
    print(f"Signed by you, for {name} ({got['sign']})\n{got['title']}: {got['text']}\nFeatures on: {', '.join(got['features']) or 'none'}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="what", required=True)
    sub.add_parser("keys")
    sub.add_parser("list")
    a = sub.add_parser("add")
    a.add_argument("name"), a.add_argument("id")
    c = sub.add_parser("check")
    c.add_argument("file")
    m = sub.add_parser("make")
    for x in ("name", "title", "text"):
        m.add_argument(x)
    m.add_argument("--feature", action="append", default=[], help="switch on a feature made for this friend")
    m.add_argument("--drop", action="append", default=[], help="switch a feature off again")
    m.add_argument("--skip-tests", action="store_true")
    m.add_argument("--key", default=KEY, help="another key file, such as the spare on your USB stick")
    m.add_argument("--signers", help="replace the keys the sign trusts with the ones in this file (needs the spare key)")
    o = ap.parse_args(argv)
    if o.what == "keys":
        make_keys()
    elif o.what == "add":
        add(o.name, o.id)
    elif o.what == "check":
        check(o.file)
    elif o.what == "list":
        for n, v in signs().items():
            print(f"{n}: {v['id']}, features on: {', '.join(v['features']) or 'none'}")
    else:
        make(o.name, o.title, o.text, o.feature, o.drop, o.key, o.signers, not o.skip_tests)


if __name__ == "__main__":
    main()
