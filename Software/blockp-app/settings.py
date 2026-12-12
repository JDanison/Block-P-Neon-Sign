"""Saved settings. Written atomically (temp file, fsync, rename), so a power cut can't corrupt them.
Each start also keeps a copy of the last file that loaded cleanly (settings.json.bak), and falls back
to it if settings.json is ever damaged, for example by a failing SD card."""
import copy, json, os
from pathlib import Path

DATA = Path(os.environ.get("BLOCKP_DATA", Path.home() / "blockp"))
FILE = DATA / "settings.json"
BACKUP = DATA / "settings.json.bak"

DEFAULTS = {
    "display": {"brightness": 80},
    "audio": {"volume": 18, "muted": False},
    "lights": {"on": True, "mode": "solid", "color": "gold", "brightness": 70, "speed": 1.0},
    "playback": {
        "startup": "idle",            # idle | videos | shuffle_videos | photos
        "slide_seconds": 8,
        "ken_burns": True,            # slow pan and zoom on photos
        "show_titles": True,          # show the title for a few seconds when a video starts
        "idle_style": "animated",     # animated | still
        "idle_clock": False,          # small clock on the idle screen
    },
    # Which videos Shuffle picks from (also used by Shuffle at startup and by scheduled shuffles).
    # seasons is a list of season start years; empty means every season.
    "shuffle": {"kinds": ["halftime", "pregame", "other"], "seasons": []},
    "schedule": {"enabled": False, "off": "23:00", "on": "07:00"},
    # Saved light looks: [{"id", "name", "lights": {"on", "mode", "color", "brightness", "speed"}}]
    "presets": [],
    # Scheduled events: [{"id", "enabled", "time": "HH:MM", "days": [0-6, Monday = 0] or "date": "YYYY-MM-DD",
    #                     "action": {"type": ..., "preset": id}}]. One-date events remove themselves once run.
    "events": [],
    "screen": {"rotation": 180, "auto_close": 15},
    "name": "Block P",
}


def _merge(base, extra):
    out = copy.deepcopy(base)
    for k, v in (extra or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        elif k in out:                       # ignore keys we no longer use
            out[k] = v
    return out


def _read(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("not a settings file")
    return _merge(DEFAULTS, data)


def load() -> dict:
    """The saved settings. A file that loads cleanly is copied to the backup; a damaged one is set
    aside (settings.json.bad) and the backup is used instead."""
    try:
        settings = _read(FILE)
    except FileNotFoundError:
        settings = None
    except (ValueError, UnicodeDecodeError, OSError) as e:
        print(f"settings.json is damaged ({type(e).__name__}); using the backup copy", flush=True)
        try:
            os.replace(FILE, FILE.with_suffix(".json.bad"))
        except OSError:
            pass
        settings = None
    else:
        _write(BACKUP, settings)
        return settings
    try:
        return _read(BACKUP)
    except (FileNotFoundError, ValueError, UnicodeDecodeError, OSError):
        return copy.deepcopy(DEFAULTS)


def _write(path, settings):
    DATA.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(settings, f, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def save(settings: dict):
    _write(FILE, settings)


def patch(settings: dict, changes: dict) -> dict:
    """Apply a partial update, keeping only known keys."""
    return _merge(settings, changes)
