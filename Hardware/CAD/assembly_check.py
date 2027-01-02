"""
    Filename: assembly_check.py
    Description:
        Simulates the build order. Each part slides in along its real path, and the check
        reports the first thing it hits. Also lists cables that cross between the front
        shell and the back cover, because those must be connected before the cover closes.
"""

import block_p as b
from build123d import Pos


def hits(part, installed, step_axis, travel):
    found = {}
    for d in range(5, travel + 1, 5):
        moved = Pos(*[v * d for v in step_axis]) * part
        box_a = moved.bounding_box()
        for name, shape in installed.items():
            box_b = shape.bounding_box()
            if box_a.max.X < box_b.min.X or box_a.min.X > box_b.max.X or box_a.max.Y < box_b.min.Y or box_a.min.Y > box_b.max.Y or box_a.max.Z < box_b.min.Z or box_a.min.Z > box_b.max.Z:
                continue
            volume = b.overlap(moved, shape)
            if volume > 1:
                found.setdefault(name, (d, volume))
    return found


def with_feet(i, speaker):
    """The feet and caps go on the rear tabs first, then the speaker slides in as one piece."""
    xs = [x for x, _ in b.SPK_FEET[2 * i:2 * i + 2]]
    return b.union([speaker, *[f(x) for x in xs for f in (b.speaker_foot, b.speaker_cap)]])


def main():
    shell = b.union(list(b.split_shell(b.front_shell())))
    ring = b.union(list(b.split_diffuser(b.diffuser(beads=False))))
    upper, lower = b.back_covers()
    brackets = b.pi_brackets()
    parts = b.stand_in_parts()
    installed = {"shell": shell}
    BACK = (0, 0, -1)
    steps = [
        ("Stem splice, from the back", b.stem_splice(), BACK, 60),
        ("Left speaker with its feet, from the back", with_feet(0, parts["Speaker left"]), BACK, 60),
        ("Right speaker with its feet, from the back", with_feet(1, parts["Speaker right"]), BACK, 60),
        ("Screen, from the back", b.union([parts["Screen"], parts["Screen board"], parts["Screen ports"]]), BACK, 70),
        ("Screen clips, from the back", b.union([b.screen_clip(x, y) for x in b.CLAMP_XS for y in (b.CLAMP_TOP_Y, b.CLAMP_BOTTOM_Y)]), BACK, 60),
    ]
    print("Part paths")
    for name, part, axis, travel in steps:
        result = hits(part, installed, axis, travel)
        print(f"  {name}: {'clear' if not result else result}")
        installed[name] = part
    print(f"  Diffuser without its snap beads, from the front: {'clear' if not hits(ring, {'shell': shell}, (0, 0, 1), 30) else 'blocked'}")
    # The halves go on one at a time, the lower one first. Its end at the seam must leave room for the upper one
    white_lower, white_upper = b.split_diffuser(b.diffuser(beads=False))
    for name, half, others in (("Lower", white_lower, {"shell": shell}), ("Upper", white_upper, {"shell": shell, "lower diffuser": white_lower})):
        print(f"  {name} diffuser on its own, from the front: {hits(half, others, (0, 0, 1), 30) or 'clear'}")
    # The beads must miss the shell once seated, and catch it as soon as the diffuser lifts or shifts
    full = b.union(list(b.split_diffuser(b.diffuser())))
    seated = b.overlap(full, shell)
    lifted = [b.overlap(Pos(0, 0, d) * full, shell) for d in (0.2, 1, 3)]
    free = b.overlap(Pos(0, 0, b.LIP) * full, shell)
    shifted = [b.overlap(Pos(x, y, 0) * ring, shell) for x, y in ((0.3, 0), (-0.3, 0), (0, 0.3), (0, -0.3))]
    print(f"  Diffuser snapped on: {'clear' if seated < 0.5 else 'HITS'}, {'held' if min(lifted) > 5 else 'NOT HELD'} against pulling, "
          f"{'held' if min(shifted) > 5 else 'NOT HELD'} sideways, {'free' if free < 0.5 else 'STUCK'} once lifted {b.LIP:.0f} mm")

    tray = b.union([upper, *brackets, parts["Pi case bottom"], parts["Pi case top"], parts["Pi connectors"], parts["Cable plugs"],
                    parts["Converter"], parts["USB audio dongle"], parts["Level shifter board"], parts["Level shifter parts"]])
    print(f"  Upper cover with electronics, closing: {hits(tray, installed, BACK, 60) or 'clear'}")
    # The DC jack rides on the lower cover in its pocket, under its strap, and its opening lines up
    # with the hole in the bottom of the foot as the cover closes.
    lower_tray = b.union([lower, parts["Power jack"], b.jack_strap()])
    print(f"  Lower cover with the DC jack, closing: {hits(lower_tray, installed, BACK, 60) or 'clear'}")

    print("\nCables crossing between the shell and the cover")
    for r in b.wire_routes():
        print(f"  {r['name']:30s} {r['length']:4d} mm")


if __name__ == "__main__":
    main()
