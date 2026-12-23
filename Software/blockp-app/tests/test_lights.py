import pytest

import lights as L


class FakeLink:
    def __init__(self, ok=True):
        self.ok, self.sent = ok, []

    def send(self, colors, k, now):
        self.sent.append((now, k))
        return self.ok


def make(link=None):
    return L.Lights(lambda: {}, None, link=link or FakeLink(False))


def run_for(lt, st, seconds, fps=60):
    frame = None
    for _ in range(int(seconds * fps)):
        frame = lt.render(1 / fps, st)
    return frame


def test_sections_cover_the_outline():
    assert len(L.POSITIONS) == L.N and len(L.SECTIONS) == L.N
    assert sorted(set(L.SECTIONS)) == list(range(L.SECTION_COUNT)) == list(range(12))
    assert L.SECTIONS == sorted(L.SECTIONS)                      # the strip runs around in order


@pytest.mark.parametrize("mode", L.MODES)
def test_power_limit_holds_for_every_effect(mode):
    lt = make()
    st = {"mode": mode, "color": "white", "brightness": 100, "speed": 3, "on": True}
    for _ in range(240):
        lt.render(1 / 60, st)
        assert lt.amps <= L.LED_BUDGET_A + 1e-6


def test_budget_scales_down_when_the_estimate_is_over(monkeypatch):
    monkeypatch.setattr(L, "MA_PER_CHANNEL", 10.0)               # a strip that draws twice the rating
    lt = make()
    run_for(lt, {"mode": "solid", "color": "white", "brightness": 100, "on": True}, 2)
    assert abs(lt.amps - L.LED_BUDGET_A) < 1e-6


def test_off_fades_to_black():
    lt = make()
    run_for(lt, {"mode": "solid", "on": True}, 1)
    frame = run_for(lt, {"mode": "solid", "on": False}, 3)
    assert frame == [[0, 0, 0]] * L.N and lt.strip_k == 0.0


def test_dark_strip_gets_one_frame_a_second():
    link = FakeLink(True)
    lt = make(link)
    lt.strip_k = 0.0
    for i in range(120):                                          # two seconds at 60 fps
        lt.show(i / 60)
    assert len(link.sent) == 2
    lt.strip_k = 0.5
    lt.show(2.0)
    lt.show(2.01)
    assert len(link.sent) == 4                                    # lit: every frame goes out


def test_section_test_walks_the_strip_even_when_off():
    lt = make()
    st = {"mode": "solid", "on": False}
    lt.start_test("sections")
    frame = run_for(lt, st, 1.0)                                  # crossfade done, still section 1
    lit = [i for i, c in enumerate(frame) if any(c)]
    assert lit and all(L.SECTIONS[i] == 0 for i in lit)
    assert frame[0][0] == frame[0][1] == frame[0][2]              # first LED of the section is white
    assert lt.test_status()["section"] == 1
    run_for(lt, st, 1.0)
    assert lt.test_status()["section"] == 2


def test_white_test_ends_by_itself_and_reports():
    events = []
    lt = L.Lights(lambda: {}, None, on_status=lambda: events.append(1), link=FakeLink(False))
    lt.start_test("white")
    run_for(lt, {"mode": "solid", "on": True}, 1)
    assert 2.5 < lt.amps <= L.LED_BUDGET_A                        # 200 LEDs at full white: about 3.0 A
    run_for(lt, {"mode": "solid", "on": True}, L.TESTS["white"])
    assert lt.test is None and events == [1]


def test_unknown_test_is_ignored():
    lt = make()
    lt.start_test("disco")
    assert lt.test is None
