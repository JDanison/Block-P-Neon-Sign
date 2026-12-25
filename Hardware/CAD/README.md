# Block P CAD

The current 8" build, sized for the Bambu H2C. The widest parts are 315 mm: 320 mm is the most that fits, and the rest is room for supports. `SIGN_W` near the top of `block_p.py` sets this width.

## See the model

Double-click `block_p_viewer.html` to open it in a browser (needs internet for the 3D library). The online copy is linked in `PROGRESS.md`. Use **Build guide** above the model for the assembly order.

## Print it

Drag the STL files into Bambu Studio. They're already laid flat, and every filename starts with its filament color and ends in `_A` or `_B`. Print from `print/Option A`, the version John chose. `print/Option B` is an unused backup shape. The full list is in `print/PRINT_LIST.md`.

Each option has three folders:

- `black`: 15 files, for black filament
- `white`: 2 files, for translucent white filament
- `test_pieces`: print the two corners first to check the diffuser's snap fit and glow. The screw hole piece is done: 2.8 mm fits best

## Files

| File | Purpose |
|---|---|
| `block_p.py` | The model and its checks. Every size is a named number near the top, and values marked ASSUMED wait on real measurements |
| `wiring.py` | Builds wire routes with real bend arcs |
| `assembly_check.py` | Simulates the build order |
| `build_viewer.py` and `viewer_src` | Build the viewer page |
| `print` | STL files for printing, in `Option A` and `Option B` folders |
| `step` | Exact CAD files for each part, plus the full assembly |
| `block_p_assembly_preview.stl` | The assembled sign, for other model viewers |


## Rebuild

From the `Hardware/CAD` folder:

```
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python block_p.py
.venv/Scripts/python build_viewer.py
.venv/Scripts/python "../../Design Process/build_combined.py"
```

The last line rebuilds `Design Process/block-p-sign.html`, the one page that holds the render, 3D model, build guide, print and shopping lists, and wiring. Its text is in `Design Process/page`. If a part is added or renamed, the build stops and asks for its name in `model-data.js`. Republish the page after rebuilding.

### Option B, an unused backup shape

John chose option A. `block_p.py --option-b` builds an exact scale of the original look. Its print files go to `print/Option B`, and its STEP files and viewer meshes go to `option_b` (not kept in git). Its screen opening is 183.5 x 110.3 mm, which leaves about 1 mm around the picture at the top and bottom, and the sign is 373.8 mm tall. It has 198 LEDs, so `lights.py` and `ledd.py` need its count and outline if you choose it. Add `--option-b` to `assembly_check.py` too.

`block_p.py` reports each part's fit on the printer, collisions, the front face check, wire bend radii, zip-tie clips, wire clashes and the smallest gaps between parts.
