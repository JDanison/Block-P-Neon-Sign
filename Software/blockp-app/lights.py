"""Gold LED outline: 200 WS2812B LEDs around the P. Renders frames on a fixed clock for the real
strip (when it's connected) and streams them to the screens for a live preview.

The outline and LED count come from Hardware/CAD/block_p.py (outline O, in mm, y up).

Every effect moves by a phase that advances by (seconds x speed) each frame, so changing the speed
only changes how fast the pattern moves from now on; it never jumps. The speed itself eases to the
slider's value, and brightness, on/off, effect and colour changes all fade instead of snapping.

Two effects follow the video: "sound" and "screen". They look up what lightmap.py worked out ahead of
time (see lightshow.py), so they cost no more than the others."""
import asyncio, colorsys, math, random, socket

import ledd
from lightmap import COLS, ROWS, SOUND_HZ, ZONES

N = 200                 # 5 mm FCOB strip, 160 LEDs/m, 12 sections (Hardware/CAD/block_p.py prints the count)
FPS = 60                # strip refresh. 200 LEDs take 6.0 ms to send (in ledd.py), so 60 fps leaves plenty of room
PREVIEW_FPS = 30        # with no strip, the screens are the only viewers, and they use at most 30
# Power limit. The FCOB strip is rated 12 W per meter at full white: 12 / 5 V / 160 LEDs = 15 mA per
# LED, 5 mA per color. That puts all 200 LEDs at full white near 3.0 A. Frames are scaled so the
# estimate never passes this budget, under the LED branch's 5 A fuse. Check MA_PER_CHANNEL once with a
# meter at full white: if the real draw is higher, raise it so the limit stays honest.
LED_BUDGET_A = 4.0
MA_PER_CHANNEL = 5.0
# LEDs are linear: half the PWM looks much brighter than half. The strip gets each LED's level raised
# to this power, so fades and the brightness slider look on the strip the way they look in the preview.
# Full level is unchanged, so the tuned gold stays exactly as tuned. 1.0 turns the correction off.
GAMMA = 2.2
EASE = {"speed": 0.35, "level": 0.25, "brightness": 0.15}   # seconds to cover ~63% of a change
CROSSFADE = 0.5                                              # seconds to blend to a new effect or colour

OUTLINE = [(0, 0), (117.56, 0), (117.56, 61.81), (89.69, 61.81), (89.69, 159.9), (315, 159.9),
           (315, 376.52), (0, 376.52), (0, 314.71), (27.88, 314.71), (27.88, 61.81), (0, 61.81)]
SIZE = (315, 376.52)

COLORS = {                                    # names shown in the app -> LED RGB (tuned for WS2812B, not screens)
    "gold": (255, 85, 0),                     # John's tested strip gold, 195:65:0 from the old goldshimmer.py
    "old_gold": (255, 175, 70),
    "warm_white": (255, 190, 120),
    "white": (255, 255, 255),
}
MODES = ["solid", "breathe", "shimmer", "chase", "wave", "sparkle", "march", "rainbow", "sound", "screen"]
FOLLOW = ("sound", "screen")                  # these need to know what's playing
TAU = 2 * math.pi


def _led_positions():
    """Spread N LEDs evenly around the outline, inset slightly. Returns ([(x, y) as 0..1 with y down],
    [section of each LED]). A section is one straight run of strip between two corners: 12 in all."""
    pts = OUTLINE + [OUTLINE[0]]
    segs = [(pts[i], pts[i + 1]) for i in range(len(OUTLINE))]
    lengths = [math.dist(a, b) for a, b in segs]
    total = sum(lengths)
    out, sec = [], []
    for k in range(N):
        d = (k + 0.5) * total / N
        for n, ((a, b), L) in enumerate(zip(segs, lengths)):
            if d <= L:
                t = d / L
                x, y = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
                out.append((round(x / SIZE[0], 4), round(1 - y / SIZE[1], 4)))
                sec.append(n)
                break
            d -= L
    return out, sec

POSITIONS, SECTIONS = _led_positions()
SECTION_COUNT = len(OUTLINE)
TESTS = {"sections": 1.5 * SECTION_COUNT * 2, "white": 60.0}   # test -> how long it runs, seconds
OUTLINE_NORM = [(round(x / SIZE[0], 4), round(1 - y / SIZE[1], 4)) for x, y in OUTLINE]
# Screen window from block_p.py: centre (171.44, 268.21) mm, 183.5 x 113 mm, y up
SCREEN_NORM = (round((171.44 - 91.75) / SIZE[0], 4), round(1 - (268.21 + 56.5) / SIZE[1], 4),
               round(183.5 / SIZE[0], 4), round(113 / SIZE[1], 4))          # x, y, w, h with y down

# Sound starts at the speakers (the middle of the foot, firing down) and runs up both sides of the P.
# WAVE_SECONDS is how long it takes to reach the far end at normal speed.
WAVE_SECONDS, WAVE_LONGEST = 0.45, 1.8
SPEAKERS = (0.187, 1.0)
REST = 0.3                                     # level while there's nothing to follow


def _from_speakers():
    """How far along the strip each LED is from the speakers, 0..1, whichever way round is shorter."""
    first = min(range(N), key=lambda i: math.dist(POSITIONS[i], SPEAKERS))
    return [min((i - first) % N, (first - i) % N) / (N / 2) for i in range(N)]


def _edge_spots():
    """Where each LED looks on the ring of zones around the picture: (zone, next zone, share of the
    next). Drawn as a line from the middle of the screen through the LED, so the whole P is covered
    and the colours meet at the corners the way they do on the screen."""
    x0, y0, w, h = SCREEN_NORM
    ax, ay = SIZE
    out = []
    for px, py in POSITIONS:
        dx, dy = (px - x0 - w / 2) * ax, (py - y0 - h / 2) * ay
        k = 1 / max(abs(dx) / (w * ax / 2), abs(dy) / (h * ay / 2))
        u, v = 0.5 + dx * k / (w * ax), 0.5 + dy * k / (h * ay)          # 0..1 across and down the picture
        if v < 1e-6:
            at = u * (COLS - 1)
        elif u > 1 - 1e-6:
            at = COLS - 1 + v * (ROWS - 1)
        elif v > 1 - 1e-6:
            at = COLS + ROWS - 2 + (1 - u) * (COLS - 1)
        else:
            at = 2 * COLS + ROWS - 3 + (1 - v) * (ROWS - 1)
        a = int(at)
        out.append((a % ZONES, (a + 1) % ZONES, at - a))
    return out

FROM_SPEAKERS, EDGE_SPOTS = _from_speakers(), _edge_spots()
# Screen colours are made for screens, where half looks half as bright; LEDs aren't. Each colour's mix is
# corrected, so orange stays orange instead of washing out to yellow. Its overall level gets a gentler
# curve, which keeps dark scenes dim without losing them.
_MIX = [(i / 255) ** GAMMA for i in range(256)]
_LEVEL = [255 * (i / 255) ** 1.4 for i in range(256)]


def led_colour(r, g, b):
    """A colour from the screen (0..255 each) as the strip should show it."""
    top = max(r, g, b)
    if not top:
        return 0.0, 0.0, 0.0
    lv, k = _LEVEL[top], 255 / top
    return lv * _MIX[int(r * k)], lv * _MIX[int(g * k)], lv * _MIX[int(b * k)]


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def ease(current, target, dt, tau):
    """Move current toward target, covering ~63% of the gap every tau seconds, whatever the frame rate."""
    return target + (current - target) * math.exp(-dt / tau)


class StripLink:
    """Sends frames to the LED helper (ledd.py, which runs as root) without ever blocking. If the
    helper isn't running, frames are dropped and only the on-screen preview shows the lights."""
    RETRY = 2.0                                   # seconds between tries while the helper is away

    def __init__(self, path=ledd.SOCK):
        self.path, self.ok, self._next = path, False, 0.0
        try:
            self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
            self.sock.setblocking(False)
        except (AttributeError, OSError):         # Windows has no Unix datagram sockets: preview only
            self.sock = None

    def send(self, colors, k, now):
        """Send one frame. Returns True if the helper is there."""
        if self.sock is None or (not self.ok and now < self._next):
            return False
        try:
            self.sock.sendto(ledd.pack(colors, k), self.path)
            ok = True
        except BlockingIOError:                   # helper busy: drop this frame, the next one follows
            return self.ok
        except OSError:                           # not running (no socket, or a stale one)
            ok, self._next = False, now + self.RETRY
        if ok != self.ok:
            print("LED strip connected" if ok else "LED strip not connected, preview only", flush=True)
            self.ok = ok
        return ok


class Lights:
    def __init__(self, get_state, on_frame, on_status=None, link=None, show=None):
        self.get_state = get_state            # returns the lights settings dict
        self.on_frame = on_frame              # called with the frame (list of [r, g, b]) for previews
        self.on_status = on_status            # called when the strip connects or disconnects
        self.link = link or StripLink()
        self.source = show                    # lightshow.Show: what the sound and screen effects follow
        self.live = 0.0                       # sound: fades between resting (0) and following (1)
        self.zones = self._seen = self._aim = None   # screen: colours shown, last seen, and aimed for
        self.seed = [random.random() for _ in range(N)]
        self.rate = [0.3 + s * 0.5 for s in self.seed]     # shimmer: each LED's own pace
        self.sparks = [0.0] * N
        self.phase = 0.0                      # effect time: advances by seconds x speed
        self.speed = None                     # eased speed, starts at the saved value
        self.level = 0.0                      # fades the whole strip on/off smoothly
        self.bright = None                    # eased brightness 0..1
        self.look = None                      # (mode, colour) being shown, to spot changes
        self.fade_from, self.fade_t = None, 1.0   # last look's colours, and crossfade progress 0..1
        self.colors = [(0.0, 0.0, 0.0)] * N   # last frame's full-level colours, before brightness
        self.amps = 0.0                       # estimated strip current for the last frame, after limiting
        self.strip_k = 0.0                    # level the strip gets: brightness after the curve and power limit
        self.test = None                      # strip test running: {"kind", "t"}
        self._dark_sent = float("-inf")       # when the last all-dark frame went to the strip

    @property
    def connected(self):
        return self.link.ok

    def start_test(self, kind):
        """Strip test patterns, shown on the strip and the preview alike. "sections" lights each of
        the 12 runs between corners in turn, with its first LED white to show the strip's direction.
        "white" is full white, for checking the real current draw with a meter. None stops it."""
        if kind not in TESTS:
            kind = None
        if kind is None and self.test is None:
            return
        self.fade_from, self.fade_t = self.colors, 0.0   # blend into and out of the test
        self.test = {"kind": kind, "t": 0.0} if kind else None

    def test_status(self):
        if not self.test:
            return None
        t = self.test
        out = {"kind": t["kind"], "left": round(max(0.0, TESTS[t["kind"]] - t["t"]), 1)}
        if t["kind"] == "sections":
            out["section"] = int(t["t"] / 1.5) % SECTION_COUNT + 1
        return out

    def _test_frame(self, dt):
        """(colours, level) for the running test, or None when it has just finished."""
        t = self.test
        t["t"] += dt
        if t["t"] >= TESTS[t["kind"]]:
            self.start_test(None)
            if self.on_status:
                self.on_status()
            return None
        if t["kind"] == "white":
            return [(255.0, 255.0, 255.0)] * N, 1.0
        cur = int(t["t"] / 1.5) % SECTION_COUNT
        gold, first = COLORS["gold"], SECTIONS.index(cur)
        cols = [((255.0, 255.0, 255.0) if i == first else gold) if s == cur else (0.0, 0.0, 0.0)
                for i, s in enumerate(SECTIONS)]
        return cols, 0.6

    def color(self, st):
        c = st.get("color", "gold")
        return COLORS.get(c) or (hex_rgb(c) if isinstance(c, str) and c.startswith("#") else COLORS["gold"])

    def pattern(self, mode, rgb, dt):
        """Each LED's colour at full brightness for the current phase: a list of (r, g, b)."""
        p, (r, g, b) = self.phase, rgb
        if mode == "breathe":
            v = 0.2 + 0.8 * (0.5 - 0.5 * math.cos(TAU * p / 4))
            return [(r * v, g * v, b * v)] * N
        if mode == "shimmer":
            out = []
            for s, k in zip(self.seed, self.rate):
                v = 0.55 + 0.45 * (0.5 + 0.5 * math.sin(TAU * (p * k + s * 7)))
                out.append((r * v, g * v, b * v))
            return out
        if mode == "chase":
            head = (p * N / 3) % N
            out = []
            for i in range(N):
                v = max(0.06, math.exp(-((head - i) % N) / 6))
                ahead = (i - head) % N             # the head fades in over 1.5 LEDs, so it glides
                if ahead < 1.5:                    # between LEDs instead of hopping from one to the next
                    v = max(v, 0.06 + 0.94 * (1 - ahead / 1.5))
                out.append((r * v, g * v, b * v))
            return out
        if mode == "wave":
            out = []
            for i in range(N):
                v = 0.15 + 0.85 * (0.5 + 0.5 * math.sin(TAU * (2 * i / N - p / 2)))
                out.append((r * v, g * v, b * v))
            return out
        if mode == "sparkle":
            chance, keep = 0.6 * self.speed * dt, math.exp(-3.84 * self.speed * dt)   # 2% a frame, x0.88, at 30 fps
            sp = self.sparks
            for i in range(N):
                if random.random() < chance:
                    sp[i] = 1.0
                sp[i] *= keep
            return [(r * (0.18 + 0.82 * s), g * (0.18 + 0.82 * s), b * (0.18 + 0.82 * s)) for s in sp]
        if mode == "march":                    # blocks step one LED per beat at 120 bpm, like 8-to-5
            step = int(p * 2)
            return [(r, g, b) if ((i + step) // 4) % 2 == 0 else (60, 60, 60) for i in range(N)]
        if mode == "rainbow":
            return [tuple(c * 255 for c in colorsys.hsv_to_rgb((i / N + p / 8) % 1, 1, 1)) for i in range(N)]
        if mode == "sound":
            return self._sound(rgb, dt)
        if mode == "screen":
            return self._screen(rgb, dt)
        return [(r, g, b)] * N                 # solid

    def _sound(self, rgb, dt):
        """Loudness as brightness, running up the P from the speakers, with drum hits flashing toward
        white. An LED further along shows what was heard a moment ago, so only as many colours as there
        are moments on the strip have to be worked out."""
        r, g, b = rgb
        heard = self.source.heard() if self.source else None
        self.live = ease(self.live, 1.0 if heard else 0.0, dt, 0.25)
        rest = REST + 0.08 * math.sin(TAU * self.phase / 6)
        if not heard:
            v = rest * (1 - self.live) + 0.1 * self.live
            return [(r * v, g * v, b * v)] * N
        levels, hits, now = heard
        reach = min(WAVE_LONGEST, WAVE_SECONDS / max(self.speed, 0.01)) * SOUND_HZ
        live, still, past = self.live, rest * (1 - self.live), []
        for i in range(now, now - int(reach) - 2, -1):
            if i < 0:
                v, w = 0.1 * live + still, 0.0
            else:
                v, w = (0.1 + 0.9 * levels[i] / 255) * live + still, 0.45 * live * hits[i] / 255
            past.append((r * v + (255 - r * v) * w, g * v + (255 - g * v) * w, b * v + (255 - b * v) * w))
        return [past[int(d * reach)] for d in FROM_SPEAKERS]

    def _screen(self, rgb, dt):
        """The colours along the edge of the picture, spread onto the LEDs nearest to them."""
        blend = 0.12 / max(self.speed, 0.1)    # seconds to cover ~63% of a change
        # Aimed ahead by as long as half a change takes, so the lights turn when the picture does
        seen = self.source.seen(min(0.3, 0.69 * blend)) if self.source else None
        if seen is None:                       # nothing to follow: the chosen colour, resting
            self._seen, self._aim = None, [tuple(c * REST for c in rgb)] * ZONES
        elif seen != self._seen:
            self._seen = seen
            self._aim = [led_colour(*seen[i:i + 3]) for i in range(0, 3 * ZONES, 3)]
        if self.zones is None:
            self.zones = self._aim
        k = 1 - math.exp(-dt / blend)
        self.zones = z = [(a[0] + (t[0] - a[0]) * k, a[1] + (t[1] - a[1]) * k, a[2] + (t[2] - a[2]) * k)
                          for a, t in zip(self.zones, self._aim)]
        out = []
        for i, j, w in EDGE_SPOTS:
            (r, g, b), (r2, g2, b2) = z[i], z[j]
            out.append((r + (r2 - r) * w, g + (g2 - g) * w, b + (b2 - b) * w))
        return out

    def render(self, dt, st):
        """Advance by dt seconds and return the preview frame: [[r, g, b], ...] as screens should show it."""
        mode = st.get("mode", "solid")
        rgb = self.color(st)
        target_speed = max(0.0, float(st.get("speed", 1.0)))
        target_bright = max(0, min(100, st.get("brightness", 70))) / 100
        if self.speed is None:
            self.speed, self.bright = target_speed, target_bright
        self.speed = ease(self.speed, target_speed, dt, EASE["speed"])
        self.bright = ease(self.bright, target_bright, dt, EASE["brightness"])
        self.level = ease(self.level, 1.0 if st.get("on", True) else 0.0, dt, EASE["level"])
        self.phase += dt * self.speed

        look = (mode, rgb)
        if mode != "screen":
            self.zones = None                  # start from the picture next time, not an old colour
        if look != self.look:                  # new effect or colour: blend from what was showing
            if self.look is not None:
                self.fade_from, self.fade_t = self.colors, 0.0
            self.look = look
        cols = self.pattern(mode, rgb, dt)
        k = self.level * self.bright
        if self.test:                          # a strip test overrides the look, on/off and brightness
            tf = self._test_frame(dt)
            if tf:
                cols, k = tf
        if self.fade_t < 1.0:
            self.fade_t = min(1.0, self.fade_t + dt / CROSSFADE)
            w = self.fade_t * self.fade_t * (3 - 2 * self.fade_t)
            cols = [(a[0] + (c[0] - a[0]) * w, a[1] + (c[1] - a[1]) * w, a[2] + (c[2] - a[2]) * w)
                    for a, c in zip(self.fade_from, cols)]
        self.colors = cols

        if k < 0.002:                          # off, or faded out: skip the work
            self.amps, self.strip_k = 0.0, 0.0
            return [[0, 0, 0]] * N
        # Current estimate uses what the strip actually gets (after the curve), then scales both outputs.
        sk = k ** GAMMA
        amps = sum(c[0] + c[1] + c[2] for c in cols) * sk / 255 * MA_PER_CHANNEL / 1000
        scale = min(1.0, LED_BUDGET_A / amps) if amps > 0 else 1.0
        self.amps = amps * scale
        self.strip_k = sk * scale
        pk = k * scale ** (1 / GAMMA)          # the preview dims by the same amount, as eyes would see it
        return [[int(c[0] * pk + 0.5), int(c[1] * pk + 0.5), int(c[2] * pk + 0.5)] for c in cols]

    def show(self, now):
        """Send the last frame to the LED helper, which applies the dithering and drives the strip.
        While the strip is dark, a dark frame goes out once a second instead of 60 times."""
        if self.strip_k == 0.0:
            if now - self._dark_sent < 1.0:
                return
            self._dark_sent = now
        else:
            self._dark_sent = float("-inf")
        was = self.link.ok
        self.link.send(self.colors, self.strip_k, now)
        if self.link.ok != was and self.on_status:
            self.on_status()

    async def run(self, sleeping):
        """Frames on a fixed clock: each one is due at start + n / FPS, so slow frames never make
        the animation drift, and a late frame catches up instead of stretching time."""
        loop = asyncio.get_running_loop()
        last = due = loop.time()
        while True:
            now = loop.time()
            st = dict(self.get_state())
            if sleeping():
                st["on"] = False
            frame = self.render(min(now - last, 0.25), st)   # cap dt so a stall can't leap the pattern
            self.show(now)
            last = now
            await self.on_frame(frame)
            step = 1 / (FPS if self.link.ok else PREVIEW_FPS)   # preview only: 30 fps is all the screens use
            due += step
            wait = due - loop.time()
            if wait < -step:                   # far behind (busy CPU): skip ahead instead of rushing
                due = loop.time()
                wait = 0
            await asyncio.sleep(max(0.0, wait))
