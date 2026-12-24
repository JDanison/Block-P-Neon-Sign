"""Wi-Fi setup by phone, with a pretend radio: the whole trip, wrong passwords, giving up at every step, and
phones on the temporary Wi-Fi trying to reach more than the setup page."""
import asyncio, random

import pytest

import guard, hw, server, wifi_setup
from live import running

PHONE = "10.42.0.50"


class Radio:
    """Stands in for hw's nmcli calls and remembers what the Wi-Fi is doing: on is wlan0's network, and
    spot the temporary Wi-Fi's channel. Like the real one, it can only join on that channel meanwhile."""
    def __init__(self, monkeypatch, saved=True, kind="beside"):
        self.on, self.log, self.kind, self.right, self.delay, self.broken = "Home" if saved else None, [], kind, "rightpass", 0, False
        self.before, self.channel, self.answers = "uuid-home" if saved else None, None, []
        self.rejoining = False
        self.hold = None                              # an Event: joining takes until it's set
        for name in ("wifi_active", "wifi_scan", "hotspot_start", "hotspot_stop", "wifi_connect", "wifi_up"):
            monkeypatch.setattr(hw, name, getattr(self, name))
        monkeypatch.setattr(wifi_setup, "READ_SECONDS", 0.05)
        monkeypatch.setattr(wifi_setup, "SEE_SECONDS", 0.3)

    async def wifi_active(self):
        return self.before if self.on == "Home" else self.on

    async def wifi_scan(self, spots=None):
        busy = self.rejoining
        await asyncio.sleep(self.delay)
        if self.broken:
            raise OSError("no radio")
        assert not self.channel, "scanned while phones were connected"
        assert not busy, "scanned while joining again"
        spots.update({"Near": [112, 11, 1], "Far": [1], "Fast": [36], "Odd": [13]})
        return {"networks": [{"ssid": n, "signal": 80, "secure": n != "Cafe", "connected": False, "saved": False}
                             for n in ("Home <b>&\"' 🏈", "Near", "Far", "Cafe")]}

    async def hotspot_start(self, ssid, password, channel):
        assert not self.channel
        await asyncio.sleep(self.delay)
        self.log.append(("hotspot", ssid, password, channel))
        self.on, self.channel = None, channel if self.kind else None
        return self.kind

    async def hotspot_stop(self):
        await asyncio.sleep(self.delay)
        self.channel = None

    async def wifi_connect(self, ssid, password="", hidden=False, spot=None):
        assert spot == self.channel, "tried on another channel than the temporary Wi-Fi's"
        self.log.append(("join", ssid, password, hidden, spot))
        await (self.hold.wait() if self.hold else asyncio.sleep(self.delay or 0.02))
        if self.answers:
            return False, self.answers.pop(0)
        if password == self.right:
            self.on = ssid
            return True, f"Connected to {ssid}"
        return False, "Wrong password. Try again."

    async def wifi_up(self, uuid):
        self.log.append(("up", uuid))
        assert not self.channel
        self.rejoining = True
        await asyncio.sleep(self.delay)
        self.rejoining = False
        self.on = "Home" if uuid == "uuid-home" else uuid


@pytest.fixture
def sign(live_sign):
    return live_sign


@pytest.fixture
def remote(monkeypatch):
    """Whoever sends X-From is taken to be at that address; everyone else is the sign itself."""
    from aiohttp import web
    monkeypatch.setattr(web.BaseRequest, "remote", property(lambda r: r.headers.get("X-From", "127.0.0.1")))


async def until(check, seconds=4):
    for _ in range(int(seconds * 50)):
        if check():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("waited too long")


def status(sign):
    return (sign.setup.state or {}).get("status")


H = {"X-From": PHONE, "Host": hw.HOTSPOT_IP, "Origin": f"http://{hw.HOTSPOT_IP}"}


async def ask(http, method, url, **kw):
    async with http.request(method, url, allow_redirects=False, **kw) as r:
        return r.status, (await r.json() if "json" in r.headers.get("Content-Type", "") else await r.text()), r.headers


async def ask_file(http, url):
    async with http.get(url, headers=H) as r:
        return r.status, await r.read()


def test_the_whole_trip(sign, monkeypatch, remote):
    radio = Radio(monkeypatch)
    monkeypatch.setattr(wifi_setup, "SEE_SECONDS", 1.5)

    async def go():
        async with running() as (http, base):
            await sign.command({"type": "wifi_setup", "on": True}, local=True)
            await until(lambda: status(sign) == "ready")
            s, mine, _ = await ask(http, "GET", base + "/api/setup")
            assert s == 200 and mine["ssid"].startswith("BlockP-") and len(mine["password"]) == 12
            assert mine["password"] not in str(sign.public_state())
            for code in ("wifi", "page"):
                s, svg, h = await ask(http, "GET", f"{base}/api/setup?code={code}")
                assert s == 200 and "<svg" in svg and h["Cache-Control"] == "no-store"
            s, page, h = await ask(http, "GET", base + "/setup", headers=H)
            assert s == 200 and "setup.js" in page and "script-src 'self'" in h["Content-Security-Policy"]
            assert (await ask(http, "GET", base + "/ui/setup.js", headers=H))[0] == 200
            s, nets, _ = await ask(http, "GET", base + "/api/setup/networks", headers=H)
            assert [n["ssid"] for n in nets["networks"]] == ["Home <b>&\"' 🏈", "Near", "Far", "Cafe"] and "saved" not in nets["networks"][0]
            assert sign.setup.state["phone"] == "page" and radio.channel == 11             # the strongest network's

            async def send(ssid, password, hidden=False):
                return (await ask(http, "POST", base + "/api/setup/join", headers=H, json={"ssid": ssid, "password": password, "hidden": hidden}))[:2]

            async def poll():
                return (await ask(http, "GET", base + "/api/setup/networks", headers=H))[1]

            # On the same channel: a wrong password is told to the phone, which never lost the sign
            radio.hold = asyncio.Event()
            assert await send("Near", "wrongpass") == (200, {"ok": True, "stays": True})
            assert (await poll())["status"] == "joining"
            radio.hold.set()
            await until(lambda: status(sign) == "ready")
            assert "Wrong password" in (await poll())["message"] and sign.setup.state["phone"] == "page"
            assert len([x for x in radio.log if x[0] == "hotspot"]) == 1 and radio.channel == 11
            # On another channel: the sign has to leave the phone, and comes back on that network's channel
            assert await send("Far", "wrongpass") == (200, {"ok": True, "stays": False})
            await until(lambda: status(sign) == "ready")
            assert "Wrong password" in sign.setup.state["message"]
            assert radio.log[-1] == ("hotspot", mine["ssid"], mine["password"], 1)        # the same one, so the phone rejoins
            # And then it can stay
            assert await send("Far", "rightpass") == (200, {"ok": True, "stays": True})
            assert (await send("Evil", "rightpass"))[0] == 409
            await until(lambda: status(sign) == "done")
            r = await poll()
            assert r["status"] == "done" and r["network"] == "Far" and radio.channel == 1   # the phone sees that it worked
            await until(lambda: not sign.setup.active())
            assert radio.on == "Far" and not radio.channel and sign.setup.password is None and status(sign) == "done"
            assert (await ask(http, "GET", base + "/api/setup"))[0] == 404
            await sign.setup.stop()
            assert sign.setup.state is None and radio.on == "Far"
    asyncio.run(go())


async def _ready(sign):
    await sign.setup.start()
    await until(lambda: status(sign) == "ready")


@pytest.mark.parametrize("kind,ssid,hidden", [("alone", "Near", False), ("beside", "Hidden", True), ("beside", "Near", True), ("beside", "Cafe", False), ("beside", "Fast", False), ("beside", "Odd", False)])
def test_joining_after_closing_the_temporary_wifi(sign, monkeypatch, kind, ssid, hidden):
    radio = Radio(monkeypatch, kind=kind)

    async def go():
        await _ready(sign)
        assert await sign.setup.join(ssid, "rightpass", hidden) and not sign.setup.state["stays"]
        await until(lambda: status(sign) == "done")
        assert radio.on == ssid and radio.log[-1] == ("join", ssid, "rightpass", hidden, None)
        await sign.setup.stop()
    asyncio.run(go())


def test_a_trial_that_fails_oddly_is_tried_again_alone(sign, monkeypatch):
    """Not a wrong password, so it may be the radio doing two things at once."""
    radio = Radio(monkeypatch)
    radio.answers = ["Couldn’t connect. Try again."]

    async def go():
        await _ready(sign)
        await sign.setup.join("Near", "rightpass", False)
        await until(lambda: status(sign) == "done")
        assert [x[4] for x in radio.log if x[0] == "join"] == [11, None] and radio.on == "Near"
        await sign.setup.stop()
    asyncio.run(go())


@pytest.mark.parametrize("ssid,again", [("Near", True), ("Far", False)])
def test_goes_back_to_5_ghz_afterwards(sign, monkeypatch, ssid, again):
    """Only if that network has it, and only once the temporary Wi-Fi is gone (see Radio.wifi_up)."""
    radio = Radio(monkeypatch)

    async def go():
        await _ready(sign)
        if ssid == "Far":                                                                # gets the temporary Wi-Fi onto its channel
            await sign.setup.join(ssid, "wrongpass", False)
            await until(lambda: status(sign) == "ready")
        await sign.setup.join(ssid, "rightpass", False)
        await until(lambda: status(sign) == "done")
        assert ("up", ssid) not in radio.log
        radio.delay = 0.2
        await sign.setup.stop()
        await sign.setup.start()                                                         # someone starts over right away: it waits its turn
        await until(lambda: status(sign) == "ready")
        ups = [i for i, x in enumerate(radio.log) if x == ("up", ssid)]
        assert len(ups) == again and all(i < len(radio.log) - 1 for i in ups) and radio.log[-1][0] == "hotspot"
        await sign.setup.stop()
    asyncio.run(go())


def test_done_on_the_sign_closes_it_at_once_and_keeps_the_new_wifi(sign, monkeypatch):
    radio = Radio(monkeypatch)
    monkeypatch.setattr(wifi_setup, "SEE_SECONDS", 60)

    async def go():
        await _ready(sign)
        await sign.setup.join("Near", "rightpass", False)
        await until(lambda: status(sign) == "done")
        await asyncio.wait_for(sign.setup.stop(), 1)
        assert radio.on == "Near" and not radio.channel and sign.setup.state is None
    asyncio.run(go())


def test_phones_on_the_hotspot_get_the_setup_page_only(sign, monkeypatch, remote):
    Radio(monkeypatch)

    async def go():
        async with running() as (http, base):
            routes = {(r.method, r.resource.canonical) for r in server.make_app().router.routes()}
            await sign.setup.start()
            await until(lambda: status(sign) == "ready")
            for path in wifi_setup.LOOKS:                                                # only looks, no data
                assert (await ask_file(http, base + path))[0] == 200, path
            for method, path in routes - wifi_setup.OPEN:
                for headers in (H, {**H, "Host": "captive.apple.com"}, {"X-From": PHONE, "Host": hw.HOTSPOT_IP}):
                    s, body, h = await ask(http, method, base + path, headers=headers)
                    assert (s == 302 and h["Location"] == wifi_setup.PAGE and not body) or s == 403, (method, path, s)
            for host, path in (("captive.apple.com", "/hotspot-detect.html"), ("connectivitycheck.gstatic.com", "/generate_204"),
                               ("www.msftconnecttest.com", "/connecttest.txt"), ("evil.example", "/setup"), ("", "/x")):
                s, _, h = await ask(http, "GET", base + path, headers={"X-From": PHONE, "Host": host})
                assert s == 302 and h["Location"] == wifi_setup.PAGE
            for headers in ({**H, "Origin": "http://evil.example"}, {**H, "Origin": "null"}, {"X-From": PHONE, "Host": hw.HOTSPOT_IP}, {**H, "Host": "evil.example"}):
                assert (await ask(http, "POST", base + "/api/setup/join", headers=headers, json={"ssid": "Evil", "password": "rightpass"}))[0] == 403
            assert (await ask(http, "GET", base + "/api/setup", headers={"X-From": "192.168.4.30"}))[0] == 404     # the password
            assert (await ask(http, "GET", base + "/api/ws", headers={**H, "Upgrade": "websocket", "Connection": "Upgrade"}))[0] == 403
            await sign.setup.stop()
            for path in ("/setup", "/api/setup", "/api/setup/networks"):                  # and it's all gone afterwards
                assert (await ask(http, "GET", base + path, headers={"X-From": "192.168.4.30"}))[0] == 404
            assert (await ask(http, "GET", base + "/", headers={**H, "Host": "10.42.0.1"}))[0] == 200
    asyncio.run(go())


@pytest.mark.parametrize("body", [{}, {"ssid": ""}, {"ssid": "   "}, {"ssid": 5}, {"ssid": ["a"]}, {"ssid": "a" * 33}, {"ssid": "🏈" * 9}, {"ssid": "a\nb"}, {"ssid": "a\0"},
                                  {"ssid": "a", "password": "short"}, {"ssid": "a", "password": "x" * 65}, {"ssid": "a", "password": "abcdefg\n"},
                                  {"ssid": "a", "password": 12345678}, {"ssid": "a", "password": {"x": 1}}])
def test_impossible_names_and_passwords(body):
    assert wifi_setup.check(body) is None


@pytest.mark.parametrize("ssid,password", [("Home", "12345678"), (" spaced ", "p@$$ w0rd;:\\\"'"), ("🏈🏈", "пароль123"), ("-x", "--help--"), ("a" * 32, "f" * 64), ("Open", "")])
def test_odd_but_real_names_and_passwords(ssid, password):
    assert wifi_setup.check({"ssid": ssid, "password": password, "hidden": "yes"}) == (ssid, password, False)


def test_only_the_sign_can_start_it(sign, monkeypatch):
    radio = Radio(monkeypatch)

    async def go():
        for on in (True, False, None, "yes"):
            await sign.command({"type": "wifi_setup", "on": on}, local=False)
        await asyncio.sleep(0.1)
        assert not sign.setup.active() and radio.on == "Home" and not radio.log
    asyncio.run(go())


@pytest.mark.parametrize("saved", [True, False])
def test_running_out_of_time(sign, monkeypatch, saved):
    radio = Radio(monkeypatch, saved)
    monkeypatch.setattr(wifi_setup, "MINUTES", 0.005)
    monkeypatch.setattr(wifi_setup, "HIDE_SECONDS", 0.3)

    async def go():
        await sign.setup.start()
        await until(lambda: status(sign) == "expired")
        assert radio.on == ("Home" if saved else None) and sign.setup.password is None and not await sign.setup.join("a", "", False)
        await until(lambda: sign.setup.state is None)
    asyncio.run(go())


@pytest.mark.parametrize("how", ["kind", "broken"])
def test_a_radio_that_wont_do_it(sign, monkeypatch, how):
    radio = Radio(monkeypatch)
    setattr(radio, how, how == "broken" or None)

    async def go():
        await sign.setup.start()
        await until(lambda: status(sign) == "failed")
        assert radio.on == "Home" and not sign.setup.active()
    asyncio.run(go())


def test_giving_up_at_any_moment_goes_back(sign, monkeypatch):
    radio, r = Radio(monkeypatch), random.Random(3)
    radio.delay = 0.004
    real_sleep = asyncio.sleep

    async def quick(s, *a):
        await real_sleep(min(s, 0.01))

    async def go():
        monkeypatch.setattr(wifi_setup.asyncio, "sleep", quick)
        for n in range(150):
            await sign.setup.start()
            await real_sleep(r.random() * 0.04)
            asyncio.ensure_future(sign.setup.join(r.choice(("Near", "Far", "New")), "wrongpass", False))
            await real_sleep(r.random() * 0.03)
            await asyncio.gather(*(sign.setup.stop() for _ in range(r.choice((1, 1, 3)))))           # impatient taps too
            assert radio.on == "Home" and sign.setup.state is None and sign.setup.password is None, n
    asyncio.run(go())


def test_two_starts_make_one_hotspot(sign, monkeypatch):
    radio = Radio(monkeypatch)

    async def go():
        for _ in range(5):
            await sign.setup.start()
        await until(lambda: status(sign) == "ready")
        await sign.setup.start()
        assert len(radio.log) == 1
        await sign.command({"type": "wifi_connect", "ssid": "Other", "password": "rightpass"}, local=True)      # not in the middle of it
        assert not sign.joined and radio.channel
        await sign.setup.stop()
        await sign.setup.start()
        await until(lambda: status(sign) == "ready")
        assert radio.log[0][1:] != radio.log[1][1:]                                      # a new password each time
        await sign.setup.stop()
    asyncio.run(go())


def test_hotspot_addresses():
    assert wifi_setup.from_hotspot("10.42.0.2") and wifi_setup.from_hotspot("10.42.0.254") and wifi_setup.from_hotspot("::ffff:10.42.0.9")
    assert not any(wifi_setup.from_hotspot(a) for a in ("10.42.1.2", "192.168.4.30", "127.0.0.1", "::1", "", None, "x"))


# ---------- the commands behind it ----------
class Calls(list):
    uap0 = False                                     # whether the second Wi-Fi interface exists


@pytest.fixture
def nmcli(monkeypatch):
    calls, answers = Calls(), {}

    async def run(*cmd, timeout=10):
        calls.append(cmd)
        return next((v for k, v in answers.items() if k in " ".join(cmd)), "")
    monkeypatch.setattr(hw, "run", run)
    monkeypatch.setattr(hw, "_has_interface", lambda name: calls.uap0)
    real = asyncio.sleep
    monkeypatch.setattr(hw.asyncio, "sleep", lambda s: real(0))
    return calls, answers


def test_the_hotspot_is_never_saved_and_never_forwards(nmcli):
    calls, answers = nmcli
    answers["con up"] = "Connection successfully activated"
    assert asyncio.run(hw.hotspot_start("BlockP-AB12", "secretsecret")) == "alone"
    add = next(c for c in calls if "ap" in c)
    assert add[add.index("save") + 1] == "no" and add[add.index("autoconnect") + 1] == "no" and add[add.index("mode") + 1] == "ap"
    assert calls[-1][-1] == "net.ipv4.ip_forward=0" and not any("pmf" in " ".join(c) for c in calls)
    calls.clear()
    answers["con up"] = "Error"
    assert not asyncio.run(hw.hotspot_start("BlockP-AB12", "secretsecret"))
    assert sum("up" in c for c in calls) == 2 and any("wifi-sec.pmf" in c for c in calls)


@pytest.mark.parametrize("dev,con,want", [("wifi:disconnected\nethernet:unavailable\n", "", True), ("wifi:disconnected\n", "Home:802-11-wireless\n", False),
                                          ("wifi:connected\n", "", False), ("wifi:disconnected\nethernet:connected\n", "", False), ("wifi:unavailable\n", "", False),
                                          ("", "", False), ("wifi:disconnected\n", "blockp-setup:802-11-wireless\nlo:loopback\n", True)])
def test_only_a_sign_without_wifi_starts_by_itself(nmcli, dev, con, want):
    nmcli[1].update({"TYPE,STATE": dev, "NAME,TYPE": con})
    assert asyncio.run(hw.wifi_needs_setup()) is want


def test_the_hotspot_gets_its_own_interface(nmcli):
    calls, answers = nmcli
    calls.uap0 = True
    answers.update({"con up": "Connection successfully activated", "DEVICE,STATE": "wlan0:disconnected\nuap0:disconnected\n"})
    assert asyncio.run(hw.hotspot_start("BlockP-AB12", "secretsecret", 11)) == "beside"
    add = next(c for c in calls if "ap" in c)
    assert add[add.index("ifname") + 1] == "uap0" and add[add.index("802-11-wireless.channel") + 1] == "11"
    assert calls.index(("nmcli", "dev", "set", "wlan0", "autoconnect", "no")) < calls.index(add)
    calls.clear()
    assert asyncio.run(hw.hotspot_stop())                                                # and gives everything back
    assert ("sudo", "-n", "iw", "dev", "uap0", "del") in calls and ("nmcli", "dev", "set", "wlan0", "autoconnect", "yes") in calls
    calls.clear()
    answers["DEVICE,STATE"] = "uap0:unmanaged\n"                                         # never becomes usable
    asyncio.run(hw.hotspot_start("BlockP-AB12", "secretsecret", 11))
    assert next(c for c in calls if "ap" in c)[7:9] == ("ifname", "wlan0")


def test_joining_on_one_channel_leaves_the_network_unpinned(nmcli):
    calls, answers = nmcli
    answers.update({"NAME,TYPE": "Home:802-11-wireless\n", "ssid con show": "Home\n", "con up": "successfully activated", "wifi connect": "successfully activated"})
    assert asyncio.run(hw.wifi_connect("Home", "some password", spot=11))[0]
    pin, save = [c for c in calls if "modify" in c]
    assert pin[-4:] == ("802-11-wireless.band", "bg", "802-11-wireless.channel", "11") and "--temporary" in pin
    assert save[-4:] == ("802-11-wireless.channel", "", "802-11-wireless.band", "") and "--temporary" not in save
    calls.clear()
    assert asyncio.run(hw.wifi_connect("New", "some password", spot=11))[0]
    add = next(c for c in calls if "add" in c)                                           # a new network is pinned the same way
    assert add[add.index("save") + 1] == "no" and ("ssid", "New", "wifi-sec.key-mgmt", "wpa-psk") == add[-4:]
    pin, save = [c for c in calls if "modify" in c]
    assert pin[-1] == "11" and save[-4:] == ("802-11-wireless.channel", "", "802-11-wireless.band", "") and not any("connect" in c for c in calls)
    assert not any("uuid" in c for c in calls)                                           # nothing old to remove
    calls.clear()
    assert asyncio.run(hw.wifi_connect("Cafe", "", spot=11))[0]
    assert not any("wifi-sec" in x for c in calls for x in c)
    calls.clear()
    answers["con up"] = "Error: Passwords or encryption keys are required to access the wireless network"
    assert asyncio.run(hw.wifi_connect("New", "wrong password", spot=11)) == (False, "Wrong password. Try again.")
    assert ("nmcli", "con", "delete", "id", hw.TRIAL) in calls[-2:] and not any("--temporary" not in c for c in calls if "modify" in c)


def test_scan_finds_each_networks_channels(nmcli):
    nmcli[1]["dev wifi list"] = ("*:Home:70:WPA2:112\n:Home:60:WPA2:6\n:Home:80:WPA2:1\n:Home:10:WPA2:1\n"
                                 ":Far:20:WPA2:13\n::90:WPA2:1\n:Odd:5::x\nbroken\n")
    spots = {}
    found = asyncio.run(hw.wifi_scan(spots))
    assert spots == {"Home": [1, 112, 6], "Far": [13]}
    assert [n["ssid"] for n in found["networks"]] == ["Home", "Far", "Odd"]


def test_a_hotspot_left_by_a_crash_is_removed(sign, nmcli, monkeypatch):
    calls, answers = nmcli
    answers["-f NAME con show"] = "Home\nblockp-setup\n"
    real = asyncio.sleep
    monkeypatch.setattr(wifi_setup.asyncio, "sleep", lambda s: real(0))
    asyncio.run(sign.setup.at_startup())
    assert ("nmcli", "--wait", "10", "con", "delete", "id", "blockp-setup") in calls and not sign.setup.active()
    assert not any("connect" in c for c in calls)                                        # nothing saved to go back to
    calls.clear()
    answers["NAME,TYPE con show"] = "Home:802-11-wireless\nblockp-setup:802-11-wireless\n"
    asyncio.run(sign.setup.at_startup())
    assert ("nmcli", "--wait", "40", "dev", "connect", "wlan0") in calls and not sign.setup.active()


def test_guard_still_checks_the_setup_page_address():
    assert guard.host_ok(hw.HOTSPOT_IP) and guard.origin_ok(f"http://{hw.HOTSPOT_IP}", hw.HOTSPOT_IP)


@pytest.mark.parametrize("up,ok", [("Error: Connection activation failed: Secrets were required, but not provided", False), ("Connection successfully activated", True)])
def test_a_wrong_password_never_replaces_the_saved_one(nmcli, up, ok):
    calls, answers = nmcli
    answers.update({"NAME,TYPE": "My Home:802-11-wireless\n", "802-11-wireless.ssid": "Home\n", "con up": up,
                    "UUID,TYPE,NAME,ACTIVE": "old:802-11-wireless:My Home:no\nnew:802-11-wireless:Home:yes\n"})
    got, message = asyncio.run(hw.wifi_connect("Home", "some password"))
    assert got is ok and (ok or message.startswith("Wrong password"))
    changed = [c for c in calls if "modify" in c or "delete" in c]
    assert all(hw.TRIAL in c for c in changed if "modify" in c) and not any("connect" in c for c in calls)
    assert (("nmcli", "con", "delete", "uuid", "old") in changed) is ok                  # only once the new one works
    assert not any("My Home" in c for c in changed)
    assert ("nmcli", "con", "delete", "id", hw.TRIAL) in changed
