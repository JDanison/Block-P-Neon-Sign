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
