"""Checks the Screen page's stand-in for the sign against the sign's own code, then tries to break the page.

    python -m pytest "Design Process/tests"

Needs Node. The browser part also needs Playwright with Chromium, and is skipped without it unless
BLOCKP_E2E_REQUIRED is set."""
import json, math, os, random, re, shutil, subprocess, sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
PAGE = HERE.parent
sys.path[:0] = [str(PAGE), str(PAGE.parent / "Software" / "blockp-app")]
import build_combined, build_screen  # noqa: E402
import lights as L  # noqa: E402

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(not NODE, reason="needs Node")


@pytest.fixture(scope="session")
def built(tmp_path_factory):
    d = tmp_path_factory.mktemp("page")
    build_combined.OUT, build_screen.OUT = d / "block-p-sign.html", d / "screen.html"
    build_combined.main()
    return d


def test_committed_pages_are_up_to_date(built):
    for name in ("block-p-sign.html", "screen.html"):
        assert (built / name).read_bytes().replace(b"\r\n", b"\n") == (PAGE / name).read_bytes().replace(b"\r\n", b"\n"), \
            f"{name} is old: run build_combined.py"


def test_nothing_private_or_from_elsewhere(built):
    page = re.sub(r"data:[\w/+-]+;base64,[A-Za-z0-9+/=]+", "", (built / "screen.html").read_text(encoding="utf-8"))
    assert "connect-src" not in page and "default-src 'none'" in page
    assert not re.search(r"\b(?:192\.168|10\.\d+|172\.(?:1[6-9]|2\d|3[01]))\.\d+\.\d+\b", page)
    assert set(re.findall(r"https?://[\w.-]+", page)) <= {"http://blockp.local", "http://the-sign"}


class Source:
    """The same made-up sound and picture for both engines."""
    def __init__(self, t=0):
        self.t = t
        self.levels = bytes(int(127 + 127 * math.sin(i / 7)) for i in range(900))
        self.hits = bytes(255 if i % 45 < 4 else 0 for i in range(900))

    def heard(self):
        i = int(self.t * 100)
        return (self.levels, self.hits, i) if 20 <= i < 700 else None

    def seen(self, ahead=0):
        k = int(self.t * 10)
        return bytes((i * 37 + k * 11) % 256 for i in range(108)) if 3 < k < 60 else None


def test_lights_match_the_sign():
    """Every effect, with changes of effect, colour, speed, brightness and power, and both strip tests."""
    r, steps, t = random.Random(4), [], 0.0
    st = dict(on=True, mode="solid", color="gold", brightness=70, speed=1.0)
    for n in range(1500):
        if n % 50 == 0:
            st = dict(on=r.random() > .12, mode=L.MODES[n // 50 % len(L.MODES)], color=r.choice([*L.COLORS, "#2a7bff", "#9b3dff"]),
                      brightness=r.choice([0, 1, 35, 70, 100]), speed=r.choice([.25, 1, 3]))
        dt = r.choice([1 / 30, 1 / 30, 1 / 60, .25])
        t = 0 if t > 8 else t + dt
        steps.append({"dt": dt, "st": st, "t": t, "test": {700: "sections", 760: None, 800: "white", 830: "nonsense"}.get(n, 0)})
    src = Source()
    eng = L.Lights(lambda: None, None, link=type("X", (), {"ok": False})(), show=src)
    noise = [r.random() for _ in range(4000)]
    eng.seed = noise[:L.N]
    eng.rate = [.3 + s * .5 for s in eng.seed]
    real = random.random
    pos = [L.N]

    def same():
        pos[0] += 1
        return noise[(pos[0] - 1) % 4000]
    want = []
    random.random = same
    try:
        for s in steps:
            src.t = s["t"]
            if s["test"] != 0:
                eng.start_test(s["test"])
            want.append([c for px in eng.render(s["dt"], s["st"]) for c in px])
    finally:
        random.random = real
    js = (PAGE / "page/screen/lights.js").read_text(encoding="utf-8")
    data = json.dumps({"facts": build_screen.facts(), "steps": steps, "noise": noise, "levels": list(src.levels), "hits": list(src.hits)})
    run = subprocess.run([NODE, "-e", """
      const D=JSON.parse(require('fs').readFileSync(0,'utf8')), FACTS=D.facts; let t=0, n=0, kept={};
      const make=new Function('FACTS', CODE+';return SimLights'); const Sim=make(FACTS);
      const src={heard(){const i=Math.floor(t*100);return i>=20&&i<700?{levels:D.levels,hits:D.hits,now:i}:null},
        seen(){const k=Math.floor(t*10);return k>3&&k<60?(kept[k]??=Array.from({length:108},(_,i)=>(i*37+k*11)%256)):null}};
      const e=new Sim(src,()=>D.noise[n++%4000]);
      console.log(JSON.stringify(D.steps.map(s=>{t=s.t;if(s.test!==0)e.startTest(s.test);return [...e.render(s.dt,s.st)]})));
    """.replace("CODE", json.dumps(js))], input=data, capture_output=True, text=True, encoding="utf-8")
    assert run.returncode == 0, run.stderr[-1500:]
    got = json.loads(run.stdout)
    for n, (a, b) in enumerate(zip(want, got, strict=True)):
        off = max(abs(x - y) for x, y in zip(a, b, strict=True))
        assert off <= 1, f"frame {n} ({steps[n]['st']}) is off by {off}"
    assert sum(map(sum, got)) > 1e6


def test_every_touchscreen_command_is_answered():
    """Each command the app can send from the sign's own screen has a branch in the stand-in server."""
    ui = PAGE.parent / "Software" / "blockp-app" / "ui"
    used = {c for f in ui.glob("*.js") if f.name != "setup.js" for c in re.findall(r"\bcmd\('(\w+)'", f.read_text(encoding="utf-8"))}
    phones_only = {"edit_video", "rename_photo", "rename_album", "preset_rename", "download", "approve", "clear_download", "idle_delete"}
    here = (PAGE / "page/screen/sign.js").read_text(encoding="utf-8")
    missing = {c for c in used - phones_only if f"t === '{c}'" not in here}
    assert len(used) > 25 and not missing, missing


def have_playwright():
    return subprocess.run([NODE, "-e", "require('playwright')"], cwd=HERE, capture_output=True).returncode == 0


@pytest.mark.parametrize("part", ["app", "page", "phone", "monkey"])
def test_in_a_browser(built, part):
    if not have_playwright():
        if os.environ.get("BLOCKP_E2E_REQUIRED"):
            pytest.fail("Playwright is not installed")
        pytest.skip("needs Playwright")
    run = subprocess.run([NODE, str(HERE / "screen.e2e.js"), built.as_uri(), part], capture_output=True, text=True, encoding="utf-8", timeout=170)
    checks = [json.loads(x) for x in run.stdout.splitlines() if x.startswith("{")]
    bad = [f"{c['name']}: {c['info']}" for c in checks if not c["ok"]]
    assert run.returncode == 0 and checks and not bad, "\n".join(bad) + run.stderr[-1500:]
