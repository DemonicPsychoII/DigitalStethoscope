# Main board revision B: finishing the routing by hand in Altium Designer

## File

Open `Product/hardware/altium/DigitalStethoscope.PrjPcb` on branch `product/pcb-rev-b-round-2` and
route in `DigitalStethoscope.PcbDoc`. It is built from the KiCad board
`Product/hardware/kicad/DigitalStethoscope.kicad_pcb`, which is the reference for the release and every
check. Your copper goes back onto that board afterwards (last section).

The board holds the best Freerouting result. It passes KiCad DRC without any copper error and has
26 open connections, shown as ratsnest lines. The copper laid by construction is locked; leave it as it
is:

- the converter loop of U5 with its top-layer pours;
- the 0.25 mm neck-downs from the fine-pitch supply pins;
- the USB pair on the top layer from J2 to U2;
- the long signals on L3 (MID1) and their ground vias.

Altium's online DRC checks only clearance, width, via, short circuit, un-routed net, hole, annular
ring, hole-to-hole and board outline. Silkscreen is left out; `silkscreen.py` lays it out afterwards.

Coordinates are board coordinates (u, v) in mm from the lower left board corner; in KiCad u = x − 100,
v = 100 − y.

## Open connections

| Cluster | Net | From (u, v) | To (u, v) | Layer |
|---|---|---|---|---|
| 1 Charger U3 | VSYS | U3.1 neck end (15.70, 25.50) | VSYS via (15.16, 26.25) | Top, piece under 1 mm |
| | VBAT | U3.2 neck end (16.10, 25.50) | VBAT on MID1 (18.60, 29.88) | via, then MID1 or Bottom, 0.5 mm |
| 2 Fuel gauge U4 | I2C_CLOCK | U4.7 (12.15, 19.54) | R24.2 (34.66, 25.60) | via beside the pin, Bottom |
| | I2C_DATA | U4.8 (11.65, 19.54) | Bottom track (35.44, 9.32) | via beside the pin, Bottom or MID1 |
| | FUEL_GAUGE_ALERT | R7.1 track (14.90, 18.09) | U16.3 (54.94, 18.79) | Bottom or MID1 |
| | VBAT_PROTECTED | Q3.2 (9.83, 15.93) | JP1.1 (12.21, 11.59) | Top or Bottom, 0.5 mm |
| 3 Cell temperature and protection | BATTERY_TEMPERATURE_NTC | R40.2 (40.81, 12.64) | JP4.2 (52.47, 19.11) | Bottom |
| | CELL_REVERSED | Q7.3 (36.95, 11.59) | R74.2 (57.46, 8.30) | via beside each pad, Bottom or MID1 |
| | CHARGE_TEMPERATURE_OK | D7.3 (53.05, 7.36) | Bottom track (54.02, 7.61) | via beside the pad |
| | CHARGE_HOT_SET | MID1 track (52.78, 7.08) | Bottom track (52.78, 7.00) | via MID1–Bottom clear of D7 and R74, or a detour on MID1 |
| 4 DAC U7 | 1V8 | C16.1 (48.87, 13.18) | C17.1 (51.94, 15.72) | Top, 0.25 mm |
| | 1V8 | MID1 track (49.33, 7.63) | C16.1 (48.87, 13.18) | via, Top |
| | DAC_WORD_CLOCK | U7.6 (48.80, 14.43) | TP17 (92.00, 11.50, bottom side) | MID1 beside DAC_BIT_CLOCK |
| | DAC_WORD_CLOCK | TP17 (92.00, 11.50) | U1.34 (105.18, 9.25) | Bottom |
| | DAC_DATA | U7.5 (48.30, 14.43) | Bottom track (87.48, 18.40) | MID1 beside DAC_BIT_CLOCK |
| | HEADPHONE_LEFT_DRIVER | U7.27 (45.55, 17.68) | C24.1 (22.25, 12.40) | Top, 0.25 mm |
| | HEADPHONE_DETECT | MID1 track end (52.21, 10.58) | Bottom track end (52.21, 10.58) | via MID1–Bottom clear of D7 and R74, or a detour |
| 5 Microphone island | GND | U10.3 (68.01, 18.00) | R71.2 (65.11, 20.40) | GND via to L2 |
| | GND | track (63.90, 19.20) | track (64.27, 15.88) | GND via to L2 |
| | 1V8_MICROPHONE | Bottom track (66.91, 11.98) | Top track (64.43, 11.92) | via |
| | 1V8_MICROPHONE | C37.1 (68.40, 23.02) | U15.14 (69.27, 23.70) | Top, 0.25 mm |
| | 1V8_MICROPHONE | track (71.85, 22.78) | U15.14 (69.27, 23.70) | Top, 0.25 mm |
| | MICROPHONE_CHANNEL_SELECT | R71.1 (64.09, 20.40) | U10.2 (66.05, 17.10) | Top |
| 6 Expander | EXPANDER_INTERRUPT | U16.22 (56.70, 20.57) | R58.2 (57.88, 24.02) | Top |
| | EXPANDER_INTERRUPT | R58.2 (57.88, 24.02) | TP40 (77.00, 29.00, bottom side) | Bottom |
| 7 Ground | GND | U17.2 (40.98, 22.92) | track (40.24, 23.46) | GND via to L2 |

Copper to correct while you are there; `plane_checks.py` reports it:

| Place (u, v) | Finding | Correction |
|---|---|---|
| U3.1 and U3.2 necks, from (15.70, 26.55) and (16.10, 26.55) | 1.05 mm long, 0.25 mm wide | shorten to under 1 mm from the pad, or join the 0.5 mm copper within 1 mm |
| J2.B4 VBUS neck from (7.49, 21.25) | 1.38 mm long, 0.25 mm wide | as above; USB_CC2 runs beside it |
| 3V3 on Top from (36.74, 33.86) to (33.19, 33.86) | 3.55 mm long | via into the L5 3V3 region within 2 mm of the pad |

Altium's DRC on the hand-over board reports, besides the 27 un-routed nets and the two net-tie notes for
the solder jumpers JP1 to JP4:

| Place (u, v) | Finding | Note |
|---|---|---|
| U3.1 and U3.2 necks at (15.70, 25.50…26.55) and (16.10, 25.50…26.55) | Supply clearance 0.15 mm | KiCad's fine-pitch rule covers copper inside U3's courtyard; Altium's covers U3's own objects only. Rerouting cluster 1 removes it. |
| Top track (69.33, 23.36) to (71.10, 23.36) at U15 | 0.15 mm on a Power-class net | Altium holds the class width as minimum; widen to 0.25 mm where the 0.4 mm pitch allows. |
| two vias at the board edge | edge clearance | one 0.2997 mm from the edge; one GND via 0.35 mm from the edge inside the VSYS split that Altium reports as a collision |

Two long-signal vias have their nearest ground via more than 3 mm away: STATUS_BLUE at (6.90, 15.80),
3.38 mm, and STATUS_GREEN at (93.80, 13.95), 3.10 mm. A ground via within 3 mm of each settles it;
`finish.py` also adds stitching vias.

## Rules

| Item | Rule |
|---|---|
| Layers | Route on Top (L1), MID1 (L3) and Bottom (L6). L2 and L4 are the ground planes and L5 the power plane (3V3 with the VSYS region); they take no tracks. |
| MID1 keep-outs | No track in the areas under the converter (u 28.5…34.6, v 26.5…30.2), the microphone (u 64.5…69.0, v 16.3…19.7) and the DAC outputs (u 44.5…47.0, v 14.0…20.0); vias may pass. |
| Hole keep-outs | No copper and no via within Ø8.0 mm of H2–H5 and Ø4.9 mm of the display screws H6–H9 on every layer; Ø7.4 mm of H1 on Top and Bottom; Ø2.6 mm around each fiducial on Top. |
| Widths | Default 0.15 mm, Power and Audio 0.25 mm, USB 0.30 mm, Supply 0.5 mm (VBUS, VBAT, VSYS, VBAT_PROTECTED, CELL_POSITIVE, 3V3_CONVERTER, switch nodes). A narrower Supply piece is allowed only under 1 mm long and ending on its pad. |
| Clearance | 0.15 mm, Supply 0.2 mm, 0.1 mm for copper inside the courtyards of U3, U4, U5 and J2, 0.15 mm at the pads of U15; 0.3 mm to the board edge, 0.2 mm to holes. |
| Vias | 0.6/0.3 mm through vias, 0.25 mm hole to hole. A new via on a long signal (DAC, display, UART, status, BOOT) gets a GND via within 1.2 mm, at most 3 mm. |
| 3V3 and VSYS | 3V3 pins reach the L5 3V3 region by a via within 2 mm. VSYS pins inside the VSYS region (u 14.5…33.4, v 20.5…37.0) reach it by via; outside it they run as 0.5 mm tracks. |
| Parts | Do not move parts; `decoupling_checks.py` holds each capacitor within 2.5 mm of its pin (5 mm at the module). |

## Back to KiCad and every check

Save the PcbDoc and close Altium. Then, from `Product/hardware/kicad/generator`:

```sh
"$LOCALAPPDATA/Programs/KiCad/9.0/bin/python.exe" altium_copper_import.py
```

It first compares the part placement of the PcbDoc with the KiCad board; if any part moved, rotated or
changed side, it stops with the list and changes nothing. Otherwise the PcbDoc's tracks and vias replace
the KiCad board's: new copper is added and copper you ripped up is removed, while tracks Altium only split
or merged stay as they are and the zones are left alone. Removed constructed copper (locked copper and the
USB pair) is printed as a FINDING, apart from the agreed corrections at U3, J2.B4 and the 3V3 top track.
It then fills the zones, saves, and runs KiCad DRC with schematic parity and `board_checks.py` (angles,
hole insulation, display zones, planes, decoupling), printing only the findings your copper adds. Zero unconnected items and no new copper finding mean the board is closed.
The finishing step, the release and the housing fit check then run from the KiCad board, as in
`Product/hardware/README.md`.

## Routing record

Freerouting 2.6, optimiser off, segments of 30 passes; within a segment Freerouting tries six
alternative strategies after stagnation.

| Run | Start | Segments: open after each | Result |
|---|---|---|---|
| 1 | constructed copper (converter, necks, USB pair, long signals) | 38, 24, 22, 22 | stopped by the no-improvement rule after 4 h 44 min; best 22 |
| 2 | as run 1, plus the 22 hard nets laid by construction | 59, then the second segment hung in its first pass for 1 h 47 min | best 59 |
| 3 | run 1's board after the reversed-cell protection (Q7, R73 to R75, D7, D8) was placed and the 11 tracks and vias in its way ripped up | 26 | one segment; best 26 |

Laying the hard nets first took the space the router needed for the charger, expander and microphone
nets (VBUS, CHARGE_ENABLE, the 1.8 V translator lines), so the hand-over board is the best state of
run 1. Its router errors were corrected by rule: fiducial keep-outs (FID3 moved 0.8 mm to keep its
field free of U6's 1V8 copper), the six pin entries widened to 0.15 mm, and neck-downs longer than
0.95 mm split and widened where the clearance allows.

The protection parts went to free spots by the board's placement rules (courtyards clear, pads 0.2 mm
from foreign copper, no SOT-23 under the display's low-height strips): Q7 (36.95, 10.45), R73
(38.65, 7.70), R74 (56.95, 8.30), R75 (10.10, 11.70), D7 (53.05, 8.60), D8 (17.10, 32.30). There is no
room for Q7 beside Q3, so R75 sits at the cell input and CELL_REVERSED_EMITTER runs to Q7. The value
changes of C5, R20, R50 and R51 keep their footprints. Run 3 restored the routes it could; the four
connections of the new parts it left open (CELL_REVERSED, CHARGE_TEMPERATURE_OK, CHARGE_HOT_SET,
HEADPHONE_DETECT) also have no path for `repair_routes.py`.
