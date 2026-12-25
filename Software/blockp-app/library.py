"""The sign's media library on the SD card:
    library/videos/<id>.mp4 + <id>.jpg + <id>.json   (made by downloader.py)
    library/photos/<album>/<photo>.jpg               (any album folder name)
    library/cache/                                   (resized photos, rebuilt if deleted)
Phone photos are often 4000 px wide, so each one gets a screen-sized copy and a thumbnail."""
import io, json, os
from pathlib import Path

from PIL import Image, ImageOps

import meta

LIBRARY = Path(os.environ.get("BLOCKP_LIBRARY", Path.home() / "blockp" / "library"))
VIDEOS, PHOTOS, CACHE = LIBRARY / "videos", LIBRARY / "photos", LIBRARY / "cache"
PHOTO_EXT = {".jpg", ".jpeg", ".png", ".webp"}
SCREEN_MAX, THUMB_MAX = (1600, 1000), (480, 300)


def videos() -> list[dict]:
    out = []
    for f in sorted(VIDEOS.glob("*.json")):
        try:
            e = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if (VIDEOS / e.get("video", "")).exists():
            e["url"] = f"/media/videos/{e['video']}"
            e["thumb_url"] = f"/media/videos/{e['thumb']}" if e.get("thumb") else None
            e.setdefault("rotation", True)           # in "Play all" and startup playback
            e.setdefault("order", 0)
            e["size"] = _size(VIDEOS / e["video"]) + _size(VIDEOS / (e.get("thumb") or "-"))
            if e.get("kind") not in meta.KINDS:      # videos added before kinds existed: guess from the title
                e["kind"] = meta.kind_from(e.get("title", ""))
            out.append(e)
    out.sort(key=sort_key)
    return out


def sort_key(e):
    """Newest season first, and within a season newest video first (by YouTube upload date), so
    the end of the season is at the top. Videos with no known date go last in their season."""
    d = e.get("upload_date") or ""
    dated = len(d) == 8 and d.isdigit()
    return (-(e.get("year") or 0), not dated, -int(d) if dated else 0, e.get("title", "").lower())


def is_plain(vid) -> bool:
    """A name that stays inside the library's folder, never a path to some other file."""
    return isinstance(vid, str) and bool(vid) and not vid.startswith(".") and not any(c in vid for c in "/\\\0")


def _entry(vid) -> Path:
    """A video's details file. The id comes from a client, so it's checked first."""
    if not is_plain(vid):
        raise ValueError("not a video in the library")
    return VIDEOS / f"{vid}.json"


def _write_entry(vid: str, e: dict):
    f = _entry(vid)
    clean = {k: v for k, v in e.items() if k not in ("url", "thumb_url")}
    tmp = f.with_suffix(".json.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(clean, fh, indent=2)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, f)


def set_rotation(vid: str, on: bool):
    e = json.loads(_entry(vid).read_text(encoding="utf-8"))
    e["rotation"] = bool(on)
    _write_entry(vid, e)


def set_upload_date(vid: str, date: str):
    """Store a video's YouTube upload date (YYYYMMDD), which orders it within its season."""
    e = json.loads(_entry(vid).read_text(encoding="utf-8"))
    e["upload_date"] = date
    _write_entry(vid, e)


def _inside(base: Path, p: Path) -> bool:
    """True if p is inside base after resolving '..' and links: deletes never reach outside the library."""
    try:
        p.resolve().relative_to(base.resolve())
        return p.resolve() != base.resolve()
    except ValueError:
        return False


def delete_photo(photo_id: str):
    p = PHOTOS / photo_id
    if not _inside(PHOTOS, p) or not p.is_file():
        raise ValueError("not a photo in the library")
    p.unlink()
    for kind in ("screen", "thumb"):
        c = CACHE / kind / Path(photo_id).with_suffix(".jpg")
        if _inside(CACHE, c) and c.exists():
            c.unlink()
    # The album stays even when its last photo goes: deleting the album is its own, separate step.


def rename_photo(photo_id: str, new: str) -> str:
    """Rename one photo inside its album. The file type stays; a name that's taken gets " (2)"."""
    p = PHOTOS / photo_id
    if not _inside(PHOTOS, p) or not p.is_file():
        raise ValueError("not a photo in the library")
    stem = "".join(c for c in Path(new).stem if c.isalnum() or c in ".-_ ").strip()
    if not stem:
        raise ValueError("can't rename to that")
    dest, n = p.with_name(stem + p.suffix), 2
    while dest.exists() and dest != p:
        dest, n = p.with_name(f"{stem} ({n}){p.suffix}"), n + 1
    p.rename(dest)
    for kind in ("screen", "thumb"):                # move the resized copies too, so nothing is rebuilt
        c = CACHE / kind / Path(photo_id).with_suffix(".jpg")
        if _inside(CACHE, c) and c.exists():
            c.rename(c.with_name(dest.stem + ".jpg"))
    return f"{p.parent.name}/{dest.name}"


def create_album(name: str) -> str:
    safe = "".join(ch for ch in name if ch.isalnum() or ch in " -_").strip()
    if not safe or (PHOTOS / safe).exists():
        raise ValueError("can't make that album")
    (PHOTOS / safe).mkdir(parents=True)
    return safe


def delete_album(name: str):
    import shutil
    d = PHOTOS / name
    if not _inside(PHOTOS, d) or not d.is_dir() or d.parent.resolve() != PHOTOS.resolve():
        raise ValueError("not an album")
    shutil.rmtree(d)
    for kind in ("screen", "thumb"):
        c = CACHE / kind / name
        if _inside(CACHE, c) and c.is_dir():
            shutil.rmtree(c)


def rename_album(name: str, new: str):
    new = "".join(ch for ch in new if ch.isalnum() or ch in " -_").strip()
    src, dst = PHOTOS / name, PHOTOS / new
    if not new or not _inside(PHOTOS, src) or not src.is_dir() or dst.exists():
        raise ValueError("can't rename to that")
    src.rename(dst)
    for kind in ("screen", "thumb"):                # move the resized copies too, so nothing is rebuilt
        c = CACHE / kind / name
        if c.is_dir():
            c.rename(CACHE / kind / new)


def _cached(photo: Path, kind: str, size) -> str:
    rel = photo.relative_to(PHOTOS)
    dest = CACHE / kind / rel.with_suffix(".jpg")
    if not dest.exists() or dest.stat().st_mtime < photo.stat().st_mtime:
        dest.parent.mkdir(parents=True, exist_ok=True)
        im = ImageOps.exif_transpose(Image.open(photo)).convert("RGB")
        im.thumbnail(size, Image.LANCZOS)
        tmp = dest.with_suffix(".tmp")
        im.save(tmp, "JPEG", quality=88)
        os.replace(tmp, dest)
    return "/media/cache/" + dest.relative_to(CACHE).as_posix()


def albums() -> list[dict]:
    out = []
    if not PHOTOS.exists():
        return out
    for d in sorted(p for p in PHOTOS.iterdir() if p.is_dir()):
        photos = sorted(p for p in d.iterdir() if p.suffix.lower() in PHOTO_EXT)
        items, size = [], 0
        for p in photos:
            size += _size(p)
            try:
                items.append({"id": f"{d.name}/{p.name}", "url": _cached(p, "screen", SCREEN_MAX),
                              "thumb_url": _cached(p, "thumb", THUMB_MAX)})
            except Exception as e:
                print("skipping photo", p, e, flush=True)
        out.append({"name": d.name, "count": len(items), "cover": items[0]["thumb_url"] if items else None,
                    "size": size, "photos": items})
    return out


def _size(p: Path) -> int:
    try:
        return p.stat().st_size
    except OSError:
        return 0


def storage(lib: dict) -> dict:
    """Space on the SD card and what the library uses, in bytes, for Settings > Storage. Uses the
    sizes scan() already read, plus one pass over the small photo cache."""
    import shutil
    LIBRARY.mkdir(parents=True, exist_ok=True)
    disk = shutil.disk_usage(LIBRARY)
    vids, albums = lib.get("videos", []), lib.get("albums", [])
    cache = sum(_size(p) for p in CACHE.rglob("*") if p.is_file()) if CACHE.exists() else 0
    vbytes = sum(v.get("size", 0) for v in vids)
    return {"total": disk.total, "used": disk.used, "free": disk.free,
            "videos": {"count": len(vids), "bytes": vbytes, "avg": vbytes // len(vids) if vids else 0},
            "photos": {"count": sum(a["count"] for a in albums), "albums": len(albums),
                       "bytes": sum(a.get("size", 0) for a in albums)},
            "cache": cache}


def scan() -> dict:
    return {"videos": videos(), "albums": albums()}


def clean_year(year):
    """A season's start year as a number, None for none given, or ValueError."""
    if year is None or not str(year).strip():
        return None
    y = int(year)
    if not 1800 <= y <= 2200:
        raise ValueError("not a year")
    return y


def edit_video(vid: str, title=None, year=None, order=None, kind=None):
    f = _entry(vid)
    e = json.loads(f.read_text(encoding="utf-8"))
    if title is not None:
        e["title"] = str(title)[:120]
    if year is not None:
        e["year"] = clean_year(year)
    if order is not None:
        e["order"] = max(-9999, min(9999, int(order)))
    if kind in meta.KINDS:
        e["kind"] = kind
    _write_entry(vid, e)


def delete_video(vid: str):
    _entry(vid)                                  # only a plain name, never a path
    for ext in (".mp4", ".jpg", ".json"):
        p = VIDEOS / f"{vid}{ext}"
        if p.exists() and p.parent == VIDEOS:
            p.unlink()


def _safe_album(album: str) -> str:
    return "".join(c for c in album if c.isalnum() or c in " -_").strip() or "Photos"


def _safe_name(filename: str) -> str:
    return "".join(c for c in Path(filename).name if c.isalnum() or c in ".-_ ").strip() or "photo.jpg"


def check_uploads(album: str, files: list[dict]) -> dict:
    """Before an upload: which photos ([{"name", "size"}]) are already in the album. Same name and
    same size is taken as the same photo ("duplicates"); same name but a different size is a
    different photo that happens to share the name ("conflicts", saved as "name (2)")."""
    d = PHOTOS / _safe_album(album)
    dup, clash = [], []
    for f in files:
        p = d / _safe_name(str(f.get("name", "")))
        if p.is_file():
            (dup if p.stat().st_size == int(f.get("size") or -1) else clash).append(f.get("name"))
    return {"duplicates": dup, "conflicts": clash}


def is_photo(data: bytes) -> bool:
    """True if this really is a picture, whatever its name says. Reads only the header, so it's quick."""
    try:
        with Image.open(io.BytesIO(data)) as im:
            return im.width > 0 and im.format in ("JPEG", "MPO", "PNG", "WEBP")
    except Exception:                            # Pillow raises many kinds of error for broken files
        return False


def save_upload(album: str, filename: str, data: bytes) -> str:
    """Save one uploaded photo. The same photo again (same name and size) replaces itself; a
    different photo with a name that's already taken is saved as "name (2)" instead of
    overwriting the one that's there."""
    safe_album, safe_name = _safe_album(album), _safe_name(filename)
    if Path(safe_name).suffix.lower() not in PHOTO_EXT:
        raise ValueError("not a photo")
    d = PHOTOS / safe_album
    d.mkdir(parents=True, exist_ok=True)
    dest = d / safe_name
    n = 2
    while dest.exists() and dest.stat().st_size != len(data):
        dest = d / f"{Path(safe_name).stem} ({n}){Path(safe_name).suffix}"
        n += 1
    safe_name = dest.name
    tmp = dest.with_suffix(dest.suffix + ".part")
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, dest)
    return f"{safe_album}/{safe_name}"
