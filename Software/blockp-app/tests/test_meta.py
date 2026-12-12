import json

import pytest

import library
import meta


@pytest.mark.parametrize("title,date,season", [
    ("Purdue AAMB Halftime vs Indiana", "20221126", 2022),       # fall: that year's season
    ("Spring Concert", "20230415", 2022),                         # spring: the season that started the year before
    ("Bowl game pregame", "20230102", 2022),
    ("2019 Halftime Show (uploaded later)", "20230301", 2019),    # a year in the title wins
    ("AAMB 2021-22 Senior Video", "20220501", 2021),
    ("2023/2024 Highlights", "", 2023),
    ("No date at all", "", None),
    ("Band camp", "20240701", 2024),
])
def test_season(title, date, season):
    assert meta.season_from(title, date) == season


@pytest.mark.parametrize("title,kind", [
    ("Purdue Halftime Show vs Michigan", "halftime"),
    ("AAMB half-time 2023", "halftime"),
    ("Pre-Game Show | Ross-Ade", "pregame"),
    ("pregame and halftime, full game", "other"),
    ("Senior night", "other"),
])
def test_kind(title, kind):
    assert meta.kind_from(title) == kind


def test_suggest_and_labels():
    s = meta.suggest({"title": " 2022 Halftime ", "upload_date": "20230110", "thumbnail": "t", "duration": 300})
    assert s["title"] == "2022 Halftime" and s["year"] == 2022 and s["kind"] == "halftime"
    assert meta.season_label(2022) == "2022-2023" and meta.season_label(None) == ""


def test_old_videos_get_a_kind_and_edits_keep_it(tmp_path, monkeypatch):
    monkeypatch.setattr(library, "VIDEOS", tmp_path)
    (tmp_path / "a.mp4").write_bytes(b"")
    (tmp_path / "a.json").write_text(json.dumps({"id": "a", "title": "Pregame 2021", "year": 2021, "video": "a.mp4"}))
    assert library.videos()[0]["kind"] == "pregame"               # guessed for videos saved before kinds
    library.edit_video("a", kind="halftime")
    library.edit_video("a", kind="bogus")                          # ignored
    assert library.videos()[0]["kind"] == "halftime"


def _video(tmp_path, vid, **kw):
    (tmp_path / f"{vid}.mp4").write_bytes(b"")
    (tmp_path / f"{vid}.json").write_text(json.dumps({"id": vid, "title": vid, "video": f"{vid}.mp4", **kw}))


def test_seasons_list_newest_video_first(tmp_path, monkeypatch):
    monkeypatch.setattr(library, "VIDEOS", tmp_path)
    _video(tmp_path, "opener", year=2022, upload_date="20220903", order=5)
    _video(tmp_path, "finale", year=2022, upload_date="20221126", order=0)    # old manual order is ignored
    _video(tmp_path, "nodate", year=2022)
    _video(tmp_path, "spring", year=2022, upload_date="20230415")
    _video(tmp_path, "newer", year=2023, upload_date="20230901")
    assert [v["id"] for v in library.videos()] == ["newer", "spring", "finale", "opener", "nodate"]


def test_missing_dates_are_filled_in_once(tmp_path, monkeypatch):
    import asyncio
    import server
    monkeypatch.setattr(library, "VIDEOS", tmp_path)
    _video(tmp_path, "a", year=2022, source="https://youtu.be/a")
    _video(tmp_path, "b", year=2022, source="https://youtu.be/b", upload_date="20220901")
    asked = []
    monkeypatch.setattr(server.downloader, "lookup", lambda url: asked.append(url) or {"upload_date": "20221001"})
    s = server.Sign()

    async def go():
        real_sleep = asyncio.sleep
        monkeypatch.setattr(server.asyncio, "sleep", lambda t: real_sleep(0))
        await s.rescan()
        await s.backfill_dates()
    asyncio.run(go())
    assert asked == ["https://youtu.be/a"]                    # only the one without a date
    assert [v["id"] for v in library.videos()] == ["a", "b"]  # and now it sorts as the newer one


def test_storage_totals(tmp_path, monkeypatch):
    monkeypatch.setattr(library, "LIBRARY", tmp_path)
    monkeypatch.setattr(library, "VIDEOS", tmp_path / "videos")
    monkeypatch.setattr(library, "CACHE", tmp_path / "cache")
    (tmp_path / "videos").mkdir()
    (tmp_path / "cache").mkdir()
    (tmp_path / "cache" / "x.jpg").write_bytes(b"c" * 10)
    _video(tmp_path / "videos", "a", year=2022)
    (tmp_path / "videos" / "a.mp4").write_bytes(b"v" * 1000)
    vids = library.videos()
    assert vids[0]["size"] == 1000
    s = library.storage({"videos": vids, "albums": [{"count": 3, "size": 300}]})
    assert s["videos"] == {"count": 1, "bytes": 1000, "avg": 1000}
    assert s["photos"]["count"] == 3 and s["photos"]["bytes"] == 300 and s["cache"] == 10
    assert s["free"] > 0 and s["total"] >= s["used"]


def test_photo_uploads_never_overwrite_a_different_photo(tmp_path, monkeypatch):
    monkeypatch.setattr(library, "PHOTOS", tmp_path)
    assert library.save_upload("Trip", "IMG_1.jpg", b"aaaa") == "Trip/IMG_1.jpg"
    c = library.check_uploads("Trip", [{"name": "IMG_1.jpg", "size": 4}, {"name": "IMG_1.jpg", "size": 9},
                                      {"name": "new.jpg", "size": 4}])
    assert c == {"duplicates": ["IMG_1.jpg"], "conflicts": ["IMG_1.jpg"]}
    assert library.save_upload("Trip", "IMG_1.jpg", b"aaaa") == "Trip/IMG_1.jpg"          # same photo: replaces itself
    assert library.save_upload("Trip", "IMG_1.jpg", b"bbbbbbbbb") == "Trip/IMG_1 (2).jpg"  # different photo: kept apart
    assert library.save_upload("Trip", "IMG_1.jpg", b"ccccccc") == "Trip/IMG_1 (3).jpg"
    assert (tmp_path / "Trip" / "IMG_1.jpg").read_bytes() == b"aaaa"


def test_suggest_carries_the_video_id():
    assert meta.suggest({"id": "abc", "title": "x"})["id"] == "abc"
