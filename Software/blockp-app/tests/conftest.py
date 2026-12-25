"""Tests run on any computer: no Pi, strip or screen needed. Data goes to a temporary folder."""
import os, sys, tempfile
from pathlib import Path

import pytest

_tmp = Path(tempfile.mkdtemp(prefix="blockp-test-"))
os.environ.setdefault("BLOCKP_DATA", str(_tmp / "data"))
os.environ.setdefault("BLOCKP_LIBRARY", str(_tmp / "data" / "library"))
os.environ.setdefault("BLOCKP_LED_SOCK", str(_tmp / "leds.sock"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture
def live_sign(monkeypatch):
    """A fresh sign behind the server that saves nothing and has no real Wi-Fi."""
    import server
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


@pytest.fixture(scope="session")
def keys(tmp_path_factory):
    from change_files import make_key
    d = tmp_path_factory.mktemp("keys")
    return {n: make_key(d, n) for n in ("main", "spare", "stranger", "main2")}


@pytest.fixture
def m(tmp_path, keys):
    """Makes files with a change for a pretend sign (see change_files.py)."""
    from change_files import Maker
    return Maker(tmp_path, keys)
