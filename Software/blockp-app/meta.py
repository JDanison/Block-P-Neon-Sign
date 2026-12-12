"""Guessing a video's season and kind of performance from its YouTube details, so adding a link
fills in the title, season and kind by itself (all three can still be changed).

Seasons are named by the year they start: the 2022 season is 2022-2023. A marching season runs
from band camp in August through bowl games and the spring concerts, so anything from July to
December belongs to that year's season, and anything from January to June to the season that
started the year before (a March 2023 concert is the 2022-2023 season). A year written in the
title wins over the upload date, since videos are often uploaded long after the show."""
import re

KINDS = ("halftime", "pregame", "other")
_SEASON = re.compile(r"\b((?:19|20)\d\d)\s*[-–/]\s*((?:19|20)?\d\d)\b")      # 2022-2023, 2022-23, 2022/23
_YEAR = re.compile(r"\b((?:19|20)\d\d)\b")
_HALF = re.compile(r"\bhalf[\s-]?time\b", re.I)
_PRE = re.compile(r"\bpre[\s-]?game\b", re.I)


def season_label(year):
    """2022 -> "2022-2023" (what the app shows for a season)."""
    return f"{year}-{year + 1}" if year else ""


def season_from(title="", upload_date=""):
    """The season's start year, or None. upload_date is YouTube's YYYYMMDD."""
    title = title or ""
    m = _SEASON.search(title)
    if m:
        return int(m.group(1))
    m = _YEAR.search(title)
    if m:
        return int(m.group(1))
    if re.fullmatch(r"\d{8}", upload_date or ""):
        y, mo = int(upload_date[:4]), int(upload_date[4:6])
        return y if mo >= 7 else y - 1
    return None


def kind_from(title=""):
    """halftime, pregame or other, from words in the title. Both words (a full-game video) is other."""
    half, pre = bool(_HALF.search(title or "")), bool(_PRE.search(title or ""))
    return "halftime" if half and not pre else "pregame" if pre and not half else "other"


def suggest(info):
    """What the Add page fills in, from yt-dlp's info for a link."""
    title = (info.get("title") or "").strip()
    return {"id": info.get("id"), "title": title, "year": season_from(title, info.get("upload_date") or ""),
            "kind": kind_from(title), "upload_date": info.get("upload_date"),
            "thumbnail": info.get("thumbnail"), "duration": info.get("duration"),
            "uploader": info.get("uploader")}
