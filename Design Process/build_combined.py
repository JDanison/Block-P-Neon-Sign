"""
    Filename: build_combined.py
    Description:
        Builds block-p-sign.html, the Block P Sign page, from the files in page/ and
        the 3D model inside Hardware/CAD/block_p_viewer.html.

          index.html       the page's layout and fixed text
          content.js       print list, shopping list, measurements and other lists
          model-data.js    what each 3D part is, and the build guide's steps
          viewer.js        the 3D model
          screen.js        the Screen page: the sign around its touchscreen app
          app.js           everything around it

        The touchscreen app itself is a second file, screen.html (see build_screen.py). The
        two belong side by side: publish both.

        The model's meshes are repacked on the way in: each corner is stored once, as
        whole numbers, which makes the page about a quarter of its old size. The build
        stops if a part has no name, or if the model's size no longer matches the text.

    Run (after block_p.py and build_viewer.py):
        python "Design Process/build_combined.py"
"""

import array
import base64
import json
import pathlib
import re
import struct
import sys

import build_screen

HERE = pathlib.Path(__file__).resolve().parent
PAGE = HERE / "page"
CAD = HERE.parent / "Hardware" / "CAD" / "block_p_viewer.html"
OUT = HERE / "block-p-sign.html"

SIZE = (315.0, 376.525, 55.0)      # the size the page's text gives, in mm


def constant(text, name):
    """The JSON value of "const NAME = ..." in the CAD viewer page."""
    found = re.search(rf"^const {name} = ", text, re.M)
    return json.JSONDecoder().raw_decode(text, found.end())[0]


def pack(stl):
    """A binary STL as unique corners (16-bit steps from the part's low corner) and triangles."""
    count = struct.unpack_from("<I", stl, 80)[0]
    if len(stl) != 84 + count * 50:
        raise SystemExit("A mesh is not a binary STL file.")
    corners = [c for tri in struct.iter_unpack("<12x9f2x", stl[84:]) for c in (tri[:3], tri[3:6], tri[6:])]
    low = [min(axis) for axis in zip(*corners)]
    step = max(max(axis) - least for axis, least in zip(zip(*corners), low)) / 65535
    index, faces = {}, []
    for corner in corners:
        key = tuple(round((v - least) / step) for v, least in zip(corner, low))
        faces.append(index.setdefault(key, len(index)))
    solid = [f for i in range(0, len(faces), 3) if len(set(f := faces[i:i + 3])) == 3]
    wide = len(index) > 65535
    return {"min": low, "step": step, "wide": wide,
            "v": encode("H", [v for key in index for v in key]),
            "f": encode("I" if wide else "H", [i for tri in solid for i in tri])}


def encode(kind, numbers):
    values = array.array(kind, numbers)
    if sys.byteorder == "big":
        values.byteswap()
    return base64.b64encode(values.tobytes()).decode()


def main():
    cad = CAD.read_text(encoding="utf-8")
    data, models = constant(cad, "DATA"), constant(cad, "MODELS")
    source = {name: (PAGE / name).read_text(encoding="utf-8").strip()
              for name in ("index.html", "style.css", "model-data.js", "content.js", "viewer.js", "screen.js", "app.js",
                           "diagram-power.svg", "diagram-shifter.svg")}

    named = source["model-data.js"].split("const COLORS")[0]
    missing = [p["name"] for p in data["parts"] if not re.search(rf"^  '?{re.escape(p['name'])}'?:\[", named, re.M)]
    if missing:
        raise SystemExit("Add these parts to INFO in page/model-data.js: " + ", ".join(missing))
    if any(abs(a - b) > .05 for a, b in zip(data["size"], SIZE)):
        raise SystemExit(f"The model is now {data['size']} mm. Update the sizes in page/, then SIZE here.")

    model = {"data": data, "photo": constant(cad, "PHOTO"),
             "meshes": {p["name"]: pack(base64.b64decode(models[p["file"]])) for p in data["parts"]}}
    script = "\n\n".join(['const {data:DATA,photo:PHOTO,meshes:MESHES}=JSON.parse(document.getElementById("model").textContent);']
                         + [source[name] for name in ("model-data.js", "content.js", "viewer.js", "screen.js", "app.js")])
    if "</script" in script.lower():
        raise SystemExit("A script file contains a closing script tag, which would end the page's code early.")

    page = source["index.html"]
    for mark, value in {"__STYLE__": source["style.css"], "__POWER__": source["diagram-power.svg"],
                        "__SHIFTER__": source["diagram-shifter.svg"], "__SCRIPT__": script,
                        "__MODEL__": json.dumps(model, separators=(",", ":")).replace("<", "\\u003c")}.items():
        if page.count(mark) != 1:
            raise SystemExit(f"index.html needs {mark} exactly once.")
        page = page.replace(mark, value)
    OUT.write_text(page + "\n", encoding="utf-8", newline="\n")
    print(f"{OUT.name}: {len(page) // 1024} KB, {len(data['parts'])} parts")
    build_screen.main()


if __name__ == "__main__":
    main()
