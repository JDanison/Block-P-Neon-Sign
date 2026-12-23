"""Idle screens: the built-in ones, and photos or short videos people upload from a phone or computer.

An upload is never shown as it came. It's decoded once and saved again as a new screen-sized picture or
video, so nothing hidden in the file (where it was taken, or something nasty) reaches the sign's screen:
    idle/<id>.jpg          the picture, or a still from the video
    idle/<id>.mp4          the video, if it is one
    idle/<id>.thumb.jpg    the small picture in the list, written last: without it, the upload isn't there
Uploads arrive in idle-incoming/, which is emptied at every start, so a power cut leaves nothing behind."""
import asyncio, ctypes, json, os, re, secrets, shutil, time
from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter, ImageOps

import guard, settings as S

IDLE, INCOMING = S.DATA / "idle", S.DATA / "idle-incoming"
SCREEN, THUMB = (1280, 800), (480, 300)
DEFAULT = "formation"
# Made by "Pi Setup/Idle Options/builtin.py"; the first one is idle.mp4 and idle.png
BUILTIN = {DEFAULT: "Band formation", "neon_p": "Neon Block P", "night_field": "Night field",
           "drum_1921": "Big Bass Drum, 1921", "script_name": "All-American"}

MAX_OWN = 12
MAX_PHOTO, MAX_VIDEO = 60 * 1024 * 1024, 500 * 1024 * 1024
MAX_PIXELS, MAX_DECODED = 110_000_000, 40_000_000     # the largest photo taken on, and the most ever held in memory
MAX_MEMORY = 2_000_000_000                             # address space for ffmpeg; real use peaks near 400 MB for 4K
MAX_FRAME = 4096 * 2304                               # 4K video; 8K would need more memory than the Pi has
SECONDS = 30                                          # a video idle screen loops, so it needn't be long
RECEIVE_TIMEOUT, CONVERT_TIMEOUT = 30 * 60, 20 * 60
CROP_OK = 0.25                                        # fill the screen if that hides no more than this much
_ID = re.compile(r"u[0-9a-f]{12}")


class Refused(Exception):
    """This file can't be an idle screen. The message is for the person who sent it."""
    def __init__(self, message, status=415):
        super().__init__(message)
        self.status = status


def start():
    """Clear out uploads that a restart or power cut interrupted."""
    shutil.rmtree(INCOMING, ignore_errors=True)
    for d in (IDLE, INCOMING):
        d.mkdir(parents=True, exist_ok=True)
    for p in IDLE.iterdir():
        if _ID.fullmatch(p.name.split(".")[0]) and not (IDLE / f"{p.name.split('.')[0]}.thumb.jpg").exists():
            p.unlink(missing_ok=True)


def screens() -> list[dict]:
    """Every idle screen, built-in ones first, then uploads with the newest first."""
    out = [{"id": i, "name": name, "own": False, "video": "/idle.mp4" if i == DEFAULT else None,
            "image": "/idle.png" if i == DEFAULT else f"/ui/idle/{i}.jpg", "thumb": f"/ui/idle/{i}.thumb.jpg"}
           for i, name in BUILTIN.items()]
    own = []
    for t in IDLE.glob("u*.thumb.jpg"):
        i = t.name.split(".")[0]
        try:
            if _ID.fullmatch(i) and (IDLE / f"{i}.jpg").exists():
                own.append((t.stat().st_mtime, i))
        except OSError:                               # deleted while we looked
            continue
    for _, i in sorted(own, reverse=True):
        video = (IDLE / f"{i}.mp4").exists()
        out.append({"id": i, "name": "Your video" if video else "Your photo", "own": True,
                    "video": f"/media/idle/{i}.mp4" if video else None,
                    "image": f"/media/idle/{i}.jpg", "thumb": f"/media/idle/{i}.thumb.jpg"})
    return out


def delete(i):
    if not isinstance(i, str) or not _ID.fullmatch(i):
        raise ValueError("not an uploaded idle screen")
    for ext in (".thumb.jpg", ".mp4", ".jpg"):        # the thumb first: then a power cut can't leave half of it listed
        (IDLE / (i + ext)).unlink(missing_ok=True)


def kind(head: bytes):
    """What a file really is, from its first bytes: "photo", the video container ffmpeg should read it
    as, or None. Its name isn't trusted, and ffmpeg never gets to guess: some formats it knows are
    playlists that make it open other files or web addresses."""
    if head[:3] == b"\xff\xd8\xff" or head[:8] == b"\x89PNG\r\n\x1a\n" or (head[:4] == b"RIFF" and head[8:12] == b"WEBP"):
        return "photo"
    if head[4:8] == b"ftyp":
        return None if head[8:12] in (b"heic", b"heix", b"heim", b"heis", b"mif1", b"msf1", b"avif", b"avis") else "mov"
    return "matroska" if head[:4] == b"\x1a\x45\xdf\xa3" else None


# ---------- receiving ----------
async def receive(stream, length, spare):
    """Save an upload to the card as it arrives, never the whole thing in memory. Returns (file, kind).
    `spare` is how much room the card must have left over."""
    loop, path = asyncio.get_running_loop(), INCOMING / secrets.token_hex(8)
    buf, total, what, limit, ended = bytearray(), 0, None, 0, False
    deadline = loop.time() + RECEIVE_TIMEOUT
    try:
        with open(path, "wb") as f:
            while not ended:
                try:
                    chunk = await asyncio.wait_for(stream.read(65536), min(guard.STALL_SECONDS, deadline - loop.time()))
                except asyncio.TimeoutError:
                    raise Refused("The upload stopped partway. Try again", 408)
                ended = not chunk
                buf += chunk
                total += len(chunk)
                if what is None and (len(buf) >= 16 or ended):
                    what = kind(bytes(buf[:16]))
                    if what is None:
                        raise Refused("The sign can’t use that kind of file. Use a JPEG or PNG photo, or an MP4 or MOV video")
                    limit = MAX_PHOTO if what == "photo" else MAX_VIDEO
                if what and max(total, length or 0) > limit:
                    raise Refused(f"That file is too big. The most is {limit // 1024 // 1024} MB", 413)
                if len(buf) >= 1024 * 1024 or ended:              # to the card in 1 MB pieces, off the main loop
                    if shutil.disk_usage(INCOMING).free < spare + max(len(buf), (length or 0) - total):
                        raise Refused("The sign is out of space. Delete something first", 507)
                    await loop.run_in_executor(None, f.write, bytes(buf))
                    buf.clear()
        if length is not None and total != length:
            raise Refused("The upload stopped partway. Try again", 408)
        return path, what
    except BaseException:
        path.unlink(missing_ok=True)
        raise


# ---------- saving ----------
def _commit(tmp: Path, dest: Path):
    with open(tmp, "rb+") as f:
        os.fsync(f.fileno())
    os.replace(tmp, dest)


def _finish(i, im, video=None):
    """Put the finished files in place. The thumbnail goes last, because that's what lists it."""
    im.save(INCOMING / f"{i}.jpg", "JPEG", quality=90)
    im.resize(THUMB, Image.LANCZOS).save(INCOMING / f"{i}.thumb.jpg", "JPEG", quality=82)
    if video:
        _commit(video, IDLE / f"{i}.mp4")
    for name in (f"{i}.jpg", f"{i}.thumb.jpg"):
        _commit(INCOMING / name, IDLE / name)


def crops_well(w, h) -> bool:
    a, b = w / h, SCREEN[0] / SCREEN[1]
    return 1 - min(a, b) / max(a, b) <= CROP_OK


def fit(im):
    """Fill the screen when little is lost; otherwise show all of it over a dim, blurred copy of itself."""
    if crops_well(*im.size):
        return ImageOps.fit(im, SCREEN, Image.LANCZOS)
    small = ImageOps.fit(im, (160, 100), Image.BILINEAR).filter(ImageFilter.GaussianBlur(5))
    out = ImageEnhance.Brightness(small.resize(SCREEN, Image.BICUBIC)).enhance(0.35)
    front = ImageOps.contain(im, SCREEN, Image.LANCZOS)
    out.paste(front, ((SCREEN[0] - front.width) // 2, (SCREEN[1] - front.height) // 2))
    return out


def save_photo(path: Path) -> str:
    Image.init()                                                  # so every format named below is loaded
    try:
        with Image.open(path, formats=("JPEG", "PNG", "WEBP")) as im:
            if im.width * im.height > MAX_PIXELS:
                raise Refused("That photo is too large for the sign. Try a smaller copy")
            im.draft("RGB", (SCREEN[0] * 2, SCREEN[1] * 2))       # a big JPEG is read at a fraction of its size
            if im.width * im.height > MAX_DECODED:
                raise Refused("That photo is too large for the sign. Try a smaller copy")
            im.load()
            im = ImageOps.exif_transpose(im)
            see_through = im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info
            im = im.convert("RGBA" if see_through else "RGB")
        if see_through:
            im = Image.alpha_composite(Image.new("RGBA", im.size, "black"), im).convert("RGB")
        im.info = {}                                              # no location, camera or anything else goes along
        im = fit(im)
    except Refused:
        raise
    except Exception as e:                                        # Pillow raises many kinds of error for broken files
        print("idle photo refused:", type(e).__name__, flush=True)
        raise Refused("That photo couldn’t be read") from e
    i = "u" + secrets.token_hex(6)
    _finish(i, im)
    return i


# ---------- videos ----------
CODECS = "h264,hevc,vp8,vp9,av1,libdav1d,mpeg4"
SAFE_INPUT = ["-protocol_whitelist", "file"]          # nothing in the file can make ffmpeg open a web address


async def _tool(*cmd, timeout, line=None) -> str:
    """Run ffmpeg or ffprobe at the lowest priority, with a limit on time and memory, and return what
    it printed. Raises Refused if it fails."""
    if shutil.which("prlimit"):
        cmd = ("prlimit", f"--as={MAX_MEMORY}", *cmd)
    if shutil.which("nice"):
        cmd = ("nice", "-n", "19", *cmd)
    try:
        proc = await asyncio.create_subprocess_exec(*cmd, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
                                                    stderr=asyncio.subprocess.DEVNULL)
    except FileNotFoundError:
        raise Refused("This sign can’t convert videos: ffmpeg isn’t installed", 500)
    out = []

    async def read():
        while text := (await proc.stdout.readline()).decode(errors="replace"):
            out.append(text) if line is None else line(text)
        return await proc.wait()
    try:
        code = await asyncio.wait_for(read(), timeout)
    except asyncio.TimeoutError:
        raise Refused("That video took too long to convert. Try a shorter one")
    except ValueError:                                # one endless line: not something ffprobe prints
        code = 1
    finally:                                          # also when the server is stopping
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
    if code:
        raise Refused("That video couldn’t be read")
    return "".join(out)


async def probe(path, container) -> dict:
    """The first video track's codec, size as shown (phones store upright video sideways) and length."""
    text = await _tool("ffprobe", "-v", "error", *SAFE_INPUT, "-f", container, "-select_streams", "v:0", "-show_entries",
                       "stream=codec_name,width,height:stream_side_data=rotation:format=duration", "-of", "json", str(path), timeout=60)
    try:
        d = json.loads(text)
        s = d["streams"][0]
        w, h = int(s["width"]), int(s["height"])
        if any(abs(int(x.get("rotation", 0))) % 180 == 90 for x in s.get("side_data_list", [])):
            w, h = h, w
        length = d.get("format", {}).get("duration")
        return {"codec": s["codec_name"], "width": w, "height": h, "seconds": float(length) if length else 0.0}
    except (ValueError, KeyError, IndexError, TypeError) as e:
        raise Refused("That video couldn’t be read") from e


async def make_still(path: Path, seconds: float, dest: Path):
    """The picture for the list, from a second in. Read from the start (-ss after -i), not by jumping
    there: the Pi's hardware encoder can mark ordinary frames as ones to jump to, and those won't decode."""
    await _tool("ffmpeg", "-y", "-v", "error", "-nostdin", *SAFE_INPUT, "-i", str(path), "-ss", str(min(1, seconds / 2)),
                "-frames:v", "1", str(dest), timeout=60)
    if not dest.exists():                             # ffmpeg can find no picture and still report success
        raise Refused("That video couldn’t be converted")


async def save_video(path: Path, container: str, progress=None) -> str:
    """Convert to what plays smoothly on the Pi (H.264, 30 fps, the size of the screen, no sound, 30 s
    at most). Uses the Pi's hardware encoder, falling back to software."""
    p = await probe(path, container)
    w, h = p["width"], p["height"]
    if p["codec"] not in CODECS.split(",") or w < 16 or h < 16:
        raise Refused("The sign can’t use that kind of video. Try an MP4 from a phone")
    if w * h > MAX_FRAME:
        raise Refused("That video is too large for the sign. Use 4K or smaller")
    how, last = ("increase", "crop=1280:800") if crops_well(w, h) else ("decrease", "pad=1280:800:-1:-1")
    vf = f"fps=30,scale=1280:800:force_original_aspect_ratio={how},{last},setsar=1,format=yuv420p"
    length = min(p["seconds"], SECONDS) if 0 < p["seconds"] < float("inf") else SECONDS
    i, best = "u" + secrets.token_hex(6), None
    out, still = INCOMING / f"{i}.mp4", INCOMING / f"{i}.png"

    def line(text):
        us = text.removeprefix("out_time_us=").strip()
        if progress and us != text.strip() and us.isdigit():
            progress(min(1.0, int(us) / 1e6 / length))
    end = time.monotonic() + CONVERT_TIMEOUT
    for enc in (["-c:v", "h264_v4l2m2m", "-b:v", "5M"],
                ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-maxrate", "6M", "-bufsize", "12M", "-profile:v", "high"]):
        try:
            await _tool("ffmpeg", "-y", "-v", "error", "-nostdin", "-progress", "pipe:1", *SAFE_INPUT, "-codec_whitelist", CODECS,
                        "-threads", "2", "-f", container, "-t", str(SECONDS), "-i", str(path), "-map", "0:v:0", "-an", "-sn", "-dn",
                        "-map_metadata", "-1", "-map_chapters", "-1", "-vf", vf, *enc, "-threads", "2", "-g", "60",
                        "-movflags", "+faststart", str(out), timeout=max(1, end - time.monotonic()), line=line)
            q = await probe(out, "mov")
            if (q["codec"], q["width"], q["height"]) == ("h264", *SCREEN):
                best = q
                break
        except Refused as e:                          # the hardware encoder isn't there, or didn't like this one
            print("idle video:", enc[1], "failed:", e, flush=True)
            if time.monotonic() >= end:
                raise
    if not best:
        raise Refused("That video couldn’t be converted")
    if best["seconds"] < 1:
        raise Refused("That video is too short. Use at least a second")
    await make_still(out, best["seconds"], still)

    def finish():
        with Image.open(still) as im:
            _finish(i, im.convert("RGB"), out)
    await asyncio.get_running_loop().run_in_executor(None, finish)
    return i


def _free_memory():
    """Hand memory back to the system. Without this, Python kept up to 400 MB after a few big photos."""
    try:
        ctypes.CDLL(None).malloc_trim(0)
    except (AttributeError, OSError, TypeError):      # not Linux
        pass


async def save(path: Path, what: str, progress=None) -> str:
    """Turn a received upload into an idle screen and return its id. Always clears up after itself."""
    try:
        if what == "photo":
            return await asyncio.get_running_loop().run_in_executor(None, save_photo, path)
        return await save_video(path, what, progress)
    except OSError as e:
        print("idle upload failed:", type(e).__name__, flush=True)
        raise Refused("The sign couldn’t save that. It may be out of space", 507) from e
    finally:
        for p in INCOMING.iterdir():                  # one upload at a time, so everything here is from this one
            p.unlink(missing_ok=True)
        await asyncio.get_running_loop().run_in_executor(None, _free_memory)
