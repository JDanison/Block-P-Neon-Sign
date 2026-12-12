from datetime import datetime

import schedule as SCH


def ev(**kw):
    base = {"time": "07:30", "days": [0, 2], "action": {"type": "lights_on"}}
    base.update(kw)
    return base


def test_clean_event_rejects_bad_input():
    assert SCH.clean_event(ev(time="25:00"), []) is None
    assert SCH.clean_event(ev(days=[]), []) is None
    assert SCH.clean_event(ev(action={"type": "explode"}), []) is None
    assert SCH.clean_event(ev(action={"type": "preset", "preset": "missing"}), []) is None
    assert SCH.clean_event(ev(date="2026-13-01"), []) is None


def test_clean_event_keeps_good_input():
    e = SCH.clean_event(ev(days=[2, "0", 9, 2]), [])
    assert e["days"] == [0, 2] and e["enabled"] is True and e["action"] == {"type": "lights_on"}
    once = SCH.clean_event(ev(date="2026-12-25"), [])
    assert once["date"] == "2026-12-25" and "days" not in once
    p = {"id": "p1"}
    assert SCH.clean_event(ev(action={"type": "preset", "preset": "p1"}), [p])["action"]["preset"] == "p1"


def test_due_weekly_one_time_and_disabled():
    mon = datetime(2026, 12, 14, 7, 30)          # a Monday
    weekly = SCH.clean_event(ev(), [])
    once = SCH.clean_event(ev(date="2026-12-14", days=None), [])
    off = dict(weekly, enabled=False, id="x")
    assert {e["id"] for e in SCH.due([weekly, once, off], mon)} == {weekly["id"], once["id"]}
    assert SCH.due([weekly], datetime(2026, 12, 15, 7, 30)) == []      # Tuesday isn't chosen
    assert SCH.due([weekly], datetime(2026, 12, 14, 7, 31)) == []      # missed minutes don't replay


def test_make_preset_names_and_forces_on():
    p = SCH.make_preset([{"name": "Preset 1"}], {"on": False, "mode": "wave", "junk": 1})
    assert p["name"] == "Preset 2" and p["lights"] == {"on": True, "mode": "wave"}


def at(h, m):
    return datetime(2026, 12, 12, h, m)


def test_night_window_across_midnight():
    assert SCH.in_night(at(23, 0), "23:00", "07:00")
    assert SCH.in_night(at(2, 0), "23:00", "07:00")
    assert SCH.in_night(at(6, 59), "23:00", "07:00")
    assert not SCH.in_night(at(7, 0), "23:00", "07:00")
    assert not SCH.in_night(at(12, 0), "23:00", "07:00")


def test_night_window_same_day_and_empty():
    assert SCH.in_night(at(3, 0), "01:00", "06:00")
    assert not SCH.in_night(at(0, 30), "01:00", "06:00")
    assert not SCH.in_night(at(3, 0), "05:00", "05:00")
