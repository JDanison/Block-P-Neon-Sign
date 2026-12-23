"""Who may talk to the sign. Phones and computers on the home network use the sign's own page, and
nothing else gets in: a website open on one of those phones could otherwise send commands here, since
the browser it runs in is on the same network. Three checks on every request:

  Host    the address asked for must be the sign's own (its IP or its name). A website that points its
          own domain at the sign's IP ("DNS rebinding") is turned away.
  Origin  a command, upload or live connection must come from the sign's own page. Browsers always
          say which page a request came from, and a page can't fake it.
  Size    nothing gets to send more than its request could need.

Big actions (see Sign.ask in server.py) also need a tap on the sign itself. "The sign itself" means a
connection from inside the Pi (127.0.0.1), which nothing on the network can imitate. The page's
?screen=1 only picks the layout and proves nothing."""
import asyncio, ipaddress, json, math, re, socket
from urllib.parse import urlsplit

from aiohttp import web

MAX_JSON = 256 * 1024                 # one command, by WebSocket or HTTP
MAX_RESTORE = 4 * 1024 * 1024         # a backup file: settings and the video list
MAX_PHOTO = 60 * 1024 * 1024          # one photo; the largest phone photos are around 25 MB
STALL_SECONDS = 30                    # an upload that stops arriving for this long is dropped
MAX_CLIENTS = 64                      # live connections from the network; the sign's own screen always gets in
RATE, BURST = 150, 400                # messages a second from one connection (a slider drag sends about 60)

LOCAL_SUFFIXES = ("local", "lan", "home", "home.arpa", "internal", "localdomain")   # what routers add to names

PAGE_POLICY = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
               "img-src 'self' data: blob: https:; media-src 'self' blob:; connect-src 'self' ws:; "
               "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")


def is_local(remote) -> bool:
    """True for a connection from the Pi itself: the sign's screen, or the blockp command."""
    try:
        ip = ipaddress.ip_address((remote or "").split("%")[0])
    except ValueError:
        return False
    return (getattr(ip, "ipv4_mapped", None) or ip).is_loopback


def host_ok(host, hostname=None) -> bool:
    """True if a Host header names this sign. Any plain IP address is fine: rebinding needs a name."""
    if not host or len(host) > 255:
        return False
    try:
        name = urlsplit("//" + host).hostname or ""
    except ValueError:
        return False
    if any(c in "/?#@\\" or c <= " " for c in host) or not name:
        return False
    try:
        ipaddress.ip_address(name.split("%")[0])
        return True
    except ValueError:
        pass
    own = (hostname or socket.gethostname()).split(".")[0].lower()
    name = name.removesuffix(".")
    if name in ("localhost", own):
        return True
    # With two signs on one network, the second is announced as blockp-2.local
    return any(re.fullmatch(re.escape(own) + r"(-\d{1,3})?", name.removesuffix("." + s)) is not None
               for s in LOCAL_SUFFIXES if name.endswith("." + s))


def origin_ok(origin, host) -> bool:
    """True if an Origin header is the sign's own page, at the address this request used."""
    try:
        o = urlsplit(origin or "")
    except ValueError:
        return False
    return o.scheme in ("http", "https") and bool(o.netloc) and o.netloc.lower() == (host or "").lower()


def refuse(request):
    """Why this request is turned away, or None to let it in."""
    host, origin = request.headers.get("Host"), request.headers.get("Origin")
    if not host_ok(host):
        return "unknown address"
    if origin is not None:
        return None if origin_ok(origin, host) else "another website"
    # No Origin: a page being opened, or a program on the Pi such as the blockp command
    changes = request.method not in ("GET", "HEAD") or request.headers.get("Upgrade")
    return "no origin" if changes and not is_local(request.remote) else None


@web.middleware
async def middleware(request, handler):
    why = refuse(request)
    if why:
        return web.Response(status=403, text=f"The sign turned this away ({why}). Open the sign's own page instead.\n")
    resp = await handler(request)
    if not resp.prepared:
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Cross-Origin-Resource-Policy"] = "same-origin"      # other sites can't show the sign's photos
        resp.headers["X-Frame-Options"] = "DENY"                          # or load its page inside theirs
        if request.path in ("/", "/setup"):
            resp.headers["Content-Security-Policy"] = PAGE_POLICY
    return resp


# ---------- message contents ----------
def _number(text):
    v = float(text)
    if not math.isfinite(v):
        raise ValueError("number out of range")
    return v


def _constant(name):
    raise ValueError(f"{name} isn't allowed")


def parse(text) -> dict:
    """JSON from a client as a dict, or ValueError. Stricter than json.loads: no NaN or Infinity (sent
    back out, they'd stop every screen from reading the sign's state) and no broken Unicode."""
    try:
        data = json.loads(text, parse_float=_number, parse_constant=_constant)
        if "\\u" in text:                        # half of a two-part emoji code can't be saved or printed
            json.dumps(data, ensure_ascii=False).encode("utf-8")
    except (ValueError, RecursionError) as e:
        raise ValueError("not a valid message") from e
    if not isinstance(data, dict):
        raise ValueError("not a valid message")
    return data


async def read_limited(stream, limit) -> bytes:
    """All of a request body or an uploaded file, stopping as soon as it passes the limit, or if
    nothing arrives for a while (a phone that left, or something holding the connection open)."""
    read, out = stream.read_chunk if hasattr(stream, "read_chunk") else stream.read, bytearray()
    while True:
        try:
            chunk = await asyncio.wait_for(read(65536), STALL_SECONDS)
        except asyncio.TimeoutError:
            raise web.HTTPRequestTimeout()
        if not chunk:
            break
        out += chunk
        if len(out) > limit:
            raise web.HTTPRequestEntityTooLarge(max_size=limit, actual_size=len(out))
    return bytes(out)


async def read_json(request, limit=MAX_JSON) -> dict:
    if (request.content_length or 0) > limit:
        raise web.HTTPRequestEntityTooLarge(max_size=limit, actual_size=request.content_length)
    try:
        return parse((await read_limited(request.content, limit)).decode("utf-8"))
    except ValueError:
        raise web.HTTPBadRequest(text="Not a valid message\n")


class Rate:
    """Allows BURST messages at once and RATE a second after that."""
    def __init__(self, now):
        self.left, self.at = float(BURST), now

    def ok(self, now) -> bool:
        self.left = min(BURST, self.left + (now - self.at) * RATE)
        self.at = now
        if self.left < 1:
            return False
        self.left -= 1
        return True
