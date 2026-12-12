import pytest

import downloader


def test_download_refetches_throttled_links(monkeypatch, tmp_path):
    """YouTube sometimes serves a link that crawls; yt-dlp must be told to fetch a fresh one."""
    seen = {}

    class Stop(Exception):
        pass

    class FakeYDL:
        def __init__(self, opts):
            seen.update(opts)

        def __enter__(self):
            raise Stop

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(downloader, "VIDEOS", tmp_path)
    monkeypatch.setattr(downloader.yt_dlp, "YoutubeDL", FakeYDL)
    with pytest.raises(Stop):
        downloader.download("https://www.youtube.com/watch?v=x")
    assert seen["throttledratelimit"] == downloader.THROTTLED_BPS > 100_000
    assert seen["retries"] >= 3
