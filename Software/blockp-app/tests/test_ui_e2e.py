"""Runs the browser tests in tests/e2e against a throwaway server with made-up videos and photos:
library.e2e.js clicks through the Library (phone and sign layouts), and lockdown.e2e.js attacks the
sign from another website and checks that big actions wait for a tap on the sign, idle.e2e.js picks,
uploads and deletes idle screens, wifi_setup.e2e.js sets up the Wi-Fi from a phone, change.e2e.js
installs a change someone sent, and lights.e2e.js checks that the sound and screen lights keep time with
the video. Skipped where Node or Playwright isn't installed."""
import json, os, shutil, socket, subprocess, sys, time
from pathlib import Path

import pytest
from PIL import Image

HERE = Path(__file__).resolve().parent
APP = HERE.parent


def _have_playwright():
    node = shutil.which("node")
    return node and subprocess.run([node, "-e", "require('playwright')"], capture_output=True,
                                   cwd=HERE / "e2e").returncode == 0


# CI sets BLOCKP_E2E_REQUIRED so a missing browser fails the run instead of skipping the test
pytestmark = pytest.mark.skipif(not _have_playwright() and not os.environ.get("BLOCKP_E2E_REQUIRED"),
                                reason="needs Node with Playwright")


def _library(root: Path, clip=HERE / "e2e" / "clip.mp4"):                # 20 s test pattern
    vids = root / "library" / "videos"
    vids.mkdir(parents=True)
    for vid, kind, year in [("half1", "halftime", 2024), ("half2", "halftime", 2023),
                            ("pre1", "pregame", 2024), ("other1", "other", 2023)]:
        shutil.copy(clip, vids / f"{vid}.mp4")
        (vids / f"{vid}.json").write_text(json.dumps({"id": vid, "title": f"{kind} {vid}", "video": f"{vid}.mp4",
                                                      "kind": kind, "year": year}))
    for i, colour in enumerate(("orange", "purple")):              # for the upload step
        Image.new("RGB", (64, 48), colour).save(root / f"{'ab'[i]}.jpg")
    for album in ("PC Album", "Phone Album", "Sign Album"):
        d = root / "library" / "photos" / album
        d.mkdir(parents=True)
        for i, colour in enumerate(("red", "green", "blue")):
            Image.new("RGB", (64, 48), colour).save(d / f"p{i}.jpg")


def _free_ports():
    """A port that's free, with the next one up free too (see e2e/lockdown_server.py)."""
    while True:
        with socket.socket() as a, socket.socket() as b:
            a.bind(("127.0.0.1", 0))
            try:
                b.bind(("127.0.0.1", a.getsockname()[1] + 1))
            except (OSError, OverflowError):
                continue
            return a.getsockname()[1]


def _run(tmp_path, script, args, at_least, server_py=APP / "server.py", more_env=None, **library):
    """Start a server, run the script with args(port), and check every line it reports."""
    _library(tmp_path, **library)
    port = _free_ports()
    env = dict(os.environ, BLOCKP_DATA=str(tmp_path), BLOCKP_LIBRARY=str(tmp_path / "library"),
               BLOCKP_PORT=str(port), BLOCKP_MAPS_AFTER="1", BLOCKP_LED_SOCK=str(tmp_path / "leds.sock"), **(more_env or {}))
    server = subprocess.Popen([sys.executable, str(server_py)], cwd=APP, env=env,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", port), 0.2).close()
                break
            except OSError:
                time.sleep(0.1)
        run = subprocess.run(["node", str(HERE / "e2e" / script), *args(port)], capture_output=True, text=True,
                             timeout=300, cwd=HERE / "e2e")
    finally:
        server.terminate()
        server.wait(10)
    results = [json.loads(line) for line in run.stdout.splitlines() if line.startswith("{")]
    failed = [f"{r['name']}: {r['info']}" for r in results if not r["ok"]]
    assert not failed, "\n".join(failed)
    assert len(results) >= at_least, run.stdout + run.stderr


def test_library_end_to_end(tmp_path):
    _run(tmp_path, "library.e2e.js", lambda port: [f"http://127.0.0.1:{port}", str(tmp_path / "a.jpg")], 45)


def test_lockdown_end_to_end(tmp_path):
    _run(tmp_path, "lockdown.e2e.js", lambda port: [str(port)], 16, HERE / "e2e" / "lockdown_server.py")


def test_idle_screens_end_to_end(tmp_path):
    shutil.copy(HERE / "e2e" / "clip.mp4", tmp_path / "idle.mp4")
    Image.new("RGB", (1280, 800), "navy").save(tmp_path / "idle.png")
    (tmp_path / "broken.jpg").write_bytes((tmp_path / "idle.png").read_bytes()[:500])
    video = str(HERE / "e2e" / "clip.mp4") if shutil.which("ffmpeg") or os.environ.get("BLOCKP_E2E_REQUIRED") else "-"
    _run(tmp_path, "idle.e2e.js", lambda port: [str(port), str(tmp_path / "a.jpg"), video, str(tmp_path / "broken.jpg")],
         14, HERE / "e2e" / "lockdown_server.py")


def test_wifi_setup_end_to_end(tmp_path):
    _run(tmp_path, "wifi_setup.e2e.js", lambda port: [str(port)], 18, HERE / "e2e" / "wifi_setup_server.py")


def test_change_end_to_end(tmp_path):
    from change_files import Maker, make_key
    keys = {n: make_key(tmp_path, n) for n in ("main", "spare", "stranger")}
    m = Maker(tmp_path, keys)
    shutil.copytree(tmp_path / "root", tmp_path / "root" / "fresh")          # the stand-in installer's view
    for name, d in {"good": dict(title="Game day look", text="Adds a button that turns the lights gold before each game."),
                    "fails": dict(title="Doesn’t work", text="Breaks.", number=101), "forged": dict(key="stranger")}.items():
        (tmp_path / name).write_bytes(m.make(**d))
    shots = os.environ.get("BLOCKP_SHOTS", "")
    _run(tmp_path, "change.e2e.js", lambda port: [str(port), *(str(tmp_path / n) for n in ("good", "fails", "forged")), shots],
         11, HERE / "e2e" / "change_server.py", more_env={"BLOCKP_ROOT": str(tmp_path / "root")})


@pytest.mark.skipif(not shutil.which("ffmpeg") and not os.environ.get("BLOCKP_E2E_REQUIRED"), reason="needs ffmpeg")
def test_lights_follow_the_video_end_to_end(tmp_path):
    clip = tmp_path / "beat.mp4"                    # a red second with a beep at its start, then a blue one
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=red:size=320x200:rate=30:duration=20",
                    "-f", "lavfi", "-i", "aevalsrc='0.6*lt(mod(t,2),0.15)*sin(2*PI*110*t)':d=20:s=44100",
                    "-vf", "drawbox=c=blue:t=fill:enable='gte(mod(t,2),1)'", "-pix_fmt", "yuv420p", str(clip)], check=True)
    _run(tmp_path, "lights.e2e.js", lambda port: [f"http://127.0.0.1:{port}"], 15, clip=clip)
