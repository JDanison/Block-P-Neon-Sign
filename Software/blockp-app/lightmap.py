"""Works out what the lights need to follow one video, once, so that playing it costs nothing extra:

    python lightmap.py sound  <video> <map>      how loud it is, 100 times a second, and where the drums hit
    python lightmap.py screen <video> <map>      the colours around the edge of the picture, 10 times a second

lightshow.py runs this as a separate program at the lowest priority, never while a video is playing, so
neither the picture nor the lights wait on it. A 10-minute show makes about 120 KB of sound and 650 KB
of colour. Needs only ffmpeg and Python itself."""
import array, math, os, re, struct, subprocess, sys

SOUND, SCREEN = b"BPA1", b"BPC1"          # first bytes of each file; a new number makes the sign redo old maps
HEAD = struct.Struct("<4sI")              # those, then how many steps (sound) or pictures (screen) follow
SOUND_HZ, SCREEN_FPS = 100, 10
MAX_SECONDS = 4 * 3600                    # anything longer is followed for its first 4 hours

RATE = 8000                               # samples a second: enough for drums and brass
HOP = RATE // SOUND_HZ
NEAR = 2 * SOUND_HZ                       # loudness is judged against the loudest moment within 2 s
RANGE_DB = 22.0                           # this much below that moment is dark
RELEASE, HIT_RELEASE = 0.16, 0.13         # seconds for a peak to fall to a third, so nothing flickers

COLS, ROWS = 12, 8                        # the picture is averaged down to this; the outer ring is kept
ZONES = 2 * (COLS + ROWS) - 4             # 36, clockwise from the top left corner
ASPECT = 1280 / 800                       # the screen fills itself with the middle of the picture (app.css)


def _ring():
    """Where each edge zone sits in a COLS x ROWS picture, clockwise from the top left."""
    cells = [(x, 0) for x in range(COLS)] + [(COLS - 1, y) for y in range(1, ROWS)]
    cells += [(x, ROWS - 1) for x in range(COLS - 2, -1, -1)] + [(0, y) for y in range(ROWS - 2, 0, -1)]
    return [3 * (y * COLS + x) for x, y in cells]

RING = _ring()


def ffmpeg(video, *before):
    return ["ffmpeg", "-nostdin", "-hide_banner", "-threads", "1", "-protocol_whitelist", "file", *before,
            "-t", str(MAX_SECONDS), "-i", video]


def read_steps(cmd, size):
    """Yield ffmpeg's output `size` bytes at a time. Raises if it fails."""
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    try:
        while len(step := proc.stdout.read(size)) == size:
            yield step
        proc.stdout.close()
        if proc.wait():
            raise RuntimeError("ffmpeg couldn't read the video")
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()


# ---------- sound ----------
def has_sound(video):
    out = subprocess.run(["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-select_streams", "a:0",
                          "-show_entries", "stream=codec_type", "-of", "csv=p=0", video],
                         capture_output=True, text=True, check=True).stdout
    return "audio" in out


def loudness(video):
    """How loud everything, and just the drums' low end, is in each 1/100 s."""
    graph = (f"[0:a:0]aresample={RATE}:async=1:first_pts=0,aformat=sample_fmts=fltp:channel_layouts=mono,asplit[a][b];"
             "[b]lowpass=f=150,lowpass=f=150[low];[a][low]amerge=inputs=2[out]")
    cmd = ffmpeg(video) + ["-v", "error", "-filter_complex", graph, "-map", "[out]", "-c:a", "pcm_s16le", "-f", "s16le", "-"]
    full, low = [], []
    for step in read_steps(cmd, HOP * 4):
        s = array.array("h", step)
        if sys.byteorder == "big":
            s.byteswap()
        full.append(sum(map(abs, s[0::2])) / HOP)
        low.append(sum(map(abs, s[1::2])) / HOP)
    return full, low


def smooth(v, reach):
    """Average over `reach` steps either side."""
    if not v:
        return []
    total, out, n = 0.0, [], len(v)
    for i in range(min(reach, n)):
        total += v[i]
    for i in range(n):
        if i + reach < n:
            total += v[i + reach]
        if i - reach - 1 >= 0:
            total -= v[i - reach - 1]
        out.append(max(0.0, total) / (min(n, i + reach + 1) - max(0, i - reach)))
    return out


def loudest_near(v, reach):
    """The loudest value within `reach` steps of each one, gliding rather than stepping."""
    block = max(1, reach // 6)
    tops = [max(v[i:i + block]) for i in range(0, len(v), block)]
    wide = [max(tops[max(0, i - 6):i + 7]) for i in range(len(tops))]
    return smooth([wide[i // block] for i in range(len(v))], block)


def fall(v, seconds):
    """Rise at once, fall away over about `seconds`."""
    keep, now, out = math.exp(-1 / (SOUND_HZ * seconds)), 0.0, []
    for x in v:
        now = max(x, now * keep)
        out.append(now)
    return out


def sound_map(full, low):
    """(levels, hits), a byte each per step. Levels follow the sound against the loudest moment nearby,
    so a quiet passage still moves, but true silence stays dark. Hits are where the low end jumps."""
    if not full:
        return b"", b""
    full, low = smooth(full, 1), smooth(low, 1)
    top = sorted(full)[int(0.98 * (len(full) - 1))]
    if top < 8:                                           # nothing but silence (32767 is full level)
        return bytes(len(full)), bytes(len(full))
    near, levels = loudest_near(full, NEAR), []
    for x, peak in zip(full, near):
        ref = max(peak, top * 0.12)                       # quiet passages are lifted, but not hiss
        v = 1 + 20 * math.log10(max(x, 1e-3) / ref) / RANGE_DB
        levels.append(min(1.0, max(0.0, v)) ** 1.6 * min(1.0, ref / top) ** 0.35)
    ltop = max(sorted(low)[int(0.98 * (len(low) - 1))], 8)
    hits = []
    for i, (x, peak) in enumerate(zip(low, loudest_near(low, NEAR))):
        jump = (x - low[max(0, i - 4)]) / max(peak, ltop * 0.2)
        hits.append(min(1.0, max(0.0, (jump - 0.2) / 0.5)))
    return (bytes(int(255 * v + 0.5) for v in fall(levels, RELEASE)),
            bytes(int(255 * v + 0.5) for v in fall(hits, HIT_RELEASE)))


# ---------- screen ----------
def picture_area(video):
    """ffmpeg's crop for the part of the picture that's on the screen, without black bars that are part
    of the video itself. The bars are looked for on key frames only, which takes a few seconds."""
    shown = f"crop='min(iw,ih*{ASPECT})':'min(ih,iw/{ASPECT})'"
    cmd = ffmpeg(video, "-skip_frame", "nokey") + ["-v", "info", "-an", "-sn", "-vf",
                                                 f"{shown},cropdetect=limit=24:round=2:reset=0:skip=0", "-f", "null", "-"]
    err = subprocess.run(cmd, capture_output=True, text=True, errors="replace").stderr
    found = re.findall(r"crop=(\d+):(\d+):(\d+):(\d+)", err)
    if found:
        w, h, x, y = map(int, found[-1])
        if w >= 64 and h >= 64:                           # less than that is a dark video, not bars
            return f"{shown},crop={w}:{h}:{x}:{y}"
    return shown


def edge_colours(video):
    """The edge zones of each picture, 10 a second: 36 x (r, g, b). Skips work that can't change an
    average this coarse (smoothing between blocks, and pictures no other picture is built from)."""
    vf = (f"fps={SCREEN_FPS}:start_time=0,{picture_area(video)},"
          f"scale={COLS}:{ROWS}:flags=area,format=rgb24")
    cmd = ffmpeg(video, "-skip_loop_filter", "all", "-skip_frame", "noref") + [
        "-v", "error", "-an", "-sn", "-vf", vf, "-f", "rawvideo", "-"]
    for step in read_steps(cmd, COLS * ROWS * 3):
        yield b"".join(step[i:i + 3] for i in RING)


# ---------- saving ----------
def save(path, magic, count, *parts):
    """Written whole, then renamed, so a power cut never leaves half a map."""
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(HEAD.pack(magic, count))
        for p in parts:
            f.write(p)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def main(what, video, out):
    video = os.path.abspath(video)
    if what == "sound":
        levels, hits = sound_map(*loudness(video)) if has_sound(video) else (b"", b"")
        save(out, SOUND, len(levels), levels, hits)
    elif what == "screen":
        frames = b"".join(edge_colours(video))
        save(out, SCREEN, len(frames) // (ZONES * 3), frames)
    else:
        raise SystemExit("sound or screen?")


if __name__ == "__main__":
    main(*sys.argv[1:4])
