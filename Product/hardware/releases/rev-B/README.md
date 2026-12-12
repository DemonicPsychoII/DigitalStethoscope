# Main board revision B: JLCPCB order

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
| Via covering | Epoxy Filled & Capped, JLCPCB's default process for boards of six or more layers, for via diameters of 0.15 to 0.55 mm (*PCB capabilities*, accessed 2026-12-12). Required: the vias in the exposed pads of U3 (charger) and U7 (DAC) lie in or beside the paste, and only filled and capped vias keep the solder under these pads; do not select tented or plugged. All 559 vias have a 0.30 mm hole and a 0.6 mm pad; the plated holes of J2, SW1 and J3 (0.7 to 1.0 mm) are component holes and stay open |
| Surface finish | ENIG (flat pads for the 0.4 mm pitch parts and the microphone land); boards of six or more layers do not take HASL at JLCPCB (*PCB capabilities*, accessed 2026-12-04) |
| Outer and inner copper | 1 oz / 0.5 oz |
| Minimum hole | 0.3 mm |
| Display screw holes | four plain NPTH Ø2.2 at H6–H9 in the drill file, no countersink and no extra machining; the display screws are M2 ultra-low-head screws (0.5 mm head, NBK SETS class) of the same nominal length as the housing's ISO 7046-1 screw, from the bottom |
| Build time | 7–8 days; do not select a faster build (from $132) |
| Expected board price | $52.80 for 5 boards with ENIG, before assembly (JLCPCB quote, 2026-12-04) |
| Board outline tolerance | ±0.2 mm (regular) |
| Panel | single board with edge rails **on top and bottom** (the two long sides, v = 0 and v = 36); the front edge (u = 114.3) stays free, because the module's antenna overhangs it by 6.0 mm and needs at least 7 mm of free space |
| PCBA type | Standard |
| Assembly side | top only; the one bottom-side SMT part, U14, is soldered by hand (below) |
| Tooling holes | added by JLCPCB on the rails |
| Confirm parts placement | yes, check D2 (side-view LED, lens towards the rear edge), U10 (T5848 microphone, sound port over the 0.6 mm hole, pin 1 at the lower left), U15 (UQFN-16 translator), U16 (WQFN-24 expander), U17 (SON-6 timer), U20 (SOT-23-5 regulator, LCSC's TSOT-23-5 footprint), SW2 (terminal 1 towards the rear edge), E1 and E2, and the SOT-23 parts, Q7 among them, in the placement preview |
| Mark on PCB | Remove Mark: no order number, date code or barcode; the silkscreen has no field for them |

## Parts JLCPCB does not place

| Designator | Part | Supply | Assembly |
|---|---|---|---|
| SW1 | E-Switch TL1240RQ illuminated tact switch (not in the JLCPCB library) | Mouser 612-TL1240RQ | solder by hand after assembly; the anode pad is marked "+" |
| E1, E2 | Alps Alpine EC05E1220401 encoder | Mouser 688-EC05E1220401 (no LCSC stock) | consign to JLCPCB, which places them from the CPL, or solder by hand |
| J3 | JST B2B-PH-K-S(LF)(SN) cell header, through hole, body on the bottom side | JST distributors (no LCSC stock of this part number) | solder by hand after assembly from the top side |
| RT2 | Murata NXFT15XH103FEAB050 leaded NTC, 10 kΩ, B25/50 3380 K | Murata distributors (no LCSC stock) | tape to the rear face of the cell; solder its leads to the bottom-side wire pads after assembly |
| U14 | TI TMP390A2DRLR temperature switch, SOT-563, bottom side (LCSC C5219772) | order five and spares with the LCSC parts | solder by hand on the bottom side after assembly: pin 1 (SETA, CHARGE_HOT_SET) at u 52.25, v 7.0, beside the silkscreen dot; fine tip or hot air, then inspect all six joints under magnification for bridges. It is the 38 °C charge cut-off: without it charging runs without a hot limit, so the trip test below is required for every board |
| J4 | Wire pads of the display cable | cable of the Waveshare 1.28inch LCD Module | solder the eight wires by hand (below) |

JP1, JP2, JP3 and JP4 are bridged solder jumpers and take no part; JP4 stays bridged 1-2, which
connects RT2 on the cell to the charger's TS input. In the JLCPCB BOM step the lines without
an LCSC part show no part; set them to "do not place".

JLCPCB lists nine TPS3420DDRYR (U17, LCSC C1848416) on 2026-12-03, enough for two boards; confirm
that JLCPCB allocates them before the order.

## After assembly

- Do not wash the board near the microphone port and do not use blow-off or ultrasonic cleaning;
  water must not reach the port of U10 (TDK DS-000479 Rev 1.1, §10.3).
- Cut the leads of SW1 after hand soldering to ≤ 1.5 mm.
- Solder J3 from the top side; its pins end on the top side, its body and the plug sit below the
  board.
- Solder the display harness (3M 3365/08 ribbon, 28 AWG) to the J4 pads with the board face up beside
  the top shell; the iron reaches the pads from the +u side, where the harness rise keeps 4.6 mm free.
  Connect by the module's former connector pins, not by wire colour: J4 pad 1 to module J1 pin 8 (VCC),
  pad 2 to pin 7 (GND), pad 3 to pin 6 (DIN), pad 4 to pin 5 (CLK), pad 5 to pin 4 (CS), pad 6 to pin 3
  (DC), pad 7 to pin 2 (RST), pad 8 to pin 1 (BL) (Waveshare, *1.28inch LCD Module* schematic,
  https://files.waveshare.com/upload/b/b4/1.28inch_LCD_Module_SchDoc.pdf, accessed 2026-12-03).
- Tape RT2 to the rear face of the cell beside its leads and solder its leads to the wire pads on the
  bottom side under the housing's wire channel; keep JP4 bridged 1-2.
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
  marked "+" on the bottom silkscreen next to J3.

---

Written by Claude-Opus-5.5 on behalf of Nico Friedrich running in T3 Code through Claude Code.
