# Block P Print List

These are the 315 mm wide parts from December 23, 2026. Don't mix them with older files, which were 322.7 mm wide and too big for the printer.

## Which folder

- `Option A`: **the chosen version. Print these.** Every filename ends in `_A`.
- `Option B`: an unused backup shape. The same 20 files, ending in `_B`.

Don't mix the two.

The codes below (P1 to P18) match the 3D model on the Block P Sign page. Click a part there to see its code. The printed parts themselves aren't marked. The upper shell, upper cover, upper diffuser, two bottom screen clips and body corner test piece are different shapes in A and B. The other parts are identical. The tables below use the Option A names.

Drag the STL files into Bambu Studio. They're already laid flat, and each filename starts with its filament color.

The model still uses estimated sizes for several parts, so print the test pieces first and wait to print the full sign until your parts are measured.

The diffuser snaps on without glue since December 23, 2026. That changed both shells, both diffusers and both corner test pieces, so print the two corners again. Older diffusers and shells don't fit the new ones.

`BLACK_cover_upper_A` changed on January 2, 2027, and can print now. Don't use a copy from before that. It fits the Pi case, converter and level shifter board John measured with calipers. The converter gets longer corner stops and a groove for one zip tie, and the USB dongle gets stops under it. The 3 Pi brackets lost a leftover second hole from the old N300 case. Brackets printed before still fit, and their smaller hole stays empty. `BLACK_cover_lower_A` changed on January 2, 2027, and can print now. Don't use a copy from before that. Its pocket fits the DC jack John has, which measures 38 mm long, 14.5 mm wide and 12.3 mm high in photos, to within about 0.7 mm. The cover no longer comes with spacers, and the jack strap did not change. Put foam tape under the strap if the jack is loose. The plug hole in `BLACK_shell_lower_A` grew from 11 to 12 mm and moved 0.35 mm. Nothing else changed then. Option B's upper cover was not updated.

Every screw hole is 2.8 mm since December 24, 2026. That changed 6 files: `BLACK_shell_upper`, `BLACK_shell_lower`, `BLACK_cover_upper`, `BLACK_cover_lower`, `BLACK_speaker_mounts` and `BLACK_test_body_corner`. A body corner printed on December 23 with the snap-on rim is still good for testing the diffuser. All other parts are the same as before.

The three white files changed again on December 24, 2026, to close the gap at the front face: `WHITE_diffuser_upper`, `WHITE_diffuser_lower` and `WHITE_test_diffuser_corner`. The black parts did not change for this.

Before printing the upper shell, print `BLACK_speaker_mounts_A.stl` and try a foot and cap on a speaker's corner tab. They should drop into the corner without force.

The 4 screen clips changed on December 23, 2026. The right ones are 33 x 22 x 8 mm. Older 33 x 16 mm clips are too short to hold the screen.

**The stem seam moved (January 2, 2027).** It is now in line with the bottom of the P, 21 mm higher, with a hidden lip, a centering wedge and a sloped white overlap. The printed test joint worked. That changed five files: `BLACK_shell_upper`, `BLACK_shell_lower`, `BLACK_stem_splice`, `WHITE_diffuser_upper` and `WHITE_diffuser_lower`. **Print those again, even if you printed them before.** Old and new ones don't fit together. The square-cornered plate from the test joint is the new stem splice, so it can go in the sign. The diffuser also has a snap bead 12 mm from all four ends at the seam. On the right side the nearest bead used to be 26 mm away. No other part changed. Option B's files still have the old seam.

Measure the plastic grip on the power cord's plug before printing `BLACK_shell_lower`. It has to fit through the 12 mm hole.

## Print first: `test_pieces`

| File | Filament |
|---|---|
| `BLACK_test_body_corner_A.stl` | Black. Needs supports under the ledge and the channel floor, like the shells |
| `WHITE_test_diffuser_corner_A.stl` | Translucent white. No supports. Slide the two T-shaped keys into their slots, then press until the beads click |
| `BLACK_test_joint_lower_A.stl`, `BLACK_test_joint_upper_A.stl` | Black. A short piece of the stem with the new joint. Done: it fits. No need to print it again |
| `BLACK_test_joint_plates_A.stl` | Black. Two joining plates, no supports. The square-cornered one is the final stem splice. The one with a clipped corner pulls harder |
| `WHITE_test_joint_diffuser_lower_A.stl`, `WHITE_test_joint_diffuser_upper_A.stl` | Translucent white. Two strips in each file, no supports. Done, no need to print them again |
| `BLACK_test_screw_holes_A.stl` | Black. Its three holes are 2.6, 2.7 and 2.8 mm, left to right. Done: 2.8 mm fits best, and the parts now use it. No need to print it again |

## Black filament: `black`

| Code | File | Qty | What it is | Notes |
|---|---|---:|---|---|
| P1 | `BLACK_shell_upper_A.stl` | 1 | Top of the sign | Try the speaker mounts first, see above. Left nozzle only. Use a smooth plate for a smooth face |
| P2 | `BLACK_shell_lower_A.stl` | 1 | Lower stem and foot | Use a smooth plate for a smooth face |
| P5 | `BLACK_cover_upper_A.stl` | 1 | Back cover, upper | Left nozzle only |
| P6 | `BLACK_cover_lower_A.stl` | 1 | Back cover, lower | |
| P11, P12 | `BLACK_speaker_mounts_A.stl` | 1 | 4 speaker feet and 4 caps, in one file | They stand upright and need no supports |
| P7 | `BLACK_screen_clip_top_left_A.stl` | 1 | Screen clip | |
| P8 | `BLACK_screen_clip_top_right_A.stl` | 1 | Screen clip | |
| P9 | `BLACK_screen_clip_bottom_left_A.stl` | 1 | Screen clip | |
| P10 | `BLACK_screen_clip_bottom_right_A.stl` | 1 | Screen clip | |
| P13 | `BLACK_stem_splice_A.stl` | 1 | Joins the two shell sections | |
| P14 | `BLACK_audio_strap_A.stl` | 1 | Holds the USB audio dongle | |
| P15 | `BLACK_jack_strap_A.stl` | 1 | Holds the DC jack on the lower cover | |
| P16 | `BLACK_pi_bracket_left_A.stl` | 1 | Pi case bracket | |
| P17 | `BLACK_pi_bracket_low_A.stl` | 1 | Pi case bracket | |
| P18 | `BLACK_pi_bracket_high_A.stl` | 1 | Pi case bracket | |

## Translucent white filament: `white`

| Code | File | Qty | What it is | Notes |
|---|---|---:|---|---|
| P3 | `WHITE_diffuser_upper_A.stl` | 1 | Glowing outline, upper | Left nozzle only. No supports |
| P4 | `WHITE_diffuser_lower_A.stl` | 1 | Glowing outline, lower | No supports |
