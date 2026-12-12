"""Runs tests/e2e/library.e2e.js: the Library clicked through in a real browser (phone and sign
layouts) against a throwaway server with made-up videos and photos. Skipped where Node or
Playwright isn't installed."""
import json, os, shutil, socket, subprocess, sys, time
from pathlib import Path

import pytest
from PIL import Image

HERE = Path(__file__).resolve().parent
APP = HERE.parent
SCRIPT = HERE / "e2e" / "library.e2e.js"


def _have_playwright():
    node = shutil.which("node")
    return node and subprocess.run([node, "-e", "require('playwright')"], capture_output=True,
                                   cwd=HERE / "e2e").returncode == 0


# CI sets BLOCKP_E2E_REQUIRED so a missing browser fails the run instead of skipping the test
pytestmark = pytest.mark.skipif(not _have_playwright() and not os.environ.get("BLOCKP_E2E_REQUIRED"),
                                reason="needs Node with Playwright")


def _library(root: Path):
    vids = root / "library" / "videos"
    vids.mkdir(parents=True)
    for vid, kind, year in [("half1", "halftime", 2024), ("half2", "halftime", 2023),
                            ("pre1", "pregame", 2024), ("other1", "other", 2023)]:
        shutil.copy(HERE / "e2e" / "clip.mp4", vids / f"{vid}.mp4")     # 20 s test pattern
        (vids / f"{vid}.json").write_text(json.dumps({"id": vid, "title": f"{kind} {vid}", "video": f"{vid}.mp4",
                                                      "kind": kind, "year": year}))
    for i, colour in enumerate(("orange", "purple")):              # for the upload step
        Image.new("RGB", (64, 48), colour).save(root / f"{'ab'[i]}.jpg")
    for album in ("PC Album", "Phone Album", "Sign Album"):
        d = root / "library" / "photos" / album
        d.mkdir(parents=True)
        for i, colour in enumerate(("red", "green", "blue")):
            Image.new("RGB", (64, 48), colour).save(d / f"p{i}.jpg")


def test_library_end_to_end(tmp_path):
    _library(tmp_path)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = dict(os.environ, BLOCKP_DATA=str(tmp_path), BLOCKP_LIBRARY=str(tmp_path / "library"),
               BLOCKP_PORT=str(port), BLOCKP_LED_SOCK=str(tmp_path / "leds.sock"))
    server = subprocess.Popen([sys.executable, str(APP / "server.py")], cwd=APP, env=env,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", port), 0.2).close()
                break
            except OSError:
                time.sleep(0.1)
        run = subprocess.run(["node", str(SCRIPT), f"http://127.0.0.1:{port}", str(tmp_path / "a.jpg")], capture_output=True, text=True,
                             timeout=300, cwd=HERE / "e2e")
    finally:
        server.terminate()
        server.wait(10)
    results = [json.loads(line) for line in run.stdout.splitlines() if line.startswith("{")]
    failed = [f"{r['name']}: {r['info']}" for r in results if not r["ok"]]
    assert len(results) >= 45, run.stdout + run.stderr
    assert not failed, "\n".join(failed)
