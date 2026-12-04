# Main board revision B: finishing the routing by hand

Starting point: `Product/hardware/kicad/DigitalStethoscope.kicad_pcb` on `product/pcb-rev-b-round-2`,
the best state of the Freerouting run (series and open list below). The copper laid by construction
passes DRC on its own; it is locked and stays as it is:

- converter loop of U5 with its F.Cu pours (VSYS, 3V3_CONVERTER, BUCK_SWITCH_INPUT, BUCK_SWITCH_OUTPUT);
- 0.25 mm neck-downs from the fine-pitch supply pins (U3, U4, J2 and the passives);
- the USB pair on F.Cu from J2 to U2 (0.2/0.2 mm, length-matched);
- the long signals on In2 (L3) and their ground return vias.

Coordinates are board coordinates (u, v) in mm: u = x − 100, v = 100 − y in KiCad.

## Open connections

Freerouting 2.6, optimiser off, segments of 30 passes from the constructed copper. Within a segment,
Freerouting tries six alternative strategies after stagnation; the lowest count per segment:

| Segment | Router passes | Open after the segment |
|---|---|---|
| 1 | 30 | 38 (pass 1: 99) |
| 2 | 138 | 24 |
| 3 | 163 | 22 (best) |
| 4 | 144 | 22, no improvement: run stopped after 4 h 44 min |

22 open connections in seven clusters:

| Cluster | Net | From (u, v) | To (u, v) | Layer to use |
|---|---|---|---|---|
| 1 Charger U3 | VSYS | U3.1 stub (15.70, 26.55) | VSYS via (15.16, 26.25) | F.Cu, piece under 1 mm |
| | VBAT | U3.2 stub (16.10, 26.55) | VBAT track on In2 (18.60, 29.88) | F.Cu 0.5 mm to a via, In2 |
| 2 Fuel gauge U4 | I2C_CLOCK | U4.7 (12.15, 19.54) | track (34.66, 25.60) | via beside the pin, B.Cu |
| | I2C_DATA | U4.8 (11.65, 19.54) | B.Cu track (35.44, 9.32) | via beside the pin, B.Cu |
| | FUEL_GAUGE_ALERT | stub (14.90, 18.09) | U16.3 (54.94, 18.79) | B.Cu or In2 |
| | VBAT_PROTECTED | Q3.2 (9.83, 15.93) | JP1.1 (12.21, 11.59) | F.Cu or B.Cu, 0.5 mm |
| 3 Cell temperature | BATTERY_TEMPERATURE_NTC | R40.2 (40.81, 12.64) | JP4.2 (52.47, 19.11) | B.Cu |
| 4 DAC U7 | 1V8 | track (48.87, 13.18) | C17.1 (51.94, 15.72) | F.Cu, 0.25 mm |
| | 1V8 | In2 track (51.28, 5.68) | track (48.87, 13.18) | via, F.Cu |
| | DAC_WORD_CLOCK | U7.6 (48.80, 14.43) | TP17 (92.00, 11.50, bottom) | In2 beside DAC_BIT_CLOCK |
| | DAC_WORD_CLOCK | TP17 (92.00, 11.50, bottom) | U1.34 (105.18, 9.25) | B.Cu |
| | DAC_DATA | U7.5 (48.30, 14.43) | B.Cu track (87.48, 18.40) | In2 beside DAC_BIT_CLOCK |
| | HEADPHONE_LEFT_DRIVER | U7.27 (45.55, 17.68) | F.Cu track (22.25, 12.40) | F.Cu or B.Cu, 0.25 mm |
| 5 Microphone island | GND | U10.3 (68.01, 18.00) | track (65.10, 20.40) | GND via to In1 |
| | GND | track (63.90, 19.20) | track (64.27, 15.88) | GND via to In1 |
| | 1V8_MICROPHONE | B.Cu track (66.91, 11.98) | F.Cu track (64.43, 11.92) | via |
| | 1V8_MICROPHONE | C37.1 (68.40, 23.02) | U15.14 (69.27, 23.70) | F.Cu, 0.25 mm |
| | 1V8_MICROPHONE | track (71.85, 22.78) | U15.14 (69.27, 23.70) | F.Cu, 0.25 mm |
| | MICROPHONE_CHANNEL_SELECT | R71.1 (64.09, 20.40) | U10.2 (66.05, 17.10) | F.Cu |
| 6 Expander | EXPANDER_INTERRUPT | U16.22 (56.70, 20.57) | R58.2 (57.88, 24.02) | F.Cu |
| | EXPANDER_INTERRUPT | R58.2 (57.88, 24.02) | TP40 (77.00, 29.00, bottom) | B.Cu |
| 7 Display supply U17 | GND | U17.2 (40.98, 22.92) | track (40.24, 23.46) | GND via to In1 |

DAC_WORD_CLOCK and DAC_DATA run from U1 to U7 like DAC_BIT_CLOCK and DAC_MASTER_CLOCK, which lie on
In2; adding both nets to `LONG_SIGNALS` in `design.py` lays them on In2 by construction in the next
run instead.

DRC of the best state, besides the open connections and the silkscreen that `silkscreen.py` lays out:

| Error | Place (u, v) | Correction |
|---|---|---|
| clearance and solder-mask bridge | GND via (9.49, 1.50) beside fiducial FID1 (8.20, 1.40) | move the via outside the fiducial's clearance |
| track width 0.112 mm < 0.15 mm | USB_CC2 (9.09, 20.86) and (9.03, 20.86) | widen the pin entry to 0.15 mm |
| track width 0.112 mm < 0.15 mm | CHARGER_STATUS (16.57, 26.48), CHARGER_FAULT (16.17, 28.72) | widen to 0.15 mm or enter U3 straight |
| track width 0.112 mm < 0.15 mm | DISPLAY_CLOCK_MCU (94.02, 17.93) and (94.02, 18.03) | widen the pin entry to 0.15 mm |

Two long-signal vias have no ground via within 3 mm before `finish.py` adds its stitching vias:
STATUS_BLUE at (6.90, 15.80), 3.38 mm, and STATUS_GREEN at (93.80, 13.95), 3.10 mm.

## Rules for the added copper

| Item | Rule |
|---|---|
| Signal layers | F.Cu (L1), In2.Cu (L3), B.Cu (L6). No tracks on In1 and In3 (ground planes) or In4 (VSYS and 3V3 regions); `plane_checks.py` fails on any track there. |
| In2 | Tracks stay out of the rule areas under the converter (u 28.5…34.6, v 26.5…30.2), the microphone (u 64.5…69.0, v 16.3…19.7) and the DAC outputs (u 44.5…47.0, v 14.0…20.0); vias may pass through them. |
| Via keep-outs | No copper and no via inside Ø8.0 mm at H2–H5 and Ø4.9 mm at the display screws H6–H9, on every layer. H1 has Ø7.4 mm on the outer layers. |
| Widths | Default 0.15 mm, Power and Audio 0.25 mm, Supply 0.5 mm, clearance 0.15 mm (Supply 0.2 mm). A Supply net joins its fine-pitch pin at the end of the locked neck-down, not at the pad; a narrower piece is allowed only under 1 mm from a pad. |
| 3V3 | Pin to via into the In4 3V3 region; each stub at most 2 mm. |
| VSYS | Inside the In4 VSYS region (u 14.5…33.4, v 20.5…37.0) by via; outside it as a 0.5 mm track. |
| Long signals | Locked; a new via on such a net gets a GND via within 1.2 mm, at most 3 mm. |
| Vias | 0.6/0.3 mm through vias, 0.25 mm hole to hole. |
| Angles | Track pieces at multiples of 45°; `octilinear.py` straightens router output, `board_checks.py` fails on the rest. |
| Parts | Positions stay; `decoupling_checks.py` holds each capacitor within 2.5 mm of its pin (5 mm at the module). |

## Checks afterwards

From `Product/hardware/kicad/generator`, with `KICAD` the KiCad 9 installation folder:

```sh
$KICAD/bin/kicad-cli.exe pcb drc --format json -o drc.json ../DigitalStethoscope.kicad_pcb   # 0 unconnected, 0 copper errors
$KICAD/bin/python.exe octilinear.py
$KICAD/bin/python.exe finish.py
$KICAD/bin/python.exe silkscreen.py
$KICAD/bin/python.exe board_checks.py          # angles, silkscreen, hole insulation, display zones, planes, decoupling
$KICAD/bin/kicad-cli.exe pcb drc --schematic-parity --severity-all ../DigitalStethoscope.kicad_pcb
$KICAD/bin/kicad-cli.exe sch erc ../DigitalStethoscope.kicad_sch
python jlcpcb_parts.py
$KICAD/bin/python.exe release.py
$KICAD/bin/python.exe check_interface.py features features.json
uv run --python 3.12 --with build123d python check_interface.py check features.json ../../releases/rev-B/DigitalStethoscope-revB-board.step.zip
$KICAD/bin/python.exe altium_export.py altium-data.txt
python ../../altium/scripts/run_altium.py altium-data.txt
cd ../../../.. && python Development/system/testing/ci/local_ci.py run static unit
```

The housing fit check runs on `product/mechanics-rev-b-round-3` with the unzipped release STEP, as
in `Product/hardware/README.md`.
