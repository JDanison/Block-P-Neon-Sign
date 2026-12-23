"""Wi-Fi setup by phone, with a pretend radio: the whole trip, wrong passwords, giving up at every step, and
phones on the temporary Wi-Fi trying to reach more than the setup page."""
import asyncio, random

import pytest

import guard, hw, server, wifi_setup
from live import running

PHONE = "10.42.0.50"


class Radio:
    """Stands in for hw's nmcli calls and remembers what the Wi-Fi is doing."""
    def __init__(self, monkeypatch, saved=True):
        self.on, self.log, self.starts, self.right, self.delay, self.broken = "Home" if saved else None, [], True, "rightpass", 0, False
        self.before = "uuid-home" if saved else None
        for name in ("wifi_active", "wifi_scan", "hotspot_start", "hotspot_stop", "wifi_connect", "wifi_up"):
            monkeypatch.setattr(hw, name, getattr(self, name))

    async def wifi_active(self):
        return self.before

    async def wifi_scan(self):
        await asyncio.sleep(self.delay)
        if self.broken:
            raise OSError("no radio")
        assert self.on != "hotspot", "scanned while phones were connected"
        return {"networks": [{"ssid": "Home <b>&\"' 🏈", "signal": 80, "secure": True, "connected": False, "saved": False},
                             {"ssid": "Cafe", "signal": 30, "secure": False, "connected": False, "saved": False}]}

    async def hotspot_start(self, ssid, password):
        await asyncio.sleep(self.delay)
        self.log.append(("hotspot", ssid, password))
        self.on = "hotspot" if self.starts else None
        return self.starts

    async def hotspot_stop(self):
        await asyncio.sleep(self.delay)
        if self.on == "hotspot":
            self.on = None

    async def wifi_connect(self, ssid, password="", hidden=False):
        assert self.on != "hotspot", "joined before closing the hotspot"
        self.log.append(("join", ssid, password, hidden))
        if password == self.right:
            self.on = ssid
            return True, f"Connected to {ssid}"
        return False, "Wrong password. Try again."

    async def wifi_up(self, uuid):
        await asyncio.sleep(self.delay)
        self.on = "Home" if uuid == "uuid-home" else None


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
            assert [n["ssid"] for n in nets["networks"]] == ["Home <b>&\"' 🏈", "Cafe"] and "saved" not in nets["networks"][0]
            assert sign.setup.state["phone"] == "page"
            s, r, _ = await ask(http, "POST", base + "/api/setup/join", headers=H, json={"ssid": "New", "password": "wrongpass"})
            assert s == 200 and r["ok"]
            await until(lambda: status(sign) == "ready" and sign.setup.state["message"])
            assert "Wrong password" in sign.setup.state["message"]
            assert radio.log[-1] == ("hotspot", mine["ssid"], mine["password"])          # the same one, so the phone rejoins
            assert (await ask(http, "POST", base + "/api/setup/join", headers=H, json={"ssid": "New", "password": "rightpass", "hidden": True}))[0] == 200
            assert (await ask(http, "POST", base + "/api/setup/join", headers=H, json={"ssid": "Evil", "password": "rightpass"}))[0] == 409
            await until(lambda: status(sign) == "done")
            assert radio.on == "New" and ("join", "New", "rightpass", True) in radio.log and sign.setup.password is None
            assert (await ask(http, "GET", base + "/api/setup"))[0] == 404
            await sign.setup.stop()
            assert sign.setup.state is None and radio.on == "New"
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
        assert radio.on == ("Home" if saved else None) and sign.setup.password is None and not sign.setup.join("a", "", False)
        await until(lambda: sign.setup.state is None)
    asyncio.run(go())


@pytest.mark.parametrize("how", ["starts", "broken"])
def test_a_radio_that_wont_do_it(sign, monkeypatch, how):
    radio = Radio(monkeypatch)
    setattr(radio, how, how == "broken")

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
            sign.setup.join("New", "wrongpass", False)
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
        assert not sign.joined and radio.on == "hotspot"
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
@pytest.fixture
def nmcli(monkeypatch):
    calls, answers = [], {}

    async def run(*cmd, timeout=10):
        calls.append(cmd)
        return next((v for k, v in answers.items() if k in " ".join(cmd)), "")
    monkeypatch.setattr(hw, "run", run)
    return calls, answers


def test_the_hotspot_is_never_saved_and_never_forwards(nmcli):
    calls, answers = nmcli
    answers["con up"] = "Connection successfully activated"
    assert asyncio.run(hw.hotspot_start("BlockP-AB12", "secretsecret"))
    add = next(c for c in calls if "add" in c)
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
