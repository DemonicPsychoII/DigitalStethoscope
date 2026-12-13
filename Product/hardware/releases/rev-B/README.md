# Main board revision B: JLCPCB order

The step-by-step order is in [ORDER-GUIDE.md](ORDER-GUIDE.md): which file and which option at each
step of JLCPCB's order form.

| File | Content |
|---|---|
| `DigitalStethoscope-revB-gerber.zip` | Gerber RS-274X (X2 attributes) of the 6 copper layers (L1 to L6), paste, silkscreen, mask and outline, plus the Excellon drill files (plated and non-plated) and drill maps; upload this for the PCB |
| `gerber/` | The same files unpacked |
| `DigitalStethoscope-revB-ODB++.zip` | ODB++ of the board, as an alternative to the Gerber set for the bare board; it is fabrication data only: it does not mark every part that is not placed (R3 and the other parts soldered by hand carry no no-population attribute), so placement comes from the BOM and the CPL alone |
| `DigitalStethoscope-revB-BOM-JLCPCB.csv` | Bill of materials in JLCPCB format: Comment, Designator, Footprint, LCSC Part #, and the JLCPCB library type (Basic or Extended) |
| `DigitalStethoscope-revB-CPL-JLCPCB.csv` | Placement in JLCPCB format: Designator, Mid X, Mid Y, Layer, Rotation |
| `DigitalStethoscope-revB-schematic.pdf` | Schematic |
| `DigitalStethoscope-revB-assembly-top.pdf`, `-assembly-bottom.pdf` | Assembly drawings with every designator at its part, top and bottom (bottom mirrored) |
| `DigitalStethoscope-revB-test-points-top.pdf`, `-test-points-bottom.pdf` | Test-point map: outline and part outlines with only the test points named, each by its number n for TPn as on the silkscreen, top and bottom (bottom mirrored) |
| `DigitalStethoscope-revB-board.step.zip` | Board with all parts as STEP, in PCB coordinates (u, v, board bottom at z 0), zipped |
| `altium-outputs/` | Gerber of the six copper layers, NC drill, ODB++, BOM and pick-and-place from the Altium project's output job, with the copper, plane connections, holes and placements of the files above (`altium/scripts/altium_output_checks.py`); its ODB++ is fabrication data only, like the one above; the files above are the order set |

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
| Via covering | Epoxy Filled & Capped, JLCPCB's default process for boards of six or more layers, for via diameters of 0.15 to 0.55 mm (*PCB capabilities*, accessed 2026-12-12). Required: the vias in the exposed pads of U3 (charger) and U7 (DAC) lie in or beside the paste, and only filled and capped vias keep the solder under these pads; do not select tented or plugged. All 566 vias have a 0.30 mm hole and a 0.6 mm pad; the plated holes of J2, SW1 and J3 (0.7 to 1.0 mm) are component holes and stay open |
| Surface finish | ENIG (flat pads for the 0.4 mm pitch parts and the microphone land); boards of six or more layers do not take HASL at JLCPCB (*PCB capabilities*, accessed 2026-12-04) |
| Outer and inner copper | 1 oz / 0.5 oz |
| Minimum hole | 0.3 mm |
| Display screw holes | four plain NPTH Ø2.2 at H6–H9 in the drill file, no countersink and no extra machining; the display screws are M2 × 6 ultra-low-head screws with a Torx T4 drive (head Ø4.0 × 0.5 mm: Misumi CBSTSE2-6), from the bottom, each chosen or filed after measuring the module's standoffs (mechanics README, Display) |
| Build time | 7–8 days; do not select a faster build (from $132) |
| Expected board price | $52.80 for 5 boards with ENIG, before assembly (JLCPCB quote, 2026-12-04) |
| Board outline tolerance | ±0.2 mm (regular) |
| Panel | single board with process rails **on top and bottom** (the two long sides, v = 0 and v = 36), as wide as JLCPCB's Standard PCBA minimum of 70 × 70 mm needs, about 17 mm each, by JLCPCB's dimensioned panel drawing ([ORDER-GUIDE.md](ORDER-GUIDE.md), confirmation 4); the front edge (u = 114.3) stays free, because the module's antenna overhangs it by 6.0 mm and needs at least 7 mm of free space |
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
| Cell cutoff (in RT2's lead) | Sensata Airpax 67L040 thermostat, TO-220-2 with metal bracket, SPST normally closed, opens at 40 ± 5 °C, gold-plated contacts; second source Airpax 66L040 (8-DIP, the same setting), which needs its own place in the housing | 10 (2 boards, one accepted cutoff per device; the model of Verification 1 estimates that the part check accepts 15 to 43 % of the parts, and at those ends ten parts give at least one accepted part with an estimated 80.3 to 99.6 % and at least two with 45.6 to 96.9 %) | part check, then in series with RT2's lead on the open board; its bracket taped to the cell's underside, over the pocket of the battery cover, when the cell goes in (below) |
| R3 | 18.0 kΩ 1 % 0402 resistor, UNI-ROYAL 0402WGF1802TCE (LCSC C25762); the BOM lists it as hand-soldered and the placement file leaves it out | the shop's smallest pack | soldered by hand at the change from the bench state to attended charging (Release states, Bring-up item 3); it sets the charger's 4.2 V and 500 mA input limit |
| U14 | TI TMP390A2DRLR temperature switch, SOT-563, bottom side | 6 | solder by hand on the bottom side after assembly: pin 1 (SETA, CHARGE_HOT_SET) at u 52.25, v 7.0, beside the silkscreen dot; fine tip or hot air, then inspect all six joints under magnification for bridges. It is the 38 °C charge cut-off: without it charging runs without a hot limit, so the trip test below is required for every board |
| U17 | TI TPS3420DDRYR push-button timer, SON-6, top side; only when it is not placed by JLCPCB ([ORDER-GUIDE.md](ORDER-GUIDE.md), Step 0, route 2) | 6 | hot air and flux under a microscope, as in the guide; then the forced switch-off, Bring-up item 12 |
| J4 | Wire pads of the display harness | 8 wires per display | eight 30 AWG silicone wires, Ø0.8, cut to the mechanics length table and soldered by hand (below) |

JP1, JP2, JP3 and JP4 are bridged solder jumpers and take no part; JP4 stays bridged 1-2, which
connects RT2 on the cell to the charger's TS input. In the JLCPCB BOM step the lines without
an LCSC part show no part, R3 among them; set them to "do not place" and check that R3 shows as not placed, so that
every board arrives with charging disabled (Release states).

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
  stencil), Epoxy Filled & Capped vias in the exposed pads, the dimensioned panel with its process rails
  together with the order of 5 PCBs, 2 of them assembled with Standard PCBA, and the two vias at J2 that lie
  0.339 and 0.395 mm from a component hole ([ORDER-GUIDE.md](ORDER-GUIDE.md), "Written confirmations from
  JLCPCB", 5).
- Order the parts of the table above, the display screws (Misumi CBSTSE2-6: M2 × 6, head Ø4.0 × 0.5 mm,
  Torx T4, length +0/−0.4 mm), the display wire and the thermal gel for U14 (below);
  `Product/production/ordering-list.md` names the sources.
- Check the placement preview as listed under "Confirm parts placement".

## After assembly

Hand work in this order: the parts on the open board, the cell plug, the checks of the open board, the
display, then the housing with the gel and the cell. The board stays in the bench state, R3 not fitted, until
Bring-up item 3 (Release states); a board that came with R3 fitted has it removed before any cell is connected.
Every joint is soldered with USB and the cell unplugged.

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
- Fit the cell cutoff into RT2's lead on the open board, together with RT2, after its part check ("Charge cut-off
  at the cell", Verification 1). Solder a short AWG 30 wire from RT2's wire pad 1, the pad that connects to TP36
  through JP4 and R40, to one lead of the cutoff, and RT2's first lead to the cutoff's other lead; RT2's second
  lead goes to wire pad 2 (GND). Cut the cutoff's leads to 4 mm, slide a 6 mm piece of 2.4/1.2 mm heat-shrink sleeve over each, and solder
  each joint quickly: the terminals take 260 °C for 10 s (Sensata, *Airpax 6700 Series*, p. 2). Shrink each
  sleeve over its own joint, from the body to 2 mm past the joint. The wire from RT2's wire pad 1 is 60 mm long.
  The cutoff stays loose with RT2's bead until the cell goes in; then its bracket is laid flat and bare on the
  cell's underside and taped with a strip of polyimide tape across its body, its leads towards the cell's rear
  face, its lead exit 3.0 mm from the rear face and its edge 6.7 mm from the cell's +y side, both measured with
  a caliper to within 0.3 mm. Its sleeved joints lie in the lead room of the battery cover's pocket behind the
  cell; its two wires turn up there, apart, and are taped to the cell's rear face on either side of RT2's bead;
  above the bead the wire to pad 1 runs twisted with RT2's second lead to the pads, and their spare length lies
  folded between the rear wall and RT2 (mechanics README, Cell temperature and Assembly).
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
  §5.5); 3.3 V from TP5 lies below that and does not trip it. Charging must stop: CE (TP37) rises
  from at most 0.4 V to at least 1.3 V, the cell current falls to zero, STAT1 (TP33) and STAT2 (TP34) read high
  and the charge light goes off. Remove the lead and charging resumes. A board that keeps charging has U14, Q4 or R45
  faulty and must not charge a cell.
- Check the USB-C receptacle J2 by hand: twenty plug cycles and a sideways push on the inserted plug in
  each direction; J2 must not move on the board and its shell joints must not crack.
- Mount the display on the board before the housing, as the mechanics README (Display) and the
  electromechanical interface (section 12, step 6) describe. While the module is unchanged, measure the position
  of its connector's pad row and the standoff bores, test-fit the printed spacer frame DSPF, measure the board
  beside H6–H9, the frame's columns and the screws, and choose or file each screw by the rule given there, so
  that no screw bottoms in a standoff. Then unsolder the module's PH2.0 connector, cut the eight 30 AWG silicone
  wires to the lengths of the table for the pad row, solder them to the module pads and tape them flat to the
  module back; screw the module onto the board top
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
  electromechanical interface (section 12, U14 gel) describe: measure the cell on arrival, before its leads are cut (9.0 to 10.0 mm thick, 51.5 to
  52.0 mm long and 34.0 to 34.5 mm wide; a cell outside these ranges goes back to the seller: a shorter or narrower
  cell travels further in its bay than the cover's pocket allows for), dose the gel
  onto U14 with the printed gauge FIX2, close the device once as a trial and check the cell's flat imprint on
  the gel over U14 (Ø3.0 mm or more) before the final closing. A new cell needs a new dose.
- Validation of the charge cut-off on every device in its housing: "Charge cut-off at the cell", Verification 3,
  below.

## Release states

Every board and device is in one of four states. A state permits only what its row names; a board enters a state
only with the proof of its row, and a failed check moves it back as "If a check fails" below states.

| State | Permits | Hardware | Proof of entry |
|---|---|---|---|
| Bench | power, firmware, every check without charging, and use from the cell or from USB without charging | R3 not placed: the BOM and the placement file leave it out and the parts-matching screen shows it as not placed ([ORDER-GUIDE.md](ORDER-GUIDE.md), Step 5), or a board that came with R3 has it removed before any cell is connected. With ILIM/VSET open, or above 180 kΩ such as 220 kΩ, the charger disables charging, regulates SYS and limits the input current to 500 mA; it reads the pin when USB is connected and when CE enables charging (SLUSF65B, §6.3.6 and Table 6-1) | Bring-up item 2: with a cell of 3.1 to 4.0 V connected through a multimeter in the cell lead and USB plugged in afresh, VBUS present, CE low and TS inside RT2's charging window, no current flows into the cell; at a high system load the cell may supply current, which reads negative. STAT1 and STAT2 both read high |
| Attended charging | charging at a room temperature of 20 to 25 °C, off the patient, with a person present; the device is not in use while it charges | R3 18.0 kΩ 1 % (0402WGF1802TCE) soldered by hand; in place it reads 17.8 to 18.2 kΩ before USB is connected (4.2 V, 500 mA input limit, SLUSF65B, Table 6-1) | the installed cutoff shown to open before any cell is connected (Bring-up item 1): unpowered, TP36 to GND rises from RT2's value to above 1 MΩ or open when the cutoff alone is warmed, and returns when it cools; Bring-up items 3 and 4 on this board, with the measured cell current and the evidence of which path acted: TP36 at the board's open-input level V_open within 5 %, CE low and STAT1 low for the cutoff (Bring-up item 4); TP36 above 1.06 V and CE low for RT2's cold limit; CE high, TP36 unchanged and STAT1 high for U14 |
| Released for charging | charging without a person present, and charging while the device is in use | as attended charging | the device validation ("Charge cut-off at the cell", Verification 3) passed on this device, with its cell and its cutoff mount; repeated after a cell change or after the cutoff's tape has been lifted or renewed, and the device is in attended charging until then |
| Use on a patient with USB connected | in addition, use on a patient while USB-C is connected | as released for charging | in addition, the dielectric-strength and leakage tests of the assembled device with the intended supply (mechanics README, Patient protection) |

The tests themselves need charging before their own state is reached; these are the attended exceptions, each with a
person at the bench and USB unplugged at once if a reading leaves its range:

- bring-up items 3 and 4 on the open board, R3 fitted, the cell exposed at room temperature; only the loose sensors
  and TP35 are stimulated;
- the device validation, instrumented as Verification 3 describes, with its abort temperature.

**If a check fails.** A protection that did not act when it had to puts the board or device into the bench state:
R3 comes off its pads, with USB and the cell unplugged. This applies to a failed bring-up item 3 or 4, to an abort in
any run of the device validation, to run A or B without a stop before the abort, to a stop that TS, CE and the cell
current do not identify, to a positive cell current after a replug before the device has cooled to the release, to a
TS reading at an opening of the cutoff more than 5 % below the board's open-input level (Bring-up item 4), and to a
closing check in which charging does not stop with CHARGER_FAULT low or TS falls back into range with the cutoff
open. Where the protection acted and only a criterion of the enclosure or of the stop's
identification was missed, the device stays in attended charging: run A with its stop before the abort and a
difference above 1.8 K; run C ended by the cutoff or by U14, or by the charger's termination with the hottest cell
thermocouple above 35.0 °C; a firmware reading of CHARGER_FAULT that disagrees with TS and CE at a stop of run A or B;
a device whose firmware does not show CHARGER_FAULT, which cannot pass the closing check; and charging that does not
resume after a soak or after the closing check, until the cutoff is replaced and the validation repeated. A board that
fails any other bring-up item is set aside in the bench state.

A 10 kΩ resistor across RT2's wire pads, instead of RT2 and the cutoff, takes both cell sensors out of the TS input. It
is used only for power checks without a cell, or in the bench state.

## Charge cut-off at the cell

**Protection concept.** Four limits stop charging, each on its own path. The cell's charge range is 0 to 45 °C
(Jauch, MATD 246520).

| Limit | Sensor and place | Acts through | Charging stops | Charging resumes |
|---|---|---|---|---|
| Hot, at the cell | Cell cutoff, Sensata Airpax 67L040: bimetal thermostat, normally closed, its bracket taped to the cell's underside, over a pocket of the battery cover, in series with RT2's lead | TS input reads open | at 35 to 45 °C at the cutoff by its tolerance; at a reading of 35.0 to 39.3 °C for the parts the part check accepts | when the cutoff closes again, at least 4 °C below its actual opening and not below 20 °C; at a reading of 27.7 °C or above for accepted parts |
| Cold, at the cell | RT2, TDK B57861S0103F040 | TS input, cold threshold | below 1.9 to 6.3 °C | above 6.1 to 10.6 °C |
| Hot, at the cell | RT2 | TS input, hot threshold | above 50.8 to 58.8 °C | below 47.0 to 54.0 °C |
| Hot, on the board | U14, TMP390A2 | CE through Q4 | at 38 ± 1.5 °C at U14 | 5 °C lower |

The cutoff's opening, tolerance, reset and contact data come from Sensata, *Airpax 6700 Series, TO-220
Subminiature Bimetal Disc Thermostat*, data sheet, Rev. 05/14/2025, pp. 2 and 4,
https://www.sensata.com/sites/default/files/a/sensata-6700-series-subminiature-bimetal-disc-thermostats-datasheet.pdf,
accessed 2026-12-12; RT2's windows from the corners of `simulation/cell_temperature_corners.net` and
`simulation/cell_temperature_cutoff.net`; U14's trip from TI, *TMP390*, SBOS904A, §6.5 and Table 7-1.

**The cutoff on the TS input.** Closed, the cutoff adds at most 50 mΩ of contact resistance (Sensata, p. 2) and its
added lead about 0.15 Ω. With 0.2 Ω in series, the 512 corners of `simulation/cell_temperature_cutoff.net` keep
RT2's windows: cold stop 1.94 to 6.32 °C, hot stop 50.80 to 58.83 °C, 90 mV button level 59.6 to 63.2 °C. Open,
the cutoff leaves TS without a path to ground: the TS current drives the pin up to its internal clamp (TI,
*BQ25185*, SLUSF65B, §6.3.9.1), and the charger suspends charging and its safety timer. The data sheet gives no
value for the clamp; TI states that the BQ25185 does not charge with TS open (Alec Lehman, Texas Instruments, reply
in "BQ25185: NTC temperature threshold", TI E2E support forums, thread 1472003,
https://e2e.ti.com/support/power-management-group/power-management/f/power-management-forum/1472003/bq25185-ntc-temperature-threshold,
accessed 2026-12-12). Bring-up item 4 shows it on every board and records the board's open-input level, V_open: the
level that the clamp sets, above the upper cold threshold of 1.06 V. A TS reading within 5 % of V_open at an opening
excludes a path across the open cutoff below 0.95 × V_open / 39.5 µA − 12.7 kΩ, which would hold TS lower with the
largest TS current and RT2 at 20 °C or warmer (12.65 kΩ at most): 12.8 kΩ for the lowest level that item 4 accepts,
1.06 V, and 23.4 kΩ for a level of 1.5 V. When the cutoff closes, TS returns to RT2's value and charging resumes as
soon as RT2 reads below 19.7 kΩ, above about 10 °C. An open cutoff drives TS up, away from the 90 mV button level,
so it cannot arm factory mode. The cutoff's wires from the pocket to RT2's pads add a few centimetres of AWG 30 to
RT2's lead, far inside the 0.2 Ω of the netlist case. The TS node carries no filter capacitor; interference picked
up by the twisted wires can make TS read outside its window for a moment and pause charging.

**Contact current.** The TS current, 36.5 to 39.5 µA at most 1.06 V, lies far below the smallest switching
current Sensata rates for the gold-plated contacts, 10 mA at 5 V (p. 2). A contact that does not conduct opens TS
and stops charging; one that conducts only at times gives bursts of charging. Bring-up item 4 checks the contact at
the TS current itself, by TP36 after each opening.

**Faults.**

| Fault | Effect |
|---|---|
| Cutoff, its lead or RT2's lead open | no charging; the same as an open cutoff |
| Cutoff bridged by its leads, its joints or a conductive path across them | the cutoff is lost: at 45 °C RT2 reads 4.369 kΩ nominal, so TS sits at 0.166 V with a hard bridge and at 0.546 V with 10 kΩ leaking across the open contacts, both inside the charging window; RT2 then stops charging at 50.8 to 58.8 °C and restarts it at 47.0 to 54.0 °C, and U14 acts only with a warm board (below) |
| RT2's lead or the TS-side lead shorted to GND | TS below 90 mV, read as a held button: charging suspended; held for 10 s with USB, unplugging then enters factory mode (SLUSF65B, §6.3.8) |
| Self-heating | at most (39.5 µA)² × 32.65 kΩ = 51 µW in RT2 at 0 °C, 0.03 K with TDK's dissipation factor of 1.5 mW/K (TDK, *B57861S*, January 2018, p. 2); none in the closed cutoff |

RT2 and U14 alone do not keep the cell at or below 45 °C. The cutoff's wiring therefore must not bridge it: tape
the bracket to the cell with polyimide tape, insulate each of the two joints on its own with heat-shrink sleeve, keep the two wires apart where they leave the cutoff, and tape them to the cell's rear face on either side of RT2's bead, so that the cell, the cutoff and its wires move together and nothing presses the joints together. Look at the cutoff, its joints and its wires at every cell change.

**Bridge across the open cutoff.** With the cutoff open, a path of resistance R across it leaves TS at the TS current,
36.5 to 39.5 µA, times RT2 plus R. The charger enters its cold fault above VCOLD_ENTRY, 0.9575 to 1.0575 V, and
leaves it below VCOLD_EXIT, 0.7775 to 0.86 V (SLUSF65B, §5.5). RT2 reads 12.34 to 12.65 kΩ at 20 °C, 9.90 to 10.10 kΩ
at 25 °C and 4.29 to 4.45 kΩ at 45 °C (TDK, R/T characteristic 8016 of the B57861S, R25 and B ±1 %).
A path of 24.7 kΩ or more keeps TS in the cold fault with RT2 at 45 °C at every corner, so the cutoff still stops
charging. A path below 11.6 kΩ with RT2 at 20 °C, or below 14.1 kΩ with RT2 at 25 °C, gives no stop at any corner.
The closing check sees the device with its own cover and without wires: it fails a path that gives no stop, and one
that lets TS fall back into range while the heat is on, after the replug that follows the heat or before the cover
has cooled. A path that keeps the inhibit through the replug with RT2 at its temperature T then, but not with RT2 at
45 °C, lies in a band RT2(T) − RT2(45 °C) wide for a given thermistor:

| RT2 at the replug | Band, all corners | Width for a given thermistor |
|---|---|---|
| 20 °C | 11.6 to 24.7 kΩ | 8.0 to 8.3 kΩ |
| 25 °C | 14.1 to 24.7 kΩ | 5.5 to 5.7 kΩ |
| 30 °C | 16.1 to 24.7 kΩ | 3.6 to 3.7 kΩ |
| 35 °C | 17.6 to 24.7 kΩ | 2.1 to 2.2 kΩ |
| 40 °C | 18.8 to 24.7 kΩ | 1.0 kΩ |

RT2's temperature at the replug is not read with the cover fitted, and nothing in the check fixes it above the
room's: RT2's bead sits on the cell's rear face, not at the heated pocket, and the cutoff's opening gives the
temperature at the cutoff only. The lowest temperature RT2 can have at the replug is therefore the lowest room
temperature the check permits, 20 °C, and the closing check does not exclude a path of 11.6 to 24.7 kΩ, a band 8.0 to
8.3 kΩ wide for a given thermistor. Where a wire reaches, in bring-up item 4 and runs A and B, the reading at V_open
within 5 % excludes the part of that band below 0.95 × V_open / 39.5 µA − 12.7 kΩ ("The cutoff on the TS input"): up
to 12.8 kΩ for the lowest level that item 4 accepts, 1.06 V, up to 23.4 kΩ for 1.5 V, and the whole band from a level
of 1.55 V.

**U14, the limit on the board.** U14 is soldered into the board's bottom-side GND copper, which runs on under and
around it on the bottom layer, with the ground planes L2 and L4 above it; the cell reaches U14 only through the
top of its package and the gel. U14 reads T_board + w × (T_cell − T_board), with
w = R_board / (R_board + R_top + R_gel):

| Term | Value | Basis |
|---|---|---|
| R_board | 111.6 K/W | junction to board, SBOS904A §6.4, on TI's JEDEC test board |
| R_top | 103.4 K/W | junction to package top, SBOS904A §6.4 |
| R_gel | 16 K/W to 461 K/W | gap / (3.5 W/(m·K) × area): 0.40 mm over the Ø3.0 mm imprint gives 16 K/W; 3.1 mm over Ø3.0 mm gives 125 K/W, and over only the 1.6 × 1.2 mm package top 461 K/W. The gap runs from 0.40 mm after cycling to 3.70 mm between the board and a 9.0 mm cell less the 0.6 mm of U14 (mechanics README, Cell temperature; SBOS904A, DRL outline) |
| w | 0.48, 0.33, 0.17 | for the three R_gel values; at most 111.6 / 215 = 0.52 for a gel joint without resistance in this two-path model |

With the board at 35 °C, U14 stops charging when the cell reaches T_board + (T_trip − T_board) / w:

| w | U14 trips at 36.5 °C | at 38.0 °C | at 39.5 °C |
|---|---|---|---|
| 0.48 | 38.1 °C | 41.2 °C | 44.4 °C |
| 0.33 | 39.5 °C | 44.1 °C | 48.6 °C |
| 0.17 | 43.8 °C | 52.6 °C | 61.5 °C |

With w = 0.17, a cell at 45 °C and the board at 35 °C put U14 at 36.7 °C, below its nominal trip. U14 alone keeps a
cell heated from outside at or below 45 °C only while the board is at (T_trip − 45 °C × w) / (1 − w) or warmer:
31.5, 34.6 or 36.6 °C at the nominal trip and 34.4, 36.8 or 38.4 °C at the high trip of 39.5 °C, for the three
values of w. U14 is the independent limit on the board; the cutoff sets the limit at the cell. U14's electrical trip
is tested on every board; its thermal coupling to the cell is not tested.

**Remaining gap.** The cutoff measures the cell's underside in the rear half of the battery cover, its bracket reaching to 4 mm from the cover's middle; it is the face that a warm surface or the sun on the battery cover heats first. The part check accepts a cutoff only up to a reading of 39.3 °C, which leaves
2.7 K for the uncertainty of the check's thermocouple and thermometer and 3.0 K for the difference between the
hottest point of the cell and the cutoff's disc; the device validation measures the difference to the bracket and
allows for the disc's lag behind the bracket and for the mounting of its probes (Verification 3, run A). Heat that enters from the other
side, through the display and the board, warms the board before the cell; the validation's second run shows
whether U14 or the cutoff then stops charging in time. With the cutoff bridged, RT2 and U14 remain, with the
numbers of the fault table above.

**Warm use.** Charging pauses when the cutoff reaches its opening, a reading of 35.0 to 39.3 °C for an accepted
part, for example in a warm room or with the device held against the body, and resumes when the cutoff has cooled
below its reset, a reading of 27.7 °C or above for an accepted part, so that charging resumes in a room at 25 °C.

**Verification.**

1. Part check, every cutoff, before it is fitted. Tape the cutoff's bracket and a type K thermocouple of class 1 to
   a small aluminium block and warm the block with a hot plate, a hot-air tool at low flow or a hair dryer, at most
   1 K per minute; read the thermocouple with a UNI-T UT320D or a thermometer of at least its accuracy, and the
   contact with an ohmmeter. Accept a part that opens at a reading of 35.0 to 39.3 °C and closes again at a reading
   of 27.7 °C or above, in two cycles; record both temperatures with the part. The class 1 thermocouple reads
   within ±1.5 K from −40 to 375 °C (IEC 60584-1); UNI-T gives the UT320D's accuracy for type K as ±(0.5 % + 1)
   (UNI-T, *UT320 Series*, product page, https://meters.uni-trend.com/product/ut320-series/, accessed
   2026-12-13), ±1.2 K at 40 °C with the constant taken as 1 °C, so the chain reads within ±2.7 K. The upper limit
   is 45 °C less 2.7 K for the chain and less 3.0 K for the gradient and lag between the hottest point of the cell
   and the cutoff's disc, which the device validation bounds (run A); the lower limit of the reset is 25.0 °C plus 2.7 K, so
   that an accepted part closes in a room at 25 °C. With Sensata's band of 35 to 45 °C, 43 % of the parts open in
   the window if the openings spread evenly over the band, 34 % if they spread normally with the band as three
   standard deviations. Sensata bounds the reset only, at least 4 K below the opening and not below 20 °C (p. 4):
   if each part resets 4 K below its opening, the reset limit keeps all of these; if the resets spread evenly
   between the two bounds, 15 to 18 % of all parts pass both limits. Neither spread is published.
2. Board check, every board: the open check of bring-up item 1, unpowered, then items 3 and 4, in the attended
   exception.
3. Device validation, every device in its housing, in a room at 20 to 25 °C, in the attended exception.
   - Instruments: the device is closed with the validation cover FIX3 of the housing, a print of the battery cover
     with the same pocket, an exit for the wires through its plate behind the cell, beside J3, and a groove in its
     inner face for the cell thermocouples; every wire leaves through that exit. A multimeter in the cell lead,
     through a short adapter lead (JST PHR-2 plug in J3 to a spare J3 header, which takes the cell's plug below the
     cover), reading the signed cell current; a second multimeter on a 30 AWG wire soldered to RT2's wire pad 1,
     the TS node through JP4 and R40, against the cell's negative terminal. TP37 (CE) lies on the board's bottom
     side in front of the bulkhead, which only the open housing reaches: on the device to be validated, a 30 AWG
     wire is soldered there before the bottom shell goes on and leaves through the same exit; after the validation
     the bottom shell comes off again to unsolder it. The second multimeter reads TS and, at each stop, CE. The
     device runs a firmware that shows CHARGER_FAULT and CHARGER_STATUS on its display or its USB serial console at
     least once per second: expander U16 port P03 (pin 4) carries the charger's STAT1 as CHARGER_FAULT and port P04
     (pin 5) its STAT2 as CHARGER_STATUS. CHARGER_FAULT low with CHARGER_STATUS high is the charger's recoverable
     fault, which the open cutoff gives as a TS fault; both high is charging disabled through CE or ended by
     termination; CHARGER_FAULT high with CHARGER_STATUS low is charging (SLUSF65B, Table 6-2). Four
     fine-wire type K thermocouples of class 1 on two thermometers of the part check, two channels each, read every
     30 s: on the first thermometer, the cell's underside under the middle of the battery cover (housing x 34, y 0)
     and the cell's top face under the middle of the board (x 36, y +8); on the second, the back of the cutoff's
     bracket tab, under a small piece of polyimide tape, its wire under the body and between the two sleeves, the
     cutoff's own tape not lifted, and the board's bottom side at x 53.2, y −2.0, just outside the largest gel
     spread around U14 (9.5 mm from its centre, the spread reaching 8.1 mm). The thermocouples for the underside,
     the top face and the bracket are first taped side by side on an aluminium block at about 38 °C, each read on
     its own channel; the difference of each cell thermocouple to the bracket's is recorded and taken off its run A
     reading. Before each run, with the device at room temperature, the four thermocouples read the room. The
     validation thus needs two thermometers with two channels each, four thermocouples and two multimeters; no
     criterion of runs A, B or C uses a reading of the housing's outside.
   - Load: the device runs as in use during runs A and B, with the display on and its firmware working, the cell at
     3.6 to 3.9 V at the start and charging with at least 100 mA into the cell.
   - Abort: when the hottest cell thermocouple reads 40.8 °C before charging has stopped, switch the heat off and
     unplug USB; the device has failed. 40.8 °C is 45 °C less 2.7 K for the thermocouple and its thermometer,
     0.5 K for a reading interval of 30 s at 1 K per minute and 1.0 K for the rise after the heat is off.
   - Run A, heat from below: warm the battery cover from outside with a hot-air tool at low flow or a hair dryer
     whose ramp at the thermocouple stays at or below 1 K per minute, the air aimed at the middle of the cover, over
     the underside thermocouple (x 34, y 0), so that this thermocouple sits at the heated spot, and kept off the
     cutoff's pocket with a card; the underside thermocouple rises by at most 1 K per minute.
     Charging must stop before the abort: the cell current falls to zero or below and the TS wire rises to the
     board's V_open of bring-up item 4, within 5 %, which identifies the cutoff and shows it open without a path
     across it, and the firmware's CHARGER_FAULT reads low. At the stop the hotter of the
     two cell thermocouples, less the bracket thermocouple and corrected by its side-by-side difference, reads at
     most 1.8 K. 1.8 K is the 3.0 K that the part check leaves between the hottest point of the cell and the
     cutoff's disc, less 0.2 K for the resolution of the two readings, 0.5 K for the lag of the disc behind the
     bracket tab and 0.5 K for the mounting of the probes. The lag allowance is an estimate, as Sensata publishes no
     response time: a disc that lags 30 s behind its tab opens with the tab 0.5 K warmer than the disc at 1 K per
     minute. The mounting allowance is an assumption: a fine-wire thermocouple taped to a surface that warms reads
     below that surface, here taken as up to 0.25 K for each of the two probes, which the side-by-side difference on
     the block does not include. Switch the heat off at the stop: for 10 min the hottest cell thermocouple stays at
     or below 42.3 °C and charging stays off; above 42.3 °C, unplug USB at once. 42.3 °C is 45 °C less 2.7 K for the
     thermocouple and its thermometer: USB stays connected and charging resumes by itself as soon as the cutoff
     closes, so the soak keeps the cell within its charge range of 0 to 45 °C and not only within its discharge
     range of −20 to 60 °C (Jauch, MATD 246520). During the soak unplug USB and plug it in again: after the replug
     TS is at V_open again, within 5 %, and the cell current stays at zero or below until the device has cooled to the
     release; a positive cell current before then is a failure ("If a check fails"). As the device cools, charging
     must resume when the cutoff closes: TS returns to RT2's value, the cell current is positive again and
     CHARGER_FAULT reads high. If charging has not resumed once the device is back at room temperature, unplug USB;
     the run has failed.
   - Run B, heat from above: let the device return to room temperature, the cell at 3.6 to 3.9 V and charging,
     then warm the top shell over the board with the hot-air tool or a hair dryer, the battery cover in room air,
     the thermocouple on the cell's top face rising by at most 1 K per minute. Charging must stop before the abort,
     the cell current at zero or below, and the stop must be identified: by U14 (CE at least 1.3 V, TS within 5 %
     of its value before the stop, CHARGER_FAULT high) or by the cutoff (TS at V_open within 5 %, CE at most 0.4 V,
     CHARGER_FAULT low). The heat soak of run A applies; during it unplug USB and plug it in again: after the replug
     the same inhibit is present again, CE at least 1.3 V for U14 or TS at V_open within 5 % for the cutoff, and the cell
     current stays at zero or below until the device has cooled to the release; a positive cell current before then
     is a failure ("If a check fails"). As the device cools, U14 releases (CE at most 0.4 V, the cell current
     positive, TS unchanged) or the cutoff closes (TS back within 5 %, the cell current positive, CHARGER_FAULT
     high). A stop that neither pattern identifies is a failure.
   - Run C, heat in use: in a room at 20 to 25 °C, with the instruments above, the device closed, the display
     on and its firmware running as in use, the cell at 3.6 V or less at the start, USB plugged in: record both
     cell thermocouples, the bracket, the board, the cell current and TS every 30 s until the charge ends (the
     charge light goes off), and CE at the end. The abort of run A applies, and a cell thermocouple rising faster
     than 1 K per minute is an abort as well, as the abort's 0.5 K for the reading interval holds only up to that
     ramp. Pass: the charge ends by the charger's termination, identified by the cell current falling to its
     termination level and then to zero while TS stays within RT2's range and CE at most 0.4 V, and the hottest cell
     thermocouple stays at or below 35.0 °C, the lowest reading at which an accepted cutoff may open, so that
     charging in use does not pause. A charge that ends by the charger's termination with the hottest cell
     thermocouple above 35.0 °C does not pass: the device's own heat in use takes the cell to a reading at which an
     accepted cutoff may open, and the device stays in attended charging. A charge that the cutoff (TS high) or U14
     (CE high) ends before the abort does not pass: the device's own heat in use stops a charge at room
     temperature, and the device stays in attended charging. The record gives the rise of the cell and of the board
     above their readings at the start, the room's, during a full charge in use.
   - Restoring the device: take the validation cover off, unsolder the TS wire, take the adapter lead out and plug
     the cell into J3, take the thermocouples off without lifting the cutoff's tape, then close the device with its
     own battery cover. Before the cover closes, RT2's wire pad 1 reads about 10 kΩ to GND at room temperature.
     Closing check, with the device's own cover fitted, read through the firmware's CHARGER_FAULT (instruments
     above): the cell must take a charge, so after run C's full charge the device first runs from its cell, USB
     unplugged, until the charge light stays on with USB plugged in. Tape one of the four thermocouples to the
     outside of the battery cover over the cutoff's pocket and read it every 30 s; with USB connected the charge
     light is on and CHARGER_FAULT reads high. Warm the cover over the pocket from outside with the hot-air tool at
     low flow or a hair dryer, the reading rising by at most 1 K per minute, the rest of the device shielded with a
     card and the top shell at room temperature, until the reading reaches 41.8 °C or 20 min after the heat went
     on, whichever comes first; the heat stays on when charging stops. While the heat is on, the cover's outside,
     where the heat enters, is warmer than the cell behind it. The budget to the cell's charge limit of 45 °C: 41.8 °C
     is 45 °C less 2.7 K for the thermocouple and its thermometer and 0.5 K for the reading interval, and in 20 min a
     ramp of 1 K per minute takes the cover from a room at 25 °C to 45 °C; the replug below follows the heat and adds
     no heating. Charging must stop
     before the heating ends, the charge light going off with CHARGER_FAULT low; note the outside reading at the
     stop. CHARGER_FAULT low identifies the cutoff: the charger reports a TS fault as STAT1 low and STAT2 high, and a
     stop through CE by U14 or by termination as both high (SLUSF65B, Table 6-2). RT2 cannot give the TS fault in
     this check: it stops charging below 1.9 to 6.3 °C and above 50.8 to 58.8 °C, and the check warms the cell from
     a room at 20 to 25 °C and keeps it below 45 °C. From the stop on, the light stays off and CHARGER_FAULT low
     without interruption while the heat is on. At 41.8 °C or 20 min, switch the heat off and at once unplug USB and
     plug it in again: within 10 s CHARGER_FAULT reads low again and the light stays off. The light then stays off and
     CHARGER_FAULT low until the outside reading has fallen 3.8 K below its reading at the stop. The cutoff closes only 4 K or more below its opening (Sensata, p. 4), its opening lies at or below the
     temperature of the cover's outside at the stop, and as the cover cools its outside is cooler than the cutoff
     behind it; 0.2 K is the resolution of the two readings. As the cover cools further, CHARGER_FAULT returns high
     and the charge light comes on again; if they have not once the outside reading is back at room temperature,
     unplug USB: the closing check has failed ("If a check fails"). Pass: all of these. A light that comes on again,
     or CHARGER_FAULT that returns high, while the heat is on, after the replug or before the outside reading has
     fallen 3.8 K below its reading at the stop, is a failure ("If a check fails"): TS has fallen back into range
     with the cutoff open ("Bridge across the open cutoff"). A stop with CHARGER_FAULT high, by U14 or by
     termination, is not a pass: switch the heat off, let the device cool to room temperature, after a termination
     run the cell down again as above, and repeat the check once, the top shell kept at room temperature. A charge
     light still on at the end of the heating, or a second stop without CHARGER_FAULT low, is a failure ("If a check
     fails"). A device whose firmware does not show CHARGER_FAULT cannot pass the closing check and stays in attended
     charging.

**If the validation fails**, "If a check fails" (Release states) decides. An abort in any run, run A or B without a
stop before the abort, a stop that TS, CE and the cell current do not identify, or a closing check in which charging
does not stop with CHARGER_FAULT low or TS falls back into range with the cutoff open: the protection did not act, R3
comes off, and the device is in the bench state. A positive cell current after a replug
before the device has cooled to the release, and a hottest cell thermocouple above 42.3 °C during a soak, count as
an abort. In run A, a stop before the abort with a difference above 1.8 K between the hotter cell thermocouple and
the bracket means the cutoff sits too far from the hottest point: it already lies on the heated face, in the rear
half of the cover; the device stays in attended charging, the cutoff moves nearer the middle of the cover, for which
the cover's pocket moves in a new print of the cover, and the validation is repeated. A run C that ends by the cutoff
(TS high) or by U14 (CE high) before the abort, or by the charger's termination with the hottest cell thermocouple
above 35.0 °C, with runs A and B passed, means that the device's own heat in use brings the cell into the cutoff's
range at room temperature; the device stays in attended charging. A CHARGER_FAULT reading that disagrees with TS and
CE at a stop of run A or B leaves the closing check without its identification: the protection acted, and the device
stays in attended charging until the firmware's reading agrees. Charging that does not resume after a soak or after
the closing check means the cutoff or its contact does not close again: the device stays in attended charging, and the
validation is repeated after the cutoff is replaced. A TS reading at an opening more than 5 % below the board's
open-input level means a path across the open cutoff: the protection is impaired, R3 comes off, and the device is in
the bench state.

## Conditions of use

- Charging and use follow the release state of the device ("Release states"): bench, attended charging, released
  for charging, use on a patient with USB connected.
- Charge at room temperature, not in direct sun or on a warm surface. Charging pauses when the cutoff reaches its
  opening and resumes when it has cooled ("Charge cut-off at the cell").
- Potentials in the cell bay. The cell's negative terminal is board ground (GND), and with USB connected GND is
  the USB supply's return: this revision has no galvanic isolation from USB. The cell cutoff's two contacts lie in
  the TS path between RT2 and GND, at 0 to about 1.1 V against GND while charging is allowed and up to the TS pin's
  clamp when open, never above the pin's absolute maximum of 5.5 V (SLUSF65B, §5.1). Its nickel-plated copper
  bracket is connected to neither contact: Sensata gives 1480 V AC (60 Hz, 1 s) dielectric strength and 100 MΩ at
  500 V DC from the terminals to the case (*Airpax 6700 Series*, p. 2), so the bracket floats. With USB connected,
  the contacts, like every conductor of the electronics, sit within a few volts of the USB supply's output, at
  whatever potential that supply holds against earth and the patient. In its pocket of the battery cover the cutoff
  keeps 8.0 mm or more along any path to the cover's openings and to the cover screw, and 1.2 mm of wall without a
  seam towards the outside (mechanics README, Patient protection).

## Bring-up

Each check names the board state and its release state ("Release states"); a board that fails one is set aside in the
bench state ("If a check fails"). A jumper cut for a check (JP1 in
items 3 and 10, JP2 in item 7) is bridged again with solder before the board goes into the housing.

1. Before the first power, in the bench state (R3 not fitted): the polarity of the cell plug; RT2 and the cell
   cutoff soldered, RT2's bead and the cutoff loose; JP4 bridged 1-2. Unpowered, TP36 to GND reads RT2 through the
   closed cutoff: about 10 kΩ at 25 °C, 8.1 kΩ at 30 °C, 12.5 kΩ at 20 °C. Then show, before any cell is connected,
   that the installed cutoff opens: still unpowered, warm the cutoff alone with a hot-air tool at low flow or a hair
   dryer, RT2 and the board shielded with a card; at its opening TP36 to GND rises from RT2's value to above 1 MΩ or
   open, and it returns when the cutoff cools. Above 1 MΩ no path across the open cutoff can hold TS below the pin's
   open-input level: the TS current, 36.5 µA or more, through 1 MΩ would give 36.5 V, above the 5.5 V the pin
   tolerates (SLUSF65B, §5.1). The opening is the bimetal's snap and does not depend on the current; the contact at
   the TS current itself is checked powered in item 4. A cutoff that does not open
   is replaced. With USB connected, TP36 reads 0.37 to 0.40 V at 10.0 kΩ. Take item 11's start-up peak at this first power:
   the oscilloscope's probe on TP41 (3V3_CONVERTER) and its ground spring on TP7 (GND, 6.1 mm from TP41, top side),
   triggered by plugging USB in. The charger restarts charging across its
   thresholds, hysteresis and TS current only while TS reads 3.975 to 19.7 kΩ (0.145 V at 36.5 µA to 0.7775 V at
   39.5 µA, SLUSF65B, §5.5), which RT2 covers from about 10 °C to about 47 °C. A 10 kΩ resistor across RT2's wire
   pads serves only for power checks without a cell.
2. The module arrives without firmware. On USB the board stays on, because VBUS holds the converter's enable
   through D6, and the module's USB Serial/JTAG controller enumerates on the host, through which the first image
   is flashed (Espressif, *ESP32-S3 Series Datasheet*, v2.2, 2026-03-05, §4.2.1.8,
   https://www.espressif.com/sites/default/files/documentation/esp32-s3_datasheet_en.pdf, accessed 2026-12-01).
   On the cell alone, or a supply at J3 set to 4.2 V, USB unplugged, before the first image is flashed: a press of
   Start/Stop brings 3V3 (TP5) up only while it is held, and item 11's start-up peak is taken on this press, because
   no firmware sets POWER_HOLD (GPIO46, TP32): 3V3 falls when Start/Stop is released, and after 10 to 15 s held,
   U17 switches it off (item 12). USB only, no cell, from a USB-C charger, which supplies 500 mA without
   configuration (item 5) and switches VBUS on only when it sees a pull-down on CC; a USB-A to USB-C cable supplies
   VBUS either way and shows nothing. The plug is inserted once each way round, which shows the CC pull-downs of J2
   in both orientations: VBUS (TP1) 4.75 to 5.5 V; VSYS (TP2) about 4.5 V; 3V3 (TP5) 3.2 to 3.4 V; STAT2 (TP34) at
   most 5.0 V in its high state, measured with the source used for the lot; without a cell STAT2 may toggle. Then the
   proof of the bench state: USB unplugged, connect a cell of 3.1 to 4.0 V through a multimeter in the cell lead (a
   short adapter lead from a JST PHR-2 plug to a spare J3 header, or through cut JP1), and plug USB in afresh. Three
   readings exclude the other causes of a charger that does not charge: VBUS (TP1) 4.75 to 5.5 V, a valid input; CE
   (TP37) at most 0.4 V, charging not inhibited; TS (TP36) 0.145 to 0.7775 V, inside RT2's charging window (item 1).
   With these, no current flows into the cell (a multimeter range that resolves 0.1 mA reads zero or a negative
   current), and STAT1 and STAT2 read high. Item 3, with the same cell, adapter lead and multimeter, is the control
   that this set-up shows a charge current: its current is positive. With a valid input, CE low and TS in its
   window, a charger with charging enabled starts a charge cycle (SLUSF65B, §6.1.1) on any cell in this range: it
   pre-charges below VLOWV, 2.9 to 3.1 V, and fast-charges above it towards the 4.2 V regulation (§5.5). Its
   recharge threshold, 100 mV below the regulation as a typical value (§5.5), governs only the restart after a
   termination. So a cell of 3.1 to 4.0 V shows whether charging is disabled. 3.1 V lies above the highest
   over-discharge detection voltage of the pack's protection, 3.05 V (3.00 ± 0.05 V), at which the pack's output
   may be switched off (Jauch, MATD 246520). A
   cell outside 3.1 to 4.0 V is set aside for this proof and charged later on a board in attended charging; a cell
   that arrives below 3.0 V, the cut-off voltage of its data sheet, is not used at all. Jauch delivers the pack at
   30 % charge or less (MATD 246520).
3. Attended charging: USB and the cell unplugged, solder R3 (18.0 kΩ; 17.8 to 18.2 kΩ in place). Connect the cell
   through the meter, then plug USB in: the signed cell current is positive and at least 100 mA (the input limit and the system
   load can hold it below the programmed 397 to 485 mA); CE (TP37) at most 0.4 V, STAT1 (TP33) high, STAT2 (TP34)
   low, the charge light on. Then the U14 trip test (After assembly): CE at least 1.3 V, the cell current at zero or
   below, TP36 unchanged, STAT1 (TP33) and STAT2 (TP34) both high: the charger reports charging disabled, not a
   fault (SLUSF65B, Table 6-2). TP33, TP34, TP36 and TP37 lie on the bottom side and are covered in the housing; the
   device validation brings its own leads for TS and CE and reads STAT1 through the firmware (Verification 3).
4. TS paths, every board, in the attended exception, with the cell charging at room temperature, the signed cell
   current on one multimeter and TP36, CE (TP37), STAT1 (TP33) and STAT2 (TP34) on a second:
   - Cutoff: warm the cutoff alone with a hot-air tool at low flow or a hair dryer, RT2, the cell and the board
     shielded from the air with a card. At its first opening TP36 rises to the board's open-input level, which lies
     above 1.06 V; record it as V_open (Charge cut-off at the cell, The cutoff on the TS input). With item 1's
     isolation above 1 MΩ, it is the level of the pin's clamp. At each opening the cell current falls to zero or
     below, CE stays at most 0.4 V, STAT1 (TP33) reads low and STAT2 (TP34) high: the charger reports the open TS
     input as a TS fault (SLUSF65B, Table 6-2), which tells the cutoff from U14 when the device is closed; at the
     second and third opening TP36 reads V_open within 5 %. While it is open, unplug USB and plug it in again: after
     the replug TP36 is at V_open again, within 5 %, and the cell current stays at zero or below until the cutoff
     closes. When it has cooled below its reset, TP36 returns to its value before the cycle, within 5 % at the same
     room temperature, STAT1 reads high again and charging resumes: this checks the contact at the TS current
     itself. Three cycles.
   - Cold: RT2's bead in a sealed bag in ice water: TP36 above 1.06 V, no cell current, CE low; out of the ice
     water, charging resumes above 6.1 to 10.6 °C.
   - Short: short RT2's wire pads for at most 3 s: TP36 below 90 mV, no cell current; released, charging resumes.
     A short held for 10 s arms factory mode for the next USB removal (SLUSF65B, §6.3.8).
   - On one board, RT2's hot limit: warm RT2's bead beside a thermocouple with the cutoff kept cool; charging stops
     at 50.8 to 58.8 °C, within the thermocouple's uncertainty, with TP36 below 0.125 V and CE low, and resumes
     below 47.0 to 54.0 °C.
   A board that passes items 3 and 4 is in attended charging. A board that fails goes back to the bench state: R3
   off its pads.
5. Input current before the module configures USB: measure the VBUS current with the device off and on;
   the board draws up to the 500 mA input limit as soon as VBUS is present, so its source must supply 500 mA
   without configuration: a USB-C charger or a dedicated charging port. A computer port or a hub may hold an
   unconfigured device to 100 mA; program the board from one on which it stays on.
6. Headphones: a click in the left earpiece when the plug goes in with the driver running is expected from
   the tip bleed; check the level with the firmware's ramp.
7. Expander: with 3V3 removed (JP2 cut on one board only) and USB present, CHARGER_FAULT (TP33) and the
   charge light still follow the charger; the expander inputs must not hold them.
8. Status light: green and blue at full duty from 3.3 V; a dim channel is a high forward-voltage bin.
9. Microphone. Prerequisite: a firmware image built for revision B that receives U10 in standard I2S at a T5848
   clock, 2.0 to 3.7 MHz with 64 clocks per frame or 600 to 800 kHz with 48 (TDK DS-000479 Rev 1.1, Table 7). On
   the open board: the bit clock at TP43 inside one of these ranges and the word select at TP44 at the frame rate;
   SD on both sides of the translator U15, at TP45 (1.8 V) and TP15 (3.3 V), with the same data; and SD at TP45
   while U10 releases it: R25 pulls it low slowly, so the translator must not read an edge there. In the housing,
   with the chestpiece adapter fitted: the acoustic check of the 20 Hz end, with the stimulus and pass criterion
   that the firmware image for revision B defines.
10. Off-state current: with the device off and no USB, the cell current through cut JP1 (on a µA range resolving 1 µA) and the voltage at
    TP5 (3V3, it must stay at 0 V). R5 (100 kΩ) pulls STAT1 up from VSYS into P03 of the unpowered expander U16:
    TP33 (STAT1) within 0.1 V of the cell voltage shows that no current flows into U16; a lower reading V shows
    (cell voltage − V) / 100 kΩ flowing into U16, at most (4.2 V − 0.6 V) / 100 kΩ = 36 µA. Record it with the
    off-state current.
11. Converter output at TP41 (3V3_CONVERTER), with an oscilloscope of at least 100 MHz, the probe on TP41 and its
    ground spring on TP7 (GND, 6.1 mm away; TP29 lies 72.8 mm away):
    - Start-up peak, on the cell or a supply at J3 at 4.2 V with USB unplugged, triggered by a press of
      Start/Stop, and on USB without a cell, triggered by plugging USB in: the peak stays at or below 3.6 V, the
      module's maximum supply (Espressif, *ESP32-S3-WROOM-1 & WROOM-1U Datasheet*, v1.8, 2026-03-02, VDD33 3.0 to
      3.6 V, https://www.espressif.com/sites/default/files/documentation/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf,
      accessed 2026-12-01). The simulation with TI's converter model gives at most 3.46 V at the nominal setpoint
      and 3.55 V at the highest (design notes, 3.3 V rail).
    - Fallback for a board above 3.6 V, before it is powered again: R8 511 kΩ is replaced by 499 kΩ, UNI-ROYAL
      0402WGF4993TCE (LCSC C25793, Extended, 232,239 in stock at JLCPCB on 2026-12-12). With VFB 0.5 V ± 1 % and
      R9 = 91 kΩ, both resistors ± 1 %, the setpoint becomes 3.24 V (3.16 to 3.33 V) instead of 3.31 V (3.22 to
      3.40 V), which lowers the peak by about 0.07 V; the simulated load step dips 0.08 V below the setpoint (design
      notes, 3.3 V rail), so the rail stays at 3.08 V or more, above the module's 3.0 V. Measure the peak again; a
      board that still exceeds 3.6 V is not used.
    - Ripple at the highest load, recorded: C7 joins the output through 12 mm of bottom-layer track, so C6 alone sits
      at the pin.
12. Forced switch-off, every board, before the housing is closed: on the cell or a 3.7 V supply at J3, USB
    unplugged, hold Start/Stop and keep it held. 3V3 (TP5) comes up at once; 10 to 15 s later U17 pulls
    POWER_KILL (TP38) to about 0 V and 3V3 falls to 0 V (TI TPS3420, SBVS211B, §6.6, §7.4). After release the
    board stays off. 3V3 still present after 16 s means U17 does not act; 3V3 that does not come up or falls at
    once means POWER_KILL is held low. A board that shows either is not closed into a housing.
13. Programming pads J5, with a Tag-Connect TC2030-IDC-NL cable and a 3.3 V USB-UART adapter: pin 1 carries the
    board's 3V3, so the adapter does not feed it. TX and RX pass the 1 kΩ resistors R80 and R79 on their way to the
    module. With the board on USB, the ROM's boot messages appear at 115200 baud after a press of RESET (S4); with
    BOOT (S3) held during RESET, an image flashed through J5 at 921600 baud verifies.

---

Written by Claude-Opus-5.5 on behalf of Nico Friedrich running in T3 Code through Claude Code.
