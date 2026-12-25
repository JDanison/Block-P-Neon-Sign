#!/usr/bin/env python3
"""Update the sign from this computer in one command (Windows, macOS or Linux; needs Python 3 and
ssh, which Windows 10 and later include).

    python deploy.py                 run the tests, copy the app to the Pi, restart, check it
    python deploy.py --skip-tests    the same without running the tests first
    python deploy.py --rollback      put back the version that was running before the last deploy
    python deploy.py --force         don't wait for video downloads in progress to finish
    python deploy.py --host pi@192.168.1.50   if blockp.local doesn't resolve

On the Pi it keeps the last 5 versions in ~/blockp/backups, installs Python packages only when
requirements.txt changed, installs the service files, the "blockp" command and the microphone block
when they changed, restarts the server (and the LED helper), checks that it answers, and reloads the screen. If the new
version doesn't start, it puts the old one back by itself."""
import argparse, io, subprocess, sys, tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE / "blockp-app"
CLI = HERE / "Pi Setup" / "blockp"
SIGNERS = Path.home() / ".blockp" / "signers"
NO_MIC = HERE / "Pi Setup" / "no-microphone"
SKIP_DIRS = {"__pycache__", "tests", "font-src", ".pytest_cache"}

REMOTE = r"""
set -e
cd ~/blockp
if [ "$(systemctl show -p ActiveState --value blockp-update 2>/dev/null)" = activating ]; then echo "The sign is installing a change right now. Try again in a few minutes."; exit 1; fi
# A restart cuts off downloads in progress, so wait for them (up to 10 minutes) unless --force
if [ "$FORCE" != 1 ]; then
  for i in $(seq 1 120); do
    n=$(curl -sf http://127.0.0.1/api/state | python3 -c 'import json,sys; print(sum(d.get("status") != "failed" for d in json.load(sys.stdin).get("downloads", [])))' 2>/dev/null || echo 0)
    [ "$n" = 0 ] && break
    [ $i = 1 ] && echo "Waiting for $n video download(s) to finish before restarting..."
    [ $i = 120 ] && { echo "Downloads still running after 10 minutes. Try again later, or use --force."; exit 1; }
    sleep 5
  done
fi
mkdir -p backups incoming
stamp=$(date +%Y%m%d-%H%M%S)

if [ "$MODE" = rollback ]; then
  last=$(ls -1d backups/app-* 2>/dev/null | tail -n 1)
  [ -n "$last" ] || { echo "No earlier version to go back to."; exit 1; }
  echo "Going back to $last"
  rm -rf app.new && cp -a "$last" app.new
else
  rm -rf app.new && mkdir app.new && tar -xzf incoming/app.tgz -C app.new && rm incoming/app.tgz
fi

if [ -d app ]; then
  cp -a app "backups/app-$stamp"
  ls -1d backups/app-* | head -n -5 | xargs -r rm -rf          # keep the last 5
fi

if ! cmp -s app.new/requirements.txt app/requirements.txt 2>/dev/null; then
  echo "Python packages changed: installing"
  venv/bin/pip install -q -r app.new/requirements.txt
fi

# Features switched on by a change someone sent stay on. Undoing that change would now skip past this version.
if [ "$MODE" != rollback ] && [ -f app/change.json ]; then cp app/change.json app.new/; fi
sudo rm -rf app.previous app.update app.incoming
rm -rf app.old; [ -d app ] && mv app app.old; mv app.new app; rm -rf app.old
chmod 755 app/kiosk.sh                                         # belt and braces: the screen needs it

reload=0
for svc in blockp blockp-leds; do
  if ! cmp -s "app/$svc.service" "/etc/systemd/system/$svc.service"; then
    sudo cp "app/$svc.service" /etc/systemd/system/ && reload=1 && echo "Installed $svc.service"
  fi
done
[ $reload = 1 ] && sudo systemctl daemon-reload
captive=/etc/NetworkManager/dnsmasq-shared.d/blockp.conf       # makes phones open the Wi-Fi setup page by themselves
if ! cmp -s app/dnsmasq-setup.conf $captive; then
  sudo install -D -m 644 app/dnsmasq-setup.conf $captive && echo "Installed the Wi-Fi setup page's address file"
fi
# What installs changes sent as a file (updater.py): its own root-only copy, this sign's ID, and your public keys
if [ -f app/updater.py ]; then
  new=0
  put() { sudo cmp -s "$1" "$2" || { sudo install -D -m "$3" "$1" "$2" && new=1; }; }
  put app/updater.py /usr/local/lib/blockp/updater.py 755
  for u in blockp-update.service blockp-update.path blockp-update-boot.service; do put app/$u /etc/systemd/system/$u 644; done
  if [ ! -s /etc/blockp/sign-id ]; then
    python3 -c 'import secrets; c="abcdefghjkmnpqrstuvwxyz23456789"; print("-".join("".join(secrets.choice(c) for _ in range(4)) for _ in range(2)))' > incoming/sign-id
    put incoming/sign-id /etc/blockp/sign-id 644; rm incoming/sign-id
  fi
  if [ -f incoming/signers ]; then put incoming/signers /etc/blockp/signers 644; rm incoming/signers; fi
  sudo install -d -m 755 /var/lib/blockp
  if [ $new = 1 ]; then
    sudo systemctl daemon-reload && sudo systemctl enable -q blockp-update-boot.service
    sudo systemctl enable -q --now blockp-update.path && echo "Installed what takes changes sent as a file. Sign ID: $(cat /etc/blockp/sign-id)"
  fi
fi
if [ -f app/pi-setup/blockp ] && ! cmp -s app/pi-setup/blockp /usr/local/bin/blockp; then
  sudo install -m 755 app/pi-setup/blockp /usr/local/bin/blockp && echo "Updated the blockp command"
fi

# No microphone input on the sign (rolling back to a version without this file leaves it in place)
if [ -f app/pi-setup/no-microphone/install.sh ]; then
  bash app/pi-setup/no-microphone/install.sh || echo "WARNING: the microphone block isn't fully in place. The self-check below says more."
fi

if venv/bin/python -c "import rpi_ws281x" 2>/dev/null; then
  sudo systemctl enable -q blockp-leds && sudo systemctl restart blockp-leds
else
  echo "LED driver (rpi_ws281x) not installed yet: lights stay preview only. See blockp-app/README.md."
fi

sudo systemctl restart blockp
ok=0
for i in $(seq 1 30); do
  if curl -sf -o /dev/null http://127.0.0.1/api/lights/layout; then ok=1; break; fi
  sleep 0.5
done
if [ $ok = 0 ]; then
  echo "The new version didn't start. Server log:"
  journalctl -u blockp -n 30 --no-pager
  if [ "$MODE" != rollback ] && [ -d "backups/app-$stamp" ]; then
    echo "Putting the previous version back."
    rm -rf app && cp -a "backups/app-$stamp" app && sudo systemctl restart blockp
  fi
  exit 1
fi

errors=$(journalctl -u blockp --since "-20s" --no-pager | grep -iE "traceback|error" || true)
[ -n "$errors" ] && { echo "Server started, but logged:"; echo "$errors"; }
echo "Server is up. Self-check:"
sleep 6
curl -sf "http://127.0.0.1/api/health?format=text" || true
if pkill -x chromium; then
  echo "Screen reloading..."
  ok=0
  for i in $(seq 1 30); do sleep 1; pgrep -x chromium >/dev/null && { ok=1; break; }; done
  if [ $ok = 1 ]; then echo "Screen is back."; else
    echo "The screen's browser didn't come back. Restarting the kiosk session."
    sudo systemctl restart lightdm
  fi
fi
"""


EXECUTABLE = {"kiosk.sh", "pi-setup/blockp", "tools/make_font.sh"}   # run directly on the Pi


def _add(tar, path, name):
    """Add a file with Linux permissions and line endings set here, not taken from this computer:
    Windows has no executable bit, and kiosk.sh must be executable or the screen stays blank."""
    data = path.read_bytes()
    if name.endswith((".sh", ".service", ".path", ".conf", ".rules", ".json")) or name == "pi-setup/blockp":
        data = data.replace(b"\r\n", b"\n")
    info = tarfile.TarInfo(name)
    info.size, info.mode, info.mtime = len(data), 0o755 if name in EXECUTABLE else 0o644, int(path.stat().st_mtime)
    tar.addfile(info, io.BytesIO(data))


def archive(how="gz", keep=lambda rel: True) -> bytes:
    """The app as a .tar.gz (or .tar.xz), with only the files `keep` says yes to (see send_change.py)."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode=f"w:{how}") as tar:
        for p in sorted(APP.rglob("*")):
            rel = p.relative_to(APP)
            if any(part in SKIP_DIRS for part in rel.parts) or p.suffix == ".pyc" or not p.is_file() or not keep(rel.as_posix()):
                continue
            _add(tar, p, rel.as_posix())
        _add(tar, CLI, "pi-setup/blockp")
        for p in sorted(NO_MIC.iterdir()):
            _add(tar, p, f"pi-setup/no-microphone/{p.name}")
    return buf.getvalue()


def ssh(host, command, data=None):
    return subprocess.run(["ssh", "-o", "ConnectTimeout=10", host, command], input=data).returncode


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--host", default="pi@blockp.local")
    ap.add_argument("--skip-tests", action="store_true")
    ap.add_argument("--rollback", action="store_true")
    ap.add_argument("--force", action="store_true", help="restart even if videos are downloading")
    a = ap.parse_args()

    if not a.rollback:
        if not a.skip_tests:
            print("Running tests...")
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests"], cwd=APP)
            if r.returncode != 0:
                sys.exit("Tests failed, so nothing was copied. (--skip-tests to copy anyway.)")
        data = archive()
        print(f"Copying the app to {a.host} ({len(data) // 1024} KB)...")
        if ssh(a.host, "mkdir -p ~/blockp/incoming && cat > ~/blockp/incoming/app.tgz", data) != 0:
            sys.exit("Couldn't reach the Pi. Is it on, and does 'ssh " + a.host + "' work?")
        if SIGNERS.exists():                             # public keys only (see send_change.py)
            ssh(a.host, "cat > ~/blockp/incoming/signers", SIGNERS.read_bytes())
    mode = "rollback" if a.rollback else "deploy"
    sys.exit(ssh(a.host, f"MODE={mode} FORCE={int(a.force)} bash -s", REMOTE.encode()))


if __name__ == "__main__":
    main()
