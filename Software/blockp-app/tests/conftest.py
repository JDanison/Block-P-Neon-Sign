"""Tests run on any computer: no Pi, strip or screen needed. Data goes to a temporary folder."""
import os, sys, tempfile
from pathlib import Path

_tmp = Path(tempfile.mkdtemp(prefix="blockp-test-"))
os.environ.setdefault("BLOCKP_DATA", str(_tmp / "data"))
os.environ.setdefault("BLOCKP_LIBRARY", str(_tmp / "data" / "library"))
os.environ.setdefault("BLOCKP_LED_SOCK", str(_tmp / "leds.sock"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
