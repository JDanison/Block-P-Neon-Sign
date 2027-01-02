"""
    Filename: block_p.py
    Description:
        Parametric CAD model of the Block P sign (8 inch build). Running it rebuilds every
        printed part, checks the fit, and writes print files, STEP files and viewer meshes.

    Coordinates:
        x runs right and y runs up from the foot's lower left corner. z = 0 is the wall side
        and z = DEPTH is the front face. All sizes are mm.

    Run:
        .venv/Scripts/python block_p.py
        .venv/Scripts/python block_p.py --option-b     (the backup shape)

    Sizes marked ASSUMED are estimates until the real parts are measured.
"""

import json
import pathlib
import sys

from wiring import build_route
from build123d import Axis, Box, Compound, Cylinder, Polygon, Pos, Plane, Rot, Solid, Sphere, Vector, extrude, export_step, export_stl, fillet

# Option B is the backup shape: an exact scale of the original look, with a screen opening 2.7 mm shorter.
# It leaves only about 1 mm between the picture and the shell at the top and bottom.
OPTION_B = "--option-b" in sys.argv
OUT = pathlib.Path(__file__).parent / ("option_b" if OPTION_B else "")
# Both options' print files sit side by side, and each filename ends in _A or _B so they can't be mixed up.
OPTION = "B" if OPTION_B else "A"
PRINT = pathlib.Path(__file__).parent / "print" / f"Option {OPTION}"

# Locked shape, in marcher grid spots
SIGN_W = 315.0            # the widest part. The H2C takes 320 mm at most, and the rest is room for supports
WINDOW_W, WINDOW_H = 183.5, 110.3 if OPTION_B else 113.0     # screen opening. It covers bezel at the sides only, never the picture
LED_STEP = 10.0           # how far the LED channel sits in from the outline
PERSON = (SIGN_W - 2 * LED_STEP - WINDOW_W) / 8   # one marcher, 13.94 mm of visible black. The width is 8 marchers plus the opening
BLACK_BAND = 3 * PERSON   # stem, base height, top-left block height, and all four sides of the screen
OVERHANG = 2 * PERSON     # how far the base and top-left block stick out past the stem
BASE_BLACK_W = 7 * PERSON

# Enclosure
DEPTH = 55.0              # set by the speakers' 45 mm width and 1.5 mm clearance
WALL = 3.0
FRONT = 3.0
FRONT_SKIN = 2.0          # no blind hole may come closer than this to the front face

# Every screw is an M3 x 10 mm self-tapping screw, threaded directly into the plastic.
PILOT_HOLE = 2.8          # the best fit on John's printed test piece, December 24, 2026. Too small is what cracks posts
TRIAL_HOLES = (2.6, 2.7, 2.8)   # the test piece's three holes
PILOT_DEPTH = 8.0         # 1 mm past the longest thread, so the tip never bottoms out
BOSS_D = 10.0             # leaves 3.65 mm of wall around the pilot
SCREW_LEN = 10.0
CLIP_RISE = 4.0           # clip posts stand this far behind the panel, for more thread
CLEAR_HOLE = 3.4          # free fit for the screw through the part being clamped
COVER = 3.0
SPLIT_SHELL = 159.9       # the shell and diffuser split in line with the underside of the band (BAND_Y)
# The stem joint. The lower shell's lips slide in behind the upper shell, so a gap shows black plastic.
# A wedge behind the upper face drops into a notch in the front lip and centers the halves left to right.
# The plate's holes sit slightly closer together than the posts, so its screws pull the seam shut.
LAP = 5.7                 # how far the lips reach past the seam
LAP_T = 3.0
LAP_FIT = 0.2             # front to back, and beside the lips
WEDGE_TIP, WEDGE_ROOT = 6.0, 12.0  # widths at its two ends
WEDGE_Y0, WEDGE_Y1 = 2.0, 8.0      # above the seam. The lip stays whole below it, so the seam is backed there too
WEDGE_FIT = 0.1
SEAM_RELIEF = 0.2         # inner walls stay this far apart, so only the visible faces touch
SPLICE_PULL = 0.5         # total. The screws' 3.4 mm holes use up 0.4 of it
SPLICE_PULL_FIRM = 0.9    # a second plate, in case the first leaves a gap
# The diffuser's ends are cut at 45 degrees through the wall, so no light shines straight out
WHITE_GAP = 0.1           # along the stem. Its keys let the halves slide closer by hand
SPLIT_COVER = 112.0       # covers split lower so they bridge the shell joint

# LED edge
LED_DEPTH = 9.0           # how far the channel runs back from the front face: 5 mm strip, 2 mm gap, 2 mm diffuser
LED_FLOOR = 2.0           # material between the channel and the rear cavity
DIFFUSER_WALL = 2.0
FIT = 0.15                # confirmed by the first corner test print
FACE_FIT = 0.05           # visible gap between the diffuser and the black face
KEY_FIT = 0.10            # how far the diffuser can move outward before its keys stop it. This play adds to the visible gap
# The diffuser snaps on. Its side wall runs LIP past the channel floor and overlaps the shell. Small beads
# inside it click into pockets in the shell. T-shaped keys between the beads slide into slots, because the
# long walls are flexible and could otherwise bow outward and let go. All of it sits behind the channel
# floor, out of the light.
LIP = 6.0
SEAT_GAP = 0.2            # lip end to the shell's ledge, so a rough ledge can't hold the diffuser up
SNAP_H, SNAP_L = 0.6, 10.0        # bead height and length. The wall flexes SNAP_H - FIT = 0.45 mm to click on
SNAP_CORNER = 26.0        # first bead's distance from a corner. Closer is much stiffer
SNAP_SPLIT = 12.0         # first bead's distance from the joint between the two halves
SNAP_PITCH = 29.0         # target distance from a bead to the next key
KEY_NECK, KEY_HEAD = 4.0, 8.0     # widths along the wall
KEY_SIDE = 0.6            # play along the wall each side, for shrinkage over long parts
RIM = 7.0                 # solid ring in the shell behind the lip
RIM_Z = 36.0              # back edge of that ring
PRY_W, PRY_H = 9.0, 1.6   # screwdriver slots for taking the diffuser off
STRIP_W, STRIP_T = 5.0, 0.3       # FCOB WS2812B, 5 mm wide (BOM)
STRIP_H = 2.5                     # total height with the phosphor coating, from sellers of this type. Used for the room check
LED_SIZE, LED_H = 2.0, 1.0        # 2020-size emitters under the phosphor, each one drawn so the model shows every LED
LED_PITCH = 1000 / 160            # 160 LEDs per meter, 6.25 mm
STRIP_Z = DEPTH - LED_DEPTH + STRIP_W / 2   # the strip's edge rests on the channel floor, which sets its height
LED_HOLE_Z = STRIP_Z + 0.5        # wire holes, kept clear of the channel floor
CUT_EVERY = 1                     # ASSUMED LEDs between cut marks. Similar strips are cut every 2 (12.5 mm): measure yours
STRIP_END = 4.0                   # bare wall left at each corner for the jumper pads and wire bend
STRIP_SEAM = 21.0                 # extra room at the two strip ends, so power wires can S-bend from the holes to the pads

# Waveshare 8DP-CAPLCD
PANEL_W, PANEL_H = 194.0, 119.0
PANEL_T = 5.0             # from Waveshare's drawing, 11 mm including the rear board. Ruler photos agree (5.1)
GLASS_T = 2.0             # the outer border is glass only. The display behind it is smaller, so there is a step
MODULE_W, MODULE_H = 184.16, 114.66   # Waveshare's display outline, centered on the glass to about 0.5 mm
CLIP_GRIP = 8.0           # clips reach this far in from the glass edge, past the step and onto the display
PICTURE_W, PICTURE_H = 172.82, 108.24
# The panel is rotated 180 degrees so its ports face down. Rear board positions are read from
# ruler photos of the real screen (three photos, corrected for perspective, good to about 1 mm):
# u and v are mm from the panel's lower-left corner as it hangs, seen from the front.
SCREEN_STANDOFFS = [(45.5, 30.5), (148, 30.5), (45.5, 97), (148, 97), (79.5, 39), (138.5, 39), (79.5, 89), (138.5, 89)]
STANDOFF_D, STANDOFF_H = 6.0, 3.2   # metal standoffs on the back of the board
SCREEN_BOARD_Z = 45.0     # rear face of the screen's circuit board

# Other parts
SPK_L, SPK_W, SPK_T = 100.0, 45.0, 21.0  # QCCAN 8 ohm 5 W. Three sellers of this part agree on 100 x 45 x 21
SPK_HOLE_L, SPK_HOLE_W = 92.0, 36.0      # mounting hole spacing, from the listings
SPK_EAR_Y0, SPK_EAR_Y1 = 10.3, 12.6      # tabs, back from the speaker face. Read from a side photo, good to 0.6 mm
SPK_EAR_HOLE = 6.5                       # read from photos. Too wide for an M3 head, so printed caps cover it
SPK_NOTCH = 8.8                          # corner notches, from photos. Their inner corners are rounded
SPK_NOTCH_R = 4.5
SPK_CHIMNEY = 9.0                        # gap from the grille wall up to the speaker face
# Raspberry Pi 4B positions are from the official mechanical drawing, with the board
# corner at PI_X, PI_Y. The GPIO header faces up the sign and the USB ports face right.
PI_X, PI_Y = 126.0, 237.0
PI_L, PI_W, PI_BOARD_T = 85.0, 56.0, 1.4
PI_HOLE_X, PI_HOLE_Y = (3.5, 61.5), (3.5, 52.5)
# Geekworm P122 armor case. John's calipers, January 2, 2027: 56.49 wide, 23.97 thick, and 88.16 from its
# left end to the end of the Ethernet port. The plate's own length was read from photos, scaled from the Pi's
# mounting holes, so the corner stops leave room along x. The thickness was taken across one of the 4 screw
# heads underneath, so the height is right whether the case stands on its fins or on those heads.
CASE_T = 24.0
CASE_X0, CASE_X1, CASE_Y0, CASE_Y1 = -1.0, 86.3, -0.25, 56.25    # relative to the board
CASE_FIT = 0.3            # gap between the case and its corner stops
CASE_FIN = 4.0            # ASSUMED, depth of the fins on both faces
CASE_PCB_Z = 6.6          # case bottom to the underside of the board: the USB ports end level with the case top
CASE_TOP_T = 8.0          # ASSUMED, thickness of the top half above the ports
CASE_CLAMP = 0.5          # the bracket posts stop this far below the case top, so the brackets press on it
CONV_X, CONV_Y = 41.7, 240.0       # clears the shell's screw post at (33.9, 295) and the Pi's post at x 112
# 12V to 5V 10A converter: the uxcell John has. Its corners are cut off, so the stops reach in to its fins.
CONV_L, CONV_W, CONV_STOP = 65.4, 59.0, 15.0   # pocket inside the corner stops, and how far each stop reaches
CONV_BODY = (64.0, 57.9, 21.75)             # uxcell body, from John's calipers
# The rest of the converter is read from the same photos, good to about 1 mm. v runs up from the wire side.
CONV_CORE = (12.0, 52.0, 17.5)              # the solid middle, left and right edges and height
CONV_FLANGE, CONV_RING = 2.0, 3.8           # thickness of the base plate, and of the rings around the ear holes
CONV_EAR_X, CONV_EAR_HOLE = (5.0, 59.0), 5.6
CONV_FINS = (0.8, 8.0, 14.8, 43.1, 49.9, 57.1)     # v of the tall fins. The first and last are 50 mm wide
CONV_LOW_FINS, CONV_LOW_FIN_Z = (22.0, 28.95, 35.9), 20.0
CONV_PADS = ((19.5, 8.0), (44.5, 8.0), (32.0, 28.95), (19.5, 49.9), (44.5, 49.9))   # round pads on the fins
CONV_WIRES = (24.2, 28.7, 33.2, 37.7)       # red in+, black in-, black out-, yellow out+, from the left end
CONV_WIRE_Z = 10.0
# One tie holds it: under the converter in a groove, through a bridge at each end, and over the solid middle,
# lying between two of the low fins so it can't slide.
CONV_TIE_Y = CONV_Y + CONV_W / 2 + 3.7
CONV_GROOVE, CONV_GROOVE_W = 1.5, 6.0
CONV_BRIDGE_W = 5.0
AUDIO_X, AUDIO_Y = 276.83, 230.0          # low end, at the speaker header
AUDIO_W, AUDIO_L, AUDIO_T = 24.5, 53.0, 14.6   # body, plus a USB plug. From the listing and John's ruler photos, widest reading
AUDIO_PLUG = 13.0
AUDIO_POST_H = AUDIO_T - 0.4               # strap posts, a little low so the strap presses on the dongle
PERF_X, PERF_Y, PERF_S = 148.0, 303.0, 30.2     # level shifter board, 30.20 x 29.95 from John's calipers
PERF_HOLE_S = 25.0        # hole centers: 27.98 across their outer edges, less a 3.0 hole. Photos agree
# DC jack: the female 5.5 x 2.1 mm screw-terminal jack John's dad had, measured from photos against a ruler.
# The camera was close, so the widths are scaled from the terminal block's standard 5.08 mm screw spacing.
# A round nose points at the hole in the foot, then come a ribbed taper, a square body and the green terminal block.
# The strap clamps the square body. The jack is pushed back against two stops behind that body, and a yoke
# ahead of it catches the taper if the strap ever loosens.
JACK_L, JACK_W, JACK_H = 38.0, 14.5, 12.3   # good to 0.7, 0.5 and 0.4 mm
JACK_NOSE_D, JACK_NOSE_L = 9.9, 10.5
JACK_TAPER = (11.0, 13.0)                   # width at each end of the ribs
JACK_BODY_Y = (22.0, 33.5)                  # square body, back from the tip of the nose
JACK_TERM_W, JACK_TERM_H = 10.3, 11.0
JACK_POCKET_W = 15.6                        # the most that fits between the strap's posts
JACK_POST_H = 11.6        # strap posts, lower than the thinnest the body can be, so the strap always clamps it
JACK_YOKE_W = 12.9
JACK_PLUG_D = 12.0        # hole in the foot for the cord's plug overmold, ASSUMED
JACK_HOLE_Z = 6.1         # hole center above the cover


def inset(points, d):
    """Offsets an axis-aligned counterclockwise outline inward by d."""
    n = len(points)
    lines = []
    for i in range(n):
        (x0, y0), (x1, y1) = points[i], points[(i + 1) % n]
        if y0 == y1:
            lines.append(("h", y0 + (d if x1 > x0 else -d)))
        else:
            lines.append(("v", x0 + (-d if y1 > y0 else d)))
    result = []
    for i in range(n):
        a, b = lines[i - 1], lines[i]
        x = a[1] if a[0] == "v" else b[1]
        y = a[1] if a[0] == "h" else b[1]
        result.append((x, y))
    return result


def prism(points, z0, z1):
    return Pos(0, 0, z0) * extrude(Polygon(*points, align=None), amount=z1 - z0)


def box(x0, x1, y0, y1, z0, z1):
    return Pos((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2) * Box(x1 - x0, y1 - y0, z1 - z0)


def cyl(x, y, d, z0, z1):
    return Pos(x, y, (z0 + z1) / 2) * Cylinder(d / 2, z1 - z0)


def union(parts):
    result = parts[0]
    for part in parts[1:]:
        result = result + part
    return result


STEM_X0 = OVERHANG
STEM_X1 = STEM_X0 + BLACK_BAND + 2 * LED_STEP
SCREEN_X = STEM_X0 + LED_STEP + BLACK_BAND + WINDOW_W / 2
W_TOTAL = SCREEN_X + WINDOW_W / 2 + BLACK_BAND + LED_STEP
BAND_Y = 159.9            # underside of the band below the screen
SCREEN_Y = BAND_Y + LED_STEP + BLACK_BAND + WINDOW_H / 2
H_TOTAL = SCREEN_Y + WINDOW_H / 2 + BLACK_BAND + LED_STEP
FOOT_W = BASE_BLACK_W + 2 * LED_STEP
FOOT_H = BLACK_BAND + 2 * LED_STEP
SERIF_Y = H_TOTAL - FOOT_H
STEM_CX = (STEM_X0 + STEM_X1) / 2
JACK_X = FOOT_W / 2
JACK_Y0 = WALL + 1.1                       # tip of the nose, behind the foot's wall with room for error, so the cover can close
JACK_ZC = COVER + JACK_H / 2               # the jack sits flat on the cover
JACK_STRAP_Y = JACK_Y0 + sum(JACK_BODY_Y) / 2    # over the square body
JACK_STRAP_XS = (JACK_X - 13, JACK_X + 13)    # matches the printed strap
O = [(0, 0), (FOOT_W, 0), (FOOT_W, FOOT_H), (STEM_X1, FOOT_H), (STEM_X1, BAND_Y), (W_TOTAL, BAND_Y), (W_TOTAL, H_TOTAL),
     (0, H_TOTAL), (0, SERIF_Y), (STEM_X0, SERIF_Y), (STEM_X0, FOOT_H), (0, FOOT_H)]

PANEL_Z0 = DEPTH - FRONT - PANEL_T
PANEL_X0, PANEL_X1 = SCREEN_X - PANEL_W / 2, SCREEN_X + PANEL_W / 2
PANEL_Y0, PANEL_Y1 = SCREEN_Y - PANEL_H / 2, SCREEN_Y + PANEL_H / 2
CLAMP_T = 4.0

SPK_CENTERS = [141.0, 251.3]
SPK_Y0 = BAND_Y + WALL + SPK_CHIMNEY
SPK_Y1 = SPK_Y0 + SPK_T
SPK_Z0 = COVER + 1.5
SPK_Z1 = SPK_Z0 + SPK_W
SPK_ZC = (SPK_Z0 + SPK_Z1) / 2
GRILLE_Z0 = 7.0           # speaker slots, 30 mm long. They end below the ledge that the diffuser overlaps
SPK_REAR_Z = SPK_ZC - SPK_HOLE_W / 2
# Each speaker end rests on a rib. A foot screwed to each rear tab then screws to the end of the rib
# from the back, through a slot that takes up 0.8 mm of error in the tab position either way.
FOOT_HALF = 3.9                          # half the foot's width, inside the speaker's corner notch
FOOT_SEAT_Z = SPK_REAR_Z + 4.0           # rear end of the rib, where the foot seats
FOOT_SCREW_Y = BAND_Y + WALL + 4.3
FOOT_CAP_T = 1.8
SPK_FEET = [(cx + out * SPK_HOLE_L / 2, out) for cx in SPK_CENTERS for out in (-1, 1)]

AUDIO_STRAP_XS = (AUDIO_X - 5.5, AUDIO_X + AUDIO_W + 5.0)   # 35 mm apart, to match the printed strap
AUDIO_STRAP_Y = AUDIO_Y + 26.0

CLAMP_XS = (PANEL_X0 - 9.5, PANEL_X1 + 9.5)
CLAMP_TOP_Y = PANEL_Y1 + 6
CLAMP_BOTTOM_Y = PANEL_Y0 - 6
SPLICE_XS = (45.4, 55.0)          # left of the LED power wire, and close enough for the two posts to merge
SPLICE_YS = (SPLIT_SHELL - 12, SPLIT_SHELL + 12)
SPLICE_BOSS = 9.0
SPLICE_Z1 = DEPTH - FRONT - SPLICE_BOSS
WEDGE_X = sum(SPLICE_XS) / 2
LAP_NOTCH = (58.5, 1.6)   # right of this x the front lip reaches only this far, to clear the LED power wire
assert SPLIT_SHELL == BAND_Y, "the seam must line up with the underside of the band"

SCREWS_UPPER = [(8, H_TOTAL - 8), (146.5, H_TOTAL - 8), (W_TOTAL - 6, H_TOTAL - 8), (8, SERIF_Y + 7),
                (STEM_X0 + 6, 295), (STEM_X0 + 6, 233), (STEM_X0 + 6, 171), (STEM_X0 + 6, 119), (STEM_X1 - 6, 119), (STEM_X1 - 6, 152),
                (W_TOTAL - 6.8, 312), (W_TOTAL - 5.3, 238.5), (W_TOTAL - 5.8, 165), (196.2, 165)]
SCREWS_LOWER = [(STEM_X0 + 6, 104), (STEM_X1 - 6, 104), (STEM_X0 + 6, 75), (STEM_X1 - 6, 75),
                (8, 8), (FOOT_W - 8, 8), (8, FOOT_H - 8), (FOOT_W - 8, FOOT_H - 8)]
KEYHOLES = [(73.2, H_TOTAL - 21), (269.4, H_TOTAL - 21)]
PI_Z0 = COVER
PI_BOARD_Z = PI_Z0 + CASE_PCB_Z + PI_BOARD_T   # top of the board
PI_BRACKET_Z = PI_Z0 + CASE_T              # the brackets rest on top of the case
PI_POST_Z = PI_BRACKET_Z - CASE_CLAMP
PI_BRACKET_T = 3.0
PI_HOLES = [(PI_X + x, PI_Y + y) for x in PI_HOLE_X for y in PI_HOLE_Y]
PI_POSTS = [(PI_X - 9, PI_Y + 3.5), (PI_X - 9, PI_Y + 52.5), (PI_X + 61.5, PI_Y - 9), (PI_X + 61.5, PI_Y + 65)]
PERF_INSET = ((PERF_S - PERF_HOLE_S) / 2, (PERF_S + PERF_HOLE_S) / 2)
PERF_POSTS = [(PERF_X + dx, PERF_Y + dy) for dx in PERF_INSET for dy in PERF_INSET]


# Natural airflow: cool air in low, warm air out high. Slots stay clear of the LED channel.
VENT_W = 5.0
VENT_Z0, VENT_Z1 = 8.0, 34.0


def vent_slots():
    """Returns (position, wall) for every vent. Wall is top, right, left or under."""
    screw_x = [q[0] for q in SCREWS_UPPER if q[1] > H_TOTAL - 20]
    right_y = [q[1] for q in SCREWS_UPPER if q[0] > W_TOTAL - 12]
    left_y = [q[1] for q in SCREWS_UPPER if 25 < q[0] < 45]
    slots = {"top": [], "right_high": [], "right_low": [], "left": [], "under": [], "foot": [], "stem_left": [], "stem_right": []}
    x = 60.0
    while x < W_TOTAL - 20:
        if all(abs(x - c) > 8 for c in screw_x):
            slots["top"].append(x)
        x += 10
    y = BAND_Y + 12
    while y < H_TOTAL - 16:
        if all(abs(y - c) > 8 for c in right_y):
            slots["right_low" if y < 262 else "right_high"].append(y)
        y += 10
    y = 182.0
    while y < SERIF_Y - 10:
        if all(abs(y - c) > 8 for c in left_y):
            slots["left"].append(y)
        y += 10
    slots["under"] = [302.8]      # the speaker ribs fill the rest of this wall
    slots["foot"] = [x for x in (18.0, 26.0, 34.0, 42.0, 72.0, 80.0, 88.0, 96.0)]
    lower = [q[1] for q in SCREWS_LOWER + SCREWS_UPPER]
    y = 84.0
    while y < 158:
        if abs(y - SPLIT_SHELL) > 8 and all(abs(y - c) > 8 for c in lower):
            slots["stem_left"].append(y)
            slots["stem_right"].append(y)
        y += 10
    return slots


def vent_cuts():
    cuts = []
    slots = vent_slots()
    half = VENT_W / 2
    for x in slots["top"]:
        cuts.append(box(x - half, x + half, H_TOTAL - WALL - 1, H_TOTAL + 1, VENT_Z0, VENT_Z1))
    for y in slots["right_low"] + slots["right_high"]:
        cuts.append(box(W_TOTAL - WALL - 1, W_TOTAL + 1, y - half, y + half, VENT_Z0, VENT_Z1))
    for y in slots["left"]:
        cuts.append(box(STEM_X0 - 1, STEM_X0 + WALL + 1, y - half, y + half, VENT_Z0, VENT_Z1))
    for y in slots["stem_left"]:
        cuts.append(box(STEM_X0 - 1, STEM_X0 + WALL + 1, y - half, y + half, VENT_Z0, VENT_Z1))
    for y in slots["stem_right"]:
        cuts.append(box(STEM_X1 - WALL - 1, STEM_X1 + 1, y - half, y + half, VENT_Z0, VENT_Z1))
    for x in slots["foot"]:
        cuts.append(box(x - half, x + half, -1, WALL + 1, VENT_Z0, VENT_Z1))
    for x in slots["under"]:
        cuts.append(box(x - 1.5, x + 1.5, BAND_Y - 1, BAND_Y + WALL + 1, 10, 36))
    return cuts


def vent_report():
    """Compares vent area with the area needed for natural airflow to carry the heat away."""
    slots = vent_slots()
    area = (VENT_Z1 - VENT_Z0) * VENT_W
    low = len(slots["right_low"]) + len(slots["foot"]) + len(slots["stem_left"]) + len(slots["stem_right"])
    inlet = low * area + len(slots["under"]) * 3 * 26
    outlet = (len(slots["top"]) + len(slots["right_high"]) + len(slots["left"])) * area
    effective = 1 / (1 / inlet ** 2 + 1 / outlet ** 2) ** 0.5 / 1e6
    heat, height = 13.0, 0.25      # W inside the cavity, and m of rise from inlets to outlets. The LEDs have their own channel
    rise = (heat / (1.2 * 1005 * 0.6 * effective * (2 * 9.8 * height / 300) ** 0.5)) ** (2 / 3)
    print(f"  {sum(len(v) for v in slots.values())} slots: {inlet:.0f} mm2 in, {outlet:.0f} mm2 out")
    print(f"  Estimated air temperature rise from airflow alone: {rise:.0f} C")


def front_shell():
    solid = prism(O, 0, DEPTH)
    solid -= prism(O, DEPTH - LED_DEPTH, DEPTH + 1) - prism(inset(O, LED_STEP), DEPTH - LED_DEPTH - 1, DEPTH + 2)
    recess = prism(O, DEPTH - LED_DEPTH - LIP, DEPTH - LED_DEPTH + 0.01)
    recess -= prism(inset(O, DIFFUSER_WALL + FIT), DEPTH - LED_DEPTH - LIP - 1, DEPTH)
    solid -= recess

    cavity = prism(inset(O, WALL), -1, DEPTH - LED_DEPTH - LED_FLOOR)
    cavity -= prism(O, RIM_Z, DEPTH) - prism(inset(O, RIM), RIM_Z - 1, DEPTH + 1)
    cavity += prism(inset(O, LED_STEP + 2), DEPTH - LED_DEPTH - LED_FLOOR - 0.1, DEPTH - FRONT)

    keep = [cyl(x, y, BOSS_D, COVER, DEPTH) for x, y in SCREWS_UPPER + SCREWS_LOWER]
    keep += [cyl(x, y, BOSS_D, PANEL_Z0 - CLIP_RISE, DEPTH) for x in CLAMP_XS for y in (CLAMP_TOP_Y, CLAMP_BOTTOM_Y)]
    keep += [cyl(x, y, BOSS_D, SPLICE_Z1, DEPTH) for x in SPLICE_XS for y in SPLICE_YS]
    for x, out in SPK_FEET:
        # The rib carries the speaker's face. The pad above the front tab stops the speaker from lifting.
        a, b = sorted((x - 4.1 * out, x + 3.9 * out))
        keep.append(box(a, b, BAND_Y, SPK_Y0, FOOT_SEAT_Z, DEPTH))
        a, b = sorted((x - 3.5 * out, x + 5 * out))
        z0, y0, y1 = SPK_Z1 - SPK_NOTCH + 0.5, SPK_Y0 + SPK_EAR_Y1 + 0.7, SPK_Y0 + SPK_EAR_Y1 + 3.7
        corner = Polygon((x - 3.6 * out, z0 - 0.1), (x + 0.9 * out, z0 - 0.1), (x - 3.6 * out, z0 + 4.4), align=None)   # clears the rounded notch
        keep.append(box(a, b, y0, y1, z0, DEPTH) - Pos(0, y0, 0) * Rot(90, 0, 0) * extrude(corner, amount=30, both=True))
    cavity -= union(keep)
    shell = solid - cavity

    holes = [cyl(x, y, PILOT_HOLE, COVER - 1, COVER + PILOT_DEPTH) for x, y in SCREWS_UPPER + SCREWS_LOWER]
    holes += [cyl(x, y, PILOT_HOLE, PANEL_Z0 - CLIP_RISE - 1, PANEL_Z0 - CLIP_RISE + PILOT_DEPTH) for x in CLAMP_XS for y in (CLAMP_TOP_Y, CLAMP_BOTTOM_Y)]
    holes += [cyl(x, y, PILOT_HOLE, SPLICE_Z1 - 1, SPLICE_Z1 + PILOT_DEPTH) for x in SPLICE_XS for y in SPLICE_YS]

    holes += [cyl(x, FOOT_SCREW_Y, PILOT_HOLE, FOOT_SEAT_Z - 1, FOOT_SEAT_Z + PILOT_DEPTH) for x, _ in SPK_FEET]

    holes.append(box(SCREEN_X - WINDOW_W / 2, SCREEN_X + WINDOW_W / 2, SCREEN_Y - WINDOW_H / 2,
                     SCREEN_Y + WINDOW_H / 2, DEPTH - FRONT - 1, DEPTH + 1))

    # Speaker grilles through the underside of the band
    for cx in SPK_CENTERS:
        for i in range(11):
            x = cx - 40 + i * 8
            holes.append(box(x - 1.7, x + 1.7, BAND_Y - 1, BAND_Y + RIM + 1, GRILLE_Z0, GRILLE_Z0 + 30))

    holes += vent_cuts()

    # The cord's plug enters through the bottom of the foot, into the jack held on the cover
    holes.append(Pos(JACK_X, 0, COVER + JACK_HOLE_Z) * Rot(90, 0, 0) * Cylinder(JACK_PLUG_D / 2, 14))

    # LED wire holes at the strip's start and end
    holes.append(Pos(STEM_X1 - LED_STEP + 5, BAND_Y + LED_STEP, LED_HOLE_Z) * Rot(90, 0, 0) * Cylinder(3, 8))
    holes.append(Pos(STEM_X1 - LED_STEP, BAND_Y + LED_STEP - 5, LED_HOLE_Z) * Rot(0, 90, 0) * Cylinder(3, 8))
    holes += snap_pockets()
    return shell - union(holes)


def prism_x(points, x0, x1):
    """Extrudes a (y, z) profile along x."""
    turn = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1]))
    ordered = points if turn > 0 else points[::-1]          # a clockwise profile would extrude toward -x
    return Pos(x0, 0, 0) * (Plane.YZ * extrude(Polygon(*ordered, align=None), amount=x1 - x0))


def wedge(grow, z0, z1):
    tip, root = WEDGE_TIP / 2 + grow, WEDGE_ROOT / 2 + grow
    y0, y1 = SPLIT_SHELL + WEDGE_Y0 - grow, SPLIT_SHELL + WEDGE_Y1
    return prism([(WEDGE_X - tip, y0), (WEDGE_X + tip, y0), (WEDGE_X + root, y1), (WEDGE_X - root, y1)], z0, z1)


def split_shell(shell):
    """Cuts the front shell in two and adds the lips, wedge and notch of the stem joint."""
    s, f = SPLIT_SHELL, LAP_FIT
    everything = (-10, W_TOTAL + 10)
    lower = shell & box(*everything, -10, s, -5, DEPTH + 5)
    upper = shell & box(*everything, s, H_TOTAL + 10, -5, DEPTH + 5)

    # Front lip, between the walls of the LED channel
    back = DEPTH - FRONT
    x0, x1 = STEM_X0 + LED_STEP + 2 + f, STEM_X1 - LED_STEP - 2 - f
    lip = box(x0, x1, s - 6, s + LAP, back - f - LAP_T, back - f) + box(x0, x1, s - 6, s, back - f - 0.01, back + 0.05)
    lip -= box(LAP_NOTCH[0], x1 + 1, s + LAP_NOTCH[1], s + LAP + 1, 0, DEPTH)
    lip -= wedge(WEDGE_FIT, 0, back - f + 0.01)
    # Side lips. Their front ends slope, so they print without supports
    z0, z1 = COVER + 1.5, RIM_Z - 0.1
    side = [(s - 6, z0), (s + LAP, z0), (s + LAP, z1 - LAP), (s, z1), (s - 6, z1)]
    left, right = STEM_X0 + WALL, STEM_X1 - WALL
    for a, b, wall in ((left + f, left + f + LAP_T, left), (right - f - LAP_T, right - f, right)):
        lip += prism_x(side, a, b) + box(min(wall, a) - 0.05, max(wall, b) + 0.05, s - 6, s, z0, z1)
    lower += lip
    upper += wedge(0, back - f - LAP_T - 1.8, back + 0.05)

    # Only the outer 3 mm touch. Anything deeper could hold the visible faces apart
    upper -= prism(inset(O, WALL), -1, back) & box(STEM_X0, STEM_X1, s - 1, s + SEAM_RELIEF, -2, DEPTH)
    return lower, upper


def split_diffuser(ring):
    """Cuts the diffuser in two with a 45 degree slope through its wall. The upper half overlaps in front."""
    s, x0, x1, reach = SPLIT_SHELL, STEM_X0, STEM_X1, 15

    def above(shift):
        front = prism_x([(s + shift - 5, DEPTH + 5), (s + 200, DEPTH + 5), (s + 200, DEPTH - reach), (s + shift + reach, DEPTH - reach)], -10, W_TOTAL + 10)
        left = prism([(x0 - 5, s - 5 + shift), (x0 + reach, s + reach + shift), (x0 + reach, 400), (x0 - 5, 400)], -5, DEPTH + 5)
        right = prism([(x1 - reach, s + reach + shift), (x1 + 5, s - 5 + shift), (x1 + 5, 400), (x1 - reach, 400)], -5, DEPTH + 5)
        return front + left + right + box(x1, W_TOTAL + 10, s - 0.01, H_TOTAL + 10, -5, DEPTH + 5) + box(-10, W_TOTAL + 10, s + reach, H_TOTAL + 10, -5, DEPTH + 5)

    near = box(-10, x1, -10, s + reach, -5, DEPTH + 5) + box(-10, W_TOTAL + 10, -10, s - 0.01, -5, DEPTH + 5)
    return (ring - above(0)) & near, ring & above(WHITE_GAP)


def joint_report(lower, upper, white_lower, white_upper):
    """Tries the stem joint every way it could jam, and measures its play."""
    splice = stem_splice()
    near = box(STEM_X0 - 1, 130, SPLIT_SHELL - 25, SPLIT_SHELL + 30, -5, DEPTH + 5)
    low, up, wl, wu = lower & near, upper & near, white_lower & near, white_upper & near
    bad = []
    if overlap(low, up) > 0.01:
        bad.append("shells overlap when closed")
    for d in (0.1, 0.3, 1, 2, 4, 6, 9):
        if overlap(Pos(0, -d, 0) * low, up) > 0.01:
            bad.append(f"shells jam {d} mm from closed")
    for x in (-0.15, 0.15):                            # the halves may start off center, before the wedge seats
        if overlap(Pos(x, -3, 0) * low, up) > 0.01:
            bad.append("no room to start off center")
    if overlap(splice, low) + overlap(splice, up) > 0.01:
        bad.append("plate hits a shell")
    if overlap(wl, wu) > 0.01:
        bad.append("white halves overlap")
    if overlap(wl, low) + overlap(wl, up) + overlap(wu, low) + overlap(wu, up) > 0.5:
        bad.append("white hits black")
    for d in (1, 3, 6, 10):                            # the upper half presses on from the front, after the lower
        if overlap(Pos(0, 0, d) * wu, wl) > 0.01:
            bad.append(f"white halves jam {d} mm from seated")

    # Nothing may be open straight through from the front, in the black face or the white legs
    for name, a, b, x in (("black", low, up, WEDGE_X - 9), ("black", low, up, WEDGE_X), ("black", low, up, STEM_X1 - LED_STEP - 5), ("white", wl, wu, STEM_X0 + 5), ("white", wl, wu, STEM_X1 - 5)):
        for shift in (0, 0.5, 1.0):                    # also with the halves this far apart
            ray = box(x, x + 0.1, SPLIT_SHELL - shift + 0.01, SPLIT_SHELL - shift + 0.06, 0, DEPTH + 1)
            if overlap(ray, Pos(0, -shift, 0) * a) + overlap(ray, b) < 1e-5:
                bad.append(f"see-through {name} seam at x {x:.0f}, {shift} mm apart")
    if white_lower.bounding_box().max.Y > SPLIT_SHELL + 4:
        bad.append("white slope reaches too far")

    # All four white ends at the seam must be held against pulling, sliding sideways and bowing outward
    ends = {"lower left": (wl, low, STEM_X0 - 1, STEM_X0 + 9, -1), "lower right": (wl, low, STEM_X1 - 9, STEM_X1 + 1, -1),
            "upper left": (wu, up, STEM_X0 - 1, STEM_X0 + 9, 1), "upper right": (wu, up, STEM_X1, STEM_X1 + 20, 1)}
    for name, (white, black, x0, x1, side) in ends.items():
        ys = sorted((SPLIT_SHELL, SPLIT_SHELL + side * 20))
        end = white & box(x0, x1, ys[0] - 0.1, ys[1], -5, DEPTH + 5)
        if overlap(Pos(0, 0, 1) * end, black) < 1:
            bad.append(f"no bead holds the {name} white end")

    def play(axis, sign):
        for i in range(1, 41):
            if overlap(Pos(*[sign * i * 0.02 if k == axis else 0 for k in range(3)]) * low, up) > 0.01:
                return (i - 1) * 0.02
        return 0.8

    print(f"  Play when closed: {play(0, -1):.2f} and {play(0, 1):.2f} mm left and right, {play(2, 1):.2f} mm toward the front")
    print(f"  {len(bad)} problems" + "".join(f"\n  {b}" for b in bad))


def wall_frame(edge, s):
    """Working plane on one outline wall: x runs into the sign, y is the sign's z, and it faces along the wall."""
    (x0, y0), (x1, y1) = O[edge], O[(edge + 1) % len(O)]
    length = abs(x1 - x0) + abs(y1 - y0)
    ux, uy = (x1 - x0) / length, (y1 - y0) / length
    return Plane(origin=(x0 + ux * s, y0 + uy * s, 0), x_dir=(-uy, ux, 0), z_dir=(ux, uy, 0))


def on_wall(edge, s, profile, length):
    """Extrudes a (depth into the sign, z) profile along a wall, centered s mm from the wall's start."""
    return wall_frame(edge, s) * extrude(Polygon(*profile, align=None), amount=length / 2, both=True)


def snap_layout():
    """Beads and keys on every wall long enough to flex: (kind, wall index, distance along the wall)."""
    items = []
    for i, (x0, y0) in enumerate(O):
        x1, y1 = O[(i + 1) % len(O)]
        length = abs(x1 - x0) + abs(y1 - y0)
        pieces = [(0, length, SNAP_CORNER, SNAP_CORNER)]
        # The seam meets the right side of the stem at a corner. Both diffuser halves end there, so they need a bead close to it
        if (x0, y0) == (STEM_X1, SPLIT_SHELL):
            pieces = [(0, length, SNAP_SPLIT, SNAP_CORNER)]
        elif (x1, y1) == (STEM_X1, SPLIT_SHELL):
            pieces = [(0, length, SNAP_CORNER, SNAP_SPLIT)]
        elif x0 == x1 and min(y0, y1) < SPLIT_SHELL < max(y0, y1):
            split = abs(SPLIT_SHELL - y0)
            pieces = [(0, split, SNAP_CORNER, SNAP_SPLIT), (split, length, SNAP_SPLIT, SNAP_CORNER)]
        for a, b, before, after in pieces:
            room = b - a - before - after
            if room < 0:
                if b - a > 20 and len(pieces) == 2:
                    items.append(("key", i, (a + b) / 2))     # too short to flex: only keep it lined up
                continue
            gaps = 2 * round(room / SNAP_PITCH / 2)           # even, so every piece starts and ends on a bead
            if gaps == 0:
                items.append(("snap", i, a + before + room / 2))
            for k in range(gaps + 1 if gaps else 0):
                items.append(("key" if k % 2 else "snap", i, a + before + room * k / gaps))
    return items


def pry_spots():
    """One bead on each half, on faces that point at the floor."""
    under = [(i, s) for kind, i, s in snap_layout() if kind == "snap" and O[i][1] == O[(i + 1) % len(O)][1]]
    foot = [q for q in under if O[q[0]][1] == 0]
    band = [q for q in under if O[q[0]][1] == BAND_Y]
    return [foot[-1], band[-1]]


def snap_pockets():
    """Everything cut into the shell for the snap-on diffuser."""
    top = DEPTH - LED_DEPTH                    # channel floor
    ledge = top - LIP
    face = DIFFUSER_WALL
    cuts = []
    for kind, i, s in snap_layout():
        if kind == "snap":
            # The front side of the pocket lies exactly on the bead's back slope, so it holds without rattling
            d = face + SNAP_H + 0.25
            peak = ledge + 1.9
            cuts.append(on_wall(i, s, [(face, ledge), (d, ledge + 1.1), (d, peak + SNAP_H - (d - face)), (face, peak + SNAP_H)], SNAP_L + 1.2))
            rim = face + FIT
            cuts.append(on_wall(i, s, [(rim - 0.1, top - 0.8), (rim, top - 0.8), (rim + 0.8, top), (rim + 0.8, top + 0.1), (rim - 0.1, top + 0.1)], SNAP_L + 3))
        else:
            back = face + 2.95
            neck, head = KEY_NECK + 2 * KEY_SIDE, KEY_HEAD + 2 * KEY_SIDE
            slope = lambda d: ledge - (back - d)          # 45 degree end, prints without supports
            cuts.append(on_wall(i, s, [(face, slope(face)), (back, ledge), (back, top + 0.1), (face, top + 0.1)], neck))
            front = face + 1.4
            cuts.append(on_wall(i, s, [(front, slope(front)), (back, ledge), (back, top + 0.1), (front - 0.6, top + 0.1), (front, top - 0.5)], head))
    for i, s in pry_spots():
        cuts.append(on_wall(i, s, [(-1, ledge - PRY_H), (1.6, ledge - PRY_H), (1.6, ledge + 0.1), (-1, ledge + 0.1)], PRY_W))
    return cuts


def snap_features(beads=True):
    """Everything added inside the diffuser's lip."""
    top = DEPTH - LED_DEPTH
    ledge = top - LIP
    tip = ledge + SEAT_GAP
    face = DIFFUSER_WALL
    add = []
    for kind, i, s in snap_layout():
        if kind == "snap" and beads:
            peak = ledge + 1.9
            add.append(on_wall(i, s, [(face - 0.2, tip + 0.3), (face, tip + 0.3), (face + SNAP_H, peak - 0.3), (face + SNAP_H, peak),
                                      (face, peak + SNAP_H), (face - 0.2, peak + SNAP_H)], SNAP_L))
        elif kind == "key":
            back, front = face + 2.75, face + 1.4 + KEY_FIT
            side = [(face - 0.2, tip), (back - 0.4, tip), (back, tip + 0.4), (back, top - 0.1 - (back - face)), (face, top - 0.1), (face - 0.2, top - 0.1)]
            key = on_wall(i, s, side, KEY_NECK)
            wings = on_wall(i, s, [(front, tip), (back - 0.4, tip), (back, tip + 0.4), (back, top - 0.1 - (back - face)), (front, top - 0.1 - (front - face))], KEY_HEAD)
            # The wings also start at 45 degrees, so the whole key prints without supports
            z1 = top - 0.1 - (front - face)
            grow = (KEY_HEAD - KEY_NECK) / 2
            outline = [(-KEY_HEAD / 2, tip - 1), (KEY_HEAD / 2, tip - 1), (KEY_HEAD / 2, z1 - grow), (KEY_NECK / 2, z1), (-KEY_NECK / 2, z1), (-KEY_HEAD / 2, z1 - grow)]
            f = wall_frame(i, s)
            taper = Plane(origin=f.origin, x_dir=f.z_dir, z_dir=f.x_dir) * extrude(Polygon(*[(a, -z) for a, z in outline], align=None), amount=20, both=True)
            add.append(key + (wings & taper))
    return add


def diffuser(beads=True):
    ring = prism(O, DEPTH - DIFFUSER_WALL, DEPTH) - prism(inset(O, LED_STEP - FACE_FIT), DEPTH - 3, DEPTH + 1)
    # The hidden back edge steps away from the face, so the tight front edge finds its way on
    for extra, z in ((0.3, DEPTH - DIFFUSER_WALL + 0.4), (0.15, DEPTH - DIFFUSER_WALL + 0.8)):
        ring -= prism(inset(O, LED_STEP - FACE_FIT - extra), DEPTH - 3, z)
    ring += prism(O, DEPTH - LED_DEPTH - LIP + SEAT_GAP, DEPTH - DIFFUSER_WALL + 0.01) - prism(inset(O, DIFFUSER_WALL), DEPTH - LED_DEPTH - LIP - 1, DEPTH)
    return ring + union(snap_features(beads))


# Every zip-tie clip: what it holds, position, and whether the tie passes along x.
# A tie crosses its wire, so wires running along y use along_x=True.
ZIP_CLIPS = [
    ("12V in, stem top", STEM_CX, 186, True),
    ("12V in, stem middle", STEM_CX, 125, True),
    ("12V in, stem bottom", STEM_CX, 80, True),
    ("5V junction", 117, 221, True),
    ("LED far end power", 87, 218, False),
    ("LED start power", 111, 207, True),
    ("Speaker leads", 238, 200, False),
    ("USB to dongle", AUDIO_X + AUDIO_W / 2, 325, True),
]


def zip_anchor(x, y, along_x=True):
    block = box(x - 6, x + 6, y - 4, y + 4, COVER, COVER + 5) if along_x else box(x - 4, x + 4, y - 6, y + 6, COVER, COVER + 5)
    slot = box(x - 7, x + 7, y - 2.5, y + 2.5, COVER, COVER + 2) if along_x else box(x - 2.5, x + 2.5, y - 7, y + 7, COVER, COVER + 2)
    return block - slot


def cradle(x0, x1, y0, y1, height, reach=8):
    """Corner stops that locate a part, which a zip tie then holds down."""
    parts = []
    for cx, sx in ((x0, -1), (x1, 1)):
        for cy, sy in ((y0, -1), (y1, 1)):
            parts.append(box(min(cx, cx + 2 * sx), max(cx, cx + 2 * sx), min(cy, cy - reach * sy), max(cy, cy - reach * sy) + 0, COVER, COVER + height))
            parts.append(box(min(cx, cx - reach * sx), max(cx, cx - reach * sx), min(cy, cy + 2 * sy), max(cy, cy + 2 * sy), COVER, COVER + height))
    return union(parts)


def back_covers():
    plate = prism(inset(O, WALL + 0.2), 0, COVER)
    add = []
    cut = []

    for x, y in KEYHOLES:
        add.append(box(x - 13, x + 13, y - 17, y + 16, COVER, COVER + 6))
        cut.append(box(x - 10, x + 10, y - 14, y + 13, COVER, COVER + 3.5))
        cut.append(cyl(x, y - 6, 9.5, -1, COVER + 1))
        cut.append(box(x - 2.5, x + 2.5, y - 6, y + 7, -1, COVER + 1))
        cut.append(cyl(x, y + 7, 5, -1, COVER + 1))

    add += [cyl(x, y, BOSS_D, COVER, PI_POST_Z) for x, y in PI_POSTS]
    add.append(cradle(PI_X + CASE_X0 - CASE_FIT, PI_X + CASE_X1 + CASE_FIT, PI_Y + CASE_Y0 - CASE_FIT, PI_Y + CASE_Y1 + CASE_FIT, 4))
    add += [cyl(x, y, 8.5, COVER, COVER + 8) for x, y in PERF_POSTS]
    add.append(cradle(CONV_X, CONV_X + CONV_L, CONV_Y, CONV_Y + CONV_W, 8, CONV_STOP))
    # Converter tie: a bridge beside each ear, and a groove that runs under both bridges and the converter
    bx0, bx1 = CONV_X - 0.5 - CONV_BRIDGE_W, CONV_X + CONV_L + 0.5 + CONV_BRIDGE_W
    for x0 in (bx0, bx1 - CONV_BRIDGE_W):
        add.append(box(x0, x0 + CONV_BRIDGE_W, CONV_TIE_Y - 7, CONV_TIE_Y + 7, COVER, COVER + 5))
    cut.append(box(bx0 - 6, bx1 + 6, CONV_TIE_Y - CONV_GROOVE_W / 2, CONV_TIE_Y + CONV_GROOVE_W / 2, COVER - CONV_GROOVE, COVER + 1.5))
    # USB audio dongle: a low cradle, with a screwed strap across the top
    ax0, ax1, ay1 = AUDIO_X - 0.2, AUDIO_X + AUDIO_W + 0.2, AUDIO_Y + AUDIO_L
    add.append(box(ax0 - 2, ax0, AUDIO_Y + 4, ay1 + 2, COVER, COVER + 8))
    add.append(box(ax1, ax1 + 2, AUDIO_Y + 4, ay1 + 2, COVER, COVER + 8))
    # Corner stops under it carry its weight, clear of the speaker plug in the middle
    add.append(box(ax0 - 2, AUDIO_X + 3, AUDIO_Y - 2.5, AUDIO_Y - 0.5, COVER, COVER + 6))
    add.append(box(AUDIO_X + AUDIO_W - 3, ax1 + 2, AUDIO_Y - 2.5, AUDIO_Y - 0.5, COVER, COVER + 6))
    add.append(box(ax0, AUDIO_X + 5, ay1 + 0.2, ay1 + 2, COVER, COVER + 8))
    add.append(box(AUDIO_X + AUDIO_W - 5, ax1, ay1 + 0.2, ay1 + 2, COVER, COVER + 8))
    add += [cyl(x, AUDIO_STRAP_Y, BOSS_D, COVER, COVER + AUDIO_POST_H) for x in AUDIO_STRAP_XS]
    # DC jack pocket: side rails, stops behind the square body that leave the terminal block and wires
    # clear, and the yoke. Inserting the plug pushes the jack into the stops.
    jx0, jx1 = JACK_X - JACK_POCKET_W / 2, JACK_X + JACK_POCKET_W / 2
    jb0, jb1 = JACK_Y0 + JACK_BODY_Y[0], JACK_Y0 + JACK_BODY_Y[1]
    for x0, x1 in ((jx0 - 2, jx0), (jx1, jx1 + 2)):
        add.append(box(x0, x1, jb0 - 5.5, jb1 + 2.5, COVER, COVER + 7))
    for x0, x1 in ((jx0, JACK_X - JACK_TERM_W / 2 - 0.6), (JACK_X + JACK_TERM_W / 2 + 0.6, jx1)):
        add.append(box(x0, x1, jb1, jb1 + 2.5, COVER, COVER + 7))
    for x0, x1 in ((jx0, JACK_X - JACK_YOKE_W / 2), (JACK_X + JACK_YOKE_W / 2, jx1)):
        add.append(box(x0, x1, jb0 - 5.5, jb0 - 3.5, COVER, COVER + 7))
    add += [cyl(x, JACK_STRAP_Y, BOSS_D, COVER, COVER + JACK_POST_H) for x in JACK_STRAP_XS]

    add += [zip_anchor(x, y, along_x) for _, x, y, along_x in ZIP_CLIPS]

    cut += [cyl(x, y, PILOT_HOLE, PI_POST_Z - PILOT_DEPTH, PI_POST_Z + 1) for x, y in PI_POSTS]
    cut += [cyl(x, y, PILOT_HOLE, COVER + 8 - PILOT_DEPTH - 1, COVER + 9) for x, y in PERF_POSTS]
    cut += [cyl(x, AUDIO_STRAP_Y, PILOT_HOLE, COVER + AUDIO_POST_H - PILOT_DEPTH, COVER + AUDIO_T + 1) for x in AUDIO_STRAP_XS]
    cut += [cyl(x, JACK_STRAP_Y, PILOT_HOLE, COVER + JACK_POST_H - PILOT_DEPTH, COVER + JACK_POST_H + 1) for x in JACK_STRAP_XS]
    for x, y in SCREWS_UPPER + SCREWS_LOWER:
        cut.append(cyl(x, y, 3.4, -1, COVER + 1))
        cut.append(cyl(x, y, 7.6, -1, 1.8))
    for i in range(6):
        y = PI_Y + 10 + i * 7.5
        cut.append(box(PI_X + 12, PI_X + 70, y - 1.5, y + 1.5, -1, COVER + 1))

    whole = plate + union(add) - union(cut)
    upper = whole & box(-10, W_TOTAL + 10, SPLIT_COVER + FIT, H_TOTAL + 10, -1, DEPTH)
    lower = whole & box(-10, W_TOTAL + 10, -10, SPLIT_COVER - FIT, -1, DEPTH)
    return upper, lower


JUNCTION = (109.0, 125.0, 216.0, 226.0)
CONV_X0 = CONV_X + (CONV_L - CONV_BODY[0]) / 2
CONV_GLANDS = tuple(CONV_X0 + (a + b) / 2 for a, b in (CONV_WIRES[:2], CONV_WIRES[2:]))   # 12V in, 5V out, facing the junction
CONV_GLAND_Z = COVER + CONV_WIRE_Z


def pi_brackets():
    """Three flat bars that screw to posts beside the case and press down on its top. Bars printed before
    January 2, 2027 have a second, smaller hole for the old N300 case. It stays empty."""
    z0, z1 = PI_BRACKET_Z, PI_BRACKET_Z + PI_BRACKET_T
    hx0, hx1 = PI_X + PI_HOLE_X[0], PI_X + PI_HOLE_X[1]
    hy0, hy1 = PI_Y + PI_HOLE_Y[0], PI_Y + PI_HOLE_Y[1]
    left = box(hx0 - 4, hx0 + 4, hy0 - 5, hy1 + 5, z0, z1)
    for y in (hy0, hy1):
        left += box(PI_X - 14, hx0, y - 5, y + 5, z0, z1)
    for x, y in PI_POSTS[:2]:
        left -= cyl(x, y, 3.4, z0 - 1, z1 + 1)
    low = box(hx1 - 5, hx1 + 5, PI_POSTS[2][1] - 5, hy0 + 5, z0, z1)
    high = box(hx1 - 5, hx1 + 3, hy1 - 5, PI_POSTS[3][1] + 5, z0, z1)
    low -= cyl(hx1, PI_POSTS[2][1], 3.4, z0 - 1, z1 + 1)
    high -= cyl(hx1, PI_POSTS[3][1], 3.4, z0 - 1, z1 + 1)
    return left, low, high


def pi_case_bottom():
    """Lower half of the armor case: a finned plate under the board. Simplified, and ASSUMED inside."""
    x0, x1, y0, y1 = PI_X + CASE_X0, PI_X + CASE_X1, PI_Y + CASE_Y0, PI_Y + CASE_Y1
    z1 = PI_Z0 + CASE_PCB_Z - 1.5
    part = fillet(box(x0, x1, y0, y1, PI_Z0, z1).edges().filter_by(Axis.Z), 3)
    fins = []
    y = y0 + 6
    while y < y1 - 7:
        fins.append(box(x0 - 1, x1 + 1, y, y + 2.2, PI_Z0 - 1, PI_Z0 + CASE_FIN - 0.5))
        y += 4.6
    part -= union(fins) + union([box(x - 3.5, x + 3.5, y - 3.5, y + 3.5, PI_Z0 - 1, PI_Z0 + 2) for x, y in PI_HOLES])
    part += union([cyl(x, y, 4.5, PI_Z0, PI_Z0 + 2.1) - cyl(x, y, 2, PI_Z0 - 1, PI_Z0 + 1.2) for x, y in PI_HOLES])   # the case's own screws
    return part + union([cyl(x, y, 6, z1 - 1, PI_BOARD_Z - PI_BOARD_T) for x, y in PI_HOLES])


def pi_case_top():
    """Upper half of the armor case: a finned block with openings for the tall ports and the pin header."""
    x0, x1, y0, y1 = PI_X + CASE_X0, PI_X + CASE_X1, PI_Y + CASE_Y0, PI_Y + CASE_Y1
    z1 = PI_Z0 + CASE_T
    z0 = z1 - CASE_TOP_T
    part = fillet(box(x0, x1, y0, y1, z0, z1).edges().filter_by(Axis.Z), 3)
    part -= box(PI_X + 65.8, x1 + 1, y0 + 2, y1 - 2, z0 - 1, z1 + 1)                    # USB and Ethernet
    part -= box(PI_X + 6.5, PI_X + 58.5, PI_Y + 49.5, y1 + 1, z0 - 1, z1 + 1)           # pin header, open to the edge
    fins = []
    y = y0 + 3.4
    while y < PI_Y + 46:                                  # the fins run the length of the case
        fins.append(box(x0 - 1, PI_X + 66, y, y + 2.6, z1 - CASE_FIN, z1 + 1))
        y += 4.9
    part -= union(fins)
    return part + union([cyl(x, y, 6, PI_BOARD_Z, z0 + 1) for x, y in PI_HOLES])


def pi_board():
    z0 = PI_BOARD_Z - PI_BOARD_T
    part = box(PI_X, PI_X + PI_L, PI_Y, PI_Y + PI_W, z0, PI_BOARD_Z)
    part = fillet(part.edges().filter_by(Axis.Z), 3)
    part += box(PI_X + 28, PI_X + 43, PI_Y + 17, PI_Y + 32, PI_BOARD_Z, PI_BOARD_Z + 2.4)
    for x, y in PI_HOLES:
        part -= cyl(x, y, 2.7, z0 - 1, PI_BOARD_Z + 1)
    return part


def pi_connectors():
    t = PI_BOARD_Z
    x, y = PI_X, PI_Y
    parts = []
    for yc in (9.0, 27.0):                                  # USB stacks
        stack = box(x + 69, x + 87, y + yc - 6.6, y + yc + 6.6, t, t + 16)
        for z in (t + 4, t + 12):
            stack -= box(x + 74, x + 88, y + yc - 6, y + yc + 6, z - 2.6, z + 2.6)
        parts.append(stack)
    parts.append(box(x + 66, x + 87, y + 45.75 - 8, y + 45.75 + 8, t, t + 13.5))   # Ethernet
    parts.append(box(x + 7, x + 58, y + 50.2, y + 54.8, t, t + 8.5))                # GPIO header
    usb_c = box(x + 11.2 - 4.5, x + 11.2 + 4.5, y - 1, y + 6, t, t + 3.2)
    parts.append(usb_c - box(x + 11.2 - 3.7, x + 11.2 + 3.7, y - 2, y + 5, t + 0.5, t + 2.7))
    for xc in (26.0, 39.5):                                 # micro-HDMI
        hdmi = box(x + xc - 3.3, x + xc + 3.3, y - 1, y + 7, t, t + 3)
        parts.append(hdmi - box(x + xc - 2.6, x + xc + 2.6, y - 2, y + 6, t + 0.5, t + 2.5))
    parts.append(box(x + 50.5, x + 57.5, y, y + 12, t, t + 6))                      # audio jack
    parts.append(Pos(x + 54, y - 1, t + 3) * Rot(90, 0, 0) * Cylinder(3, 3))
    parts.append(box(x + 1, x + 5, y + 15, y + 40, t, t + 5.5))                     # display connector
    parts.append(box(x + 45, x + 48, y + 3.5, y + 15, t, t + 5.5))                  # camera connector
    parts.append(box(x + 2, x + 14, y + 22, y + 34, PI_BOARD_Z - PI_BOARD_T - 0.9, PI_BOARD_Z - PI_BOARD_T))  # microSD
    return union(parts)


def usb_a_plug(x0, y, z):
    """Plugged-in USB-A: metal collar, molded body and strain relief, running in +x."""
    collar = box(x0, x0 + 5, y - 6.2, y + 6.2, z - 2.6, z + 2.6)
    body = box(x0 + 5, x0 + 24, y - 7, y + 7, z - 3.9, z + 3.9)
    body = fillet(body.edges().filter_by(Axis.X), 1.5)
    relief = Pos(x0 + 29, y, z) * Rot(0, 90, 0) * Cylinder(2.8, 10)
    return collar + body + relief


def cable_plugs():
    """Plugs on the Pi: two USB-A in the lower stack, USB-C power and the micro-HDMI ribbon head."""
    t = PI_BOARD_Z
    x, y = PI_X, PI_Y
    parts = [usb_a_plug(x + 87, y + 9, t + 4), usb_a_plug(x + 87, y + 9, t + 12)]
    xc = x + 11.2
    usb_c = box(xc - 5.5, xc + 5.5, y - 22, y - 3, t - 2.5, t + 5.5)
    usb_c = fillet(usb_c.edges().filter_by(Axis.Y), 2)
    parts.append(usb_c + Pos(xc, y - 26, t + 1.5) * Rot(90, 0, 0) * Cylinder(2.4, 8))
    parts.append(box(x + 26 - 5.5, x + 26 + 5.5, y - 11, y - 3, t - 1.5, t + 3.5))
    parts.append(box(x + 26 - 4.5, x + 26 + 4.5, y - 18, y - 11, t - 0.1, t + 1.1))
    return union(parts)


def audio_strap():
    z0 = COVER + AUDIO_T
    bar = box(AUDIO_STRAP_XS[0] - 6, AUDIO_STRAP_XS[1] + 4.2, AUDIO_STRAP_Y - 6, AUDIO_STRAP_Y + 6, z0, z0 + 3)
    for x in AUDIO_STRAP_XS:
        bar -= cyl(x, AUDIO_STRAP_Y, 3.4, z0 - 1, z0 + 4)
    return bar


def jack_strap():
    """Holds the DC jack in its pocket on the lower cover, like the USB dongle strap."""
    z0 = COVER + max(JACK_H, JACK_POST_H)
    bar = box(JACK_STRAP_XS[0] - 6, JACK_STRAP_XS[1] + 6, JACK_STRAP_Y - 6, JACK_STRAP_Y + 6, z0, z0 + 3)
    for x in JACK_STRAP_XS:
        bar -= cyl(x, JACK_STRAP_Y, CLEAR_HOLE, z0 - 1, z0 + 4)
    return bar


def speaker(cx, cable_side):
    """Speaker from photos: notched body, corner tabs and two 40 mm drivers. The body is modeled full size
    all the way back, though the real one steps in slightly at the rear."""
    n, hl, hw = SPK_NOTCH, SPK_L / 2, SPK_W / 2
    outline = [(-hl + n, -hw), (hl - n, -hw), (hl - n, -hw + n), (hl, -hw + n), (hl, hw - n), (hl - n, hw - n),
               (hl - n, hw), (-hl + n, hw), (-hl + n, hw - n), (-hl, hw - n), (-hl, -hw + n), (-hl + n, -hw + n)]
    body = prism(outline, 0, SPK_T)
    inner = [e for e in body.edges().filter_by(Axis.Z)
             if abs(abs(e.center().X) - (hl - n)) < 0.01 and abs(abs(e.center().Y) - (hw - n)) < 0.01]
    body = fillet(inner, SPK_NOTCH_R)
    for sx in (-1, 1):
        body -= cyl(sx * 24, 0, 40, -1, 2.2)
        body += cyl(sx * 24, 0, 37, 2, 3)
        for sy in (-1, 1):
            x, y = sx * SPK_HOLE_L / 2, sy * SPK_HOLE_W / 2
            x0, x1 = sorted((sx * (hl - n - 0.1), sx * (hl - 0.4)))
            y0, y1 = sorted((sy * (hw - n - 0.1), sy * (hw - 0.4)))
            body += box(x0, x1, y0, y1, SPK_EAR_Y0, SPK_EAR_Y1) - cyl(x, y, SPK_EAR_HOLE, SPK_EAR_Y0 - 1, SPK_EAR_Y1 + 1)
    body += cyl(-24, 0, 25, 1.4, 2.2)
    body += Pos(24, 0, 10.8) * Sphere(10.2)
    body += Pos(cable_side * (hl + 0.5), 9 * cable_side, 11) * Rot(0, 90, 0) * Cylinder(1.6, 1)
    return Pos(cx, SPK_Y0, SPK_ZC) * Rot(-90, 0, 0) * body


def cyl_y(x, z, d, y0, y1):
    return Pos(x, (y0 + y1) / 2, z) * Rot(90, 0, 0) * Cylinder(d / 2, y1 - y0)


def rounded_y(x, y0, y1, z0, z1):
    """A foot-width block with its long edges rounded."""
    block = box(x - FOOT_HALF, x + FOOT_HALF, y0, y1, z0, z1)
    return fillet(block.edges().filter_by(Axis.Y), 3.2)


def speaker_foot(x):
    """Stands under a rear tab. The tab screws down into its top, and a U-slot takes the screw into the rib."""
    top, z0, z1 = SPK_Y0 + SPK_EAR_Y0, SPK_REAR_Z - 4, FOOT_SEAT_Z
    y0, y1 = BAND_Y + WALL + 1, SPK_Y0 - 0.9
    part = box(x - 3.6, x + 3.6, y0, y1 + 0.01, z1 - CLAMP_T, z1)
    slope = Polygon((z1 - CLAMP_T, y1), (z1, y1), (z1, y1 + 4), (z0, y1 + 4), align=None)       # prints without supports
    part += Pos(x + FOOT_HALF, 0, 0) * Rot(0, -90, 0) * extrude(slope, amount=2 * FOOT_HALF)
    part += box(x - FOOT_HALF, x + FOOT_HALF, y1 + 3.99, top, z0, z1)
    # Round the sides that sit in the speaker's rounded notch
    part &= box(x - 5, x + 5, y0 - 1, y1, z0 - 1, z1 + 1) + rounded_y(x, y1 - 0.01, top, z0, z1)
    part -= cyl(x, FOOT_SCREW_Y + 0.8, CLEAR_HOLE, z1 - CLAMP_T - 1, z1 + 1)
    part -= box(x - CLEAR_HOLE / 2, x + CLEAR_HOLE / 2, y0 - 1, FOOT_SCREW_Y + 0.8, z1 - CLAMP_T - 1, z1 + 1)
    return part - cyl_y(x, SPK_REAR_Z, PILOT_HOLE, top - PILOT_DEPTH, top + 1)


def speaker_cap(x):
    """Flat cap over a tab's wide hole. Its loose spigot leaves 0.5 mm of float for the notch size."""
    y0 = SPK_Y0 + SPK_EAR_Y1
    part = rounded_y(x, y0, y0 + FOOT_CAP_T, SPK_REAR_Z - 4, SPK_REAR_Z + 4)
    part += cyl_y(x, SPK_REAR_Z, SPK_EAR_HOLE - 1.1, y0 - 1.5, y0 + 0.01)
    return part - cyl_y(x, SPK_REAR_Z, CLEAR_HOLE, y0 - 2, y0 + FOOT_CAP_T + 1)


def speaker_feet():
    return Compound(children=[speaker_foot(x) for x, _ in SPK_FEET])


def speaker_caps():
    return Compound(children=[speaker_cap(x) for x, _ in SPK_FEET])


def speaker_mount_plate():
    """The 4 feet and 4 caps stood up on the bed, ready to print as one file."""
    items = []
    for i in range(4):
        foot, cap = Rot(90, 0, 0) * speaker_foot(0), Rot(-90, 0, 0) * speaker_cap(0)
        for shape, y in ((foot, 0), (cap, 16)):
            low = shape.bounding_box().min
            items.append(Pos(i * 14 - low.X, y - low.Y, -low.Z) * shape)
    return Compound(children=items)


def audio_dongle():
    """USB dongle from product photos: rounded case, USB-A plug and 4-pin speaker header."""
    x0, x1 = AUDIO_X, AUDIO_X + AUDIO_W
    y0, y1 = AUDIO_Y, AUDIO_Y + AUDIO_L
    z0, z1 = COVER, COVER + AUDIO_T
    case = box(x0, x1, y0, y1, z0, z1)
    case = fillet(case.edges().filter_by(Axis.Y), 2.5)
    case -= box(x0 - 1, x1 + 1, y0 - 1, y1 + 1, (z0 + z1) / 2 - 0.2, (z0 + z1) / 2 + 0.2) - box(x0 + 0.6, x1 - 0.6, y0 - 2, y1 + 2, z0, z1)
    xc, zc = (x0 + x1) / 2, (z0 + z1) / 2
    case -= box(xc - 5.5, xc + 5.5, y0 - 1, y0 + 6, zc - 3, zc + 3)
    plug = box(xc - 6, xc + 6, y1, y1 + AUDIO_PLUG, zc - 2.25, zc + 2.25)
    plug -= box(xc - 5.2, xc + 5.2, y1 + 3, y1 + AUDIO_PLUG + 1, zc - 1.7, zc + 1.7)
    return case + plug


def screw_coupon():
    """Three posts with trial pilot holes, to choose the size for your printer and filament."""
    part = box(0, 44, 0, 14, 0, 12)
    for x, d in zip((8, 22, 36), TRIAL_HOLES):
        part -= cyl(x, 7, d, 12 - PILOT_DEPTH, 13)
    return part


def screw_report():
    """Every screw joint: wall around the pilot, thread length, and material left past the tip."""
    rows = [
        ("Back covers to shell", 22, COVER, BOSS_D),
        ("Screen clips", 4, CLAMP_T, BOSS_D),
        ("Stem splice", 4, 4.0, BOSS_D),
        ("Speaker tabs to feet", 4, FOOT_CAP_T + SPK_EAR_Y1 - SPK_EAR_Y0, 2 * FOOT_HALF),
        ("Speaker feet to ribs", 4, CLAMP_T, 8.0),
        ("USB dongle strap", 2, 3.0, BOSS_D),
        ("DC jack strap", 2, 3.0 + max(0, JACK_H - JACK_POST_H), BOSS_D),
        ("Pi brackets", 4, PI_BRACKET_T, BOSS_D),
        ("Level shifter board", 4, 1.6, 8.5),
    ]
    bad = 0
    for name, count, clamped, boss in rows:
        wall = (boss - PILOT_HOLE) / 2
        thread = SCREW_LEN - clamped
        fits = wall >= 2.5 - 1e-6 and 5.9 <= thread <= PILOT_DEPTH + 0.5
        bad += 0 if fits else 1
        print(f"  {name:22s} x{count:<2d} wall {wall:.2f} mm, thread {thread:.1f} mm in an {PILOT_DEPTH:.0f} mm hole  {'ok' if fits else 'CHECK'}")
    skin = DEPTH - max(PANEL_Z0 - CLIP_RISE + PILOT_DEPTH, SPLICE_Z1 + PILOT_DEPTH)
    print(f"  {sum(r[1] for r in rows)} screws, {bad} joints to fix, {skin:.1f} mm of plastic left behind the deepest front holes")


def screen_clip(x, y):
    """Corner clip. The screw end stands on a raised post, and the tongue steps down onto the panel."""
    toward_center = 1 if x < SCREEN_X else -1
    x0, x1 = sorted((x - 7 * toward_center, x + 26 * toward_center))
    # The inner edge must pass the glass border (about 2.2 mm) and land on the display behind it.
    # Option B's screen sits lower, so its bottom clips are trimmed to keep clear of the speakers
    if y < SCREEN_Y:
        y0, y1 = y - (6.5 if OPTION_B else 8), PANEL_Y0 + CLIP_GRIP
    else:
        y0, y1 = PANEL_Y1 - CLIP_GRIP, y + 8
    ear = box(x0, x1, y0, y1, PANEL_Z0 - CLIP_RISE - CLAMP_T, PANEL_Z0 - CLIP_RISE)
    t0, t1 = sorted((x + 6.5 * toward_center, x + 26 * toward_center))
    tongue = box(t0, t1, y0, y1, PANEL_Z0 - CLIP_RISE - 0.01, PANEL_Z0)
    return (ear + tongue) - cyl(x, y, CLEAR_HOLE, PANEL_Z0 - CLIP_RISE - CLAMP_T - 1, PANEL_Z0 - CLIP_RISE + 1)


def screen_panel():
    """Cover glass, with the smaller display bonded behind it."""
    front = PANEL_Z0 + PANEL_T
    glass = box(PANEL_X0, PANEL_X1, PANEL_Y0, PANEL_Y1, front - GLASS_T, front)
    return glass + box(SCREEN_X - MODULE_W / 2, SCREEN_X + MODULE_W / 2, SCREEN_Y - MODULE_H / 2, SCREEN_Y + MODULE_H / 2,
                       PANEL_Z0, front - GLASS_T + 0.01)


def screen_uv(u, v):
    return PANEL_X0 + u, PANEL_Y0 + v


def screen_board():
    x0, y0 = screen_uv(41.9, 27.0)
    x1, y1 = screen_uv(151.4, 100.0)
    z0, z1 = SCREEN_BOARD_Z, SCREEN_BOARD_Z + 1.6
    board = box(x0, x1, y0, y1, z0, z1)
    for u0, u1, v0, v1 in ((40, 55, 74.4, 90.4), (74.2, 143.3, 26, 35), (144.5, 152, 35, 78)):   # touch port, bottom ports, ribbon
        a, b = screen_uv(u0, v0), screen_uv(u1, v1)
        board -= box(a[0], b[0], a[1], b[1], z0 - 1, z1 + 1)
    for u, v in SCREEN_STANDOFFS:
        x, y = screen_uv(u, v)
        board += cyl(x, y, STANDOFF_D, z0 - STANDOFF_H, z0)
        board -= cyl(x, y, 2.8, z0 - STANDOFF_H - 1, z1 + 1)
    return board


def screen_ports():
    z1 = SCREEN_BOARD_Z
    parts = []
    # HDMI, power USB-C, touch USB-C, audio jack, chip, speaker and button headers, switch
    x, y = screen_uv(109.6, 33.0)
    hdmi = box(x - 7.6, x + 7.6, y, y + 11, z1 - 3.6, z1)
    parts.append(hdmi - box(x - 6.9, x + 6.9, y - 1, y + 10, z1 - 3, z1 - 0.6))
    x, y = screen_uv(130.7, 33.7)
    usb = box(x - 4.5, x + 4.5, y, y + 7.5, z1 - 3.2, z1)
    parts.append(usb - box(x - 3.7, x + 3.7, y - 1, y + 6.5, z1 - 2.7, z1 - 0.5))
    x, y = screen_uv(53.3, 83.0)
    usb = box(x, x + 7.5, y - 4.5, y + 4.5, z1 - 3.2, z1)
    parts.append(usb - box(x - 1, x + 6.5, y - 3.7, y + 3.7, z1 - 2.7, z1 - 0.5))
    x, y = screen_uv(87.5, 33.0)
    parts.append(box(x - 3.5, x + 3.5, y, y + 12, z1 - 5.5, z1))
    x, y = screen_uv(69, 66)
    parts.append(box(x - 7.5, x + 7.5, y - 7.5, y + 7.5, z1 - 1.4, z1))
    for u in (91, 103):
        x, y = screen_uv(u, 98.5)
        parts.append(box(x - 4, x + 4, y - 3, y + 3, z1 - 3, z1))
    return union(parts)


def screen_ribbon():
    x0, y0 = screen_uv(143.5, 35)
    x1, y1 = screen_uv(151, 88)
    flat = box(x0, x1, y0, y1, PANEL_Z0 - 0.3, PANEL_Z0)
    c0, c1 = screen_uv(138.5, 78), screen_uv(150.5, 86)
    return flat + box(c0[0], c1[0], c0[1], c1[1], SCREEN_BOARD_Z - 2.4, SCREEN_BOARD_Z)


def screen_plugs():
    """HDMI head (straight), power USB-C (straight) and the side-angle touch USB-C, all lying flat
    behind the panel. A side-angle plug turns the cable 90 degrees within the plug's flat plane, so it
    leaves along the board instead of standing off it."""
    zc = SCREEN_BOARD_Z - 1.8
    parts = []
    x, y = screen_uv(109.6, 33.0)
    head = box(x - 6.7, x + 6.7, y - 4, y + 8, zc - 1.1, zc + 1.1)
    head += box(x - 8, x + 8, y - 22, y - 4, zc - 3.5, zc + 1.7)
    parts.append(head)
    x, y = screen_uv(130.7, 33.7)
    collar = box(x - 3.6, x + 3.6, y - 4, y + 6, zc - 0.7, zc + 1.1)
    body = box(x - 5.5, x + 5.5, y - 22, y - 4, zc - 3.6, zc + 1.7)
    parts.append(collar + fillet(body.edges().filter_by(Axis.Y), 2) + Pos(x, y - 26, zc) * Rot(90, 0, 0) * Cylinder(2.4, 8))
    x, y = screen_uv(53.3, 83.0)
    collar = box(x - 4, x + 6, y - 3.6, y + 3.6, zc - 0.7, zc + 1.1)                # USB-C tongue shell, in the port
    body = box(x - 15, x - 4, y - 6.5, y + 11, zc - 3.6, zc + 1.7)                  # side-angle housing, ASSUMED size
    body = fillet(body.edges().filter_by(Axis.Z), 2)
    parts.append(collar + body + Pos(x - 13, y + 14.5, zc) * Rot(90, 0, 0) * Cylinder(1.9, 7))   # strain relief, held 3 mm outward to pass the corner standoff
    return union(parts)


def stem_splice(pull=SPLICE_PULL):
    """Joining plate. The firmer one has a clipped corner, so the two can be told apart."""
    x0, x1, y0, y1 = SPLICE_XS[0] - 4.8, SPLICE_XS[1] + 4.2, SPLIT_SHELL - 20, SPLIT_SHELL + 20
    plate = box(x0, x1, y0, y1, SPLICE_Z1 - 4, SPLICE_Z1)
    for x in SPLICE_XS:
        for y in SPLICE_YS:
            plate -= cyl(x, y + (pull / 2 if y < SPLIT_SHELL else -pull / 2), CLEAR_HOLE, SPLICE_Z1 - 5, SPLICE_Z1 + 1)
    if pull > SPLICE_PULL:
        plate -= prism([(x1 - 3, y1 + 1), (x1 + 1, y1 - 3), (x1 + 1, y1 + 1)], SPLICE_Z1 - 5, SPLICE_Z1 + 1)
    return plate


def usb_socket():
    xc, zc = AUDIO_X + AUDIO_W / 2, COVER + AUDIO_T / 2
    y0 = AUDIO_Y + AUDIO_L + 2.4
    body = box(xc - 8.5, xc + 8.5, y0, y0 + 28, zc - 5.3, zc + 5.3)
    body = fillet(body.edges().filter_by(Axis.Y), 2)
    body -= box(xc - 6.2, xc + 6.2, y0 - 1, y0 + AUDIO_PLUG, zc - 2.4, zc + 2.4)
    return body + Pos(xc, y0 + 31, zc) * Rot(90, 0, 0) * Cylinder(3, 7)


def speaker_plug():
    """4-pin JST housing, seated in the dongle's header."""
    xc, zc = AUDIO_X + AUDIO_W / 2, COVER + 7.3
    y0, y1 = AUDIO_Y - 8, AUDIO_Y + 6
    part = box(xc - 5.2, xc + 5.2, y0, y1, zc - 2.7, zc + 2.7)
    for i in range(4):
        x = xc - 3 + i * 2
        part -= box(x - 0.6, x + 0.6, y0 - 1, y0 + 4, zc - 1.2, zc + 1.2)
    return part


def power_jack():
    """Female 5.5 x 2.1 mm DC jack with a 2-way screw terminal, lying in its pocket on the cover.
    The opening faces down through the foot; the terminal screws face the front of the sign."""
    def along(y0, y1, d):
        return Pos(JACK_X, JACK_Y0 + (y0 + y1) / 2, JACK_ZC) * Rot(90, 0, 0) * Cylinder(d / 2, y1 - y0)

    y0, y1 = JACK_Y0 + JACK_BODY_Y[0], JACK_Y0 + JACK_BODY_Y[1]
    body = box(JACK_X - JACK_W / 2, JACK_X + JACK_W / 2, y0, y1, COVER, COVER + JACK_H)
    body = fillet(body.edges().filter_by(Axis.Y), 1.2)
    body += along(0, 1, 7.5) + along(1, JACK_NOSE_L, JACK_NOSE_D)
    n, step = 6, (JACK_BODY_Y[0] - JACK_NOSE_L) / 6
    for i in range(n):
        d = JACK_TAPER[0] + (JACK_TAPER[1] - JACK_TAPER[0]) * i / (n - 1)
        body += along(JACK_NOSE_L + i * step, JACK_NOSE_L + (i + 1) * step, min(d, JACK_H))
    body += box(JACK_X - JACK_TERM_W / 2, JACK_X + JACK_TERM_W / 2, y1 - 1, JACK_Y0 + JACK_L, COVER, COVER + JACK_TERM_H)
    body -= along(-1, 9, 5.6)                                                         # socket for the plug
    for dx in (-2.54, 2.54):
        body -= cyl(JACK_X + dx, JACK_Y0 + JACK_L - 2.3, 3.6, COVER + JACK_TERM_H - 1.5, COVER + JACK_H)   # screw heads
        body -= Pos(JACK_X + dx, JACK_Y0 + JACK_L, COVER + 3.5) * Rot(90, 0, 0) * Cylinder(1.6, 6)         # wire entries
    return body


def level_shifter():
    """Perfboard with the DIP-14 chip, resistor and capacitor."""
    z = COVER + 8
    board = box(PERF_X, PERF_X + PERF_S, PERF_Y, PERF_Y + PERF_S, z, z + 1.6)
    for x, y in PERF_POSTS:
        board -= cyl(x, y, 3.0, z - 1, z + 3)
    chip = box(PERF_X + 7, PERF_X + 14, PERF_Y + 8, PERF_Y + 27, z + 1.6, z + 5.6)
    resistor = Pos(PERF_X + 20, PERF_Y + 10, z + 3) * Rot(90, 0, 0) * Cylinder(1.25, 6.5)
    cap = cyl(PERF_X + 21, PERF_Y + 20, 8, z + 1.6, z + 13)
    return board, chip + resistor + cap


def converter():
    """Potted 10A converter (uxcell), from John's photos: a base plate with two ears, a solid middle, six tall
    fins and three low ones. Flat side on the cover, wires facing the 5V junction. The ears aren't used."""
    bl, bw, bt = CONV_BODY
    x0, y0, z0 = CONV_X0, CONV_Y + (CONV_W - bw) / 2, COVER

    def fin(u0, u1, v, top):
        bar = box(x0 + u0, x0 + u1, y0 + v - 0.8, y0 + v + 0.8, z0, z0 + top)
        return fillet(bar.edges().filter_by(Axis.Y).group_by(Axis.Z)[-1], 2)

    c, e = 7.0, CONV_FINS[1]
    plate = prism([(x0 + c, y0), (x0 + bl - c, y0), (x0 + bl, y0 + e), (x0 + bl, y0 + bw - e), (x0 + bl - c, y0 + bw),
                   (x0 + c, y0 + bw), (x0, y0 + bw - e), (x0, y0 + e)], z0, z0 + CONV_FLANGE)
    core = box(x0 + CONV_CORE[0], x0 + CONV_CORE[1], y0 + 0.1, y0 + bw - 0.1, z0, z0 + CONV_CORE[2])
    part = plate + fillet(core.edges().filter_by(Axis.Y).group_by(Axis.Z)[-1], 1.5)
    for v in CONV_FINS:
        outer = v in (CONV_FINS[0], CONV_FINS[-1])
        part += fin(c if outer else 0, bl - c if outer else bl, v, bt)
    for v in CONV_LOW_FINS:
        part += fin(CONV_CORE[0] + 2, CONV_CORE[1] - 2, v, CONV_LOW_FIN_Z)
    for u, v in CONV_PADS:
        part += cyl(x0 + u, y0 + v, 4.4, z0, z0 + (CONV_LOW_FIN_Z if v in CONV_LOW_FINS else bt))
    for u in CONV_EAR_X:
        part += cyl(x0 + u, y0 + bw / 2, 8.8, z0, z0 + CONV_RING)
        part -= cyl(x0 + u, y0 + bw / 2, CONV_EAR_HOLE, z0 - 1, z0 + CONV_RING + 1)
    return part


def converter_tie():
    """The zip tie around the converter: through the groove and both bridges, then over the solid middle."""
    left, right = CONV_X - 1 - CONV_BRIDGE_W, CONV_X + CONV_L + 1 + CONV_BRIDGE_W
    low, high = COVER - 1.3, COVER + CONV_CORE[2] + 0.1
    c0, c1 = CONV_X0 + CONV_CORE[0], CONV_X0 + CONV_CORE[1]

    def loop(t):
        outline = [(left - t, low - t + 1.2), (right + t, low - t + 1.2), (right + t, COVER + 5.2), (c1, high + t), (c0, high + t), (left - t, COVER + 5.2)]
        plane = Plane(origin=(0, CONV_TIE_Y + 1.5, 0), x_dir=(1, 0, 0), z_dir=(0, -1, 0))
        return plane * extrude(Polygon(*outline, align=None), amount=3)
    return loop(1.2) - loop(0)


def converter_lead(*which):
    """The start of the converter's wires, where they leave its body. 0 to 3, from the left."""
    y = CONV_Y + (CONV_W - CONV_BODY[1]) / 2
    return union([Pos(CONV_X0 + CONV_WIRES[i], y - 2, CONV_GLAND_Z) * Rot(90, 0, 0) * Cylinder(1.2, 4) for i in which])


BENCH_TIES = ("5V junction", "USB to dongle")         # these hold parts and wires that go in before the cover closes


def zip_ties(routes, bench):
    """A closed zip tie in each wire clip: through the clip's slot and snug around the wire it holds."""
    ties = []
    for name, x, y, along_x in ZIP_CLIPS:
        if (name in BENCH_TIES) != bench:
            continue
        across = 0 if along_x else 1                  # the axis the tie runs along
        here = (x, y)
        if name == "5V junction":
            left, right, top = JUNCTION[0] - x - 0.4, JUNCTION[1] - x + 0.4, COVER + 10.3
        else:
            # every wire this clip holds. One can climb as it passes, so clear its highest point there
            held = [(q[across] - here[across], q[2], max(r["r"], len(r["paths"]) * r["r"] * 0.9) + 0.5) for r in routes for q in r["center"]
                    if abs(q[1 - across] - here[1 - across]) < 3 and abs(q[across] - here[across]) < 5 and q[2] < COVER + 15]
            left, right = min(a - reach for a, _, reach in held), max(a + reach for a, _, reach in held)
            top = max(z + reach for _, z, reach in held)

        def loop(t):
            outline = [(-6.4 - t, COVER + 1.2 - t), (6.4 + t, COVER + 1.2 - t), (6.4 + t, COVER + 5.3), (max(right, 6.4) + t, COVER + 5.4), (right + t, top + t),
                       (left - t, top + t), (min(left, -6.4) - t, COVER + 5.4), (-6.4 - t, COVER + 5.3)]
            if along_x:
                plane = Plane(origin=(x, y + 1.25, 0), x_dir=(1, 0, 0), z_dir=(0, -1, 0))
            else:
                plane = Plane(origin=(x - 1.25, y, 0), x_dir=(0, 1, 0), z_dir=(1, 0, 0))
            return plane * extrude(Polygon(*outline, align=None), amount=2.5)
        # its square head, beside the clip
        head = box(x + 6.4, x + 9, y - 2.2, y + 2.2, COVER + 1.5, COVER + 5) if along_x else box(x - 2.2, x + 2.2, y - 9, y - 6.4, COVER + 1.5, COVER + 5)
        ties.append(loop(1.0) - loop(0) + head)
    return union(ties)


def stand_in_parts():
    shifter = level_shifter()
    items = {
        "Screen": screen_panel(),
        "Screen board": screen_board(),
        "Screen ports": screen_ports(),
        "Screen ribbon": screen_ribbon(),
        "Screen plugs": screen_plugs(),
        "Pi case bottom": pi_case_bottom(),
        "Pi case top": pi_case_top(),
        "Pi board": pi_board(),
        "Pi connectors": pi_connectors(),
        "Cable plugs": cable_plugs(),
        "Converter": converter(),
        "Converter wire 12V": converter_lead(0),
        "Converter wires ground": converter_lead(1, 2),
        "Converter wire 5V": converter_lead(3),
        "Converter zip tie": converter_tie(),
        "USB audio dongle": audio_dongle(),
        "Speaker plug": speaker_plug(),
        "USB cable socket": usb_socket(),
        "Level shifter board": shifter[0],
        "Level shifter parts": shifter[1],
        "5V junction": box(JUNCTION[0], JUNCTION[1], JUNCTION[2], JUNCTION[3], COVER + 5.5, COVER + 10),
        "Power jack": power_jack(),
        "Speaker left": speaker(SPK_CENTERS[0], 1),
        "Speaker right": speaker(SPK_CENTERS[1], -1),
    }
    return items


def led_runs():
    """One strip section per straight wall, stopping short of each corner for the jumpers."""
    wall = inset(O, LED_STEP)
    n = len(wall)
    start = next(i for i, q in enumerate(O) if q == (STEM_X1, BAND_Y))
    runs = []
    for k in range(n):
        i = (start + k) % n
        (x0, y0), (x1, y1) = wall[i], wall[(i + 1) % n]
        length = abs(x1 - x0) + abs(y1 - y0)
        ux, uy = (x1 - x0) / length, (y1 - y0) / length
        nx, ny = uy, -ux                     # points outward from the wall
        runs.append((x0, y0, ux, uy, nx, ny, length))
    return runs


def run_layout(index, total, length):
    """Offset, LED count and span for one strip section."""
    before = STRIP_END + (STRIP_SEAM if index == 0 else 0)
    after = STRIP_END + (STRIP_SEAM if index == total - 1 else 0)
    # Sections can only be cut at the strip's cut marks, every CUT_EVERY LEDs
    piece = LED_PITCH * CUT_EVERY
    leds = max(1, int((length - before - after) // piece)) * CUT_EVERY
    span = leds * LED_PITCH
    return before + (length - before - after - span) / 2, leds, span


def led_ends():
    """First and last point of each strip section, with its outward normal."""
    result = []
    runs = led_runs()
    for index, (x0, y0, ux, uy, nx, ny, length) in enumerate(runs):
        a, leds, span = run_layout(index, len(runs), length)
        z = STRIP_Z
        lift = STRIP_T + 0.6
        result.append(((x0 + ux * a + nx * lift, y0 + uy * a + ny * lift, z),
                       (x0 + ux * (a + span) + nx * lift, y0 + uy * (a + span) + ny * lift, z), (ux, uy, 0), (nx, ny, 0)))
    return result


def led_jumpers():
    ends = led_ends()
    runs = led_runs()
    routes = []
    z_axis = (0, 0, 1)
    for i in range(len(ends) - 1):
        a, b = ends[i], ends[i + 1]
        cx, cy = runs[i + 1][:2]
        lift = 1.0
        corner = (cx + (a[3][0] + b[3][0]) * lift, cy + (a[3][1] + b[3][1]) * lift, a[0][2])
        # The 5 mm strip's pads sit closer together (1.6 mm). Power for the whole strip passes through
        # these jumpers, so they are 26 AWG, except the tight corner under the top-left notch.
        tight = i == 4
        routes.append(build_route(dict(
            name=f"LED corner {i + 1}", colors=["#d9342b", "#2fae5e", "#1b1b1b"], od=0.7 if tight else 1.0, bend=2.2 if tight else 3.0,
            kind="28 AWG jumper" if tight else "26 AWG jumper", pitch=1.6, lead=0.2,
            start=(a[1], a[2], z_axis), end=(b[0], tuple(-c for c in b[2]), z_axis), via=[corner], check=False)))
    return routes


def led_strip():
    """Returns the strip boards, the LED chips and the jumper paths between sections."""
    z = STRIP_Z
    boards, chips = [], []
    ends = []
    count = 0
    runs = led_runs()
    for index, (x0, y0, ux, uy, nx, ny, length) in enumerate(runs):
        a, leds, span = run_layout(index, len(runs), length)
        p0 = (x0 + ux * a, y0 + uy * a)
        p1 = (x0 + ux * (a + span), y0 + uy * (a + span))
        cx, cy = (p0[0] + p1[0]) / 2 + nx * STRIP_T / 2, (p0[1] + p1[1]) / 2 + ny * STRIP_T / 2
        if abs(ux) > 0.5:
            boards.append(box(cx - span / 2, cx + span / 2, cy - STRIP_T / 2, cy + STRIP_T / 2, z - STRIP_W / 2, z + STRIP_W / 2))
        else:
            boards.append(box(cx - STRIP_T / 2, cx + STRIP_T / 2, cy - span / 2, cy + span / 2, z - STRIP_W / 2, z + STRIP_W / 2))
        for i in range(leds):
            d = a + LED_PITCH * (i + 0.5)
            lx, ly = x0 + ux * d + nx * (STRIP_T + LED_H / 2), y0 + uy * d + ny * (STRIP_T + LED_H / 2)
            half_x = LED_SIZE / 2 if abs(ux) > 0.5 else LED_H / 2
            half_y = LED_H / 2 if abs(ux) > 0.5 else LED_SIZE / 2
            chips.append(box(lx - half_x, lx + half_x, ly - half_y, ly + half_y, z - LED_SIZE / 2, z + LED_SIZE / 2))
            count += 1
        ends.append((p0, p1, (nx, ny)))
    return Compound(children=boards), Compound(children=chips), count


CHECK_SKIP = 12.0   # route ends sit inside their connectors


def led_pads():
    runs = led_ends()
    return runs[0][0], runs[-1][1]


def wire_routes():
    """Every cable, with its terminals, waypoints and minimum bend radius in mm."""
    RED, BLK, GRN, ORG = "#d9342b", "#1b1b1b", "#2fae5e", "#f2a33a"
    jz = COVER + 7.75
    led_z = STRIP_Z
    pad_a, pad_b = led_pads()
    X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)
    NX, NY = (-1, 0, 0), (0, -1, 0)
    hole_a = (STEM_X1 - LED_STEP + 5, BAND_Y + LED_STEP, led_z)
    hole_b = (STEM_X1 - LED_STEP, BAND_Y + LED_STEP - 5, led_z)
    t = PI_BOARD_Z
    xc = AUDIO_X + AUDIO_W / 2
    plug_y = AUDIO_Y - 8
    socket_y = AUDIO_Y + AUDIO_L + 2.4 + 32
    usb_x = PI_X + 87 + 32
    leg = usb_x + 17.2
    climb_x, loop_x = usb_x + 18.5, xc - 33.5   # the dongle cable leans left as it climbs, so both turns keep the full 16 mm radius
    loop_y = min(socket_y + 22, KEYHOLES[1][1] - 19)   # stays below the keyhole pocket
    turn_y = BAND_Y + LED_STEP - 6.5
    turn_x = STEM_X1 - LED_STEP + 5.2
    top = SPK_Y1 + 6
    # The speaker gap is 10 mm, so each pair runs down the far side of it and the two
    # cross without touching: the right pair passes in front (higher z), the left pair behind.
    right_x, left_x = SPK_CENTERS[1] - SPK_L / 2 - 6.0, SPK_CENTERS[0] + SPK_L / 2 + 6.0
    sz = SCREEN_BOARD_Z - 1.8
    pwr, tch, hdm = screen_uv(130.7, 33.7), screen_uv(53.3, 83.0), screen_uv(109.6, 33.0)
    spk_y = SPK_Y0 + 11
    routes = [
        dict(name="12V in", colors=[ORG, BLK], od=2.4, bend=7.5, kind="18 AWG", pitch=2.5, end_offsets=[-2.25, 2.25],
             start=((JACK_X, JACK_Y0 + JACK_L, COVER + 3.5), Y, X), start_offsets=[-2.54, 2.54], end=((CONV_GLANDS[0], CONV_Y - 5, CONV_GLAND_Z), NY, X),
             via=[(JACK_X, 58, 11), (JACK_X, 195, 11), (CONV_GLANDS[0], 220, CONV_GLAND_Z)]),
        dict(name="5V converter to junction", colors=[BLK, RED], od=2.4, bend=7.5, kind="18 AWG", pitch=2.5, start_offsets=[-2.25, 2.25],
             start=((CONV_GLANDS[1], CONV_Y - 5, CONV_GLAND_Z), NY, X), end=((JUNCTION[0], 223, jz), NX, Y),
             via=[(CONV_GLANDS[1], 223, jz)], lead=2),
        dict(name="5V to Pi", colors=[RED, BLK], od=3.0, bend=8, kind="USB-C power lead", pitch=1.6, lead=2,
             start=((117, JUNCTION[2], jz), NY, X), end=((PI_X + 11.2, PI_Y - 27, t + 1.5), NY, X),
             via=[(117, 196.5, jz), (PI_X + 11.2, 196.5, jz + 2)]),
        dict(name="5V to screen", colors=[RED, BLK], od=3.0, bend=5, kind="USB-C power lead", pitch=1.6, lead=2,
             start=((123.5, JUNCTION[2], jz), NY, X), end=((pwr[0], pwr[1] - 29, sz), NY, X),
             via=[(123.5, 200, jz), (pwr[0] - 6, 200, 38), (pwr[0], 200, sz)]),
        dict(name="5V to LED start", colors=[RED, BLK], od=1.6, bend=5, kind="20 AWG", offsets=[-1.6, 1.6], end_offsets=[-3.2, 3.2], lead=2,
             start=((111, JUNCTION[2], jz), NY, Z), start_offsets=[-1.2, 1.2], end=(pad_a, NX, Z), end_lead=2.5,
             via=[(111, 201, jz), (88.5, 195, 26), (hole_a[0], 188, led_z), hole_a, (hole_a[0], turn_y, led_z), (pad_a[0] - 10, turn_y, led_z)]),
        dict(name="5V to LED far end", colors=[RED, BLK], od=1.6, bend=4.5, kind="20 AWG", offsets=[-1.6, 1.6], end_offsets=[-3.2, 3.2], lead=1.5,
             start=((JUNCTION[0], 218, jz), NX, Z), start_offsets=[-1.2, 1.2], end=(pad_b, Y, Z),
             end_lead=2.5, via=[(69, 218, jz), (62.5, 194, 34), (62.5, hole_b[1], led_z), hole_b, (turn_x, hole_b[1], led_z), (turn_x, pad_b[1] + 10, led_z)]),
        dict(name="LED data", colors=[GRN], od=1.6, bend=5, kind="20 AWG", lead=2,
             start=((PERF_X + 4, PERF_Y + 8, COVER + 9.6), NX, Z), end=(pad_a, NX, Z),
             via=[(122, PERF_Y + 8, PI_BRACKET_Z + 7), (110, 245, PI_BRACKET_Z + 7), (99, 202, 24), (84, 195, 30), (hole_a[0], 188, led_z), hole_a, (hole_a[0], turn_y, led_z), (pad_a[0] - 10, turn_y, led_z)], end_lead=2.5),
        # The SN74AHCT125 runs on 5V, from the junction. It climbs over the converter's right edge,
        # because the Pi's mounting posts and brackets close the gap between the converter and the case.
        dict(name="5V to level shifter", colors=[RED, BLK], od=1.4, bend=4, kind="22 AWG", lead=2, offsets=[-0.9, 0.9],
             start=((115, JUNCTION[3], jz), Y, X), end=((PERF_X + 4, PERF_Y + 20, COVER + 9.6), NX, Z),
             via=[(115, 232, 13), (105, 240, 27), (105, 253, 31), (105, PERF_Y + 20, 31)]),
        dict(name="Pi GPIO to shifter", colors=[GRN, BLK], od=1.4, bend=4, kind="24 AWG", lead=2, offsets=[1.0, -1.0], start_offsets=[3.8, -3.8],
             start=((PI_X + 17.8, PI_Y + 54, t + 9), Y, X), end=((PERF_X + 15, PERF_Y + 2, COVER + 9.6), NY, X),
             via=[(PI_X + 17.8, PI_Y + 64, t + 8), (PERF_X + 15, PI_Y + 58, COVER + 18)]),
        dict(name="USB to dongle", colors=["#26262a"], od=4.0, bend=16, kind="USB cable", lead=1,
             start=((usb_x, PI_Y + 9, t + 4), X, Z), end=((xc, socket_y, COVER + 7.3), Y, Z),
             via=[(climb_x, PI_Y + 9, t + 4), (loop_x, loop_y, COVER + 7.3), (xc, loop_y, COVER + 7.3)]),
        dict(name="Touch USB", colors=["#26262a"], od=4.0, bend=16, kind="USB cable", lead=1,
             start=((usb_x, PI_Y + 9, t + 12), X, Z), end=((tch[0] - 13, tch[1] + 18, sz), Y, Z),
             via=[(leg, PI_Y + 9, t + 12), (leg, 335, 33), (tch[0] - 13, 335, sz)]),
        dict(name="Speaker pair, right", colors=[RED, BLK], od=1.2, bend=4, kind="Speaker lead", offsets=[-0.7, 0.7], start_offsets=[-3, -1], lead=2,
             start=((xc, plug_y, COVER + 7.3), NY, X), end=((SPK_CENTERS[1] - SPK_L / 2 - 1, spk_y, SPK_ZC + 9), NX, Z),
             via=[(xc - 2, top + 3, 14), (right_x, top + 3, 14), (right_x, spk_y, SPK_ZC + 9)], end_lead=1),
        dict(name="Speaker pair, left", colors=[RED, BLK], od=1.2, bend=4, kind="Speaker lead", offsets=[-0.7, 0.7], start_offsets=[1, 3], lead=2,
             start=((xc, plug_y, COVER + 7.3), NY, X), end=((SPK_CENTERS[0] + SPK_L / 2 + 1, spk_y, SPK_ZC - 9), X, Z),
             via=[(xc + 2, top, 11), (left_x, top, 11), (left_x, spk_y, SPK_ZC - 9)], end_lead=1),
        dict(name="HDMI ribbon", colors=["#6c6f76"] * 9, od=1.0, bend=5, kind="Flat ribbon", pitch=1.0, lead=4,
             start=((PI_X + 26, PI_Y - 18, t + 0.5), NY, X), end=((hdm[0], hdm[1] - 22, sz), NY, X),
             via=[(PI_X + 26, 200, t + 0.5), (hdm[0], 200, sz)], check_r=0.8),
    ]
    return [build_route(r) for r in routes]


def wire_check(routes, stand_ins, printed):
    """Sweeps each route's bundle through the model. Ends are skipped, because they sit in connectors."""
    hits = {}
    solids = {**stand_ins, **printed}
    boxes = {k: v.bounding_box() for k, v in solids.items()}
    for route in routes:
        if not route["check"]:
            continue
        points = route["center"]
        radius = route["check_r"] or max(route["r"], len(route["paths"]) * route["r"] * 0.9)
        travelled = 0.0
        total = sum(sum((points[i + 1][k] - points[i][k]) ** 2 for k in range(3)) ** 0.5 for i in range(len(points) - 1))
        i = 0
        while i < len(points) - 1:
            j = min(i + 3, len(points) - 1)
            a, b = points[i], points[j]
            seg = sum((q - p) ** 2 for p, q in zip(a, b)) ** 0.5
            travelled += seg
            if seg > 0.1 and CHECK_SKIP < travelled < total - CHECK_SKIP:
                cyl_part = Solid.make_cylinder(radius, seg, Plane(origin=a, z_dir=Vector(*[q - p for p, q in zip(a, b)])))
                bb = cyl_part.bounding_box()
                for name, shape in solids.items():
                    other = boxes[name]
                    if bb.max.X < other.min.X or bb.min.X > other.max.X or bb.max.Y < other.min.Y or bb.min.Y > other.max.Y or bb.max.Z < other.min.Z or bb.min.Z > other.max.Z:
                        continue
                    volume = overlap(cyl_part, shape)
                    if volume > 0.5:
                        key = (route["name"], name)
                        hits[key] = hits.get(key, 0) + volume
            i = j
    for (route, name), volume in hits.items():
        print(f"  {route} touches {name}: {volume:.0f} mm3")
    print(f"  {len(hits)} wire clashes")


def clip_report(routes):
    """Each clip must sit under the wire it holds, or under the part it ties down."""
    for name, x, y, _ in ZIP_CLIPS:
        if name.startswith("Converter") or name == "5V junction":
            print(f"  {name:24s} holds a part")
            continue
        nearest = min(((q[0] - x) ** 2 + (q[1] - y) ** 2) ** 0.5 for r in routes for q in r["center"])
        print(f"  {name:24s} wire {nearest:4.1f} mm away  {'ok' if nearest <= 6 else 'NO WIRE NEARBY'}")


def bend_report(routes):
    bad = 0
    for r in routes:
        actual = "straight" if r["actual"] is None else f"{r['actual']:.1f} mm"
        flag = "ok" if r["ok"] else "TOO TIGHT"
        bad += 0 if r["ok"] else 1
        print(f"  {r['name']:28s} needs {r['required']:4.1f} mm, tightest {actual:9s} length {r['length']:4d} mm  {flag}")
    print(f"  {bad} routes below their minimum radius")


SCREEN_GROUP = {"Screen", "Screen board", "Screen ports", "Screen ribbon", "Screen plugs"}
MOUNTED = {("Screen", "shell_upper"), ("Screen", "screen_clip_top_left"), ("Screen", "screen_clip_top_right"),
           ("Screen", "screen_clip_bottom_left"), ("Screen", "screen_clip_bottom_right"),
           ("Speaker left", "shell_upper"), ("Speaker right", "shell_upper"),
           ("Speaker left", "speaker_feet"), ("Speaker right", "speaker_feet"), ("Speaker left", "speaker_caps"), ("Speaker right", "speaker_caps"),
           ("USB audio dongle", "cover_upper"), ("USB audio dongle", "audio_strap"), ("USB audio dongle", "USB cable socket"),
           ("USB audio dongle", "Speaker plug"), ("Level shifter board", "Level shifter parts"), ("Converter", "cover_upper"), ("Level shifter board", "cover_upper"),
           ("Power jack", "cover_lower"), ("Power jack", "jack_strap"),("Pi case bottom", "cover_upper"), ("Pi case top", "pi_bracket_left"),
           ("Pi case top", "pi_bracket_low"), ("Pi case top", "pi_bracket_high"), ("USB cable socket", "cover_upper")}


def front_face_check(*shells):
    """Compares the printed front face with the shape it should be, so stray holes get caught."""
    def poly_area(points):
        return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1]))) / 2

    slab = 0.2
    actual = sum(shell.volume - (shell - box(-10, W_TOTAL + 10, -10, H_TOTAL + 10, DEPTH - slab, DEPTH + 1)).volume for shell in shells) / slab
    expected = poly_area(inset(O, LED_STEP)) - WINDOW_W * WINDOW_H
    print(f"  face {actual:.0f} mm2, expected {expected:.0f} mm2, difference {actual - expected:.1f} mm2")


def clearance_report(stand_ins, printed):
    pi_group = {"Pi case bottom", "Pi case top", "Pi board", "Pi connectors", "Cable plugs"}
    names = list(stand_ins)
    rows = []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if {a, b} <= pi_group or {a, b} <= SCREEN_GROUP or (a, b) in MOUNTED or (b, a) in MOUNTED:
                continue
            rows.append((stand_ins[a].distance_to(stand_ins[b]), a, b))
        for b, shape in printed.items():
            if (a, b) in MOUNTED or a.startswith("Pi ") and b == "cover_upper":
                continue
            rows.append((stand_ins[a].distance_to(shape), a, b))
    rows.sort(key=lambda r: r[0])
    for gap, a, b in rows[:14]:
        print(f"  {gap:5.1f} mm  {a} to {b}")


def channel_report():
    """Room around the LED strip, and what holds the diffuser."""
    front = DEPTH - DIFFUSER_WALL
    height = STRIP_H
    print(f"  Channel: {LED_STEP:.0f} mm wide, {LED_STEP - DIFFUSER_WALL:.0f} mm inside the diffuser, {front - (DEPTH - LED_DEPTH):.0f} mm front to back")
    print(f"  Strip on edge: {STRIP_W:.0f} mm of the {front - (DEPTH - LED_DEPTH):.0f} mm, {front - STRIP_Z - STRIP_W / 2:.1f} mm to the diffuser front")
    print(f"  Strip height {height:.1f} mm of the {LED_STEP - DIFFUSER_WALL:.0f} mm, {LED_STEP - DIFFUSER_WALL - height:.1f} mm to the diffuser side")
    items = snap_layout()
    for label, inside in (("upper", lambda y: y >= SPLIT_SHELL), ("lower", lambda y: y < SPLIT_SHELL)):
        mine = [k for k, i, s in items if inside(wall_frame(i, s).origin.Y)]
        print(f"  Diffuser {label}: {mine.count('snap')} beads, {mine.count('key')} keys")
    gaps = [abs(a[2] - b[2]) for a, b in zip(items, items[1:]) if a[1] == b[1]]
    print(f"  Visible gap: {FACE_FIT:.2f} mm centered, {FACE_FIT + KEY_FIT:.2f} mm with the diffuser pushed out as far as it goes")
    print(f"  Beads overlap the shell by {SNAP_H - FIT:.2f} mm. Bead to key: {min(gaps):.0f} to {max(gaps):.0f} mm")


def overlap(a, b):
    try:
        common = a & b
        volume = common.volume if common is not None else 0
    except Exception:
        return 0.0
    return volume


def main():
    print("Building shell")
    shell = front_shell()
    ring = diffuser()
    shell_lower, shell_upper = split_shell(shell)
    white_lower, white_upper = split_diffuser(ring)
    joint = box(STEM_X0 - 1, 124, SPLIT_SHELL - 34, SPLIT_SHELL + 26, 20, DEPTH + 1)     # test piece: reaches a bead on all four ends
    cover_upper, cover_lower = back_covers()
    brackets = pi_brackets()

    parts = {
        "shell_upper": (shell_upper, "print", "body", "front"),
        "shell_lower": (shell_lower, "print", "body", "front"),
        "diffuser_upper": (white_upper, "print", "diffuser", "front"),
        "diffuser_lower": (white_lower, "print", "diffuser", "front"),
        "cover_upper": (cover_upper, "print", "body", "back"),
        "cover_lower": (cover_lower, "print", "body", "back"),
        "screen_clip_top_left": (screen_clip(CLAMP_XS[0], CLAMP_TOP_Y), "print", "body", "back"),
        "screen_clip_top_right": (screen_clip(CLAMP_XS[1], CLAMP_TOP_Y), "print", "body", "back"),
        "screen_clip_bottom_left": (screen_clip(CLAMP_XS[0], CLAMP_BOTTOM_Y), "print", "body", "back"),
        "screen_clip_bottom_right": (screen_clip(CLAMP_XS[1], CLAMP_BOTTOM_Y), "print", "body", "back"),
        "stem_splice": (stem_splice(), "print", "body", "back"),
        "audio_strap": (audio_strap(), "print", "body", "back"),
        "jack_strap": (jack_strap(), "print", "body", "back"),
        "pi_bracket_left": (brackets[0], "print", "body", "back"),
        "pi_bracket_low": (brackets[1], "print", "body", "back"),
        "pi_bracket_high": (brackets[2], "print", "body", "back"),
        "speaker_feet": (speaker_feet(), "print", "body", "back"),
        "speaker_caps": (speaker_caps(), "print", "body", "back"),
        "speaker_mounts": (speaker_mount_plate(), "plate", "body", "back"),
        "test_body_corner": (shell & box(W_TOTAL - 70, W_TOTAL + 1, H_TOTAL - 70, H_TOTAL + 1, -1, DEPTH + 1), "test", "body", "front"),
        "test_joint_upper": (shell_upper & joint, "test", "body", "front"),
        "test_joint_lower": (shell_lower & joint, "test", "body", "front"),
        "test_joint_plates": (Compound(children=[stem_splice(), Pos(SPLICE_XS[1] - SPLICE_XS[0] + 14, 0, 0) * stem_splice(SPLICE_PULL_FIRM)]), "test", "body", "back"),
        "test_joint_diffuser_upper": (white_upper & joint, "test", "diffuser", "front"),
        "test_joint_diffuser_lower": (white_lower & joint, "test", "diffuser", "front"),
        "test_screw_holes": (screw_coupon(), "test", "body", "back"),
        "test_diffuser_corner": (ring & box(W_TOTAL - 70, W_TOTAL + 1, H_TOTAL - 70, H_TOTAL + 1, -1, DEPTH + 1), "test", "diffuser", "front"),
    }

    for folder in (PRINT / "black", PRINT / "white", PRINT / "test_pieces", OUT / "step", OUT / "viewer"):
        folder.mkdir(parents=True, exist_ok=True)

    print(f"\nPrint fit on the H2C (widest part allowed: {SIGN_W:.0f} mm)")
    manifest = []
    for name, (shape, kind, material, face) in parts.items():
        bb = shape.bounding_box()
        dims = (bb.size.X, bb.size.Y, bb.size.Z)
        ok = shape.is_valid
        footprint = sorted(dims[:2])
        print(f"  {name:22s} {dims[0]:6.1f} x {dims[1]:6.1f} x {dims[2]:5.1f}  "
              f"{'fits' if footprint[1] <= SIGN_W + 0.01 else 'TOO BIG'}  valid={ok}")
        # Print files lie on the bed: the front face down for shells, the wall face down for covers.
        placed = Rot(0, 180, 0) * shape if face == "front" else shape
        low = placed.bounding_box().min
        placed = Pos(-low.X, -low.Y, -low.Z) * placed
        color = "white" if material == "diffuser" else "black"
        folder = "test_pieces" if kind == "test" else color
        if name not in ("speaker_feet", "speaker_caps"):      # these print together, as speaker_mounts
            export_stl(placed, str(PRINT / folder / f"{color.upper()}_{name}_{OPTION}.stl"), tolerance=0.02, angular_tolerance=0.15)
        if kind == "print":
            export_step(shape, str(OUT / "step" / f"{name}.step"))
            export_stl(shape, str(OUT / "viewer" / f"{name}.stl"), tolerance=0.2, angular_tolerance=0.6)
            manifest.append({"name": name, "file": f"models/{name}.stl", "kind": material, "z": face})

    stand_ins = stand_in_parts()
    routes = wire_routes()
    stand_ins["Bench zip ties"] = zip_ties(routes, True)
    stand_ins["Closing zip ties"] = zip_ties(routes, False)
    for name, shape in stand_ins.items():
        slug = name.lower().replace(" ", "_")
        export_stl(shape, str(OUT / "viewer" / f"part_{slug}.stl"), tolerance=0.15, angular_tolerance=0.6)
        manifest.append({"name": name, "file": f"models/part_{slug}.stl", "kind": "part", "z": "inside"})
    boards, chips, led_count = led_strip()
    jumpers = led_jumpers()
    export_stl(boards, str(OUT / "viewer" / "part_led_strip.stl"), tolerance=0.2, angular_tolerance=0.6)
    export_stl(chips, str(OUT / "viewer" / "part_led_chips.stl"), tolerance=0.2, angular_tolerance=0.6)
    manifest.append({"name": "LED strip", "file": "models/part_led_strip.stl", "kind": "led", "z": "inside"})
    manifest.append({"name": "LED chips", "file": "models/part_led_chips.stl", "kind": "led", "z": "inside"})
    print(f"\nLED strip: {led_count} LEDs in {len(jumpers) + 1} sections, {len(jumpers)} corner joints")
    assembled = Compound(children=[v[0] for v in parts.values() if v[1] == "print"])
    export_step(assembled, str(OUT / "step" / "block_p_assembly.step"))
    export_stl(assembled, str(OUT / "block_p_assembly_preview.stl"), tolerance=0.1, angular_tolerance=0.4)
    clean = [{k: v for k, v in r.items() if k != "center"} for r in routes + jumpers]
    data = {"parts": manifest, "wires": clean, "size": [W_TOTAL, H_TOTAL, DEPTH],
            "picture": [SCREEN_X, SCREEN_Y, DEPTH - FRONT + 0.05, PICTURE_W, PICTURE_H]}
    (OUT / "viewer" / "manifest.json").write_text(json.dumps(data, indent=1), encoding="utf-8")

    print("\nCollision check (0 is clean)")
    printed = {k: v[0] for k, v in parts.items() if v[1] == "print"}
    problems = 0
    names = list(stand_ins)
    for i, name in enumerate(names):
        for other in names[i + 1:]:
            volume = overlap(stand_ins[name], stand_ins[other])
            if volume > 0.5:
                print(f"  {name} hits {other}: {volume:.0f} mm3")
                problems += 1
        for part, shape in printed.items():
            volume = overlap(stand_ins[name], shape)
            if volume > 0.5:
                print(f"  {name} hits {part}: {volume:.0f} mm3")
                problems += 1
    keys = list(printed)
    for i, part in enumerate(keys):
        for other in keys[i + 1:]:
            volume = overlap(printed[part], printed[other])
            if volume > 0.5:
                print(f"  {part} hits {other}: {volume:.0f} mm3")
                problems += 1
    print(f"  {problems} collisions")

    print("\nVent check")
    vent_report()

    above = H_TOTAL - LED_STEP - (SCREEN_Y + WINDOW_H / 2)
    below = SCREEN_Y - WINDOW_H / 2 - (BAND_Y + LED_STEP)
    side = SCREEN_X - WINDOW_W / 2 - (STEM_X0 + LED_STEP)
    stem = STEM_X1 - STEM_X0 - 2 * LED_STEP
    base_h = FOOT_H - 2 * LED_STEP
    base_w = FOOT_W - 2 * LED_STEP
    block = H_TOTAL - SERIF_Y - 2 * LED_STEP
    print(f"\nFormation check, one person = {PERSON:.2f} mm of black")
    rows = (("Stem width", stem, 3), ("Base height", base_h, 3), ("Base width", base_w, 7), ("Top-left block height", block, 3),
            ("Top-left block past stem", STEM_X0, 2), ("Base past stem, left", STEM_X0, 2), ("Base past stem, right", FOOT_W - STEM_X1, 2),
            ("Above screen", above, 3), ("Below screen", below, 3), ("Left of screen", side, 3),
            ("Right of screen", W_TOTAL - LED_STEP - (SCREEN_X + WINDOW_W / 2), 3))
    for name, value, people in rows:
        print(f"  {name:26s} {value:6.1f} mm = {value / PERSON:4.2f} people  {'ok' if abs(value / PERSON - people) < 0.01 else 'DOES NOT MATCH'}")


    print("\nLED channel and diffuser check")
    channel_report()

    print("\nStem joint check")
    joint_report(shell_lower, shell_upper, white_lower, white_upper)

    print("\nScrew joint check")
    screw_report()

    print("\nFront face check")
    front_face_check(printed["shell_upper"], printed["shell_lower"])

    print("\nBend radius check")
    bend_report(routes + jumpers)

    print("\nZip-tie clip check")
    clip_report(routes)

    print("\nWire route check")
    wire_check(routes, stand_ins, printed)

    print("\nSmallest gaps between parts that should not touch")
    clearance_report(stand_ins, printed)

    total = sum(shape.volume for shape, kind, _, _ in parts.values() if kind == "print") * 1.24 / 1000
    print(f"\nPrinted volume at 100% infill: about {total:.0f} g of PLA")


if __name__ == "__main__":
    main()
