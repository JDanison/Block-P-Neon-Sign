"""The sign's clock: which time zones a phone may ask for, and what follows when it changes."""
import asyncio, os
from datetime import datetime

import pytest

import hw, server
from test_wifi_setup import Radio

needs_zones = pytest.mark.skipif(not os.path.isdir(hw.ZONES), reason="needs the system's time zone files")


@needs_zones
def test_real_places_are_accepted():
    for z in ("America/Chicago", "America/Indiana/Indianapolis", "America/Argentina/Buenos_Aires", "Asia/Kolkata", "Europe/London"):
        assert hw.clean_zone(z) == z


@needs_zones
@pytest.mark.parametrize("bad", [None, 5, True, [], {}, "", "UTC", "Etc/UTC", "GMT", "America", "America/", "America/Nowhere", "america/chicago",
    "America/Argentina", "right/America/Chicago", "posix/America/Chicago", "America/../../../../etc/passwd", "../../../etc/passwd",
    "/etc/passwd", "America/Chicago\n", "America/Chicago\0", "America/Chicago ", " America/Chicago", "America/Chicago;reboot", "America/$(reboot)",
    "--help", "America/--help", "America/" + "a" * 100000, "America/Chicago/../Chicago", "Américа/Chicago"])
def test_anything_else_is_not(bad):
    assert hw.clean_zone(bad) is None


@pytest.fixture
def clock(monkeypatch, live_sign):
    """Pretend zones: the sign starts in New York at 23:30, which is 22:30 in Chicago and 5:30 in Berlin."""
    times = {"America/New_York": (23, 30), "America/Chicago": (22, 30), "Europe/Berlin": (5, 30)}
    live_sign.timezone, live_sign.asked, live_sign.works = "America/New_York", [], True

    async def change(zone):
        live_sign.asked.append(zone)
        await asyncio.sleep(0)
        if live_sign.works:
            live_sign.now = zone
        return live_sign.works

    class Now(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2027, 1, 2, *times[live_sign.now])
    live_sign.now = live_sign.timezone
    monkeypatch.setattr(hw, "set_timezone", change)
    monkeypatch.setattr(hw, "timezone", lambda: live_sign.now)
    monkeypatch.setattr(hw, "clean_zone", lambda z: z if isinstance(z, str) and z in times else None)
    monkeypatch.setattr(server, "datetime", Now)
    return live_sign


def ask(sign, zone):
    asyncio.run(sign.command({"type": "timezone", "zone": zone}))


def test_a_phone_changes_it(clock):
    ask(clock, "America/Chicago")
    assert clock.timezone == "America/Chicago"


def test_the_same_zone_changes_nothing(clock):
    ask(clock, "America/New_York")
    assert clock.asked == []


@pytest.mark.parametrize("bad", [None, 7, {}, "x", "UTC", "--help"])
def test_nonsense_never_reaches_the_system(clock, bad):
    ask(clock, bad)
    assert clock.asked == [] and clock.timezone == "America/New_York"


def test_a_failed_change_keeps_the_old_zone(clock):
    clock.works = False
    ask(clock, "America/Chicago")
    assert clock.timezone == "America/New_York"


@pytest.mark.parametrize("zone, asleep", [("America/Chicago", False), ("Europe/Berlin", True)])
def test_the_night_schedule_follows(clock, zone, asleep):
    clock.settings["schedule"] = {"enabled": True, "off": "23:00", "on": "07:00"}
    clock.sleeping = True
    ask(clock, zone)
    assert clock.sleeping is asleep


def test_someone_who_woke_it_at_night_keeps_it_on(clock):
    clock.settings["schedule"] = {"enabled": True, "off": "23:00", "on": "07:00"}
    clock.sleeping = False
    ask(clock, "Europe/Berlin")
    assert clock.sleeping is False


def test_no_schedule_no_sleep(clock):
    clock.settings["schedule"] = {"enabled": False, "off": "22:00", "on": "23:00"}
    ask(clock, "America/Chicago")
    assert clock.sleeping is False


def test_twenty_phones_at_once(clock):
    async def all_of_them():
        await asyncio.gather(*(clock.command({"type": "timezone", "zone": z}) for z in ["America/Chicago", "Europe/Berlin"] * 10))
    asyncio.run(all_of_them())
    assert clock.timezone == clock.now


@pytest.mark.parametrize("kind, network", [("beside", "Near"), ("alone", "Far")])
@pytest.mark.parametrize("trouble", [None, "refused", "crash"])
def test_wifi_setup_sets_it_and_survives_trouble(clock, monkeypatch, kind, network, trouble):
    radio = Radio(monkeypatch, kind=kind)
    clock.works = trouble != "refused"
    if trouble == "crash":
        async def crash(zone):
            raise OSError
        monkeypatch.setattr(hw, "set_timezone", crash)

    async def trip():
        setup = clock.setup
        await setup.start()
        await until(lambda: (setup.state or {}).get("status") == "ready")
        assert await setup.join(network, "wrongpass", False, "America/Chicago")
        await until(lambda: setup.state["status"] == "ready" and setup.state["message"])
        assert clock.asked == [], "changed before the sign had joined"
        assert await setup.join(network, "rightpass", False, "America/Chicago")
        await asyncio.wait_for(setup.task, 5)
        assert setup.state["status"] == "done" and radio.on == network
    asyncio.run(trip())
    assert clock.timezone == ("America/New_York" if trouble else "America/Chicago")


def test_wifi_setup_without_a_zone_keeps_it(clock, monkeypatch):
    Radio(monkeypatch)

    async def trip():
        await clock.setup.start()
        await until(lambda: (clock.setup.state or {}).get("status") == "ready")
        assert await clock.setup.join("Near", "rightpass", False)
        await asyncio.wait_for(clock.setup.task, 5)
    asyncio.run(trip())
    assert clock.asked == []


async def until(true):
    for _ in range(300):
        if true():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("never happened")
