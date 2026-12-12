import json

import settings as S


def test_round_trip_and_unknown_keys(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "DATA", tmp_path)
    monkeypatch.setattr(S, "FILE", tmp_path / "settings.json")
    monkeypatch.setattr(S, "BACKUP", tmp_path / "settings.json.bak")
    st = S.load()
    st["lights"]["mode"] = "wave"
    S.save(st)
    (tmp_path / "settings.json").write_text(json.dumps(dict(st, old_key=1)))
    again = S.load()
    assert again["lights"]["mode"] == "wave" and "old_key" not in again
    assert (tmp_path / "settings.json.bak").exists()              # a clean load refreshes the backup


def test_damaged_file_falls_back_to_backup(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "DATA", tmp_path)
    monkeypatch.setattr(S, "FILE", tmp_path / "settings.json")
    monkeypatch.setattr(S, "BACKUP", tmp_path / "settings.json.bak")
    st = S.load()
    st["name"] = "Kept"
    S.save(st)
    S.load()                                                       # makes the backup
    (tmp_path / "settings.json").write_bytes(b"\x00\x00{not json")
    assert S.load()["name"] == "Kept"
    assert (tmp_path / "settings.json.bad").exists()


def test_no_files_gives_defaults(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "DATA", tmp_path)
    monkeypatch.setattr(S, "FILE", tmp_path / "settings.json")
    monkeypatch.setattr(S, "BACKUP", tmp_path / "settings.json.bak")
    (tmp_path / "settings.json").write_text("[1, 2]")              # valid JSON, wrong shape
    assert S.load() == S.DEFAULTS
