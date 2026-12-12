# Main board revision B: routing by hand in Altium Designer

## File

Open `Product/hardware/altium/DigitalStethoscope.PrjPcb` on branch `product/pcb-rev-b-round-2` and route
`DigitalStethoscope.PcbDoc`. The PcbDoc holds the placement, the outline, the holes, the keep-outs, the net
classes, the rules and the poured planes, and no other copper. It opens with only the six copper layers,
Multi-Layer and Keep-Out visible. The KiCad board `Product/hardware/kicad/DigitalStethoscope.kicad_pcb`
stays the reference for the release and every check; your copper goes back onto it afterwards (last
section). The autorouted board is kept at tag `pcb-rev-b-autorouted-26-open`.

Coordinates are board coordinates (u, v) in mm from the lower left board corner; in KiCad u = x − 100,
v = 100 − y.

**Work:** 460 connections (KiCad count). 194 of them are GND, 3V3 and VSYS pins that need only a via
into their plane; the other 266 are signal and supply routes.

## Layers

| Layer | Role |
|---|---|
| L1 Top | parts; short connections, the converter loop, the USB pair, supply pours |
| L2 GND plane | unbroken ground under Top; no tracks |
| L3 MID1 | long signals crossing the board, between the two ground planes |
| L4 GND plane | ground under MID1; no tracks |
| L5 power plane | 3V3, with the VSYS region u 14.5…33.4, v 20.5…37.0; no tracks |
| L6 Bottom | remaining signals; the cell bay keep-outs below |

## Rules (the PcbDoc's online DRC checks them)

| Item | Rule |
|---|---|
| Widths | Default 0.15 mm; Power and Audio 0.25 mm; USB 0.30 mm; Supply 0.5 mm (VBUS, VBAT, VSYS, VBAT_PROTECTED, CELL_POSITIVE, 3V3_CONVERTER, both switch nodes). A piece shorter than 1 mm may narrow to 0.15 mm (neck-down). |
| Clearance | 0.15 mm; Supply 0.2 mm; 0.1 mm for copper inside the courtyards of U3, U4, U5 and J2; 0.15 mm between the pads of U15; 0.3 mm to the board edge; 0.2 mm to holes. |
| Vias | 0.6/0.3 mm through vias (0.5 mm minimum pad), 0.25 mm hole to hole. |
| MID1 keep-outs | No track under the converter (u 28.5…34.6, v 26.5…30.2), the microphone (u 64.5…69.0, v 16.3…19.7) and the DAC headphone outputs (u 44.5…47.0, v 14.0…20.0); vias may pass. |
| Hole keep-outs | No copper and no via within Ø8.0 mm of H2–H5 and Ø4.9 mm of the display screws on every layer, within Ø7.4 mm of H1 on Top and Bottom, and within Ø2.6 mm of each fiducial on Top. |
| Bottom | No copper on the adapter seal land; the cell bay keep-outs forbid parts only, tracks may pass. |
| Angles | Tracks at 0, 45 or 90 degrees (`board_checks.py`). |
| Parts | Do not move, rotate or flip parts; the import stops on any placement change. |

## Critical blocks, in routing order

1. **Converter U5 (30.0, 28.5).** Its switching loops carry the full input and output current at 2.3 MHz.
   Lay them first and smallest, on Top:
   - C5 (VIN pin 10 to GND) right at the pins;
   - L1 between pin 9 (L1) and pin 7 (L2);
   - C6 at VOUT (pin 6) to GND.
   Each node leaves its 0.5 mm-pitch pad with a neck under 1 mm and widens at once into a Top region of its
   net: VSYS, BUCK_SWITCH_INPUT, BUCK_SWITCH_OUTPUT, 3V3_CONVERTER. GND pins 3 and 8 and the capacitor
   grounds each get vias to L2 right beside the pad. Do not put vias inside the switch-node regions or under
   L1. Leave MID1 empty under the block, which its keep-out enforces. C7 and the feedback divider R8/R9 join
   3V3_CONVERTER at the output; keep the feedback trace away from the switch nodes.
   *Check:* plane and width checks for Supply widths and necks; `decoupling_checks.py` for C5/C6 at 2.5 mm;
   TI SLVSEU9D §12.
2. **Charger U3 (16.5, 27.6) and supply nets.** U3's 0.4 mm pitch fits only a neck. Leave each VBUS, VSYS and
   VBAT pin with a neck under 1 mm, then 0.5 mm. VSYS pins inside the VSYS region go to L5 by a via within
   2 mm. Place C1, C2 and C3 beside their pins and give each its own GND via. Route the cell path J3 (bottom side) → Q3
   → JP1 → VBAT at 0.5 mm.
   *Check:* `plane_checks.py`, which flags a piece narrower than 0.5 mm that is longer than 1 mm or does not
   end on a pad.
3. **USB pair J2 (5.1, 23.5) → U2 (10.4, 23.5) → R15/R16 at the module (91.0, 26.2…27.6).** Route it as a pair on
   Top only, with no layer change: 0.30 mm wide, about 0.2 mm gap, over the unbroken L2 ground, and the two
   lengths within 1 mm of each other. Full-speed USB (12 Mbit/s) needs no controlled impedance at this length;
   the coupling and the unbroken return path keep the pair quiet.
   *Check:* USB class width in the DRC; look at it once before saving.
4. **Microphone 1.8 V island (U10 at 66.6, 18.0; U20 at 62.0, 14.0; U15 at 70.5, 23.5).**
   - Route 1V8_MICROPHONE from U20 through C41 and C27 to U10 and the A side of U15 at 0.25 mm on Top.
   - 3V3_MICROPHONE runs from FB2 to U20 with C28 at its input.
   - The microphone ring and its sound hole carry their own rules. Keep MID1 empty under U10, which its
     keep-out enforces.
   - GND of U10 and R71 goes to L2 by vias close by.
   *Check:* decoupling distance; DRC at U10's ring and U15's 0.4 mm pads.
5. **DAC U7 (48.1, 16.9) and audio.**
   - Each 1V8, 3V3 and 3V3_AUDIO pin has its capacitor next to it (pin → capacitor → via).
   - HEADPHONE_LEFT_DRIVER and HEADPHONE_RIGHT_DRIVER run at 0.25 mm (Audio) to C24/C23 near the jack, on Top
     where possible, away from the clocks.
   - MID1 stays empty beside the outputs, which its keep-out enforces.
   *Check:* Audio class width; decoupling distance.
6. **Long signals on MID1.** These are DAC_MASTER_CLOCK, DAC_BIT_CLOCK, DAC_WORD_CLOCK, DAC_DATA,
   DISPLAY_CLOCK, DISPLAY_DATA, DISPLAY_DATA_COMMAND, UART_RECEIVE, UART_TRANSMIT, BOOT and STATUS_RED,
   STATUS_GREEN, STATUS_BLUE. They cross the board between the two ground planes. Every via of such a signal
   gets a GND via 1.2 mm from it, at most 3 mm, so that the return current changes planes there too.
   *Check:* none automatic; after the import `long_signal_return_vias.py` adds a ground via where one is
   missing.
7. **Protection parts.**
   - CELL_REVERSED_EMITTER runs from R75 (10.1, 11.7) to Q7 (36.95, 10.45).
   - CELL_REVERSED runs from Q7 to R74 (56.95, 8.3), then CHARGE_TEMPERATURE_OK to D7 (53.05, 8.6), Q4
     (53.7, 13.3) and U14 OUTA on the bottom side.
   - R73 goes from Q7's base to GND.
   - D8 (17.1, 32.3) joins VBAT to GND close to U3.
   These are low-current signals at 0.15 mm; Bottom or MID1 suit the long runs.
8. **The rest.** I2C, expander, buttons, LEDs, display and test points. Every 3V3 pin reaches L5 by a via
   within 2 mm. Every GND pad gets its own via to L2. Decoupling goes pin → capacitor → via, so the
   capacitor sits in the path.

## Back to KiCad and every check

Save the PcbDoc and close Altium. Then, from `Product/hardware/kicad/generator`:

```sh
"$LOCALAPPDATA/Programs/KiCad/9.0/bin/python.exe" altium_copper_import.py
```

1. The import compares the placement first. A part that moved, rotated or changed side stops it, and nothing
   changes.
2. Otherwise the PcbDoc's tracks, arcs and vias replace the KiCad board's.
3. Polygon pours, solid regions and fills on Top, MID1 and Bottom come back as KiCad zones on their net and
   layer.
4. The import then fills the zones and runs KiCad DRC with schematic parity and `board_checks.py`. It prints
   what your copper adds.

Zero unconnected items and no new finding mean the board is closed. The finishing step, the release and the
housing fit check then run from the KiCad board, as in `Product/hardware/README.md`.

## Routing record

Freerouting 2.6, optimiser off, segments of 30 passes. Run 3 reached 26 open connections; it is kept at tag
`pcb-rev-b-autorouted-26-open`. The board was then stripped to placement and planes for routing by hand
(`strip_copper.py`).
