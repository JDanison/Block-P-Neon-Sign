"""The sign's server for change.e2e.js, on two ports like lockdown_server.py, with a stand-in for the
installer: it waits for the request and writes the same notes (the real one is in test_updater.py)."""
import asyncio, json, runpy, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))
import server, updater


async def installer():
    p = server.CHANGES
    while True:
        await asyncio.sleep(0.1)
        if not p.request.exists():
            continue
        what = p.request.read_text()
        p.request.unlink()
        note = lambda **k: updater.write(p.state, json.dumps({"number": 100, **k}).encode())
        note(status="installing", at=1)
        await asyncio.sleep(1.5)
        if what == "install":
            d, _ = updater.read_change(p.file, updater.Places(p.root / "fresh", p.home))
            if d["title"] == "Doesn’t work":
                note(status="failed", message="It didn’t work properly, so the sign went back to how it was", at=2)
                continue
            updater.write(p.app / "change.json", json.dumps({"title": d["title"], "features": []}).encode())
            p.old.mkdir(exist_ok=True)
        else:
            p.old.rmdir()
            (p.app / "change.json").unlink()
        note(status="installed" if what == "install" else "undone", at=3, again=True)


started = server.on_startup


async def on_startup(app):
    await started(app)
    app["installer"] = asyncio.create_task(installer())

server.on_startup = on_startup
runpy.run_path(str(HERE / "lockdown_server.py"))
