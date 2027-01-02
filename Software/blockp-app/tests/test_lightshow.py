"""The sound and screen lights: making the maps (needs ffmpeg), keeping time with the video, and
staying out of the way of playback."""
import asyncio, json, math, os, random, shutil, subprocess, sys, time
from pathlib import Path

import pytest
from PIL import Image

import library, lightmap as M, lights as L, lightshow as W

from live import running

HAVE = shutil.which("ffmpeg") and shutil.which("ffprobe")
media = pytest.mark.skipif(not HAVE and not os.environ.get("BLOCKP_E2E_REQUIRED"), reason="needs ffmpeg")
linux = pytest.mark.skipif(not Path("/proc/self/stat").exists(), reason="looks at Linux's process list")


def ff(*args):
    subprocess.run(["ffmpeg", "-y", "-v", "error", *map(str, args)], check=True)


def make_map(kind, video, out):
    r = subprocess.run([sys.executable, "-I", str(W.HERE / "lightmap.py"), kind, str(video), str(out)], capture_output=True)
    return W.read_map(out, kind) if r.returncode == 0 else None


class Clock:
    t = 100.0

    def __call__(self):
        return self.t


class NoLink:
    ok = False

    def send(self, *a):
        return False


def engine(show):
    return L.Lights(lambda: {}, None, link=NoLink(), show=show)


def state(mode, **more):
    return {"mode": mode, "color": "gold", "brightness": 100, "speed": 1.0, "on": True, **more}


# ---------- making maps ----------
@media
def test_sound_map_hits_on_the_beat(tmp_path):
    """A 60 Hz thump every half second, quiet at first, then loud, then nothing."""
    v = tmp_path / "v.mp4"
    ff("-f", "lavfi", "-i", "color=black:size=320x180:rate=30:duration=12", "-f", "lavfi", "-i",
       "aevalsrc='(lt(t,4)*0.06+gte(t,4)*lt(t,8)*0.8)*exp(-mod(t,0.5)*20)*sin(2*PI*60*mod(t,0.5))':d=12:s=44100", "-shortest", v)
    levels, hits = make_map("sound", v, tmp_path / "m")
    assert abs(len(levels) - 1200) < 10 and len(hits) == len(levels)
    for beat in range(9, 15):                                       # 4.5 s to 7 s
        near = levels[beat * 50 - 5:beat * 50 + 10]
        assert max(near) > 200 and max(hits[beat * 50 - 5:beat * 50 + 10]) > 150
        assert levels[beat * 50 + 40] < 0.4 * max(near)             # dark again before the next one
        rise = next(i for i in range(beat * 50 - 10, beat * 50 + 20) if levels[i] > 150)
        assert abs(rise - beat * 50) <= 3                           # within 30 ms of the thump
    assert max(levels[50:120]) > 60                                # the quiet part still moves
    assert max(levels[950:]) == 0                                   # silence stays dark


@media
def test_screen_map_keeps_time_and_ignores_black_bars(tmp_path):
    """Red on the left and blue on the right inside black bars, swapping sides at 3 s."""
    v = tmp_path / "v.mp4"
    halves = "color={}:size=480x400:rate=30:duration={}[{}];"
    ff("-filter_complex", halves.format("red", 3, "a") + halves.format("blue", 3, "b") + halves.format("blue", 3, "c")
       + halves.format("red", 3, "d") + "[a][b]hstack[x];[c][d]hstack[y];[x][y]concat,pad=1280:720:160:160", "-pix_fmt", "yuv420p", v)
    m = make_map("screen", v, tmp_path / "m")
    n = len(m) // W.FRAME
    assert abs(n - 60) <= 1
    zone = lambda step, z: tuple(m[step * W.FRAME + 3 * z:step * W.FRAME + 3 * z + 3])
    for step in range(n):
        left, right = zone(step, 32), zone(step, 15)
        assert max(left) > 200 and max(right) > 200, step           # no black bar in any zone
        red_left = left[0] > left[2]
        assert red_left == (step < 30) or abs(step - 30) <= 1, step
        assert (right[0] > right[2]) != red_left


@media
def test_what_the_screen_cuts_off_is_not_used(tmp_path):
    """The sign fills its 16:10 screen, so the far sides of a 16:9 video aren't on it."""
    v = tmp_path / "v.mp4"
    ff("-f", "lavfi", "-i", "color=white:size=1280x720:rate=30:duration=1", "-vf",
       "drawbox=0:0:60:720:red:fill,drawbox=1220:0:60:720:red:fill", "-pix_fmt", "yuv420p", v)
    m = make_map("screen", v, tmp_path / "m")
    assert min(m) > 225


@media
def test_odd_videos(tmp_path):
    silent = tmp_path / "silent.mp4"
    ff("-f", "lavfi", "-i", "color=black:size=320x180:rate=30:duration=1", silent)
    assert make_map("sound", silent, tmp_path / "a") == (b"", b"")
    black = make_map("screen", silent, tmp_path / "b")
    assert len(black) == 10 * W.FRAME and max(black) < 20
    for name, data in (("empty", b""), ("junk", os.urandom(5000)), ("cut", silent.read_bytes()[:700])):
        bad = tmp_path / f"{name}.mp4"
        bad.write_bytes(data)
        for kind in W.KINDS:
            assert make_map(kind, bad, tmp_path / "c") is None
    assert not (tmp_path / "c").exists() and not (tmp_path / "c.tmp").exists()


@pytest.mark.parametrize("size", [(1600, 900), (900, 1600), (64, 48), (3, 2000)])
def test_photo_edges(tmp_path, size):
    Image.new("RGB", size, (250, 120, 10)).save(tmp_path / "p.jpg", quality=95)
    e = W.picture_edges(tmp_path / "p.jpg")
    assert len(e) == W.FRAME
    assert all(abs(a - b) < 12 for i in range(0, len(e), 3) for a, b in zip(e[i:i + 3], (250, 120, 10)))


@pytest.mark.parametrize("n", [0, 1, 2, 5, 99, 1000])
def test_sound_map_of_any_length_stays_in_range(n):
    rnd = random.Random(n)
    for top in (0, 1, 32767):
        v = [rnd.random() * top for _ in range(n)]
        levels, hits = M.sound_map(v, v[::-1])
        assert len(levels) == len(hits) == n


# ---------- damaged maps ----------
def test_a_damaged_map_is_turned_down(tmp_path):
    good = tmp_path / "g"
    M.save(str(good), M.SCREEN, 2, bytes(2 * W.FRAME))
    assert len(W.read_map(good, "screen")) == 2 * W.FRAME
    with pytest.raises(ValueError):
        W.read_map(good, "sound")                                   # the other kind
    data = good.read_bytes()
    rnd = random.Random(4)
    for bad in [b"", data[:5], data[:-1], data + b"x", b"XXXX" + data[4:]] + [rnd.randbytes(rnd.randrange(400)) for _ in range(200)]:
        good.write_bytes(bad)
        with pytest.raises(ValueError):
            W.read_map(good, "screen")


# ---------- keeping time ----------
def test_playback_stays_close_and_never_stutters():
    """A minute of reports that arrive up to 40 ms late: within 40 ms throughout, and always forward."""
    clock, rnd = Clock(), random.Random(3)
    p, start, due, last = W.Playback(clock), clock.t, 0.0, -1.0
    for _ in range(60 * 60):
        clock.t += 1 / 60
        true = clock.t - start
        if true >= due:
            due += 1.0
            p.report(max(0.0, true - rnd.random() * 0.04), True)
        pos, moving = p.now()
        assert moving and abs(pos - true) <= 0.041
        assert pos > last
        last = pos


def test_playback_pauses_jumps_and_goes_stale():
    clock = Clock()
    p = W.Playback(clock)
    assert p.now() == (None, False)
    p.report(10, True)
    clock.t += 1
    assert p.now() == (11.0, True)
    p.report(300.0, True)                                           # someone tapped the progress bar
    assert p.now() == (300.0, True)
    p.report(300.5, False)
    clock.t += 60
    assert p.now() == (300.5, False)
    p.report(300.5, True)
    clock.t += 3.5                                                  # the screen went away
    assert p.now()[1] is False
    for bad in (float("nan"), float("inf"), -1, None, "x", [], 10 ** 400):
        p.report(bad, True)
    assert math.isfinite(p.now()[0])


# ---------- the two effects ----------
def test_sound_runs_up_from_the_speakers():
    clock = Clock()
    show = W.Show(clock)
    levels = bytearray(1000)
    levels[500:510] = b"\xff" * 10                                  # one short burst at 5.0 s
    show.sound = (bytes(levels), bytes(1000))
    lt, foot = engine(show), L.FROM_SPEAKERS.index(0.0)
    far = max(range(L.N), key=lambda i: L.FROM_SPEAKERS[i])
    show.playback.report(3.0, True)
    peak = {}
    for step in range(200):
        clock.t += 1 / 60
        if step % 60 == 59:
            show.playback.report(3.0 + (step + 1) / 60, True)
        frame = lt.render(1 / 60, state("sound"))
        for i in (foot, far):
            if frame[i][0] > peak.get(i, (0, 0))[0]:
                peak[i] = (frame[i][0], 3.0 + (step + 1) / 60)
    assert abs(peak[foot][1] - 5.0) < 0.05
    assert 0.3 < peak[far][1] - peak[foot][1] < 0.6                 # it arrives there a moment later
    assert L.POSITIONS[foot][1] > 0.95 and L.POSITIONS[far][1] < 0.2


def test_screen_colours_land_on_the_right_side():
    show = W.Show(Clock())
    top, right, bottom = (255, 0, 0), (0, 255, 0), (0, 0, 255)
    show.still = bytes(top * 12 + right * 7 + bottom * 11 + (255, 255, 255) * 6)
    lt = engine(show)
    for _ in range(300):
        frame = lt.render(1 / 60, state("screen", speed=3))
    at = lambda x, y: frame[min(range(L.N), key=lambda i: math.dist(L.POSITIONS[i], (x, y)))]
    assert at(0.55, 0.0)[0] > 200 and at(0.55, 0.0)[2] < 20
    assert at(1.0, 0.29)[1] > 200 and at(1.0, 0.29)[0] < 20
    assert at(0.2, 1.0)[2] > 200 and at(0.2, 1.0)[0] < 20
    assert min(at(0.0, 0.1)) > 150


def test_every_led_has_somewhere_to_look():
    assert len(L.EDGE_SPOTS) == len(L.FROM_SPEAKERS) == L.N
    assert all(0 <= a < L.ZONES and 0 <= b < L.ZONES and 0 <= w <= 1 for a, b, w in L.EDGE_SPOTS)
    assert min(L.FROM_SPEAKERS) == 0 and 0.95 < max(L.FROM_SPEAKERS) <= 1
    assert len({a for a, _, _ in L.EDGE_SPOTS}) > 25                # the whole edge is used, not one corner


@pytest.mark.parametrize("mode", L.FOLLOW)
def test_nothing_to_follow_rests_in_the_chosen_colour(mode):
    for show in (None, W.Show(Clock())):
        lt = engine(show)
        for _ in range(240):
            frame = lt.render(1 / 60, state(mode))
        r, g, b = frame[0]
        assert 40 < r < 130 and g < r / 2 and b == 0 and frame.count(frame[0]) == L.N


def test_wild_input_never_breaks_a_frame():
    """Random maps, jumps, pauses, speeds and mode changes: every frame whole, in range, in budget."""
    rnd, clock = random.Random(8), Clock()
    show = W.Show(clock)
    lt = engine(show)
    st = state("sound")
    for _ in range(6000):
        dt = rnd.choice((1 / 60, 1 / 60, 0.25, 0.0))
        clock.t += dt
        if rnd.random() < 0.05:
            n = rnd.choice((0, 1, 7, 500))
            show.sound = rnd.choice((None, (rnd.randbytes(n), rnd.randbytes(n))))
            show.screen = rnd.choice((None, b"", rnd.randbytes(n * W.FRAME)))
            show.still = rnd.choice((None, rnd.randbytes(W.FRAME)))
        if rnd.random() < 0.1:
            show.playback.report(rnd.choice((0, 0.5, 4.99, 5, 1e9, 1e300)), rnd.random() < 0.8)
        if rnd.random() < 0.05:
            st = state(rnd.choice(L.MODES), color=rnd.choice(("white", "gold", "#00ff80")), speed=rnd.choice((0, 0.25, 1, 5)),
                       on=rnd.random() < 0.9)
        frame = lt.render(dt, st)
        assert len(frame) == L.N and all(0 <= v <= 255 for c in frame for v in c)
        assert lt.amps <= L.LED_BUDGET_A + 1e-6


def test_following_costs_no_more_than_the_other_effects():
    """The strip gets 60 frames a second from the same loop that answers touches."""
    clock = Clock()
    show = W.Show(clock)
    rnd = random.Random(1)
    show.sound, show.screen = (rnd.randbytes(60000), rnd.randbytes(60000)), rnd.randbytes(6000 * W.FRAME)
    cost = {}
    for mode in L.MODES:
        lt, best = engine(show), 9e9
        for _ in range(8):
            t = time.perf_counter()
            for i in range(60):
                clock.t += 1 / 60
                if i == 0:
                    show.playback.report(clock.t - 90, True)
                lt.render(1 / 60, state(mode))
            best = min(best, time.perf_counter() - t)
        cost[mode] = best
    dearest = max(cost[m] for m in L.MODES if m not in L.FOLLOW)
    assert max(cost[m] for m in L.FOLLOW) < 1.3 * dearest, cost


# ---------- making them out of the way ----------
@pytest.fixture
def videos(tmp_path, monkeypatch):
    monkeypatch.setattr(library, "VIDEOS", tmp_path / "videos")
    monkeypatch.setattr(W, "MAPS", tmp_path / "maps")
    (tmp_path / "videos").mkdir()
    return tmp_path / "videos"


async def until(check, seconds=20):
    end = time.monotonic() + seconds
    while not check():
        assert time.monotonic() < end, "took too long"
        await asyncio.sleep(0.02)


def clip(path, seconds=1):
    ff("-f", "lavfi", "-i", f"testsrc=size=320x180:rate=30:duration={seconds}", "-f", "lavfi", "-i", f"sine=duration={seconds}",
       "-pix_fmt", "yuv420p", path)


@media
def test_maker_makes_what_is_missing_and_gives_up_on_broken_ones(videos):
    clip(videos / "good.mp4")
    clip(videos / "-dash.mp4")                                      # YouTube ids can start with a dash
    (videos / "bad.mp4").write_bytes(b"not a video")

    async def go():
        ids, made = ["bad", "good", "-dash"], []
        m = W.Maker(lambda: ids, lambda: False, lambda *job: made.append(job))
        m.scan()
        (W.MAPS / "gone.sound").write_bytes(b"x")
        (W.MAPS / "good.screen.tmp").write_bytes(b"x")
        m.start()
        await until(lambda: len(made) == 6)
        assert m.status() == {"sound": 2, "screen": 2, "videos": 3}
        assert [k for _, k in made] == ["sound"] * 3 + ["screen"] * 3
        m.scan()
        assert sorted(p.name for p in W.MAPS.iterdir()) == ["-dash.screen", "-dash.sound", "good.screen", "good.sound"]
        os.utime(videos / "good.mp4", (time.time() + 5, time.time() + 5))    # downloaded again
        m.scan()
        assert m.ready == {"sound": 1, "screen": 1}
        await m.stop()
    asyncio.run(go())


def _family(pid):
    """The states of a process and everything it started."""
    out = {}
    for p in Path("/proc").iterdir():
        if p.name.isdigit():
            try:
                f = (p / "stat").read_text().rsplit(")", 1)[1].split()
            except OSError:
                continue
            if int(f[2]) == pid:                                    # same process group
                out[int(p.name)] = f[0]
    return out


@media
@linux
def test_maker_freezes_the_moment_a_video_plays(videos):
    ff("-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30:duration=20", "-preset", "ultrafast", "-pix_fmt", "yuv420p", videos / "long.mp4")

    async def go():
        playing, made = [True], []
        m = W.Maker(lambda: ["long"], lambda: playing[0], lambda *job: made.append(job))
        m.scan()
        m.start()
        await asyncio.sleep(0.3)
        assert m.proc is None                                       # nothing starts during a video
        playing[0] = False
        m.poke()
        await until(lambda: made and m.proc and len(_family(m.proc.pid)) > 1)
        pid = m.proc.pid
        playing[0] = True
        m.poke()
        await until(lambda: set(_family(pid).values()) == {"T"}, 1)
        used = lambda: [Path(f"/proc/{p}/stat").read_text().rsplit(")", 1)[1].split()[11:13] for p in _family(pid)]
        before = used()
        await asyncio.sleep(1)
        assert used() == before and len(made) == 1                  # not a moment of CPU time meanwhile
        playing[0] = False
        m.poke()
        await until(lambda: len(made) == 2)
        assert W.is_ready("long", "screen")
        # stopped while frozen: nothing is left behind
        W.map_file("long", "screen").unlink()
        m.scan()
        m.poke()
        await until(lambda: m.proc and len(_family(m.proc.pid)) > 1)
        pid, playing[0] = m.proc.pid, True
        m.poke()
        await m.stop()
        await until(lambda: not [s for s in _family(pid).values() if s != "Z"], 2)
    asyncio.run(go())


# ---------- in the server ----------
def play(sign, kind="video", i="v1"):
    sign.player.update(mode="playing", paused=False, index=0, serial=sign.player["serial"] + 1,
                       queue=[{"kind": kind, "id": i, "url": f"/media/cache/{i}", "title": "t"}])


def test_playback_always_comes_first(live_sign):
    s = live_sign
    assert not s.keep_clear()                                       # the idle screen
    play(s)
    assert s.keep_clear()
    s.player["paused"] = True
    assert not s.keep_clear()
    s.player["paused"], s.sleeping = False, True
    assert not s.keep_clear()                                       # night mode pauses the video
    s.sleeping = False
    play(s, "photo")
    assert not s.keep_clear()
    s.menus.add(object())
    assert s.keep_clear()
    s.menus.clear()
    s.downloads["a"] = {"status": "failed"}
    assert not s.keep_clear()
    s.downloads["b"] = {"status": "optimizing"}
    assert s.keep_clear()
    s.downloads.clear()
    s.health["alerts"] = ["The Pi is hot"]
    assert s.keep_clear()


def test_the_lights_get_the_right_map(live_sign, videos, tmp_path, monkeypatch):
    s = live_sign
    monkeypatch.setattr(library, "CACHE", tmp_path)
    Image.new("RGB", (160, 100), "red").save(tmp_path / "p.jpg")
    W.MAPS.mkdir()
    for v in ("v1", "v2"):
        (videos / f"{v}.mp4").write_bytes(b"x")
    M.save(str(W.map_file("v1", "sound")), M.SOUND, 3, b"abc", b"def")
    M.save(str(W.map_file("v1", "screen")), M.SCREEN, 1, bytes(W.FRAME))
    W.map_file("v2", "sound").write_bytes(b"damaged")

    async def settle():
        await s.push_state()
        await asyncio.sleep(0.15)
        return s.show.sound, s.show.screen, s.show.still

    async def go():
        play(s)
        assert await settle() == (None, None, None)                 # other effects: nothing is even read
        s.settings["lights"]["mode"] = "sound"
        assert await settle() == ((b"abc", b"def"), None, None)
        s.settings["lights"]["mode"] = "screen"
        assert await settle() == (None, bytes(W.FRAME), None)
        play(s, "photo", "p.jpg")
        assert (await settle())[2][:3] in (b"\xfe\x00\x00", b"\xff\x00\x00")
        play(s, i="v2")
        s.settings["lights"]["mode"] = "sound"
        assert await settle() == (None, None, None)
        assert not W.map_file("v2", "sound").exists()               # thrown out, to be made again
        s.lib = {"videos": [{"id": "v2"}], "albums": []}
        M.save(str(W.map_file("v2", "sound")), M.SOUND, 1, b"a", b"b")
        s.map_made("v2", "sound")                                   # ready while it's playing: picked up at once
        assert await settle() == ((b"a", b"b"), None, None)
        W.map_file("v2", "sound").unlink()                          # deleted by hand while the sign runs
        s._show_key = None
        assert await settle() == (None, None, None) and s.maker._next() == ("v2", "sound")
        s.settings["lights"]["mode"] = "screen"
        s.player.update(mode="idle", queue=[], serial=s.player["serial"] + 1)
        s.settings["playback"]["idle_screen"] = "neon_p"
        assert (await settle())[2]
        s.settings["playback"]["idle_on"] = False                   # a black screen: the lights rest
        assert await settle() == (None, None, None) and s._show_key is None
        s.settings["playback"]["idle_on"] = True
        assert (await settle())[2]
        play(s, "photo", "../../secret")
        s.settings["lights"]["mode"] = "screen"
        assert await settle() == (None, None, None)
        s.settings["lights"]["mode"] = "solid"
        assert await settle() == (None, None, None) and s._show_key is None
    asyncio.run(go())


def test_only_the_signs_own_screen_keeps_time(live_sign):
    s = live_sign

    async def go():
        play(s)
        await s.push_state()
        serial = s.player["serial"]
        await s.command({"type": "progress", "position": 50, "duration": 90, "serial": serial, "moving": True}, local=False)
        assert s.show.playback.now() == (None, False)
        await s.command({"type": "progress", "position": 50, "duration": 90, "serial": serial - 1, "moving": True}, local=True)
        assert s.show.playback.now() == (None, False)               # about the video before this one
        await s.command({"type": "progress", "position": 50, "duration": 90, "serial": serial, "moving": True}, local=True)
        pos, moving = s.show.playback.now()
        assert moving and 50 <= pos < 50.5
        play(s)
        await s.push_state()
        assert s.show.playback.now() == (None, False)
    asyncio.run(go())


def test_menu_open_is_forgotten_when_the_screen_goes(live_sign):
    async def go():
        async with running() as (http, base):
            ws = await http.ws_connect(base.replace("http", "ws") + "/api/ws", headers={"Origin": base})
            await ws.send_str(json.dumps({"type": "menu", "open": True}))
            await until(lambda: live_sign.menus)
            await ws.close()
            await until(lambda: not live_sign.menus)
    asyncio.run(go())
