from PIL import Image

import library


def _album(name, *files):
    d = library.PHOTOS / name
    d.mkdir(parents=True, exist_ok=True)
    for f in files:
        Image.new("RGB", (32, 24), "red").save(d / f)
    return d


def test_last_photo_deleted_keeps_the_album():
    _album("Keep", "only.jpg")
    library.delete_photo("Keep/only.jpg")
    a = next(a for a in library.albums() if a["name"] == "Keep")
    assert a["count"] == 0 and a["photos"] == [] and a["cover"] is None
    library.delete_album("Keep")
    assert not any(a["name"] == "Keep" for a in library.albums())


def test_rename_photo_keeps_type_and_never_overwrites():
    _album("Ren", "a.jpg", "b.png", "Night.jpg")
    library.albums()                                          # makes the cached copies
    assert library.rename_photo("Ren/a.jpg", "Night") == "Ren/Night (2).jpg"
    assert library.rename_photo("Ren/b.png", "Senior Night!.jpg") == "Ren/Senior Night.png"
    names = sorted(p["id"] for p in next(a for a in library.albums() if a["name"] == "Ren")["photos"])
    assert names == ["Ren/Night (2).jpg", "Ren/Night.jpg", "Ren/Senior Night.png"]
    assert (library.CACHE / "thumb" / "Ren" / "Night (2).jpg").exists()
    for bad in ("../x", "Ren/missing.jpg"):
        try:
            library.rename_photo(bad, "y")
            assert False, bad
        except ValueError:
            pass


def test_create_album():
    assert library.create_album("New / Album!") == "New  Album"
    assert any(a["name"] == "New  Album" for a in library.albums())
