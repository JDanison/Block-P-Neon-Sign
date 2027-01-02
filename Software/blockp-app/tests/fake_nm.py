"""A pretend NetworkManager behind hw.run: saved networks, networks on the air and their passwords. Like the real
one, it picks by priority and then by last use when it has to choose, and never leaves a network that works. Its
output is escaped like the real nmcli 1.46's, which the commands here were also tried on."""
import asyncio, itertools


def esc(text):
    return str(text).replace("\\", "\\\\").replace(":", "\\:")


class FakeNM:
    def __init__(self):
        self.saved, self.air, self.active, self.calls = {}, {}, None, []
        self.delay, self.readonly, self._clock, self._ids = 0, False, itertools.count(1), itertools.count(1)

    def on_air(self, ssid, password="", signal=80, channels=(6,)):
        self.air[ssid] = {"password": password, "signal": signal, "channels": channels}

    def save(self, ssid, password="", name=None, **more):
        uuid = f"uuid-{next(self._ids)}"
        self.saved[uuid] = {"name": name or ssid, "ssid": ssid, "password": password, "priority": 0, "auto": True, "used": 0, "type": "802-11-wireless", **more}
        return uuid

    def up(self, uuid):
        c = self.saved[uuid]
        self.active = None
        net = self.air.get(c["ssid"])
        if not net:
            return "Error: Connection activation failed: The Wi-Fi network could not be found"
        if net["password"] != c["password"]:
            return "Error: Connection activation failed: Secrets were required, but not provided"
        self.active, c["used"] = uuid, next(self._clock)
        return "Connection successfully activated"

    def settle(self):
        """What NetworkManager does by itself: drop a network that's gone, and join the best one if on none."""
        if self.active and (self.active not in self.saved or self.saved[self.active]["ssid"] not in self.air):
            self.active = None
        if not self.active:
            for uuid, _ in sorted(((u, c) for u, c in self.saved.items() if c["auto"] and c["type"] == "802-11-wireless"), key=lambda x: (-x[1]["priority"], -x[1]["used"])):
                if "success" in self.up(uuid):
                    break

    @property
    def on(self):
        return self.saved[self.active]["ssid"] if self.active else None

    def find(self, kind, value):
        return [u for u, c in self.saved.items() if (u if kind == "uuid" else c["name"]) == value]

    async def run(self, *cmd, timeout=10):
        self.calls.append(cmd)
        await asyncio.sleep(self.delay)
        if cmd[0] != "nmcli":
            return ""
        a = list(cmd[1:])
        while a and a[0].startswith("-"):
            a = a[1:] if a[0] == "-t" else a[2:]
        fields = cmd[cmd.index("-f") + 1].split(",") if "-f" in cmd else []
        if a[:2] == ["dev", "wifi"] and a[2] == "list":
            return "".join(":".join(map(esc, ("*" if self.on == s and i == 0 else " ", s, n["signal"] - i, "WPA2" if n["password"] else "", ch))) + "\n"
                           for s, n in self.air.items() for i, ch in enumerate(n["channels"]))
        if a[:2] == ["dev", "wifi"]:
            ssid, password = a[3], a[a.index("password") + 1] if "password" in a else ""
            if ssid not in self.air and "hidden" not in a:
                return f"Error: No network with SSID '{ssid}' found."
            return self.up(self.save(ssid, password))
        if a[:2] == ["dev", "show"]:
            return "GENERAL.HWADDR:02:00:00:00:00:01\n" + ("IP4.ADDRESS[1]:192.0.2.32/24\nIP4.GATEWAY:192.0.2.1\nIP4.DNS[1]:192.0.2.1\nIP4.DNS[2]:192.0.2.2\n" if self.active else "IP4.GATEWAY:\n")
        if a[:2] == ["con", "show"] and len(a) == 4:
            return "".join(esc(self.saved[u]["ssid"]) + "\n" for u in self.find(a[2], a[3]))
        if a[:2] == ["con", "show"]:
            get = {"NAME": lambda u, c: c["name"], "UUID": lambda u, c: u, "TYPE": lambda u, c: c["type"], "AUTOCONNECT-PRIORITY": lambda u, c: c["priority"]}
            return "".join(":".join(esc(get[f](u, c)) for f in fields) + "\n" for u, c in self.saved.items() if "--active" not in a or u == self.active)
        if a[0] != "con" or self.readonly:
            return "Error: Insufficient privileges"
        if a[1] == "add":
            self.save(a[a.index("ssid") + 1], name=a[a.index("con-name") + 1], auto=False)
            return "successfully added"
        a = [x for x in a if x != "--temporary"]
        found = self.find(a[2], a[3])
        if not found:
            return "Error: unknown connection"
        if a[1] == "up":
            return self.up(found[0])
        if a[1] == "delete":
            for u in found:
                del self.saved[u]
                self.active = None if self.active == u else self.active
        elif a[1] == "clone":
            self.save(**{**self.saved[found[0]], "name": a[4]})
        elif a[1] == "modify":
            keys = {"connection.autoconnect-priority": ("priority", int), "connection.id": ("name", str), "wifi-sec.psk": ("password", str), "connection.autoconnect": ("auto", lambda v: v == "yes")}
            for k, v in zip(a[4::2], a[5::2]):
                if k in keys:
                    self.saved[found[0]][keys[k][0]] = keys[k][1](v)
        return "ok"
