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
| Display screw holes | four plain NPTH Ø2.2 at H6–H9 in the drill file, no countersink and no extra machining; the display screws are M2 × 6 ultra-low-head screws with a Torx T4 drive (head Ø4.0 × 0.5 mm: Misumi CBSTSE2-6), from the bottom, each chosen or filed after measuring the module's standoffs (mechanics README, Display) |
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
| RT2 | TDK B57861S0103F040 leaded NTC, 10 kΩ ±1 %, B25/100 3988 K ±1 % (B25/50 3934 K), 50 mm; second source Murata NXFT15XV103FEAB050 (same curve, end of life); a part with B25/50 3380 K (Murata NXFT15XH103) does not fit | 4 | solder its leads to the bottom-side wire pads on the open board, before bring-up; its bead stays loose until it is taped to the rear face of the cell when the cell goes in |
| U14 | TI TMP390A2DRLR temperature switch, SOT-563, bottom side | 6 | solder by hand on the bottom side after assembly: pin 1 (SETA, CHARGE_HOT_SET) at u 52.25, v 7.0, beside the silkscreen dot; fine tip or hot air, then inspect all six joints under magnification for bridges. It is the 38 °C charge cut-off: without it charging runs without a hot limit, so the trip test below is required for every board |
| U17 | TI TPS3420DDRYR push-button timer, SON-6, top side; only when it is not placed by JLCPCB ([ORDER-GUIDE.md](ORDER-GUIDE.md), Step 0, route 2) | 6 | hot air and flux under a microscope, as in the guide; then the forced switch-off, Bring-up item 12 |
| J4 | Wire pads of the display harness | 8 wires per display | eight 30 AWG silicone wires, Ø0.8, cut to the mechanics length table and soldered by hand (below) |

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
- Order the parts of the table above, the display screws (Misumi CBSTSE2-6: M2 × 6, head Ø4.0 × 0.5 mm,
  Torx T4, length +0/−0.4 mm), the display wire and the thermal gel for U14 (below);
  `Product/production/ordering-list.md` names the sources.
- Check the placement preview as listed under "Confirm parts placement".

## After assembly

Hand work in this order: the parts on the open board, the cell plug, the checks of the open board, the
display, then the housing with the gel and the cell.

- Do not wash the board near the microphone port and do not use blow-off or ultrasonic cleaning;
  water must not reach the port of U10 (TDK DS-000479 Rev 1.1, §10.3).
- Solder J3 from the top side; its pins end on the top side, its body and the plug sit below the
  board.
- Solder the four shell stakes of J2 (USB4105) from the bottom side before a plug is inserted for the
  first time; a top-side SMT order leaves them unsoldered, and the plug forces then load the signal pads.
- Solder RT2's leads to the wire pads on the bottom side, under the housing's wire channel, on the open
  board before bring-up, and keep JP4 bridged 1-2; the bead stays loose and is taped to the rear face of the
  cell beside its leads when the cell goes in. Before the bottom shell goes on, RT2 is led out through its
  cell-bay opening (mechanics README, Assembly). The TDK bead is Ø2.41 × 6.5 mm (the
  Murata bead Ø1.2 mm); tape it upright against the rear face, leads up. Shorten the 6 mm bare ends of the AWG 30 leads to
  about 3 mm, the length of the wire pads. Solder each lead with the iron at most 360 °C for at most 2 s, at
  least 6 mm from the bead (TDK Electronics, *NTC thermistors for temperature measurement, Miniature sensors
  with bendable wires, Series B57861S*, data sheet, January 2018, mounting instructions, p. 7,
  https://www.tdk-electronics.tdk.com/inf/50/db/ntc/NTC_Mini_sensors_S861.pdf, accessed 2026-12-12).
- Cut the leads of SW1 after hand soldering to ≤ 1.5 mm.
- Crimp the cell plug (JST PHR-2 with two SPH-002T-P0.5S) so that the red wire lands on pin 1,
  marked "+" on the bottom silkscreen next to J3. Measure the polarity at the plug before the first
  insertion.
- Plug in or swap the cell only with USB unplugged. With USB connected the charger holds 4.2 V on the
  board's cell capacitor C3; a pack plugged in reversed then discharges it through Q3 with more current
  than Q3 is rated for.
- Trip test of the charge temperature switch, every board, on the open board (Bring-up, item 3): with USB connected and the cell charging (green
  charge light on), connect TP35 (SETA of U14) to TP2 (VSYS) with a test lead. U14 trips when SETA lies above
  0.8 × its supply, which is VSYS at 4.41 to 4.59 V (TI TMP390, SBOS904A, §7.3.2; TI BQ25185, SLUSF65B,
  §5.5); 3.3 V from TP5 lies below that and does not trip it. Charging must stop: the charge light goes off
  and TP34 goes high. Remove the lead and charging resumes. A board that keeps charging has U14, Q4 or R45
  faulty and must not charge a cell.
- Check the USB-C receptacle J2 by hand: twenty plug cycles and a sideways push on the inserted plug in
  each direction; J2 must not move on the board and its shell joints must not crack.
- Mount the display on the board before the housing, as the mechanics README (Display) and the
  electromechanical interface (section 12, step 6) describe: unsolder the module's PH2.0 connector;
  measure the position of its pad row and cut the eight 30 AWG silicone wires to the lengths of the table for
  it; solder them to the module pads and tape them flat to the module back; measure the standoff bores, the
  board beside H6–H9, the columns of the printed spacer frame DSPF and the screws, and choose or file each
  screw by the rule given there, so that no screw bottoms in a standoff; screw the module onto the board top
  on DSPF with the four screws from the bottom (Torx T4, until the heads sit); gather the wires behind the
  module board and solder them to the J4 pads, which stay reachable there. Connect by the module's pins,
  not by wire colour: J4 pad 1 to module J1 pin 8 (VCC), pad 2 to pin 7 (GND), pad 3 to pin 6 (DIN), pad 4
  to pin 5 (CLK), pad 5 to pin 4 (CS), pad 6 to pin 3 (DC), pad 7 to pin 2 (RST), pad 8 to pin 1 (BL)
  (Waveshare, *1.28inch LCD Module* schematic,
  https://files.waveshare.com/upload/b/b4/1.28inch_LCD_Module_SchDoc.pdf, accessed 2026-12-03). Relieve the
  joints: fix the wires to the board beside the pads with a strip of the polyimide tape (CELLCON PA-N163).
- Couple U14 to the cell with thermal gel, Parker Chomerics THERM-A-GAP GEL 35VT (10 cc syringe
  65-00-GEL35VT-0010, "fully cured", "no secondary curing required", 3.5 W/(m·K), 8 kV/mm; Parker Chomerics,
  *THERM-A-GAP GEL 35VT*, data sheet CHODS1061, November 2026, p. 1 and p. 2,
  https://www.parker.com/content/dam/Parker-com/Literature/Chomerics/datasheets/Parker-Chomerics-THERM-A-GAP-GEL-35VT-Datasheet-CHODS1061.pdf,
  accessed 2026-12-12), when the housing is closed, as the mechanics README (Cell temperature) and the
  electromechanical interface (section 12, U14 gel) describe: measure the cell on arrival, before its leads are cut (9.0 to 10.0 mm; a cell outside this
  range goes back to the seller), dose the gel
  onto U14 with the printed gauge FIX2, close the device once as a trial and check the cell's flat imprint on
  the gel over U14 (Ø3.0 mm or more) before the final closing. A new cell needs a new dose.
- Validation of the cut-off with the cell warmer than the board, on one device in its housing: "Charge
  cut-off at the cell" below.

## Charge cut-off at the cell

**Protection concept.** Two sensors stop charging, each on its own path. RT2, taped to the cell, measures the
cell itself; through the charger's TS input it stops charging below 1.9 to 6.3 °C and above 50.8 to 58.8 °C
([design notes](../../design-notes.md), charge temperature window). U14 acts on CE through Q4, without RT2 or the
TS input, and trips at 38 ± 1.5 °C (TI, *TMP390*, SBOS904A, §6.5, Table 7-1). Of the two, only U14 acts below the
cell's charge limit of 45 °C (Jauch, MATD 246520); RT2's hot limit lies above it.

**What U14 reads.** U14 is soldered into the board's bottom-side GND copper, which runs on under and around it
on the bottom layer, with the ground planes L2 and L4 above it; the cell reaches U14 only through the top of its
package and the gel. U14 reads T_board + w × (T_cell − T_board), with w = R_board / (R_board + R_top + R_gel):

| Term | Value | Basis |
|---|---|---|
| R_board | 111.6 K/W | junction to board, SBOS904A §6.4, on TI's JEDEC test board |
| R_top | 103.4 K/W | junction to package top, SBOS904A §6.4 |
| R_gel | 16 K/W to 461 K/W | gap / (3.5 W/(m·K) × area): 0.40 mm over the Ø3.0 mm imprint gives 16 K/W; 3.1 mm over Ø3.0 mm gives 125 K/W, and over only the 1.6 × 1.2 mm package top 461 K/W. The gap runs from 0.40 mm after cycling to 3.70 mm between the board and a 9.0 mm cell less the 0.6 mm of U14 (mechanics README, Cell temperature; SBOS904A, DRL outline) |
| w | 0.48, 0.33, 0.17 | for the three R_gel values; at most 111.6 / 215 = 0.52 for a gel joint without resistance |

**Margin of the 38 °C trip.** Charging stops when the cell reaches T_board + (T_trip − T_board) / w. With the
board at 35 °C, as in the validation below:

| w | U14 trips at 36.5 °C | at 38.0 °C | at 39.5 °C |
|---|---|---|---|
| 0.48 | 38.1 °C | 41.2 °C | 44.4 °C |
| 0.33 | 39.5 °C | 44.1 °C | 48.6 °C |
| 0.17 | 43.8 °C | 52.6 °C | 61.5 °C; RT2 stops charging at 50.8 to 58.8 °C |

Charging stops below 45 °C if w ≥ (T_trip − 35 °C) / 10 K: 0.15, 0.30 or 0.45 over U14's tolerance. A thin gel
joint (a thick cell, an imprint wider than Ø3.0 mm) passes with any U14; the thickest joint (a 9.0 mm cell)
passes with a U14 at or below its nominal trip and can fail with one near the top of its tolerance.

The worst case for U14 is a cell hotter than the board while charging: heat that reaches the cell through the
battery cover, from a warm surface or the sun, while the board stays cooler. The charger itself warms the board
with about 0.4 W ([design notes](../../design-notes.md)). At U14's nominal trip, the cell stays below 45 °C only
while the board is at (38 °C − 45 °C × w) / (1 − w) or warmer: 31.5 °C for w = 0.48, 34.6 °C for w = 0.33. With a
cooler board, an externally heated cell charges until RT2 stops it at 50.8 to 58.8 °C.

**Why RT2 does not stop at 45 °C.** The TS input sources 36.5 to 39.5 µA and stops charging hot below 0.105 to
0.125 V and cold above 0.9575 to 1.0575 V (TI, *BQ25185*, SLUSF65B, §5.5): below 2.66 to 3.42 kΩ and above
24.2 to 29.0 kΩ. A hot stop at or below 45 °C and a cold stop at or above 0 °C at every corner need
R(0 °C) / R(45 °C) ≥ 28.97 kΩ / 2.66 kΩ = 10.9 before the thermistor's own tolerances. The leaded TDK B57861S
thermistors give 6.0 to 7.5 (R/T characteristics 1038, 2901, 8016, 8018), the 100 kΩ type 9.4 (characteristic
2014) (TDK, *B57861S*, January 2018, pp. 3, 5 and 6); a resistor in series (R40) or in parallel (RT1's position
with JP4 bridged 1-2-3) lowers the ratio further. The charger is a standalone part without registers
(SLUSF65B, §1), and no GPIO or expander pin reaches TS, CE, ISET or ILIM, so the firmware can neither read RT2
nor stop charging. Corners of `simulation/cell_temperature_corners.net` with R25 and R40 changed:

| RT2, R40 | Hot stop | Cold stop | 90 mV button level |
|---|---|---|---|
| TDK B57861S0103F040 (10 kΩ), 0 Ω | 50.8 to 58.8 °C | 1.9 to 6.3 °C | 59.6 to 63.2 °C |
| TDK B57861S0502F040 (5 kΩ), 0 Ω | 33.5 to 40.5 °C | −11.4 to −7.1 °C | 41.5 to 44.4 °C |
| TDK B57861S0502F040 (5 kΩ), 390 Ω | 36.4 to 44.5 °C | −11.1 to −6.8 °C | 45.8 to 49.3 °C |
| TDK 10 kΩ with 6.2 kΩ in RT1's position | 30.6 to 44.0 °C | none | — |

RT2 stays the 10 kΩ type. The 5 kΩ type holds 45 °C but lets charging start below 0 °C, where metallic lithium
forms on the anode, and an NTC below 90 mV reads as a held button: after 10 s with USB, unplugging puts the
charger into factory mode, which keeps the device off until USB returns (SLUSF65B, §6.3.8). Both a cell below
its minimum and above its maximum charge temperature must not be charged with any current (Japan Electronics
and Information Technology Industries Association, *A Guide to the Safe Use of Lithium-Ion Secondary Cells in
Notebook-type Personal Computers and Tablet Terminals*, February 1, 2021, §1-4-3, pp. 12–13,
https://home.jeita.or.jp/upload_file/20210407112651_JbDgUSWGiB.pdf, accessed 2026-12-12).

**Remaining gap of this revision.** With USB connected, the board cooler than 31.5 to 34.6 °C and the cell heated
from outside, charging continues above the cell's 45 °C limit until RT2 stops it at 50.8 to 58.8 °C. The
condition of use below keeps the device out of this case.

**Validation**, on one device in its housing with the gel dosed. It checks the gel joint and U14 together at a
board temperature of 35 °C. A pass does not cover a cooler board, where the remaining gap applies, and a
correctly built device can fail with the thickest gel joint and a U14 near the top of its tolerance (table
above).

1. Fit fine-wire type K thermocouples (wires 0.1 mm or thinner) before the control run (item 5): one taped to
   the cell's face 10 mm from U14 and one to the board's bottom side beside U14, outside the gauge FIX2 and the
   gel. Lead both wires out under the edge of the battery cover and leave them in place through the gel dosing
   and the closing.
2. Start with the cell at 3.6 to 3.9 V, so that charging runs through the whole test. Keep the device in an
   enclosure at 35 °C until the cell thermocouple reads 35 ± 0.5 °C, with USB connected and the cell charging
   (charge light on).
3. Warm the battery cover from outside with a hot-air tool at low flow, the cell thermocouple rising by at most
   1 K per minute, while the enclosure stays at 35 °C.
4. Charging must stop (charge light off) before the cell thermocouple reads 45 °C. Record both readings when it
   stops.
5. Control run on the same device before the gel is dosed: charging goes on up to 45 °C at the cell, where the
   warming stops. If the control run also stops charging below 45 °C, the board has been warmed as well; the
   board thermocouple then reads 36.5 °C or more. Repeat both runs with slower warming.

**If the validation fails**, these are the measures on the existing board:

1. Dose the gel again and check the imprint. A wider flat imprint and a thinner joint lower R_gel; w reaches
   0.48 at 0.40 mm.
2. Fit a strip of insulated graphite or copper foil from the cell's face to U14. It replaces only the gel's
   resistance, so w stays below the same 0.52. As a conductor in the cell bay it counts in the
   patient-protection distances (mechanics README, Patient protection).
3. Lower U14's trip with R41: 1.62 kΩ gives 36 °C, 1.40 kΩ 34 °C (SBOS904A, Table 7-1).
   - At 36 °C and w = 0.33, the validation stops charging at 38.0 °C at the cell, or 42.6 °C at the top of
     the tolerance.
   - Charging then also stops whenever the board itself reaches 34.5 to 37.5 °C, in a warm room or from the
     charger's heat, and resumes 5 °C lower.
   - R41 is a part value of this release, so its BOM changes.
4. Keep the device as it is. An externally heated cell then charges up to RT2's 50.8 to 58.8 °C also at a
   board temperature of 35 °C, outside the cell's charge range of 0 to 45 °C. The charger still bounds the
   voltage at 4.2 V and each charging period at 360 min ([design notes](../../design-notes.md)). This accepts
   a risk outside the cell's specification; it does not pass the validation.

## Conditions of use

- Do not charge in direct sun or on a warm surface. A cell heated from outside while the board stays cooler
  charges above its 45 °C limit until RT2 stops it at 50.8 to 58.8 °C ("Charge cut-off at the cell").

## Bring-up

Each check names the board state; a board that fails one is set aside. A jumper cut for a check (JP1 in
items 3 and 10, JP2 in item 7) is bridged again with solder before the board goes into the housing.

1. Before the first power: the polarity of the cell plug, RT2 soldered to its wire pads with its bead loose
   (TP36 to GND about 10 kΩ at 25 °C), JP4 bridged 1-2. The charger charges only while the TS input reads 3.97
   to 19.7 kΩ to GND, the range inside both thresholds and their hysteresis over the TS current (SLUSF65B,
   §5.5); RT2 reads inside it from about 10 °C up. With USB connected, TP36 reads 0.145 to 0.78 V to GND. A
   board brought up without RT2 takes a 10 kΩ resistor across the RT2 wire pads instead (TP36 0.37 to
   0.40 V), removed before RT2 is soldered.
2. USB only, no cell: VBUS (TP1) 4.75 to 5.5 V; VSYS (TP2) about 4.5 V; 3V3 (TP5) 3.2 to 3.4 V;
   STAT2 (TP34) at most 5.0 V when high, measured with the source used for the lot.
3. Charge: with a cell at 3.6 to 4.0 V, the charge current through cut JP1 or a current probe in the cell
   lead, and the charge light. Then the U14 trip test and, on one board, the validation with the cell warmer
   than the board (above). Observe CE at TP37 in the trip test. In the validation the housing is closed and
   TP37 is covered; the charge light shows the stop.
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
9. Microphone, in two parts: on the open board, the data line SD at TP45 (below); in the housing with the
   chestpiece adapter fitted, capture audio in standard I2S at a T5848 clock rate (for example
   32 kHz × 64 = 2.048 MHz) and check the 20 Hz end of the acoustic assembly. In the chosen mode, check the
   data line SD at TP45 while U10 releases it: R25 pulls it low slowly, so the translator must not read an
   edge there.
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
