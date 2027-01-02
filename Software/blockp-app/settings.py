"""Saved settings. Written atomically (temp file, fsync, rename), so a power cut can't corrupt them.
Each start also keeps a copy of the last file that loaded cleanly (settings.json.bak), and falls back
to it if settings.json is ever damaged, for example by a failing SD card."""
import copy, json, os, re
from pathlib import Path

import lights as L, meta, schedule as SCH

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
        "idle_screen": "formation",   # an id from idle.py; if it's gone, the formation shows
        "idle_on": True,              # off: plain black when nothing is playing
        "idle_style": "animated",     # animated | still, for a picture that can move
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


# What each setting may be. A value that doesn't fit is ignored and the old one stays, so a garbled
# message or a hand-edited backup can't save something the sign would then crash on at every start.
_TIME = re.compile(r"([01]\d|2[0-3]):[0-5]\d")
_HEX = re.compile(r"#[0-9a-fA-F]{6}")


def _between(lo, hi):
    return lambda v: lo <= v <= hi


RULES = {
    ("display", "brightness"): _between(1, 100),
    ("audio", "volume"): _between(0, 100),
    ("lights", "mode"): lambda v: v in L.MODES,
    ("lights", "color"): lambda v: v in L.COLORS or bool(_HEX.fullmatch(v)),
    ("lights", "brightness"): _between(0, 100),
    ("lights", "speed"): _between(0, 5),
    ("playback", "startup"): lambda v: v in ("idle", "videos", "shuffle_videos", "photos"),
    ("playback", "slide_seconds"): _between(1, 3600),
    ("playback", "idle_screen"): lambda v: bool(re.fullmatch(r"[a-z0-9_]{1,40}", v)),
    ("playback", "idle_style"): lambda v: v in ("animated", "still"),
    ("shuffle", "kinds"): lambda v: all(k in meta.KINDS for k in v),
    ("shuffle", "seasons"): lambda v: len(v) <= 200 and all(type(y) is int and 0 < y < 10000 for y in v),
    ("schedule", "off"): lambda v: bool(_TIME.fullmatch(v)),
    ("schedule", "on"): lambda v: bool(_TIME.fullmatch(v)),
    ("screen", "rotation"): lambda v: v in (0, 180),
    ("screen", "auto_close"): _between(0, 3600),
    ("name",): lambda v: 0 < len(v) <= 40,
}


def _kind(v):
    return "number" if type(v) in (int, float) else type(v)


def _merge(base, extra, path=()):
    out = copy.deepcopy(base)
    for k, v in (extra or {}).items():
        if k not in out or _kind(v) != _kind(out[k]):        # a key we no longer use, or the wrong type
            continue
        here = path + (k,)
        if isinstance(v, dict):
            out[k] = _merge(out[k], v, here)
        elif here not in RULES or RULES[here](v):
            out[k] = copy.deepcopy(v)
    return out


def check(section, changes, current) -> dict:
    """One section with these changes, minus any that don't fit. Copies only that section, so a slider
    drag costs the same however many presets and events are saved."""
    return _merge(current, changes, (section,))


def _clean_lists(s):
    """Presets and events are lists of records, so each one is checked by itself and bad ones dropped."""
    presets, seen = [], set()
    for p in s["presets"]:
        if (isinstance(p, dict) and isinstance(p.get("id"), str) and 0 < len(p["id"]) <= 64 and p["id"] not in seen
                and isinstance(p.get("lights"), dict) and len(presets) < SCH.MAX_PRESETS):
            seen.add(p["id"])
            presets.append({"id": p["id"], "name": SCH.clean_name(p.get("name"), "Preset"),
                            "lights": _merge(DEFAULTS["lights"], p["lights"], ("lights",))})
    s["presets"] = presets
    events = [SCH.clean_event(e, presets) for e in s["events"]]
    s["events"] = [e for e in events if e][:SCH.MAX_EVENTS]
    return s


def _read(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("not a settings file")
    return _clean_lists(_merge(DEFAULTS, data))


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
    """Apply a partial update, keeping only known keys with values that fit."""
    if not isinstance(changes, dict):
        return copy.deepcopy(settings)
    out = _merge(settings, changes)
    return _clean_lists(out) if "presets" in changes or "events" in changes else out
