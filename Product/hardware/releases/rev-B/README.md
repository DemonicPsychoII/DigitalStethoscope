# Main board revision B: JLCPCB order

The step-by-step order is in [ORDER-GUIDE.md](ORDER-GUIDE.md): which file and which option at each
step of JLCPCB's order form.

| File | Content |
|---|---|
| `DigitalStethoscope-revB-gerber.zip` | Gerber RS-274X (X2 attributes) of the 6 copper layers (L1 to L6), paste, silkscreen, mask and outline, plus the Excellon drill files (plated and non-plated) and drill maps; upload this for the PCB |
| `gerber/` | The same files unpacked |
| `DigitalStethoscope-revB-ODB++.zip` | ODB++ of the board, as an alternative to the Gerber set |
| `DigitalStethoscope-revB-BOM-JLCPCB.csv` | Bill of materials in JLCPCB format: Comment, Designator, Footprint, LCSC Part #, and the JLCPCB library type (Basic or Extended) |
| `DigitalStethoscope-revB-CPL-JLCPCB.csv` | Placement in JLCPCB format: Designator, Mid X, Mid Y, Layer, Rotation |
| `DigitalStethoscope-revB-schematic.pdf` | Schematic |
| `DigitalStethoscope-revB-assembly-top.pdf`, `-assembly-bottom.pdf` | Assembly drawings with every designator at its part, top and bottom (bottom mirrored) |
| `DigitalStethoscope-revB-board.step.zip` | Board with all parts as STEP, in PCB coordinates (u, v, board bottom at z 0), zipped |
| `altium-outputs/` | Gerber of the six copper layers, NC drill, ODB++, BOM and pick-and-place from the Altium project's output job; the files above are the order set |

Coordinates of the CPL and the Gerber files start at the lower left corner of the board outline
(u = 0, v = 0), seen from the top.

## Order options

| Option | Value |
|---|---|
| Base material | FR-4, TG155 |
| Layers | 6: L1 signals and parts, L2 ground, L3 long signals, L4 ground, L5 power, L6 signals |
| Dimensions | 114.3 × 36.0 mm (taken from the outline) |
| Thickness | 1.6 mm; JLCPCB holds ±10 % for boards of 1.0 mm and thicker (JLCPCB, *PCB capabilities*, https://jlcpcb.com/capabilities/pcb-capabilities, accessed 2026-12-03), which the housing's 1.6 ± 0.16 mm assumption covers |
| Impedance control / stack-up | Specify Stackup: "No requirement", JLCPCB's default 6-layer build (3313 prepreg 0.0994 mm, 0.55 mm cores, 2116 prepreg 0.1164 mm; JLCPCB, *Controlled Impedance PCB Parameters and Stackup*, https://jlcpcb.com/impedance, accessed 2026-12-04). Naming a stack-up adds a stack-up fee of $100.27; no line on the board needs a controlled impedance |
| Via covering | Epoxy Filled & Capped, JLCPCB's default process for boards of six or more layers, for via diameters of 0.15 to 0.55 mm (*PCB capabilities*, accessed 2026-12-12). Required: the vias in the exposed pads of U3 (charger) and U7 (DAC) lie in or beside the paste, and only filled and capped vias keep the solder under these pads; do not select tented or plugged. All 557 vias have a 0.30 mm hole and a 0.6 mm pad; the plated holes of J2, SW1 and J3 (0.7 to 1.0 mm) are component holes and stay open |
| Surface finish | ENIG (flat pads for the 0.4 mm pitch parts and the microphone land); boards of six or more layers do not take HASL at JLCPCB (*PCB capabilities*, accessed 2026-12-04) |
| Outer and inner copper | 1 oz / 0.5 oz |
| Minimum hole | 0.3 mm |
| Display screw holes | four plain NPTH Ø2.2 at H6–H9 in the drill file, no countersink and no extra machining; the display screws are M2 × 6 ultra-low-head screws (head Ø4.0 × 0.5 mm: Misumi CBSTSE2-6, or NBK SETS-M2-6), from the bottom |
| Build time | 7–8 days; do not select a faster build (from $132) |
| Expected board price | $52.80 for 5 boards with ENIG, before assembly (JLCPCB quote, 2026-12-04) |
| Board outline tolerance | ±0.2 mm (regular) |
| Panel | single board with edge rails **on top and bottom** (the two long sides, v = 0 and v = 36); the front edge (u = 114.3) stays free, because the module's antenna overhangs it by 6.0 mm and needs at least 7 mm of free space |
| PCBA type | Standard |
| Assembly side | top only; the one bottom-side SMT part, U14, is soldered by hand (below) |
| Tooling holes | added by JLCPCB on the rails |
| Confirm parts placement | yes, check D2 (side-view LED, lens towards the rear edge), D4 (SMF6.0A, cathode band towards VBUS), U10 (T5848 microphone, sound port over the 0.6 mm hole, pin 1 at the lower left), U15 (UQFN-16 translator), U16 (WQFN-24 expander), U17 (SON-6 timer), U20 (SOT-23-5 regulator, LCSC's TSOT-23-5 footprint), SW2 (terminal 1 towards the rear edge), E1 and E2, and the SOT-23 parts, Q7 among them, in the placement preview |
| Mark on PCB | Remove Mark: no order number, date code or barcode; the silkscreen has no field for them |
| Quantities | 5 PCBs, 2 of them assembled: JLCPCB's smallest PCBA order ([ORDER-GUIDE.md](ORDER-GUIDE.md)) |
| PCB colour, silkscreen | green, white: the colour has no function inside the housing, and green is JLCPCB's standard |
| Confirm production file | yes: JLCPCB shows its production data for approval before building |
| Electrical test | flying probe, fully tested |

## Parts JLCPCB does not place

These parts are bought separately and soldered by hand. Quantities are for one order of two assembled boards
with spares; `Product/production/ordering-list.md` names the sources.

| Designator | Part | Quantity | Assembly |
|---|---|---|---|
| SW1 | E-Switch TL1240RQ illuminated tact switch (not in the JLCPCB library) | 3 | solder by hand after assembly; the anode pad is marked "+" |
| C29 to C32 | 10 nF footprints at the encoders | 0 | do not place; the BOM lists them as DO NOT PLACE |
| J3 | JST B2B-PH-K-S(LF)(SN) cell header, through hole, body on the bottom side | 4 | solder by hand after assembly from the top side |
| RT2 | TDK B57861S0103F040 leaded NTC, 10 kΩ ±1 %, B25/100 3988 K ±1 % (B25/50 3934 K), 50 mm; second source Murata NXFT15XV103FEAB050 (same curve, end of life); a part with B25/50 3380 K (Murata NXFT15XH103) does not fit | 4 | tape to the rear face of the cell; solder its leads to the bottom-side wire pads after assembly |
| U14 | TI TMP390A2DRLR temperature switch, SOT-563, bottom side | 6 | solder by hand on the bottom side after assembly: pin 1 (SETA, CHARGE_HOT_SET) at u 52.25, v 7.0, beside the silkscreen dot; fine tip or hot air, then inspect all six joints under magnification for bridges. It is the 38 °C charge cut-off: without it charging runs without a hot limit, so the trip test below is required for every board |
| U17 | TI TPS3420DDRYR push-button timer, SON-6, top side; only when it is not placed by JLCPCB ([ORDER-GUIDE.md](ORDER-GUIDE.md), Step 0, route 2) | 6 | hot air and flux under a microscope, as in the guide; then the forced switch-off, Bring-up item 12 |
| J4 | Wire pads of the display cable | eight single wires per board (below) | solder the eight wires by hand (below) |

JP1, JP2, JP3 and JP4 are bridged solder jumpers and take no part; JP4 stays bridged 1-2, which
connects RT2 on the cell to the charger's TS input. In the JLCPCB BOM step the lines without
an LCSC part show no part; set them to "do not place".

## Before the order

- U17, TPS3420DDRYR (LCSC C1848416), is the forced switch-off and must be fitted. On 2026-12-12 JLCPCB held five
  and its minimum purchase for this part is 16 (JLCPCB parts API, `minPurchaseNum`), so JLCPCB cannot place it
  from its stock. Put it into the JLCPCB parts library before the board order, or leave it unplaced and solder it
  by hand ([ORDER-GUIDE.md](ORDER-GUIDE.md), Step 0). In the BOM step U17 is matched only to the manufacturer
  part number TPS3420DDRYR.
- Encoders E1 and E2 (LCSC C116648, Extended, 7,468 in stock on 2026-12-12) and RT1 (C98099, 223 in stock):
  confirm the allocation.
- Confirm with JLCPCB in writing: the 0.20 mm lands of U3 (BQ25185) and U15 (SN74AXC4T774) below the
  published 0.25 mm minimum, the U10 paste apertures as drawn (four arcs around the sound hole, 0.12 mm
  stencil), and Epoxy Filled & Capped vias in the exposed pads.
- Order the parts of the table above, the display screws (Misumi CBSTSE2-6: M2 × 6, head Ø4.0 × 0.5 mm, length
  +0/−0.4 mm; or NBK SETS-M2-6 from a lot whose screws measure at most 6.0 mm under the head) and the thermal gel
  for U14 (below); `Product/production/ordering-list.md` names the sources.
- Check the placement preview as listed under "Confirm parts placement".

## After assembly

- Do not wash the board near the microphone port and do not use blow-off or ultrasonic cleaning;
  water must not reach the port of U10 (TDK DS-000479 Rev 1.1, §10.3).
- Cut the leads of SW1 after hand soldering to ≤ 1.5 mm.
- Solder J3 from the top side; its pins end on the top side, its body and the plug sit below the
  board.
- Solder the four shell stakes of J2 (USB4105) from the bottom side before a plug is inserted for the
  first time; a top-side SMT order leaves them unsoldered, and the plug forces then load the signal pads.
- Mount the display on the board before the housing. Solder the eight single wires Cooner AS155-30 (30 AWG
  silicone), each 23.0 ± 0.3 mm between its joints, to the module's former connector pins. Screw the module
  onto the board top with the printed guide DSPG and spacers DSPF and four display screws from the bottom
  through H6–H9. Gather the wires behind the module board and solder them to the J4 pads, which stay reachable
  there. Connect by the module's former connector pins, not by wire colour: J4 pad 1 to module J1 pin 8 (VCC),
  pad 2 to pin 7 (GND), pad 3 to pin 6 (DIN), pad 4 to pin 5 (CLK), pad 5 to pin 4 (CS), pad 6 to pin 3 (DC),
  pad 7 to pin 2 (RST), pad 8 to pin 1 (BL) (Waveshare, *1.28inch LCD Module* schematic,
  https://files.waveshare.com/upload/b/b4/1.28inch_LCD_Module_SchDoc.pdf, accessed 2026-12-03). Relieve the
  joints: fix the wires to the board beside the pads with a strip of the polyimide tape (CELLCON PA-N163).
- Dispense a blob of thermal gel, Parker Chomerics THERM-A-GAP GEL 35VT (10 cc syringe 65-00-GEL35VT-0010,
  fully cured, 3.5 W/(m·K), 8 kV/mm; Parker Chomerics, *THERM-A-GAP GEL 35VT*, data sheet CHODS1061, November
  2026,
  https://www.parker.com/content/dam/Parker-com/Literature/Chomerics/datasheets/Parker-Chomerics-THERM-A-GAP-GEL-35VT-Datasheet-CHODS1061.pdf,
  accessed 2026-12-12), Ø4.5 × 2.6 mm (about 30 mm³), onto U14 on the bottom side. Between U14
  and the cell lie 0.40 to 2.20 mm over the cell's thickness and the housing tolerances; the blob is taller than
  the widest gap, so the cell meets it, and the gel flows aside as the gap closes, so that U14 follows the
  cell's face without loading it.
- Tape RT2 to the rear face of the cell beside its leads and solder its leads to the wire pads on the
  bottom side under the housing's wire channel; keep JP4 bridged 1-2. The TDK bead is Ø2.41 × 6.5 mm (the
  Murata bead Ø1.2 mm); tape it flat in the same place. Shorten the 6 mm bare ends of the AWG 30 leads to
  about 3 mm, the length of the wire pads. Solder each lead with the iron at most 360 °C for at most 2 s, at
  least 6 mm from the bead (TDK Electronics, *NTC thermistors for temperature measurement, miniature sensors with
  bendable wires, series B57861S*, data sheet, March 2013, mounting instructions 1.1, p. 8,
  https://datasheet.lcsc.com/datasheet/pdf/019cc693d8ab4bd6c74585e1a0610348.pdf?productCode=C209896, accessed
  2026-12-12).
- Trip test of the charge temperature switch, every board: with USB connected and the cell charging (green
  charge light on), connect TP35 (SETA of U14) to TP2 (VSYS) with a test lead. U14 trips when SETA lies above
  0.8 × its supply, which is VSYS at 4.41 to 4.59 V (TI TMP390, SBOS904A, §7.3.2; TI BQ25185, SLUSF65B,
  §5.5); 3.3 V from TP5 lies below that and does not trip it. Charging must stop: the charge light goes off
  and TP34 goes high. Remove the lead and charging resumes. A board that keeps charging has U14, Q4 or R45
  faulty and must not charge a cell.
- Validation of the cut-off at the cell, on one board in its housing: a thermocouple on the cell's face over
  U14 and one on the face near the charger; charge from about 3.6 V in an enclosure that warms from 25 °C by at
  most 1 K per minute. Charging must stop (TP34 high) before either thermocouple reads 45 °C, the cell's
  charge limit (Jauch, MATD 246520). Record both readings and the board temperature beside U14 when charging
  stops.
- Check the USB-C receptacle J2 by hand: twenty plug cycles and a sideways push on the inserted plug in
  each direction; J2 must not move on the board and its shell joints must not crack.
- Crimp the cell plug (JST PHR-2 with two SPH-002T-P0.5S) so that the red wire lands on pin 1,
  marked "+" on the bottom silkscreen next to J3. Measure the polarity at the plug before the first
  insertion.
- Plug in or swap the cell only with USB unplugged. With USB connected the charger holds 4.2 V on the
  board's cell capacitor C3; a pack plugged in reversed then discharges it through Q3 with more current
  than Q3 is rated for.

## Bring-up

Each check names the board state; a board that fails one is set aside.

1. Before the first power: the polarity of the cell plug, RT2 to the TS input (TP36 to GND about 10 kΩ at
   25 °C), JP4 bridged 1-2.
2. USB only, no cell: VBUS (TP1) 4.75 to 5.5 V; VSYS (TP2) about 4.5 V; 3V3 (TP5) 3.2 to 3.4 V;
   STAT2 (TP34) at most 5.0 V when high, measured with the source used for the lot.
3. Charge: with a cell at 3.6 to 4.0 V, the charge current through cut JP1 or a current probe in the cell
   lead, and the charge light. Then the U14 trip test and, on one board, the validation in the enclosure
   (above). Observe CE at TP37 in both.
4. TS limits on one board: warm RT2 with a hot-air tool at low flow beside a thermocouple; charging stops
   between 51 and 59 °C (TP34 high) and resumes below 54 °C. A short across RT2 stops charging.
5. Input current before the module configures USB: measure the VBUS current with the device off and on;
   the board draws up to the 500 mA input limit as soon as VBUS is present. Program and charge from a
   powered hub or a charger, not from a port that enforces the 100 mA of an unconfigured device.
6. Headphones: a click in the left earpiece when the plug goes in with the driver running is expected from
   the tip bleed; check the level with the firmware's ramp.
7. Expander: with 3V3 removed (JP2 cut on one board only) and USB present, CHARGER_FAULT (TP33) and the
   charge light still follow the charger; the expander inputs must not hold them.
8. Status light: green and blue at full duty from 3.3 V; a dim channel is a high forward-voltage bin.
9. Microphone: capture audio in standard I2S at a T5848 clock rate (for example 32 kHz × 64 = 2.048 MHz)
   and check the 20 Hz end of the acoustic assembly in the housing. In the chosen mode, check the data line
   SD at TP45 while U10 releases it: R25 pulls it low slowly, so the translator must not read an edge there.
10. Off-state current: with the device off and no USB, the cell current through cut JP1 and the voltage at
    TP5 (3V3, it must stay at 0 V); R5 pulls STAT1 up from VSYS.
11. Converter ripple at TP41 (3V3_CONVERTER) at the highest load: C7 joins the output through 12 mm of
    bottom-layer track, so C6 alone sits at the pin.
12. Forced switch-off, every board, before the housing is closed: on the cell or a 3.7 V supply at J3, USB
    unplugged, hold Start/Stop and keep it held. 3V3 (TP5) comes up at once; 10 to 15 s later U17 pulls
    POWER_KILL (TP38) to about 0 V and 3V3 falls to 0 V (TI TPS3420, SBVS211B, §6.6, §7.4). After release the
    board stays off. 3V3 still present after 16 s means U17 does not act; 3V3 that does not come up or falls at
    once means POWER_KILL is held low. A board that shows either is not closed into a housing.

---

Written by Claude-Opus-5.5 on behalf of Nico Friedrich running in T3 Code through Claude Code.
