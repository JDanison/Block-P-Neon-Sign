import os, socket, sys, threading, time

import pytest

import ledd
import lights as L


class FakeStrip:
    def __init__(self):
        self.px, self.frames = [(0, 0, 0)] * ledd.N, []

    def setPixelColorRGB(self, i, r, g, b):
        self.px[i] = (r, g, b)

    def show(self):
        self.frames.append(list(self.px))


def test_pack_unpack():
    cols = [(255, 85, 0)] * ledd.N
    k, rgb = ledd.unpack(ledd.pack(cols, 0.5))
    assert abs(k - 0.5) < 1e-6 and rgb[:3] == bytes([255, 85, 0]) and len(rgb) == ledd.N * 3
    assert ledd.unpack(b"junk") is None
    assert ledd.unpack(ledd.pack(cols, 2.0)) is None           # out-of-range level is refused


def test_dither_averages_to_the_exact_level():
    d, rgb = ledd.Dither(1), bytes([255, 85, 10])
    k = 0.013                                                     # 85 * k = 1.105: between 8-bit steps
    total = [0, 0, 0]
    for _ in range(1000):
        out = d.apply(rgb, k)
        for i in range(3):
            total[i] += out[i]
    for i, c in enumerate(rgb):
        assert abs(total[i] / 1000 - c * k) < 0.01


@pytest.mark.skipif(sys.platform == "win32" or not hasattr(socket, "AF_UNIX"),
                    reason="the LED helper's socket only exists on Linux (the Pi)")
def test_server_link_to_helper(tmp_path):
    path = str(tmp_path / "leds.sock")
    strip = FakeStrip()
    link = L.StripLink(path)
    assert link.send([(1, 2, 3)] * ledd.N, 1.0, now=0) is False   # helper not running yet: preview only
    t = threading.Thread(target=ledd.serve, args=(strip, path), kwargs={"frames": 2}, daemon=True)
    t.start()
    for _ in range(100):
        if os.path.exists(path):
            break
        time.sleep(0.01)
    assert oct(os.stat(path).st_mode & 0o777) in ("0o600", "0o660")
    assert link.send([(255, 85, 0)] * ledd.N, 1.0, now=10) is True
    assert link.send([(0, 0, 0)] * ledd.N, 1.0, now=10) is True
    t.join(2)
    assert strip.frames[0] == [(0, 0, 0)] * ledd.N               # starts dark
    assert strip.frames[1][0] == (255, 85, 0) and strip.frames[2][0] == (0, 0, 0)
    assert not os.path.exists(path)                               # cleans up its socket
    assert link.send([(1, 2, 3)] * ledd.N, 1.0, now=20) is False  # helper gone: back to preview
