"""Tries to break idle-screen uploads: files that lie about what they are, bombs, playlists that point
at other files, cut-off and stalled uploads, a full card, and two at once. Photos and videos really go
through the server; the video tests need ffmpeg."""
import asyncio, io, json, os, random, shutil, struct, subprocess, zlib
from collections import namedtuple

import pytest
from PIL import Image
from aiohttp import ClientError

import guard, idle, picture as P, server, settings as S
from live import running

HAVE = shutil.which("ffmpeg") and shutil.which("ffprobe")
video = pytest.mark.skipif(not HAVE and not os.environ.get("BLOCKP_E2E_REQUIRED"), reason="needs ffmpeg")


@pytest.fixture
def sign(live_sign):
    return live_sign


@pytest.fixture(autouse=True)
def clean():
    for d in (idle.IDLE, idle.INCOMING):
        shutil.rmtree(d, ignore_errors=True)
    idle.start()
    yield


def picture(size=(1600, 1000), fmt="JPEG", mode="RGB", colour="red", **kw):
    b = io.BytesIO()
    Image.new(mode, size, colour).save(b, fmt, **kw)
    return b.getvalue()


def make(path, *args, size="320x200", rate=30, seconds=2):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"testsrc=size={size}:rate={rate}:duration={seconds}",
                    *args, str(path)], check=True)
    return path.read_bytes()


def left():
    return sorted(p.name for p in idle.IDLE.iterdir()), list(idle.INCOMING.iterdir())


async def put(http, base, data, **kw):
    async with http.post(base + "/api/idle", data=data, headers={"Origin": base}, **kw) as r:
        body = await r.json()
    if server.sign._idle_task:
        await server.sign._idle_task
    return r.status, body


def send(data):
    """Upload through a real server; returns the status, the answer and the sign's own screens."""
    async def go():
        async with running() as (http, base):
            status, body = await put(http, base, data)
            return status, body, [s for s in server.sign.idle if s["own"]]
    return asyncio.run(go())


def refused(sign, data, *statuses):
    before = sign.settings["playback"]["idle_screen"]
    status, body, own = send(data)
    assert (status in statuses or (status == 202 and sign.idle_job["status"] == "failed")) and not own, (status, body)
    assert left() == ([], []) and not sign.idle_busy() and sign.settings["playback"]["idle_screen"] == before
    return body.get("error") or sign.idle_job["message"]


# ---------- photos ----------
@pytest.mark.parametrize("data", [picture(), picture(fmt="PNG"), picture(fmt="WEBP"), picture(mode="L", colour=9), picture(mode="CMYK", colour=(1, 2, 3, 4)),
                                  picture(fmt="PNG", mode="RGBA", colour=(255, 0, 0, 90)), picture(fmt="PNG", mode="P", colour=3),
                                  picture(fmt="PNG", mode="I;16", colour=900), picture(fmt="PNG", mode="1", colour=1),
                                  picture(size=(1, 1), fmt="PNG"), picture(size=(3000, 1)), picture(size=(1, 3000)), picture(size=(8000, 6000), quality=20)], ids=range(13))    # short names: pytest hands them to picture.py, which has a limit
def test_photos_become_screen_sized_jpegs(sign, data):
    status, body, own = send(data)
    assert status == 200 and body["ok"] and len(own) == 1 and own[0]["video"] is None
    i = own[0]["id"]
    assert left() == ([f"{i}.jpg", f"{i}.thumb.jpg"], []) and sign.settings["playback"]["idle_screen"] == i and sign.idle_job is None
    with Image.open(idle.IDLE / f"{i}.jpg") as im, Image.open(idle.IDLE / f"{i}.thumb.jpg") as th:
        assert (im.size, im.format, im.mode, th.size) == ((1280, 800), "JPEG", "RGB", (480, 300))


@pytest.mark.skipif(not os.path.exists("/proc/self/statm"), reason="reads Linux's memory figures")
def test_memory_is_given_back(sign):
    def used():
        return int(open("/proc/self/statm").read().split()[1]) * 4 // 1024      # MB
    photos = [picture((8000, 6000), quality=20), picture((6000, 4500), fmt="PNG")] * 3

    async def go():
        async with running() as (http, base):
            await put(http, base, picture())
            before = used()
            for p in photos:
                assert (await put(http, base, p))[0] == 200
            return used() - before
    grown = asyncio.run(go())
    assert grown < 60, grown


def test_a_crashing_or_stuck_picture_reader_doesnt_hurt_the_sign(sign, monkeypatch, tmp_path):
    for body in ("import os; os.abort()", "import sys; sys.exit(3)", "print('x' * 10 ** 6)"):
        (tmp_path / "picture.py").write_text(body)
        monkeypatch.setattr(idle, "HERE", tmp_path)
        assert refused(sign, picture(), 415)


def test_location_and_everything_else_hidden_is_dropped(sign):
    ex = Image.Exif()
    ex[0x010F], ex[0x9286] = "SecretPhone", "SecretComment"
    ex.get_ifd(0x8825).update({1: "N", 2: (40.0, 26.0, 1.0), 3: "W", 4: (86.0, 54.0, 1.0)})
    data = picture(exif=ex, icc_profile=b"SecretProfile", comment=b"SecretNote") + b"SecretTail"
    own = send(data)[2]
    for p in idle.IDLE.iterdir():
        assert b"Secret" not in p.read_bytes()
        with Image.open(p) as im:
            assert not im.getexif() and "comment" not in im.info and "icc_profile" not in im.info
    assert own


def test_sideways_phone_photos_are_turned_upright(sign):
    ex = Image.Exif()
    ex[0x0112] = 6                                                 # "turn me clockwise to show"
    im = Image.new("RGB", (1000, 1600), "blue")
    im.paste("red", (0, 0, 1000, 800))                             # the top half, which ends up on the right
    b = io.BytesIO()
    im.save(b, "JPEG", exif=ex)
    own = send(b.getvalue())[2]
    with Image.open(idle.IDLE / f"{own[0]['id']}.jpg") as out:
        assert out.getpixel((1100, 400))[0] > 200 and out.getpixel((100, 400))[2] > 200


def test_tall_photos_show_whole_and_wide_ones_fill():
    tall, near = P.fit(Image.new("RGB", (900, 1600), "white")), P.fit(Image.new("RGB", (1600, 1200), "white"))
    assert tall.getpixel((640, 2)) == (255, 255, 255) and max(tall.getpixel((10, 400))) < 120
    assert near.getpixel((2, 2)) == near.getpixel((1277, 797)) == (255, 255, 255)


def png_claiming(w, h):
    def chunk(k, d):
        return struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(bytes(10 ** 6))) + chunk(b"IEND", b"")


@pytest.mark.parametrize("size", [(9000, 9000), (60000, 60000), (2 ** 31 - 1, 2 ** 31 - 1), (0, 0)])
def test_picture_bombs(sign, size):
    refused(sign, png_claiming(*size), 415)


JUNK = random.Random(1).randbytes(5000)


@pytest.mark.parametrize("data", [b"", b"x", b"\xff\xd8\xff", b"\xff\xd8\xff" + JUNK, b"\x89PNG\r\n\x1a\n" + JUNK, b"RIFF\0\0\0\0WEBP" + JUNK, picture()[:900], JUNK,
                                  b"#EXTM3U\n#EXTINF:1,\nfile:///etc/passwd\n", b"ffconcat version 1.0\nfile /etc/passwd\n",
                                  b'<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg"/>', b"<!doctype html><script>alert(1)</script>",
                                  b"GIF89a" + JUNK, b"%PDF-1.7", b"PK\x03\x04" + JUNK, b"\0\0\0\x18ftypheic" + JUNK, b"\x7fELF" + JUNK])
def test_files_that_arent_photos_or_videos(sign, data):
    assert refused(sign, data, 415)


def test_random_damage_to_real_photos(sign):
    r = random.Random(7)

    async def go():
        async with running() as (http, base):
            for n in range(60):
                data = bytearray(picture((320, 200), fmt=("JPEG", "PNG", "WEBP")[n % 3]))
                for _ in range(r.choice((1, 5, 40))):
                    data[r.randrange(len(data))] = r.randrange(256)
                status, _ = await put(http, base, bytes(data))
                assert status in (200, 415) and not list(idle.INCOMING.iterdir())
                for s in list(sign.idle):
                    if s["own"]:
                        await sign.command({"type": "idle_delete", "id": s["id"]})
    asyncio.run(go())
    assert left() == ([], [])


# ---------- uploads ----------
def test_too_big_is_refused_before_it_arrives(sign, monkeypatch):
    monkeypatch.setattr(idle, "MAX_PHOTO", 5000)
    monkeypatch.setattr(idle, "MAX_VIDEO", 9000)
    refused(sign, picture() + bytes(9000), 413)
    refused(sign, b"\0\0\0\x18ftypisom" + bytes(10000), 413)

    async def pieces():                                            # no length given: counted as it arrives
        yield picture()[:3000]
        for _ in range(50):
            yield bytes(1000)
    refused(sign, pieces(), 413)


def test_a_full_card(sign, monkeypatch):
    real, Usage = shutil.disk_usage, namedtuple("Usage", "total used free")
    monkeypatch.setattr(shutil, "disk_usage", lambda p: Usage(100, 99, server.MIN_FREE + 100))
    assert "space" in refused(sign, picture(), 507)
    monkeypatch.setattr(shutil, "disk_usage", real)

    def full(*a):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(idle, "_commit", full)                     # it fills up while saving
    assert "space" in refused(sign, picture(), 415)


def test_a_failure_halfway_leaves_nothing_listed(sign, monkeypatch):
    real, n = idle._commit, []

    def once(tmp, dest):
        n.append(1)
        if len(n) == 2:
            raise OSError
        real(tmp, dest)
    monkeypatch.setattr(idle, "_commit", once)
    send(picture())
    assert len(left()[0]) == 1 and not any(s["own"] for s in idle.screens())
    idle.start()                                                   # the next start clears up the half that was saved
    assert left() == ([], [])


def test_start_keeps_good_ones_and_clears_leftovers(sign):
    good = send(picture())[2][0]["id"]
    (idle.IDLE / "u000000000000.mp4").write_bytes(b"half")
    (idle.IDLE / "notes.txt").write_text("not ours")
    (idle.INCOMING / "abc").write_bytes(b"half")
    idle.start()
    assert left() == (["notes.txt", f"{good}.jpg", f"{good}.thumb.jpg"], [])
    assert [s["id"] for s in idle.screens() if s["own"]] == [good]


def test_cut_off_stalled_and_second_uploads(sign, monkeypatch):
    monkeypatch.setattr(guard, "STALL_SECONDS", 0.6)

    async def go():
        async with running() as (http, base):
            host, port = base[7:].split(":")
            head = f"POST /api/idle HTTP/1.1\r\nHost: {host}:{port}\r\nOrigin: {base}\r\nContent-Length: 90000\r\n\r\n".encode()
            r, w = await asyncio.open_connection(host, int(port))
            w.write(head + picture()[:2000])
            await w.drain()
            await asyncio.sleep(0.2)
            assert sign.idle_busy()
            assert (await put(http, base, picture()))[0] == 409    # one at a time
            assert b" 408 " in await asyncio.wait_for(r.readline(), 5)      # stalled: given up on
            w.close()
            assert not sign.idle_busy() and left() == ([], [])
            r, w = await asyncio.open_connection(host, int(port))
            w.write(head + picture()[:2000])
            await w.drain()
            await asyncio.sleep(0.1)
            w.transport.abort()                                    # the phone left
            await asyncio.sleep(0.3)
            assert not sign.idle_busy() and left() == ([], [])
            assert (await put(http, base, picture()))[0] == 200    # and the next one works
            got = await asyncio.gather(*(put(http, base, picture()) for _ in range(6)))
            assert sorted(s for s, _ in got).count(200) >= 1 and {s for s, _ in got} <= {200, 409}
    asyncio.run(go())
    assert not left()[1] and len(left()[0]) % 2 == 0


def test_limit_delete_and_fallback(sign, monkeypatch):
    monkeypatch.setattr(idle, "MAX_OWN", 2)

    async def go():
        async with running() as (http, base):
            assert [(await put(http, base, picture()))[0] for _ in range(3)] == [200, 200, 409]
            shown, other = [s["id"] for s in sign.idle if s["own"]]
            for bad in (None, 5, "", "formation", "neon_p", "../settings", "u" + "0" * 12 + "/../x", shown + ".jpg", ["u"], {"a": 1}):
                await sign.command({"type": "idle_delete", "id": bad})
            assert len(left()[0]) == 4
            await sign.command({"type": "settings", "patch": {"playback": {"idle_screen": other}}})
            await sign.command({"type": "idle_delete", "id": shown})
            assert sign.settings["playback"]["idle_screen"] == other
            await sign.command({"type": "idle_delete", "id": other})
            assert sign.settings["playback"]["idle_screen"] == "formation" and left() == ([], [])
            for name in ("..%2fsettings.json", "../settings.json", "..%5csettings.json", ""):
                async with http.get(f"{base}/media/idle/{name}") as r:
                    assert r.status in (403, 404)
    asyncio.run(go())


@pytest.mark.parametrize("value,ok", [("neon_p", True), ("u0123456789ab", True), ("", False), ("../x", False), ("a" * 41, False), ("A b", False), (3, False), (None, False),
                                      ("neon_p\n", False)])
def test_idle_screen_setting(value, ok):
    out = S.patch(S.DEFAULTS, {"playback": {"idle_screen": value}})
    assert (out["playback"]["idle_screen"] == value) is ok


@pytest.mark.parametrize("value,kept", [(False, False), (True, True), (0, True), (1, True), ("off", True), ("", True), (None, True), ([], True), ({}, True)])
def test_idle_on_setting(value, kept):
    assert S.patch(S.DEFAULTS, {"playback": {"idle_on": value}})["playback"]["idle_on"] is kept


def test_settings_saved_before_idle_on_still_load(tmp_path, monkeypatch):
    """An older file has no idle_on: the picture stays on, and everything it did say is kept."""
    monkeypatch.setattr(S, "DATA", tmp_path)
    monkeypatch.setattr(S, "FILE", tmp_path / "settings.json")
    monkeypatch.setattr(S, "BACKUP", tmp_path / "settings.json.bak")
    (tmp_path / "settings.json").write_text('{"playback": {"idle_screen": "neon_p", "idle_style": "still", "idle_clock": true}, "name": "Ours"}')
    s = S.load()
    assert s["name"] == "Ours" and s["playback"] == {**S.DEFAULTS["playback"], "idle_screen": "neon_p", "idle_style": "still", "idle_clock": True}
    s["playback"]["idle_on"] = False
    S.save(s)
    assert S.load()["playback"]["idle_on"] is False


def test_adding_a_photo_turns_the_idle_screen_on(sign):
    sign.settings["playback"].update(idle_on=False, idle_style="still")
    status, body, own = send(picture())
    pb = sign.settings["playback"]
    assert pb["idle_screen"] == own[0]["id"] and pb["idle_on"] and pb["idle_style"] == "still"


def test_a_broken_upload_leaves_the_idle_screen_off(sign):
    sign.settings["playback"]["idle_on"] = False
    send(picture()[:200])
    assert sign.settings["playback"]["idle_on"] is False


def test_built_in_screens_are_all_there():
    for s in idle.screens():
        for f in (s["image"], s["thumb"]):
            if f.startswith("/ui/"):
                with Image.open(server.UI / f.removeprefix("/ui/")) as im:
                    assert im.size == ((480, 300) if "thumb" in f else (1280, 800))


# ---------- videos ----------
def streams(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)], capture_output=True, text=True)
    return json.loads(out.stdout)


@video
@pytest.mark.parametrize("name,args,size", [("a.mp4", ["-f", "lavfi", "-i", "sine", "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                                                       "-metadata", "location=+40.4259-086.9081/", "-metadata", "title=Secret"], "640x360"),
                                            ("b.webm", ["-c:v", "libvpx-vp9", "-deadline", "realtime", "-cpu-used", "8"], "320x200"),
                                            ("c.mov", ["-c:v", "libx265", "-x265-params", "log-level=none", "-pix_fmt", "yuv420p10le"], "360x640"),
                                            ("d.mkv", ["-c:v", "mpeg4"], "322x202")])
def test_videos_become_what_the_pi_plays_smoothly(sign, tmp_path, name, args, size):
    status, body, own = send(make(tmp_path / name, *args, size=size, rate=60))
    assert status == 202 and own and own[0]["video"], sign.idle_job
    i = own[0]["id"]
    assert left() == ([f"{i}.jpg", f"{i}.mp4", f"{i}.thumb.jpg"], []) and sign.settings["playback"]["idle_screen"] == i
    d = streams(idle.IDLE / f"{i}.mp4")
    v, = d["streams"]                                              # one track: no sound, subtitles or data
    assert (v["codec_name"], v["width"], v["height"], v["r_frame_rate"], v["pix_fmt"]) == ("h264", 1280, 800, "30/1", "yuv420p")
    assert 1.8 < float(d["format"]["duration"]) < 2.2
    assert not {"location", "title"} & set(d["format"].get("tags", {})) and b"Secret" not in (idle.IDLE / f"{i}.mp4").read_bytes()


@video
def test_long_videos_are_cut(sign, tmp_path):
    own = send(make(tmp_path / "a.mp4", "-c:v", "libx264", "-preset", "ultrafast", size="160x100", rate=10, seconds=100))[2]
    assert 29 < float(streams(idle.IDLE / f"{own[0]['id']}.mp4")["format"]["duration"]) < 31


@video
def test_videos_that_cant_be_used(sign, tmp_path):
    good = make(tmp_path / "a.mp4", "-c:v", "libx264", "-pix_fmt", "yuv420p")
    sound = tmp_path / "s.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=2", "-c:a", "aac", str(sound)], check=True)
    for data in (good[:len(good) // 2], good[:40] + JUNK, b"\x1a\x45\xdf\xa3" + JUNK, sound.read_bytes(),
                 make(tmp_path / "one.mp4", "-frames:v", "1", "-c:v", "libx264"),
                 make(tmp_path / "strip.mp4", "-c:v", "libx264", "-pix_fmt", "yuv420p", size="2000x16", seconds=1)[:300],
                 make(tmp_path / "pr.mov", "-c:v", "prores_ks")):
        assert refused(sign, data, 415)


@video
def test_a_slow_conversion_is_stopped(sign, tmp_path, monkeypatch):
    data = make(tmp_path / "a.mp4", "-c:v", "libx264", "-preset", "ultrafast", size="1920x1080", seconds=20)
    monkeypatch.setattr(idle, "CONVERT_TIMEOUT", 0.7)
    assert "too long" in refused(sign, data, 415)


@video
def test_stopping_the_server_stops_the_conversion(sign, tmp_path):
    data = make(tmp_path / "a.mp4", "-c:v", "libx264", "-preset", "ultrafast", size="1920x1080", seconds=20)

    async def go():
        async with running() as (http, base):
            async with http.post(base + "/api/idle", data=data, headers={"Origin": base}) as r:
                assert r.status == 202
            await asyncio.sleep(0.8)
            assert sign.idle_busy()
        with pytest.raises(asyncio.CancelledError):
            await sign._idle_task
    asyncio.run(go())
    assert left() == ([], [])


@video
def test_a_phone_that_leaves_doesnt_stop_its_video(sign, tmp_path):
    data = make(tmp_path / "a.mp4", "-c:v", "libx264", "-pix_fmt", "yuv420p")

    async def go():
        async with running() as (http, base):
            try:
                async with http.post(base + "/api/idle", data=data, headers={"Origin": base}) as r:
                    r.close()
            except ClientError:
                pass
            for _ in range(100):
                if not sign.idle_busy():
                    break
                await asyncio.sleep(0.1)
            assert any(s["own"] for s in sign.idle)
    asyncio.run(go())


@video
def test_a_still_from_a_video_with_wrong_jump_points(tmp_path):
    """The Pi's hardware encoder can list ordinary frames as key frames. Here the list is altered to do that."""
    data = bytearray(make(tmp_path / "a.mp4", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-g", "250", "-sc_threshold", "0"))
    at = data.index(b"stss")
    assert struct.unpack_from(">II", data, at + 8) == (1, 1)       # only the first frame, and now the 26th as well
    struct.pack_into(">I", data, at + 8, 2)
    data[at + 16:at + 16] = struct.pack(">I", 26)
    for box in (b"moov", b"trak", b"mdia", b"minf", b"stbl", b"stss"):
        i = data.index(box) - 4
        struct.pack_into(">I", data, i, struct.unpack_from(">I", data, i)[0] + 4)
    (tmp_path / "b.mp4").write_bytes(data)
    asyncio.run(idle.make_still(tmp_path / "b.mp4", 2.0, tmp_path / "s.png"))
    with Image.open(tmp_path / "s.png") as im:
        assert im.size == (320, 200)


@video
@pytest.mark.parametrize("seconds", [1.1, 1.5, 2, 2.5])
def test_short_videos(sign, tmp_path, seconds):
    assert send(make(tmp_path / "a.mp4", "-c:v", "libx264", "-g", "5", "-pix_fmt", "yuv420p", seconds=seconds))[2], sign.idle_job


@video
def test_no_picture_isnt_blamed_on_space(sign, tmp_path, monkeypatch):
    data, real = make(tmp_path / "a.mp4", "-c:v", "libx264"), idle._tool

    async def tool(*cmd, **kw):
        return "" if cmd[-1].endswith(".png") else await real(*cmd, **kw)
    monkeypatch.setattr(idle, "_tool", tool)
    assert "converted" in refused(sign, data, 415)
