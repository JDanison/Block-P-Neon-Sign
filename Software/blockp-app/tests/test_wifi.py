"""The Wi-Fi page's side of the server, on a pretend NetworkManager: what it lists, the default network, forgetting,
and the sign finding its way back to the default. Plus the nmcli commands on a real one, where there is one."""
import asyncio, json, os, random, subprocess

import pytest

import hw, server
from fake_nm import FakeNM
from live import running

ODD = ["we:ird\\", "-rf", "a\\:b", "uuid", "'; reboot #", "two\nlines", " spaces ", "<img src=x onerror=alert(1)>", "🏈" * 8]


@pytest.fixture
def nm(monkeypatch):
    nm = FakeNM()
    monkeypatch.setattr(hw, "run", nm.run)
    return nm


@pytest.fixture
def sign(monkeypatch, nm):
    s = server.Sign()
    s.toasts = []

    async def toast(text):
        s.toasts.append(text)
    for name, f in (("toast", toast), ("save_soon", lambda: None), ("save_now", lambda: None)):
        monkeypatch.setattr(s, name, f)
    monkeypatch.setattr(server, "sign", s)
    return s


@pytest.fixture
def homes(nm):
    """Two home networks, like John's, with the sign on the second."""
    for ssid in ("Home", "Attic"):
        nm.on_air(ssid, ssid + "-pass", channels=(112, 1))
        nm.up(nm.save(ssid, ssid + "-pass"))
    return nm


def defaults():
    return [s["ssid"] for s in asyncio.run(hw.wifi_saved()) if s["default"]]


async def tell(sign, local=True, **c):
    await sign.command(c, local=local)
    for _ in range(200):
        await asyncio.sleep(0.002)
        if sign.wifi["status"] != "connecting":
            break


def test_what_the_page_gets(homes):
    homes.save("Grandma", "x")
    homes.on_air("Cafe", signal=20)
    asyncio.run(hw.wifi_default("Grandma"))
    d = asyncio.run(hw.wifi_scan())
    assert d["current"] == "Attic" and d["link"] == {"ip": "192.0.2.32", "router": "192.0.2.1", "dns": "192.0.2.1", "mac": "02:00:00:00:00:01", "band": "5 GHz"}
    assert [(n["ssid"], n["connected"], n["saved"], n["secure"], n["bands"]) for n in d["networks"]] == [
        ("Attic", True, True, True, ["2.4 GHz", "5 GHz"]), ("Home", False, True, True, ["2.4 GHz", "5 GHz"]), ("Cafe", False, False, False, ["2.4 GHz"])]
    assert d["saved"][0] == {"ssid": "Grandma", "default": True} and len(d["saved"]) == 3
    assert "pass" not in json.dumps(d) and "uuid" not in json.dumps(d)
    homes.active = None
    assert asyncio.run(hw.wifi_scan())["link"] is None


@pytest.mark.parametrize("ssid", ODD)
def test_odd_names_are_listed_kept_and_forgotten_exactly(nm, ssid):
    nm.save("Home", "x")
    nm.save("Wired", type="802-3-ethernet", name=ssid)
    nm.save(ssid, "x")
    assert asyncio.run(hw.wifi_default(ssid)) and defaults() == [ssid]
    nm.on_air(ssid, "x")
    nm.on_air("Home", "x")
    if "\n" not in ssid:                             # nmcli prints a line break as it is; such a network can't be listed
        assert ssid in [n["ssid"] for n in asyncio.run(hw.wifi_scan())["networks"]]
    assert "Home" in [n["ssid"] for n in asyncio.run(hw.wifi_scan())["networks"]]
    assert asyncio.run(hw.wifi_forget(ssid))
    assert sorted(c["ssid"] for c in nm.saved.values()) == ["Home", "Wired"]


def test_one_default_at_most_and_it_wins_after_a_restart(homes):
    assert defaults() == []
    for pick in ("Home", "Attic", "Home"):
        assert asyncio.run(hw.wifi_default(pick)) and defaults() == [pick]
        homes.active = None
        homes.settle()
        assert homes.on == pick
    assert asyncio.run(hw.wifi_default("Home", False)) and defaults() == []
    assert not asyncio.run(hw.wifi_default("Nowhere")) and defaults() == []
    asyncio.run(hw.wifi_default("Attic"))
    assert asyncio.run(hw.wifi_default("Home", False)) and defaults() == ["Attic"]       # turning another one off changes nothing
    homes.readonly = True
    assert not asyncio.run(hw.wifi_default("Home")) and defaults() == ["Attic"]


def test_a_new_password_keeps_it_the_default_and_a_wrong_one_changes_nothing(homes):
    asyncio.run(hw.wifi_default("Home"))
    homes.air["Home"]["password"] = "changed it"
    before = dict(homes.saved)
    ok, message = asyncio.run(hw.wifi_connect("Home", "wrong one"))
    assert not ok and message.startswith("Wrong password") and homes.saved == before
    assert asyncio.run(hw.wifi_connect("Home", "changed it"))[0]
    assert homes.on == "Home" and defaults() == ["Home"] and len(homes.saved) == 2


def test_a_failed_join_never_deletes_something_else(homes):
    homes.save("LAN", type="802-3-ethernet", name="Evil")
    homes.on_air("Evil", "secret")
    assert not asyncio.run(hw.wifi_connect("Evil", "wrong one"))[0]
    assert sorted(c["name"] for c in homes.saved.values()) == ["Attic", "Evil", "Home"]


def test_goes_back_to_the_default_by_itself(sign, homes):
    async def go():
        assert await sign.try_default() is False and homes.on == "Attic"                 # no default: stay
        await hw.wifi_default("Home")
        del homes.air["Home"]
        assert await sign.try_default() is True and homes.on == "Attic"                  # not in range: look again later
        homes.on_air("Home", "Home-pass", signal=20)
        assert await sign.try_default() is True and homes.on == "Attic"                  # too weak to be worth it
        homes.on_air("Home", "Home-pass")
        sign.downloads["x"] = {"status": "downloading"}
        assert await sign.try_default() is False and homes.on == "Attic"                 # not during a download
        sign.downloads.clear()
        assert await sign.try_default() is False and homes.on == "Home"
        scans = len([c for c in homes.calls if "list" in c])
        assert await sign.try_default() is False and len([c for c in homes.calls if "list" in c]) == scans   # on it: no scanning
        assert sign.wifi["status"] == "idle"
    asyncio.run(go())


def test_a_default_that_wont_connect_doesnt_cost_the_network_that_works(sign, homes):
    async def go():
        await hw.wifi_default("Home")
        homes.air["Home"]["password"] = "changed"
        assert await sign.try_default() is True
        assert homes.on == "Attic" and sign.wifi["status"] == "idle"
    asyncio.run(go())


def test_a_network_someone_picked_is_left_alone_until_it_drops(sign, homes):
    async def go():
        await hw.wifi_default("Home")
        await tell(sign, type="wifi_connect", ssid="Attic")
        assert await sign.try_default() is False and homes.on == "Attic"
        gone = homes.air.pop("Attic")
        homes.settle()
        assert homes.on == "Home" and await sign.try_default() is False
        homes.air["Attic"] = gone
        homes.up(next(u for u, c in homes.saved.items() if c["ssid"] == "Attic"))        # ends up there by itself
        await sign.try_default()
        assert homes.on == "Home"
    asyncio.run(go())


def test_someone_changing_it_during_the_scan_wins(sign, homes):
    async def go():
        await hw.wifi_default("Home")
        homes.on_air("Cafe")
        homes.delay = 0.02
        task = asyncio.create_task(sign.try_default())
        await asyncio.sleep(0.09)
        homes.up(homes.save("Cafe"))
        await task
        assert homes.on == "Cafe"
    asyncio.run(go())


def test_the_check_backs_off_and_survives_errors(sign, monkeypatch):
    waits, answers = [], [True] * 6 + [OSError("x"), False, True]

    async def sleep(s):
        waits.append(s / 60)

    async def look():
        if not answers:
            raise asyncio.CancelledError
        a = answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a
    monkeypatch.setattr(sign, "try_default", look)
    monkeypatch.setattr(server.asyncio, "sleep", sleep)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(sign.keep_default())
    assert waits == [3, 6, 12, 24, 48, 60, 60, 60, 3, 6]


def test_commands(sign, homes):
    async def go():
        await tell(sign, type="wifi_default", ssid="Home", on=True)
        assert sign.toasts[-1] == "Home is now the default" and homes.on == "Attic"      # choosing it doesn't move the sign
        assert await sign.try_default() is False and homes.on == "Attic"
        await tell(sign, type="wifi_forget", ssid="Attic")
        homes.settle()
        assert sign.toasts[-1] == "Forgot Attic" and homes.on == "Home"
        homes.readonly = True
        await tell(sign, type="wifi_forget", ssid="Home")
        assert sign.toasts[-1].startswith("Couldn’t forget") and homes.on == "Home"
        for bad in ("", "  ", None, "a" * 33, "é" * 17, "\ud800" * 20, [], 5 * "toolong "):
            for t in ("wifi_connect", "wifi_forget", "wifi_default"):
                await tell(sign, type=t, ssid=bad, on=True)
        assert homes.on == "Home" and len(homes.saved) == 1
    asyncio.run(go())


@pytest.mark.parametrize("t,left", [("wifi_forget", 1), ("wifi_default", 2)])
def test_from_a_phone_it_waits_for_the_sign(sign, homes, t, left):
    async def go():
        await sign.command({"type": t, "ssid": "Home", "on": True}, local=False)
        assert sign.approval and "Home" in sign.approval["text"] and len(homes.saved) == 2 and not any("modify" in c for c in homes.calls)
        sign.wifi = {"status": "connecting", "ssid": "Attic", "message": None}            # the tap comes at a bad moment
        await sign.answer(sign.approval["id"], True)
        assert len(homes.saved) == 2 and sign.toasts[-1] == server.WIFI_BUSY
        sign.wifi = {"status": "idle", "ssid": None, "message": None}
        await sign.command({"type": t, "ssid": "Home", "on": True}, local=False)
        await sign.answer(sign.approval["id"], True)
        assert len(homes.saved) == left and (t == "wifi_forget" or [s["ssid"] for s in await hw.wifi_saved() if s["default"]] == ["Home"])
    asyncio.run(go())


def test_many_screens_share_one_scan(sign, homes):
    homes.delay = 0.02

    async def go():
        async with running() as (http, base):
            async def get(q=""):
                async with http.get(base + "/api/wifi" + q) as r:
                    return await r.json()
            got = await asyncio.gather(*(get() for _ in range(20)))
            assert all(g == got[0] for g in got) and sum("list" in c for c in homes.calls) == 1
            quick = await get("?scan=0")
            assert quick["current"] == "Attic" and homes.calls[-1] and any(c[-1] == "no" for c in homes.calls if "list" in c)
    asyncio.run(go())


@pytest.mark.parametrize("seed", range(6))
def test_a_hundred_random_days(sign, homes, seed):
    """Networks come and go, people tap at random, the sign restarts. It's never left offline while a saved network
    that works is in range, never gets two defaults, and never forgets anything by itself."""
    rnd = random.Random(seed)
    homes.save("LAN", type="802-3-ethernet")
    nets = {"Home": "Home-pass", "Attic": "Attic-pass", "Cafe": ""}

    async def go():
        for _ in range(100):
            ssid, want = rnd.choice(list(nets)), {c["ssid"] for c in homes.saved.values()}
            act = rnd.randrange(8)
            if act == 0:
                homes.air.pop(ssid, None)
            elif act <= 2:
                homes.on_air(ssid, nets[ssid], rnd.randint(5, 99))
            elif act == 3:
                await tell(sign, type="wifi_default", ssid=ssid, on=rnd.random() < .8)
            elif act == 4:
                await tell(sign, type="wifi_connect", ssid=ssid, password=rnd.choice([nets[ssid], "wrong one"]))
            elif act == 5:
                homes.active = sign.wifi_picked = None                                   # a restart
            elif act == 6 and rnd.random() < .3:
                await tell(sign, type="wifi_forget", ssid=ssid)
                want.discard(ssid)
            homes.settle()
            await sign.try_default()
            homes.settle()
            saved = await hw.wifi_saved()
            assert sum(s["default"] for s in saved) <= 1 and {c["ssid"] for c in homes.saved.values()} >= want
            assert homes.on or not any(c["ssid"] in homes.air and homes.air[c["ssid"]]["password"] == c["password"] for c in homes.saved.values() if c["auto"])
    asyncio.run(go())


@pytest.mark.skipif(not os.environ.get("BLOCKP_REAL_NM"), reason="changes this computer's saved networks")
def test_on_a_real_networkmanager():
    names = ["Home", "a:b", " spaces ", "uuid"]         # Ubuntu's NetworkManager 1.46 itself crashes on saving the others
    def cli(*a):
        return subprocess.run(["nmcli", *a], capture_output=True, text=True, check=True, env=hw.ENV).stdout
    try:
        for ssid in names:
            cli("con", "add", "type", "wifi", "ifname", "wlan0", "con-name", "blockp-test", "ssid", ssid, "wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.psk", "x" * 8)
        for ssid in names:
            assert asyncio.run(hw.wifi_default(ssid)) and defaults() == [ssid]
        assert asyncio.run(hw.wifi_connect("Home", "wrong one")) == (False, "Couldn’t connect. Try again.")      # no radio here
        cli("con", "clone", "--temporary", "uuid", asyncio.run(hw.wifi_saved())[0]["uuid"], "blockp-copy")
        assert "blockp-copy:100" in cli("-t", "-f", "NAME,AUTOCONNECT-PRIORITY", "con", "show")      # a new password keeps the default
        for ssid in names:
            assert asyncio.run(hw.wifi_forget(ssid)) and ssid not in [s["ssid"] for s in asyncio.run(hw.wifi_saved())]
        asyncio.run(hw.wifi_scan())                  # only mustn't fail
    finally:
        subprocess.run(["nmcli", "con", "delete", "id", "blockp-test"], capture_output=True)
