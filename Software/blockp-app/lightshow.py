"""What the Sound and Match screen lights follow. There is no microphone, and nothing listens or looks
while a video plays: lightmap.py has already worked out each video's loudness and edge colours, and the
lights only look up the entry for the moment that's on the screen.

    Playback   where the sign's video is right now, kept between its once-a-second reports
    Show       the maps for what's on the screen, as the lights engine reads them
    Maker      makes the missing maps, one at a time, and stops dead whenever a video plays

Maps are in library/cache/lights and are made again if they're deleted."""
import asyncio, math, os, shutil, signal, sys, time
from pathlib import Path

from PIL import Image, ImageOps

import library
from lightmap import COLS, HEAD, RING, ROWS, SCREEN, SCREEN_FPS, SOUND, SOUND_HZ, ZONES

HERE = Path(__file__).resolve().parent
MAPS = library.CACHE / "lights"
KINDS = ("sound", "screen")                          # sound first: it's quick, so it's soon ready for every video
FRAME = ZONES * 3


def map_file(vid: str, kind: str) -> Path:
    return MAPS / f"{vid}.{kind}"


def is_ready(vid: str, kind: str) -> bool:
    """There's a map, made from the video file as it is now."""
    try:
        return map_file(vid, kind).stat().st_mtime >= (library.VIDEOS / f"{vid}.mp4").stat().st_mtime
    except OSError:
        return False


def read_map(path: Path, kind: str):
    """(levels, hits) or the edge colours. ValueError if the file isn't whole."""
    data = path.read_bytes()
    size = 2 if kind == "sound" else FRAME
    if len(data) < HEAD.size:
        raise ValueError("not a light map")
    magic, n = HEAD.unpack_from(data)
    if magic != (SOUND if kind == "sound" else SCREEN) or len(data) != HEAD.size + n * size:
        raise ValueError("not a light map")
    body = data[HEAD.size:]
    return (body[:n], body[n:]) if kind == "sound" else body


def picture_edges(path: Path) -> bytes:
    """The edge colours of a photo or idle picture, as one step of a screen map."""
    with Image.open(path) as im:
        im.draft("RGB", (160, 100))                  # a JPEG is read at an eighth of its size
        im = ImageOps.fit(im.convert("RGB"), (COLS * 8, ROWS * 8), Image.BOX, centering=(0.5, 0.5))
    small = im.resize((COLS, ROWS), Image.BOX).tobytes()
    return b"".join(small[i:i + 3] for i in RING)


class Playback:
    """Where the video is, between reports. The sign's screen reports once a second, and at once when
    the video starts, stops or jumps. Small differences are eased in, so the lights never stutter."""
    STALE = 3.0                                      # no report for this long: the screen has gone

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.reset()

    def reset(self):
        self._pos, self._at, self._moving = None, 0.0, False

    def report(self, position, moving):
        try:
            position = float(position)
        except (TypeError, ValueError, OverflowError):
            return
        if not math.isfinite(position) or position < 0:
            return
        now = self.clock()
        if moving and self._moving and self._pos is not None:
            off = position - (self._pos + now - self._at)
            if abs(off) < 0.25:
                position -= off * 0.7
        self._pos, self._at, self._moving = position, now, bool(moving)

    def now(self):
        """(seconds into the video, moving), or (None, False) before the first report."""
        if self._pos is None:
            return None, False
        if not self._moving:
            return self._pos, False
        since = self.clock() - self._at
        return self._pos + since, since < self.STALE


class Show:
    """What's on the screen, for the lights engine: `sound` and `screen` maps for a video, or one step
    of colours that holds still for a picture. Anything missing is None and the lights rest."""
    def __init__(self, clock=time.monotonic):
        self.playback = Playback(clock)
        self.sound = self.screen = self.still = None

    def heard(self):
        """(levels, hits, step now) while a video with sound is moving, else None."""
        pos, moving = self.playback.now()
        if not self.sound or not moving:
            return None
        i = int(pos * SOUND_HZ)
        return (*self.sound, i) if i < len(self.sound[0]) else None

    def seen(self, ahead=0.0):
        """The edge colours on the screen `ahead` seconds from now (36 x r, g, b), or None."""
        if self.screen:
            pos, _ = self.playback.now()
            last = len(self.screen) // FRAME - 1         # before the first report, it's about to start
            i = min(last, int(((pos or 0.0) + ahead) * SCREEN_FPS)) * FRAME
            return self.screen[i:i + FRAME]
        return self.still


class Maker:
    """Makes missing maps in the background, one at a time: only while `busy()` is false, at the lowest
    priority Linux has, on one core. When a video starts, the program is frozen where it is and carries
    on afterwards, so playback always has the whole Pi to itself."""
    LIMIT = 3600                                     # seconds of real work before a map is given up on
    MEMORY = 1_000_000_000

    def __init__(self, videos, busy, on_change):
        self.videos, self.busy, self.on_change = videos, busy, on_change   # videos(): their ids
        self.failed = set()                          # not tried again until the server restarts
        self.proc, self.frozen = None, False
        self.ready = {k: 0 for k in KINDS}
        self._have, self._wake, self._task = set(), asyncio.Event(), None

    def start(self):
        if not self._task and shutil.which("ffmpeg") and shutil.which("ffprobe"):
            self._task = asyncio.create_task(self._run())

    async def stop(self):
        if self._task:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
            self._task = None

    def poke(self):
        """Something changed: freeze or carry on at once, and look for new work. Cheap to call often."""
        if self.proc:
            self._freeze(self.busy())
        self._wake.set()

    def status(self):
        return {**self.ready, "videos": len(self.videos())}

    def scan(self):
        """See which maps are there, and delete the ones whose video is gone."""
        ids = set(self.videos())
        MAPS.mkdir(parents=True, exist_ok=True)
        for p in MAPS.iterdir():
            if p.suffix == ".tmp" and self.proc:         # the one being written now
                continue
            if p.suffix == ".tmp" or p.stem not in ids:
                p.unlink(missing_ok=True)
        self._have = {(v, k) for v in ids for k in KINDS if is_ready(v, k)}
        self._count()

    def _count(self):
        self.ready = {k: sum(1 for _, kind in self._have if kind == k) for k in KINDS}

    def _next(self):
        for kind in KINDS:
            for v in self.videos():
                if (v, kind) not in self._have and (v, kind) not in self.failed:
                    return v, kind
        return None

    async def _run(self):
        loop = asyncio.get_running_loop()
        while True:
            self._wake.clear()
            job = None if self.busy() else self._next()
            if not job:
                await self._wake.wait()
                continue
            try:
                if not is_ready(*job):
                    await self._make(*job)
                ok = is_ready(*job)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                print("light map failed:", type(e).__name__, flush=True)
                ok = False
            if ok:
                self._have.add(job)
            elif (library.VIDEOS / f"{job[0]}.mp4").exists():
                print(f"no {job[1]} lights for {ascii(job[0])}: the video couldn't be read", flush=True)
                self.failed.add(job)
            else:                                    # deleted meanwhile: the library is about to say so
                await asyncio.sleep(1)
            await loop.run_in_executor(None, self._tidy, job[0])
            self._count()
            self.on_change(*job)

    @staticmethod
    def _tidy(vid):
        if not (library.VIDEOS / f"{vid}.mp4").exists():
            for k in KINDS:
                map_file(vid, k).unlink(missing_ok=True)

    async def _make(self, vid, kind):
        cmd = [sys.executable, "-I", str(HERE / "lightmap.py"), kind, str(library.VIDEOS / f"{vid}.mp4"), str(map_file(vid, kind))]
        for tool, *args in (("prlimit", f"--as={self.MEMORY}"), ("ionice", "-c", "3"), ("chrt", "--idle", "0"), ("nice", "-n", "19")):
            if shutil.which(tool):
                cmd = [tool, *args, *cmd]
        self.proc = await asyncio.create_subprocess_exec(*cmd, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.DEVNULL,
                                                         stderr=asyncio.subprocess.DEVNULL, start_new_session=True)
        self.frozen, worked = False, 0
        try:
            self._freeze(self.busy())                # a video may have started in the meantime
            while worked < self.LIMIT:
                try:
                    await asyncio.wait_for(asyncio.shield(self.proc.wait()), 5)
                    break
                except asyncio.TimeoutError:
                    worked += 0 if self.frozen else 5
        finally:
            proc, self.proc = self.proc, None
            if proc.returncode is None:
                self._signal(proc, "SIGKILL")
                await proc.wait()

    def _freeze(self, on):
        if on != self.frozen:
            self.frozen = on
            self._signal(self.proc, "SIGSTOP" if on else "SIGCONT")

    @staticmethod
    def _signal(proc, name):
        """To the program and the ffmpeg it runs. (Windows, used only for testing, can just end it.)"""
        try:
            if hasattr(os, "killpg"):
                os.killpg(proc.pid, getattr(signal, name))
            elif name == "SIGKILL":
                proc.kill()
        except ProcessLookupError:
            pass
