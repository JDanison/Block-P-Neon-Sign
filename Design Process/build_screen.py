"""
    Filename: build_screen.py
    Description:
        Builds screen.html, the sign's touchscreen on the Block P Sign page's Screen tab.

        It is the sign's real app: the same index.html, app.css and scripts as in
        Software/blockp-app/ui, unchanged except for the few lines in PATCHES. What the Pi
        would do is stood in for by page/screen:

          shows.js      draws the sample videos, a band marching on a field
          lights.js     the light effects, the same sums as Software/blockp-app/lights.py
          sign.js       the server: playback, settings, library, Wi-Fi and the rest
          start.js      joins the app to the page around it, and the "Show me" tours
          screen.css    the few looks that differ from the sign

        Names, limits, LED positions and default settings are read from the sign's own Python
        files, so they can't drift apart. The build stops if the app changed in a way that the
        patches no longer fit. Nothing in the result loads from, or sends to, anywhere else.

    Run (build_combined.py also does it):
        python "Design Process/build_screen.py"
"""

import base64
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE / "page" / "screen"
APP = HERE.parent / "Software" / "blockp-app"
OUT = HERE / "screen.html"

# (file, text in the sign's app, what the page needs instead). Each must be there exactly once.
PATCHES = [
    ("index.html", '<video id="vid" playsinline></video>', '<canvas id="vid" width="1280" height="720"></canvas>'),
    ("core.js", "const SCREEN = new URLSearchParams(location.search).has('screen');", "const SCREEN = true;"),
    ("pages-settings.js", "/api/qr.svg?u=${encodeURIComponent(target)}", "${SIGN.qr(target)}"),
    ("pages-settings.js", "`/api/qr.svg?u=${encodeURIComponent(`http://${host}/`)}`", "SIGN.qr(`http://${host}/`)"),
    ("pages-settings.js", "`/api/setup?code=wifi&n=${encodeURIComponent(net.ssid)}`", "SIGN.qr('demo')"),
    ("pages-settings.js", "'/api/setup?code=page'", "SIGN.qr('demo')"),
]


def text(path):
    return path.read_text(encoding="utf-8")


def data_uri(path, kind):
    return f"data:{kind};base64," + base64.b64encode(path.read_bytes()).decode()


def app_file(name):
    source = text(APP / "ui" / name)
    for file, old, new in PATCHES:
        if file == name:
            if source.count(old) != 1:
                raise SystemExit(f"ui/{name} changed: fix this line in PATCHES in build_screen.py: {old}")
            source = source.replace(old, new)
    return source


def facts():
    """What the stand-in server needs to know, from the sign's own code."""
    sys.path.insert(0, str(APP))
    import lightmap
    import lights as L
    import meta
    import schedule
    import settings
    names = re.search(r"^BUILTIN = (\{.*?\})", text(APP / "idle.py").replace("DEFAULT:", '"formation":'), re.M | re.S)
    version = re.search(r'^VERSION = "(.+)"', text(APP / "server.py"), re.M)
    if not names or not version:
        raise SystemExit("BUILTIN in idle.py or VERSION in server.py moved: fix facts() in build_screen.py")
    return {
        "layout": {"positions": L.POSITIONS, "outline": L.OUTLINE_NORM, "screen": L.SCREEN_NORM,
                   "aspect": L.SIZE[0] / L.SIZE[1], "modes": L.MODES,
                   "colors": {k: "#%02x%02x%02x" % v for k, v in L.COLORS.items()}},
        "lights": {"n": L.N, "gamma": L.GAMMA, "budget": L.LED_BUDGET_A, "ma": L.MA_PER_CHANNEL, "ease": L.EASE,
                   "crossfade": L.CROSSFADE, "colors": L.COLORS, "follow": L.FOLLOW, "sections": L.SECTIONS,
                   "sectionCount": L.SECTION_COUNT, "tests": L.TESTS, "rest": L.REST, "waveSeconds": L.WAVE_SECONDS,
                   "waveLongest": L.WAVE_LONGEST, "fromSpeakers": L.FROM_SPEAKERS, "edgeSpots": L.EDGE_SPOTS,
                   "soundHz": lightmap.SOUND_HZ, "cols": lightmap.COLS, "rows": lightmap.ROWS, "ring": lightmap.RING},
        "defaults": settings.DEFAULTS, "kinds": meta.KINDS, "actions": schedule.ACTIONS,
        "lightKeys": schedule.LIGHT_KEYS, "maxPresets": schedule.MAX_PRESETS, "maxEvents": schedule.MAX_EVENTS,
        "idle": json.loads(names.group(1).replace("\n", " ")), "version": version.group(1),
    }


def media():
    idle = APP / "ui" / "idle"
    found = {f"idle/{p.name}": data_uri(p, "image/jpeg") for p in sorted(idle.glob("*.jpg"))}
    found["idle.jpg"] = data_uri(SRC / "media" / "idle.jpg", "image/jpeg")
    found["idle.mp4"] = data_uri(SRC / "media" / "idle.mp4", "video/mp4")
    for p in sorted((SRC / "media").glob("qr-*.svg")):
        found[p.stem] = data_uri(p, "image/svg+xml")
    return found


def main():
    index = app_file("index.html")
    body = re.search(r"<body>(.*?)<script", index, re.S).group(1)
    scripts = re.findall(r'<script defer src="/ui/([\w-]+\.js)"></script>', index)
    if scripts[:2] != ["icons.js", "core.js"] or scripts[-1] != "controls.js":
        raise SystemExit("The app's scripts changed order: check index.html against build_screen.py")
    font = 'url("/ui/fonts/Inter-latin.woff2")'
    css = text(APP / "ui" / "app.css")
    if css.count(font) != 1:
        raise SystemExit("app.css no longer loads its font as build_screen.py expects")
    css = css.replace(font, f'url("{data_uri(APP / "ui" / "fonts" / "Inter-latin.woff2", "font/woff2")}")')
    code = [text(SRC / name) for name in ("shows.js", "lights.js", "sign.js")]
    code += [app_file(name) for name in scripts] + [text(SRC / "start.js")]
    if re.search(r'''["'`(]/(?:api|ui|media)/(?!system|wifi|setup['"]|lights/layout|ws|video_info|upload|restore|idle['"]|backup|photos\.zip|icons/icon-192)''',
                 "\n".join(code[3:-1])):
        raise SystemExit("The app asks its server for something new: add it to page/screen/sign.js and to this check")
    blocks = "\n".join(f"<script>\n{c.strip()}\n</script>" for c in code)
    if any("</script" in c.lower() for c in code):
        raise SystemExit("A script file contains a closing script tag, which would end the code early.")
    as_json = {name: json.dumps(value, separators=(",", ":")).replace("<", "\\u003c")
               for name, value in (("facts", facts()), ("media", media()))}
    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; media-src data: blob:; font-src data:">
<meta name="viewport" content="width=1280">
<title>Block P Sign: the touchscreen</title>
<meta name="claude:search" content="The Block P sign's touchscreen app, running with sample videos, photos and networks. It is the live screen inside the Screen tab of the Block P Sign page.">
<style>
{css}
{text(SRC / "screen.css")}</style>
</head>
<body>{body}
<script type="application/json" id="facts">{as_json["facts"]}</script>
<script type="application/json" id="media">{as_json["media"]}</script>
{blocks}
</body>
</html>
"""
    OUT.write_text(page, encoding="utf-8", newline="\n")
    print(f"{OUT.name}: {len(page) // 1024} KB")


if __name__ == "__main__":
    main()
