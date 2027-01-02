# Block P Sign: Bill of Materials

For the locked Block P shape with the 8" screen: about 14.8 x 12.4 x 2.2 in, black print, a 5 mm FCOB WS2812B strip at 160 LEDs/m (200 LEDs, about 1.3 m in 12 sections).

Only the screen's details come from the maker. Other details are seller listings, so check each listing before buying.

## Buy

| Part | Spec | Notes |
|---|---|---|
| [Waveshare 8DP-CAPLCD 8" screen](https://www.amazon.com/dp/B0BPMCTQQ8) | 1280 x 800 HDMI | Includes HDMI, USB, micro-HDMI adapter and spacers |
| [Meiyue 12V 5A adapter](https://www.amazon.com/dp/B0BPSQ84TT) | 60W, 5.5 x 2.1 mm plug | About 5 ft cord. Check it is center positive |
| Female DC jack with screw terminal | 5.5 x 2.1 mm, 2-way screw terminal | Often included with 12V adapters; buy a pack if yours wasn't. It sits in a pocket on the lower cover under a printed strap, and the cord plugs in through the bottom of the foot. The pocket fits the jack John has, measured from photos on January 2, 2027: 38 mm long, 14.5 mm wide and 12.3 mm high, with a round 9.9 mm nose |
| [uxcell 12V to 5V converter, 10A 50W](https://www.amazon.com/dp/B01ENT1PPM) | 12V/24V in, fixed 5V 10A out, potted, 64 x 57 x 22 mm | John has it: 63.95 x 57.89 x 21.73 mm by calipers. The back cover fits this exact one. Its red wire is 12V in and its yellow wire is 5V out. Assume no reverse-polarity protection, so confirm the adapter is center positive before connecting |
| [Vovucai USB-C power leads, 5 pack](https://www.amazon.com/dp/B0F31YX6XX) | 22 AWG, 5V 3A | Uses 2. Cut to about 30 cm |
| [SN74AHCT125N, 5 pack](https://www.amazon.com/dp/B08FHD994N) | 3.3V to 5V level shifter | Skip if you have one |
| [chenyang flat HDMI to micro-HDMI cable](https://www.amazon.com/dp/B01367WEI4) | 0.2 m, straight plugs at both ends | The CAD uses straight plugs at both ends. If the listing offers angled versions, pick the straight one |
| USB-A to side-angle USB-C cable | About 1 ft, straight USB-A, side-angle USB-C, must carry data | For touch. A side-angle plug turns the cable flat along the screen board. The CAD route is 259 mm between the plugs, so 6 in is too short |
| [Geekworm P122 armor case](https://www.amazon.com/dp/B07VD568FB) | Aluminum, no fan, for Pi 4. 56.49 mm wide and 23.97 mm thick by calipers | Cools the Pi with no fan. Its own 4 screws hold it together, and the printed brackets hold it to the back cover. A metal case can weaken Wi-Fi, so test it before closing the sign |
| [Glvaner M3 x 10 mm self-tapping screws, 100 pack](https://www.amazon.com/dp/B09NPL4P9W) | 304 stainless steel, pan washer head | Uses 50 |
| [PATIKIL perfboard, 24 pack](https://www.amazon.com/dp/B0CBPRBRTT) | 1.2 x 1.2 in | Holds the level shifter |
| [eSUN Lithophane White PLA+, 1 kg](https://www.amazon.com/dp/B0D7PZS1VV) | LED diffuser | Translucent white. Test with your strip first |
| [FCOB WS2812B strip, 6.56 ft](https://www.amazon.com/dp/B0FL7GKGVM) | 5V, 160 LEDs/m, 5 mm wide | The sign's LED outline: 200 LEDs, about 1.3 m. Check where its cut marks are: the CAD assumes every LED (6.25 mm), but BTF-Lighting's version of this strip is cut every 2 LEDs (12.5 mm), which would make it 192 LEDs |

## Optional

| Part | Spec | Notes |
|---|---|---|
| [YUNPICAR fuse holders, 2 pack](https://www.amazon.com/dp/B09539L14T) | 18 AWG, with 5A mini blade fuses | LED branch, recommended |
| [Fancasee DC extension cord](https://www.amazon.com/dp/B09SZ88S1Y) | 6 ft, 18 AWG, 5.5 x 2.1 mm | If the 5 ft cord falls short. Check that it is rated for 3A or more |

## Small hardware

Needed for the current CAD model, if you don't already have them.

- 8 small zip ties, 3.6 mm wide or narrower, for the wire clips
- 1 zip tie for the converter, 10 in or longer and up to 4.8 mm wide, or two or three small ones joined
- 2 wall screws with heads under 9 mm and shafts under 5 mm
- 4 stick-on rubber bumpers, about 8 mm tall
- Thin foam tape. The diffuser snaps on, so it needs no glue
- Stranded 26 AWG wire for 33 corner jumpers (28 AWG for the one tight corner), and 22 AWG red and black for the level shifter's 5V

## Already owned

Raspberry Pi 4B, microSD card, Waveshare USB to Audio dongle and its short USB extension cable, QCCAN 8 ohm 5W speakers (about 100 x 45 x 21 mm, holes 92 x 36 mm, mounted under the screen firing down), wire, heat shrink, resistor, capacitor, multimeter, black filament, soldering gear and a Bambu printer.
