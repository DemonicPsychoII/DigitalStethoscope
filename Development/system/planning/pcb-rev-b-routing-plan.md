# Main board revision B: routing plan

For the agent that routes `Product/hardware/kicad/DigitalStethoscope.kicad_pcb` on branch
`product/pcb-rev-b-round-2`. The board is ordered once; the result of this plan is a board with no
open connection and no copper error. Read `Product/hardware/README.md` (generation flow and checks)
and [pcb-rev-b-routing-finish.md](pcb-rev-b-routing-finish.md) (rule table and per-block layout
rules, written for routing by hand in Altium) first. This plan replaces the "route by hand in Altium"
path of that note; its rule table and block rules stay valid.

Everything here is on the KiCad side. Do not write under `Product/hardware/altium/`, do not start
or stop Altium, and do not run `altium_copper_import.py` or the Altium build. The Altium project is
regenerated after the routing.

## 1. Coordinates, layers, tools

- Board coordinates (u, v) in mm from the lower left board corner seen from the top.
  KiCad: x = 100 + u, y = 100 − v. All coordinates in this plan are (u, v).
- Layers: L1 = `F.Cu` (parts, short connections, converter loop, USB pair), L2 = `In1.Cu` (GND plane),
  L3 = `In2.Cu` (long signals), L4 = `In3.Cu` (GND plane), L5 = `In4.Cu` (3V3 plane with the VSYS region
  u 14.5…33.4, v 20.5…37.0), L6 = `B.Cu` (remaining signals). No track on L2, L4, L5.
- KiCad 9 Python: `"$LOCALAPPDATA/Programs/KiCad/9.0/bin/python.exe"` (called `KP` below),
  `kicad-cli.exe` beside it (`KC`). Java 25 and Freerouting 2.6 are at `C:/Users/nicop/pcbwork/jre/jdk-25.0.5.1+2-jre/bin/java.exe`
  and `C:/Users/nicop/pcbwork/freerouting/freerouting.jar` on this machine. Run one Java process at a
  time and never stop processes by a blanket name.
- All commands run from `Product/hardware/kicad/generator`.

## 2. Starting state

The board at the head of the branch is bare: 221 parts, the planes on L2, L4 and L5, no track, no via,
460 open connections. 194 of them are GND, 3V3 and VSYS pads that only need a via into their plane.

The placement differs from the autorouted board of tag `pcb-rev-b-autorouted-26-open` in 29 parts
(section 3). Copper of that tag or of the abandoned Altium attempt does not fit this placement; do not
import either.

## 3. Placement review

### 3.1 What was measured

`ratsnest_metrics.py` computes, per net, the minimum spanning tree over the pad centres (GND, 3V3 and
VSYS left out, because they end in plane vias), its length, and the number of crossings between
lines of different nets. Run `KP ratsnest_metrics.py` for the table and the 5 mm crossing map.

| Region | Pads | Pads/cm² | Ratsnest before → after (mm) | Crossings before → after |
|---|---|---|---|---|
| Rear: USB, charger, jack (u 0…22) | 141 | 17.8 | 269.0 → 291.4 | 99 → 103 |
| Converter and display pads (u 22…36) | 66 | 13.1 | 488.3 → 443.3 | 165 → 162 |
| Centre between the display screws (u 36…62) | 180 | 19.2 | 1477.9 → 1455.5 | 486 → 462 |
| Microphone and Start/Stop (u 62…90) | 109 | 10.8 | 1246.5 → 1240.1 | 438 → 431 |
| Module (u 90…114.3) | 86 | 9.8 | 369.7 → 367.3 | 120 → 117 |
| Congested centre (u 45…72, v 11…24) | 102 → 99 | 29.1 → 28.2 | 1150.1 → 1128.9 | 358 → 325 |
| Whole board | 582 | 14.1 | 3851.3 → 3797.5 | 1308 → 1275 |

The rear got slightly worse because R49 left its place above U4 (3.2). The ratsnest numbers move
little, and they cannot move much: of the 1308 crossings, 1228 involve a
line longer than 12 mm, which crosses the same lines whatever way a resistor is turned. The nets with
the most crossings are the long ones (I2C_CLOCK 95, I2C_DATA 90, CHARGE_ENABLE 84, BOOT 84,
BATTERY_TEMPERATURE 71). Rotation is therefore not what closes this board. Two other things are:

1. **Escape blockers.** The connections the autorouter left open were not long ones in crowded
   channels. Most were short connections that have no legal path at all on the placement, because a
   capacitor or a jumper stands in front of the pin, or because a rule area forbids the via the pin
   needs. Table 3.2 lists each one with the measured gap. These are fixed by placement.
2. **Layer use.** L6 under the cell (u 8…62) carries no part except U14 and may carry tracks; the
   long rear-to-centre nets belong there, in lanes (section 7), instead of in the top layer between the
   fine-pitch parts.

### 3.2 Escape blockers found, and the fix

A 0.15 mm track needs a 0.45 mm gap between two foreign pads (0.15 + 2 × 0.15).

| Open at the tag | Cause on the old placement (measured) | Fix |
|---|---|---|
| U15 pin 14 – C37 (1V8_MICROPHONE), 0.9 mm apart | C37 stands 0.23 mm left of U15's pin column with its GND pad at pin 14 and its 1V8 pad at the GND pins 15/16; no track fits the 0.23 mm gap, and pin 13 (3V3) cannot leave either | C37 turned (1V8 pad at pin 14, GND pad at pins 15/16) and moved 0.45 mm left: gap 0.68 mm; C38 moved 0.46 mm up to clear C37 |
| U16 pin 22 (EXPANDER_INTERRUPT) – R58, TP40 | Pin 22 lies between the 3V3 pins 21 and 23, and C39's 3V3 pad sits 0.43 mm above all three: the pin is walled in on the top layer | C39 moved 0.71 mm up, R58 0.53 mm up: pin 22 drops into a via at (56.705, 21.55) below C39, the 3V3 pins pass it on both sides |
| U10 pin 2 (MICROPHONE_CHANNEL_SELECT) – R71 | Pin 2 is an inner pad: 0.18 mm to the GND ring, 0.30 mm to pin 1; it can only be reached from below, and R71 sat above the microphone | R71 moved below pin 2 (0.5 mm straight stub) |
| GND of U10 (pin 3, seal ring), R71, C27; 1V8_MICROPHONE island | The adapter seal land forbids vias (and bottom copper) within Ø10.0 of the sound hole (67.3, 18.0), so no via is possible within 5.3 mm of it; L3 carries no track under U10. Every net of the island must leave on the top layer, and the old arrangement made that non-planar | Island re-arranged: C27 turned, C28 moved onto U20 pin 1, R71 moved; routed and verified by job 40 (section 6.4) |
| DAC_WORD_CLOCK, DAC_DATA (U7 pins 6, 5) | C16's 1V8 pad lies 0.57 mm below the tips of pins 5, 6 and 7; C14 and C16 each sat 0.9…1.5 mm to the right of the pin they decouple | C14 moved 1.13 mm and C16 1.17 mm left, under pins 2 and 3; pins 5…8 are free below |
| HEADPHONE_LEFT_DRIVER (U7 pin 27) | C22's GND pad 0.44 mm in front of pin 27; a 0.25 mm audio track needs 0.55 mm, a neck 0.45 mm | C22 moved 0.3 mm left: 0.74 mm |
| U7 pin 21 (3V3_AUDIO) | C20 had its GND pad towards the pin | C20 turned |
| I2C_DATA, I2C_CLOCK, FUEL_GAUGE_ALERT at U4 | R49's VBUS pad 0.26 mm above the tips of pins 7 and 8; D1 and U19 leave 0.39 mm on the left: pin 8 has no exit | R49 moved to (13.4, 21.9), beside R50's VBUS pad; the strip above U4 is free for two vias |
| FUEL_GAUGE_ALERT, EXPANDER_INTERRUPT and the other five lines at U16 pins 1…6 | JP4 (2.6 × 4.7 mm courtyard) stood between the DAC and the expander and left a 1.30 mm strip for six pins that all need a via | JP4 moved to (39.0, 16.0), next to R40 and RT1, which it connects; the strip is 3.57 mm wide (U7 pin tips u 50.95 to U16 pads u 54.52) |
| BATTERY_TEMPERATURE_NTC R40 – JP4, 13.6 mm across the DAC | JP4 on the far side of the DAC from both parts it connects | Same move: R40 – JP4 3.9 mm, RT1 – JP4 3.3 mm |

### 3.3 Every changed part

Orientation is the KiCad footprint orientation in `design.py`. "Pad n at" names where the pad now lies.

| Part | Old (u, v, °) | New (u, v, °) | Reason |
|---|---|---|---|
| C14 | 47.68, 12.7, −90 | 46.55, 12.7, −90 | Under U7 pin 2 (3V3); frees pins 5…8 |
| C16 | 48.87, 12.7, −90 | 47.7, 12.7, −90 | Under U7 pin 3 (1V8); frees pins 5…8 |
| C20 | 47.65, 21.09, −90 | 47.65, 21.09, 90 | 3V3_AUDIO pad towards U7 pin 21 |
| C22 | 44.4, 17.6, 90 | 44.1, 17.6, 90 | 0.74 mm for the left headphone output past its GND pad |
| C26 | 27.12, 9.29, 0 | 27.12, 9.29, 180 | Coupled pad towards C25: 5.2 → 3.0 mm |
| C27 | 63.42, 19.2, 0 | 63.42, 19.2, 180 | 1V8 pad at U10 pin 7 (0.79 mm), GND pad outwards, where a via is allowed |
| C28 | 64.3, 15.43, 90 | 62.5, 16.4, 180 | On U20: 3V3_MICROPHONE pad above pin 1, GND pad above pin 2; frees the strip left of U10 |
| C37 | 68.4, 23.5, 90 | 67.95, 23.5, −90 | See 3.2 |
| C38 | 67.26, 24.99, 90 | 67.26, 25.45, 90 | Clears C37's courtyard; 2.19 mm to U15 pin 13 (limit 2.5) |
| C39 | 56.75, 22.19, 90 | 56.75, 22.9, 90 | See 3.2; 1.93 mm to U16 pin 23 |
| C40 | 48.7, 6.2, 180 | 48.7, 6.2, 0 | DISPLAY_SUPPLY pad towards R63: 5.6 → 4.1 mm |
| D5 | 20.25, 4.74, 0 | 20.25, 4.74, 180 | HEADPHONE_DETECT pad towards R38: 6.8 → 5.2 mm |
| JP4 | 52.47, 19.11, −90 | 39.0, 16.0, 90 | See 3.2. Pad 3 (board NTC) up towards RT1, pad 2 to R40, pad 1 (cell NTC) down towards the rear |
| R3 | 15.0, 23.4, 90 | 15.0, 23.4, −90 | Signal pad towards U3: 6.1 → 5.1 mm |
| R4 | 16.4, 23.4, 90 | 16.4, 23.4, −90 | Signal pad towards U3: 5.8 → 4.7 mm |
| R6 | 4.8, 17.2, 90 | 4.8, 17.2, −90 | LED pad towards D2, VBUS pad towards J2 |
| R7 | 14.9, 18.6, 90 | 14.9, 18.6, −90 | FUEL_GAUGE_ALERT pad towards U4 pin 5: 2.3 → 1.8 mm |
| R10 | 43.08, 30.05, 90 | 43.08, 30.05, −90 | Gate pad towards Q1: 4.3 → 3.5 mm |
| R38 | 23.67, 9.22, 180 | 23.67, 9.22, 0 | HEADPHONE_SWITCH pad towards J1 |
| R42 | 56.4, 12.2, 180 | 56.4, 12.2, 0 | CHARGE_COLD_SET pad towards U14 |
| R49 | 11.57, 20.79, 90 | 13.4, 21.9, 0 | See 3.2 |
| R58 | 57.37, 24.02, 0 | 57.37, 24.55, 0 | Clears C39 |
| R61 | 93.02, 18.27, 0 | 93.02, 18.27, 180 | Module pad towards U1 pin 20: 2.5 → 1.5 mm |
| R64 | 100.8, 5.41, 0 | 100.8, 5.41, 180 | Module pad towards U1 pin 31 |
| R68 | 75.8, 22.85, 0 | 75.8, 25.12, 180 | Translator pad towards U15; R68 and R70 swap places so that the three translator outputs reach their resistors on the top layer without crossing (U15 pins 12, 11, 10 from left to right fan out to the top, middle and bottom resistor) |
| R69 | 75.65, 23.99, 0 | 75.65, 23.99, 180 | Translator pad towards U15 |
| R70 | 75.84, 25.12, 0 | 75.84, 22.85, 0 | Swap with R68 |
| R71 | 64.6, 20.4, 0 | 66.05, 15.5, −90 | See 3.2 |
| R74 | 56.95, 8.3, 0 | 56.95, 8.3, 180 | Both pads nearer their neighbours |

Not changed although a rotation search proposed it: Q3 (its CELL_POSITIVE pad already faces J3, which
the 0.5 mm supply track needs), D4, Q1, Q4, Q6, R5 (trade one connection against another), and every
IC. The ICs keep their orientation because their capacitors and the construction scripts are placed
on them.

Fixed and untouched: J1…J5, E1, E2, SW1, SW2, S3, S4, D1, D2, U1, U10, U14, RT2, Y1 with C33/C34,
H1…H9, the fiducials, every test point, and the converter and charger blocks (U5, L1, C5, C6, C7, U3).

### 3.4 Checks on the new placement

KiCad ERC 0 violations; schematic sheets unchanged; KiCad DRC with schematic parity: 0 errors,
31 parity items as before the change (30 unconnected-pad net names, 1 footprint type, both closed by
`finish.py`), 460 unconnected; no courtyard overlap; `decoupling_checks.py` 0 violations (worst
U17.4 2.48 mm, unchanged); `plane_checks.py` clean; `board_checks.py` reports only the silkscreen
findings of a board on which `silkscreen.py` has not run (as before the change).

For the housing: no part changed its side; nothing was added to or moved on the bottom. JP4 is a
solder jumper without a body; it now lies under the display harness guide (cross bar u 38.8…40.3,
height limit 1.0 mm) and in the 2.2 mm zone. `design.DISPLAY_HEIGHT_LIMITS` is checked by no script,
so confirm a bridged jumper there with the fit check after the release. All other moved parts are
0402 and 0603 parts that stay within 1.3 mm of their old place, except C28 (2.0 mm) and R49 (2.1 mm).

## 4. Starting point: decision

**Start from the bare board at the head of the branch. Lay the blocks of section 6 in order, by the
construction scripts and by job files, and use Freerouting only for the remainder (6.9). Do not
start with Freerouting, and do not expect it to close the board.**

Evidence:

| Run on the new placement | Result |
|---|---|
| Construction as in the README (converter, neck-downs, USB pair, job 31, long signals, return vias, job 32), then Freerouting 2.6, optimiser off, 30 passes | Job 32 already failed four nets (CHARGER_FAULT, FUEL_GAUGE_ALERT, I2C_CLOCK, I2C_DATA: "no path from U4.8"). Freerouting started at 142 unrouted items and stood at 37 after pass 26, between 37 and 43 since pass 18. The run reached its 100-minute limit before pass 30 and wrote no session, so there is no KiCad count; Freerouting's own count is not the KiCad count of the earlier runs (22…26 open), and the two must not be compared as one number |
| Converter, neck-downs, USB pair, job 42, job 31, job 40, job 41 | 460 → 400 open, KiCad DRC 0 errors |
| The same, then long signals and return vias | 387 open, KiCad DRC 0 errors, all 13 long signals closed |

What this shows: an autorouter does not close this board from the new placement either. It plateaus
again, and where a greedy router works first near a fine-pitch part it closes the part in (U4 pin 8).
The connections that stayed open at the tag are closed by planned copper where this plan lays them
(microphone island, expander interrupt, DAC clocks, fuel gauge), each with 0 DRC errors, and the
construction scripts and the long-signal router work on top of them. The remaining 387 connections
are 194 plane pads and 193 signal and supply connections; none of the remaining ones has been laid
yet, so sections 6.2, 6.5 (rest), 6.6, 6.8, 6.9 and 7 are a plan, not a result.

Do **not** run `hard_net_copper.py repairs/32-hard-signals.json`: jobs 40, 41 and 42 replace it, and
its grid router is what walled in U4.


## 5. How to execute

### 5.1 Mechanism

Three tools, in this order of preference for a given connection:

1. **Planned copper in a job file** (`repairs/NN-name.json`, laid by `KP repair_routes.py <board> <job>`):
   `"tracks": [[net, layer, [[u, v], …], width], …]`, `"vias": [[net, u, v], …]`. With `"nets": []` the
   script only lays the planned copper. Use this for every connection this plan gives coordinates for
   and for every fan-out of a fine-pitch part. Jobs 40, 41 and 42 are in the repository and verified.
2. **The grid router of `repair_routes.py`** for a named list of nets (`"nets": [...]`, optional
   `"layers"`, `"box"`, `"area"`): it joins the open islands of those nets on the allowed layers around
   existing copper. Use it per block with the layer restriction of section 7, a few nets per job, in
   the order given.
3. **Freerouting**, once, for what is left after the blocks of section 6 are laid and locked
   (plane vias and local top-layer connections), with the settings of the README (optimiser off,
   `-mp 30`), then `complete_routes.py` for its remainder.

Lock planned copper (`hard_net_copper.py` shows how: `SetLocked(True)` on the tracks and vias of the
job's nets) before Freerouting; `route.py export` writes locked copper as fixed.

### 5.2 One step

```sh
KP repair_routes.py ../DigitalStethoscope.kicad_pcb repairs/NN-name.json
KP -c "import pcbnew; b=pcbnew.LoadBoard('../DigitalStethoscope.kicad_pcb'); pcbnew.ZONE_FILLER(b).Fill(b.Zones()); pcbnew.SaveBoard('../DigitalStethoscope.kicad_pcb', b)"
KC pcb drc --format json --severity-all -o drc.json ../DigitalStethoscope.kicad_pcb
KP board_checks.py
```

After each block: 0 DRC violations of severity error, the unconnected count lower by the block's
connections, no new non-silkscreen finding of `board_checks.py`. Then commit the block
(board file and job file). A block that does not pass is reverted (`git checkout` of the board) and
its job corrected; do not pile the next block on a failing one.

### 5.3 Definition of done

- KiCad DRC with `--schematic-parity`: 0 unconnected items, 0 violations of severity error.
- `board_checks.py` (which runs `plane_checks.py` and `decoupling_checks.py`): 0 violations after
  `octilinear.py`, `finish.py` and `silkscreen.py`.
- Every row of the rule table in `pcb-rev-b-routing-finish.md` holds; section 8 lists how each is checked.
- The README sequence from `octilinear.py` onwards runs clean: `finish.py`, `silkscreen.py`,
  `board_checks.py`, DRC with parity, `jlcpcb_parts.py`. The release, the interface check and the
  housing fit check follow from the released board and are the owner's step.

## 6. Routing order by block

Each block names its nets, layers, corridor, widths and its check. "Verified" means: laid on the bare
board of this placement and passed KiCad DRC with 0 errors. Everything else is a target that the
grid router or the executor realises and DRC confirms; move a target by up to 0.3 mm where DRC asks.

### 6.1 Converter U5 (30.0, 28.5): by construction

`KP converter_copper.py`. Nets VSYS, BUCK_SWITCH_INPUT, BUCK_SWITCH_OUTPUT, 3V3_CONVERTER, GND on L1:
C5 at pin 10, L1 between pins 9 and 7, C6 at pin 6, 0.5 mm with 0.3 mm necks under 1 mm. No via in a
switch-node region or under L1; L3 stays empty under u 28.5…34.6, v 26.5…30.2 (rule area).
Then C7 (26.84, 26.38) and R8 join 3V3_CONVERTER at the output on L1, 0.5 mm to C7; the feedback
trace R8/R9 – pin 4 leaves on the side away from L1 (u < 29).
*Check:* DRC; `plane_checks.py` "supply nets: 0 track piece(s) narrower than 0.5 mm outside neck-downs";
`decoupling_checks.py`. Unchanged parts: this step ran unchanged on the new placement in the trial.

### 6.2 Charger U3 (16.5, 27.6), supply neck-downs, cell path

`KP neck_downs.py`; after the USB pair (6.3) `KP repair_routes.py ../DigitalStethoscope.kicad_pcb
repairs/42-fuel-gauge-escapes.json`, then `KP hard_net_copper.py repairs/31-hard-nets.json` (VBAT,
VBAT_PROTECTED, VSYS at U3; its coordinates are at U3, which did not move).

Job 42 (verified) gives the fuel gauge U4 its three escapes before any router works near it: I2C_DATA
pin 8 up to a via (11.45, 20.75), I2C_CLOCK pin 7 up at u 12.15 to a via (11.65, 21.70),
FUEL_GAUGE_ALERT pin 5 on L1 to R7 with a via (14.05, 19.30). Without it the grid router puts the
I2C_CLOCK via straight above pin 8 and I2C_DATA has no path left; that happened in the trial.
Job 31 then lays VBAT on L3 at u 12.45 past these vias.

- VBUS: J2 pins A4/B9 and B4/A9 → D4 → C1 → U3 pin 10, L1, 0.5 mm, neck at the pins.
- VSYS: U3 pin 1 → C2, via to the VSYS region of L5 within 2 mm.
- VBAT: U3 pin 2 → C3 (20.6, 27.6) and D8 (17.1, 32.3), U4 pins 2/3 with C4, JP1; 0.5 mm.
- Cell path: J3 pin 1 (4.3, 15.07, through hole) → Q3 pad 3, straight on L1; Q3 pad 2 → JP1 pad 1
  (12.2, 11.6) on L1 around TP4, 0.5 mm; JP1 pad 2 → VBAT.
- U3's signal pins lie on the far side from their resistors: pins 7, 8, 9 (top row, v 28.65) go up,
  right and down through the corridor u 17.7…19.8 between U3 and C3 to R3, R4 (signal pads now at
  v 23.9) and R5/Q6. Pin 6 (BATTERY_TEMPERATURE) and pin 4 (CHARGE_ENABLE), pin 3 (CHARGER_STATUS)
  drop into vias and leave on L6 (section 7.1).

*Check:* `plane_checks.py` supply widths; DRC.

### 6.3 USB pair

`KP route_usb_pair.py`: J2 → U2 → R15/R16 on L1 only, 0.20 mm with a 0.20 mm gap (net class USB, 11.5), coupled, lengths within 1 mm. In the
trial on this placement it laid D+ 95.5 mm and D− 94.6 mm. *Check:* DRC; the script's length report.

### 6.4 Microphone 1.8 V island: job 40, verified

`KP repair_routes.py ../DigitalStethoscope.kicad_pcb repairs/40-microphone-island.json`

Invariants (they are why the autorouter failed here):
- No via within 5.3 mm of (67.3, 18.0): the seal land (Ø10.0, B.Cu, no track, no via) plus the via radius.
- No L3 track in u 64.5…69.0, v 16.3…19.7.
- Therefore every net inside the circle is on L1 only, and the arrangement must be planar.

What the job lays:

| Net | Path |
|---|---|
| MICROPHONE_CLOCK_1V8 | U10 pin 6 up and right on L1 to U15 pin 1: (66.05, 18.9) → (66.05, 19.8) → (68.2, 21.95) → (69.9, 21.95) → pin |
| MICROPHONE_WORD_SELECT_1V8 | U10 pin 1 left on L1 at v 17.10 to a via (61.40, 17.25); L3 around the island: u 60.60 up to v 25.95, right to u 74.25, down to v 21.20, left to a via (71.70, 21.20); L1 into U15 pin 2 |
| MICROPHONE_DATA_1V8 | U10 pin 8 left at v 18.00 to a via (61.40, 18.05); L1 branch to R25; L3 inside the WS loop (u 60.95, v 25.60, u 73.90, v 22.05) to a via (72.00, 22.05); L1 into U15 pin 3 |
| MICROPHONE_CHANNEL_SELECT | U10 pin 2 straight down to R71 |
| 1V8_MICROPHONE | U20 pin 5 → C41; via (64.30, 11.00); L3 up at u 63.90 (left of the L3 keep-out) to a via (63.90, 22.30); L1 down to C27 and into U10 pin 7 (pin ← capacitor ← via). From (63.90, 22.30) on L6 to a via (66.30, 24.10), L1 to C37 and U15 pin 14; L6 on to a via (72.80, 22.90) for U15 pin 5. L3 branch from (64.30, 11.00) to a via (58.30, 10.06) and TP10 |
| 3V3_MICROPHONE | FB2 pad 2 → U20 pin 3; under U20 at v 14.25 to pin 1; up to C28 |
| GND | U10 ring → right at v 18.0 to a via (72.90, 18.00); R71 and C41 → via (66.05, 12.50); C27 → via (62.24, 19.90); C28 and U20 pin 2 → via (61.20, 16.40); C37 and U15 pins 15/16 → via (66.90, 23.35); U15 pins 6…9 → via (72.90, 23.70) |
| 3V3 | U15 pin 13 → left, up, C38 → via (66.35, 24.97) |

The job also lays:

| Net | Path |
|---|---|
| MICROPHONE_CLOCK_1V8, branch for TP43 | From the corner (66.05, 19.80) up-left on L1 to a via (64.30, 24.00), 6.7 mm from the hole. No place on the direct run to U15 is 5.3 mm from the hole, so the test-point via hangs on this branch |
| MICROPHONE_CLOCK_TRANSLATOR | U15 pin 12 up to v 25.60, east, into R68 (75.29, 25.12) |
| MICROPHONE_WORD_SELECT_TRANSLATOR | U15 pin 11 up to v 25.25, east to u 74.60, down into R69 (75.14, 23.99) |
| MICROPHONE_DATA_TRANSLATOR | U15 pin 10 up to v 24.90, east to u 74.25, down between R27 and R69 into R70 (75.33, 22.85) |

The three translator outputs leave U15 straight up for 0.25 mm before they turn (the pin tips are
0.2 mm apart from the next pin), and they nest: the right-hand pin turns first and takes the lowest
resistor. That is why R68 and R70 swapped places.

Still open in this block after the job (grid router, `"layers": ["B.Cu"]`, one job, in this order):
MICROPHONE_CLOCK_1V8 via (64.30, 24.00) → TP43 (83, 29); MICROPHONE_WORD_SELECT_1V8 via
(71.70, 21.20) → TP44 (86, 29); MICROPHONE_DATA_1V8 via (72.00, 22.05) → TP45 (89, 29). They use the
north corridor of 7.2. Then MICROPHONE_CLOCK, MICROPHONE_WORD_SELECT, MICROPHONE_DATA from the right
pads of R68, R69, R70 to U1 pins 4, 5, 6 (108.99 / 107.72 / 106.45, 26.75) and to TP13, TP14, TP15
(80 / 83 / 86, 7.0, bottom): a via 1 mm right of each resistor, L3 east to a via in front of the
module pin, L6 from the same via pair to the test points.

*Check:* DRC 0 errors; `decoupling_checks.py`; `plane_checks.py` "3V3 tracks … longest piece" ≤ 2.0 mm.

### 6.5 DAC U7 (48.05, 16.93) and expander U16 (56.96, 18.55): job 41, verified

`KP repair_routes.py ../DigitalStethoscope.kicad_pcb repairs/41-expander-dac-escapes.json`

The job lays only the escapes: every pin of the two parts that needs a via or a capacitor gets it.

| Part, pins | Escape |
|---|---|
| U7 pins 5, 6, 7, 8 (DAC_DATA, WORD_CLOCK, BIT_CLOCK, MASTER_CLOCK) | Down on L1 to vias (48.45, 11.60), (48.90, 13.00), (49.70, 13.00), (50.50, 13.00) |
| U7 pins 2, 3 | Down into C14 (3V3, 0.15 mm) and C16 (1V8, 0.25 mm); 1V8 on through the gap between the two capacitors to a via (47.125, 11.30) |
| U7 pin 9 I2C_DATA | Right, down to a via (51.22, 14.10) |
| U7 pin 10 I2C_CLOCK | Right, up at u 51.22 to a via (51.22, 21.10) |
| U7 pin 28 | 0.25 mm left into C22 |
| U7 pins 27, 30 (headphone outputs) | 0.25 mm on L1 to (43.00, 19.08) and (43.00, 15.73); continue in section 6.6 |
| U7 pins 17, 21, 24 | 0.25 mm up into C21, C20, C18 |
| U16 pin 22 EXPANDER_INTERRUPT | Via (56.705, 21.55); L6 to a via (58.60, 24.55); L1 to R58 |
| U16 pins 21, 23 (3V3) | Up past that via on both sides into C39; C39 → via (55.95, 22.60); C39 GND → via (55.95, 23.40) |
| U16 pin 24 EXPANDER_RESET | Up-left, up at u 55.35, right at v 25.40 to a via (58.64, 25.85); L6 under the USB pair (L1, v 26.55…27.25 here) to a via (59.35, 28.31); L1 into R59 |
| U16 pins 19, 20 (I2C) | Vias (59.30, 21.60) and (59.30, 22.40) |
| U16 pins 1…6 | Vias in three columns in the strip JP4 left: FILTER_BPM (53.70, 20.30), HEADPHONE_DETECT (52.90, 19.45), FUEL_GAUGE_ALERT (52.10, 18.785), CHARGER_FAULT (53.70, 18.10), CHARGER_STATUS (52.90, 17.45), USB_POWER_SENSE (53.70, 16.75) |

Still to lay in this block (targets):
- U7 exposed pad: five GND vias at the centre and 1.475 mm from it on both axes; GND pins 1, 11, 16,
  18, 20, 25, 29 tie into the pad on L1 (design notes, "DAC exposed pad").
- U7 pin 31 DAC_RESET: left on L1 at v 15.68, via at about (44.2, 14.9), then L6 (section 7.2). L3 is closed
  to tracks in u 44.5…47.0, v 14.0…20.0.
- 1V8: job 41 gives C16 its via at (47.125, 11.30), reached by a 0.15 mm track down the 0.53 mm gap
  between C14 and C16 (pin → capacitor → via). From there L6 to U6 pin 5 / C10 (46.25, 3.71 /
  43.45, 3.51) and TP6 (42.5, 10.5), and L6 to a via at about (51.95, 14.6) below C17's 1V8 pad.
- 3V3_AUDIO: FB1 pad 2 (42.7, 20.3) → C19 (45.73, 25.18), C18, C20, C21, C22, TP9. C22 and pin 28 on L1
  from FB1 along v 20.3 → 18.6 is blocked by the left headphone track; give 3V3_AUDIO one via at FB1
  pad 2 and one at each capacitor, and join them on L6 (0.25 mm). L6 under the DAC is free.
- R33 pad 2 (FILTER_BPM) joins the pin 1 fan-out from above at u 54.8, between R33 and the
  EXPANDER_RESET track at u 55.35.

*Check:* DRC; `decoupling_checks.py`; Audio width in `board_checks.py`.

### 6.6 Headphone outputs: L1, 0.25 mm

From job 41's ends. HEADPHONE_LEFT_DRIVER from (43.00, 19.08) west at v 19.08 (above JP4's pads, which
end at v 17.8; below FB1 at v 19.8) to u 34.8, south to v 11.25, west below J4's lowest pad (its pads
lie in v 12.0…24.0 at u 29.1…30.5; no track fits between two of them), north at u 28.5 to v 13.3, west
over C25 to C24 pad 1 and C23 pad 1. HEADPHONE_RIGHT_DRIVER from (43.00, 15.73) south-west to v 13.5
(between JP4's lowest pad at v 14.2 and R40 at v 12.9), west to u 35.25, south to v 10.8, west below
J4 to C25 pad 1 and C26 pad 1 (28.59, 9.29). R23 (32.6, 10.0) reaches up to v 10.32: both tracks
pass above it. The coupled sides (C23…C26 → R56, R57 → J1) stay on L1 at the rear.
Fallback if the two tracks do not fit below J4: L6 for the stretch u 28…35 with one via pair each;
they are low-impedance outputs at audio frequency.
*Check:* DRC; widths.

### 6.7 Long signals on L3

`KP long_signal_copper.py`, then `KP long_signal_return_vias.py`. Nets: `design.LONG_SIGNALS`
(DAC_MASTER_CLOCK, DAC_BIT_CLOCK, DAC_WORD_CLOCK, DAC_DATA, DISPLAY_CLOCK, DISPLAY_DATA,
DISPLAY_DATA_COMMAND, UART_RECEIVE, UART_TRANSMIT, BOOT, STATUS_RED, STATUS_GREEN, STATUS_BLUE). The
script's guard forces them onto L3 between u 61 and u 88. Run it **after** jobs 40 and 41, so that
the DAC lines start from the vias of job 41 and the router sees the microphone's L3 loop
(u 60.6…74.25, v 17.25…25.95) as an obstacle. East of the DAC the L3 corridor is v 9.0…16.0 (south of
the L3 keep-out at v 16.3 and of the microphone loop); west of it, to J4 and to the status LED, all
of L3 is free outside the converter keep-out.

Measured on this placement, in the order converter, neck-downs, USB pair, job 42, job 31, job 40,
job 41, long signals: all 13 nets closed (400 → 387 open), KiCad DRC 0 errors. Two things remain
from that run and are the executor's:
- `long_signal_return_vias.py` added 15 return vias and found no free place for five: DAC_BIT_CLOCK
  at (49.70, 13.00) and (96.3, 10.75), DAC_WORD_CLOCK at (48.90, 13.00), (96.85, 11.4) and
  (90.95, 11.75). Add them by job. For the two under the DAC, a GND via at about (49.3, 11.9) serves
  both (0.9 mm and 1.2 mm away; check 0.25 mm hole to hole against the vias at v 13.00 and the DAC_DATA
  via at (48.45, 11.60)); the DAC's own exposed-pad vias lie 2.2 mm away and already meet the 3 mm limit.
- The router joins the vias of job 41 at (48.45, 11.60), (48.90, 13.00), (49.70, 13.00) and
  (50.50, 13.00) with four short L3 pieces that are not at 45 degrees, because these vias are off its
  0.05 mm grid. `octilinear.py` bends them; `board_checks.py` must report no angle finding afterwards.

*Check:* every via of these nets has a GND via within 3 mm (`long_signal_return_vias.py` reports the
ones it adds); DRC.

### 6.8 Rear-to-centre nets on L6, protection parts, I2C: section 7

### 6.9 Plane vias and the rest: Freerouting, then the grid router

Lock everything laid so far. `KP route.py export board.dsn`, Freerouting with the project settings
(`freerouting-home`, optimiser off, `-mp 30`), `KP route.py import board.ses`, DRC,
`KP complete_routes.py drc.json`. The export marks L2, L4 and L5 as planes, so Freerouting closes a
plane pad with a short stub and a via.

Pattern for the 194 plane pads, which the result must show (correct by job where it does not):
- One 0.6/0.3 mm via per GND, 3V3 or VSYS pad, 0.6…1.0 mm from the pad on the side away from the
  part's other pad, joined by a 0.25 mm track. Two pads may share a via only when they are pads of
  the same part.
- Decoupling: pin → capacitor pad → via. The via sits beyond the capacitor, never between pin and
  capacitor. 3V3 pieces are at most 2.0 mm long (`plane_checks.py`).
- VSYS pads inside u 14.5…33.4, v 20.5…37.0 go to L5 by a via within 2 mm; VSYS pads outside that
  region (U14, C35, R45 at u 50…55; Q1, R10, U17, C36 at u 40…43) are joined by a 0.5 mm track on L6
  to a via inside the region. L6 lane: v 27.5…29.0 from u 33 to u 43, then south at u 43.6 to v 9, east
  to C35/U14.
- Exposed pads: U7 five vias (6.5), U3 two (0.5 mm either side of the centre along its length), U1 four
  (at the crossings of the gaps between its nine pad segments), U16 one at its centre. They are in the
  footprints or laid by job; do not add vias inside paste.
- No via within 5.3 mm of (67.3, 18.0), within Ø8.0 of H2…H5, Ø4.9 of the display screws
  (40.0, 4.65), (40.0, 31.35), (58.6, 4.65), (58.6, 31.35), Ø7.4 of H1 and of the battery cover boss
  (3.8, 6.0, bottom), Ø2.6 of a fiducial; none in a converter switch-node region.

## 7. The congested regions, mapped

### 7.1 Rear ↔ centre: L6 lanes under the cell

L6 between u 8 and u 62 has one part (U14 at 51.5, 6.5) and the four display screw keep-outs. The
cell bay rule areas forbid parts there, not tracks. These nets cross it in straight horizontal lanes
at the v of their via at the centre, 0.15 mm wide; lanes are at least 0.65 mm apart:

| Lane v | Net | Centre end | Rear end (via beside) |
|---|---|---|---|
| 20.30 | FILTER_BPM | via (53.70, 20.30) | SW2 terminals 4 and 8 (26.3, 15.25 / 20.75) |
| 19.45 | HEADPHONE_DETECT | via (52.90, 19.45) | R38 pad 2 (24.18, 9.22), D5 pad 3 (21.49, 4.74) |
| 18.785 | FUEL_GAUGE_ALERT | via (52.10, 18.785) | via (14.05, 19.30) of job 42 |
| 18.10 | CHARGER_FAULT | via (53.70, 18.10) | R5 pad 1, Q6 pad 1, U3 pin 9 |
| 17.45 | CHARGER_STATUS | via (52.90, 17.45) | Q6 pad 2, R49 pad 2 (13.91, 21.90), U3 pin 3 |
| 16.75 | USB_POWER_SENSE | via (53.70, 16.75) | R50 pad 2, R51 pad 1 (14.5, 20.3) |
| 14.10 | I2C_DATA | via (51.22, 14.10) | via (11.45, 20.75) of job 42; R23 (32.6, 10.0) on the way |
| 21.10 | I2C_CLOCK | via (51.22, 21.10) | via (11.65, 21.70) of job 42; R24 (34.15, 25.6) on the way |
| 13.3 | CHARGE_ENABLE | Q4 pad 3 (52.7, 13.28), R45, TP37 | U3 pin 4 |
| 12.5 | BATTERY_TEMPERATURE | R40 pad 1 (40.81, 11.62), TP36 | U3 pin 6 |
| 15.3 | BATTERY_TEMPERATURE_CELL | JP4 pad 1 (39.00, 14.70) | RT2 pad 1 (bottom, u 4.55, v 23.5 region): L6 all the way, no via at the rear |
| 10.9 | CELL_REVERSED_EMITTER | Q7 pad 2 | R75 pad 2 (10.6, 11.7) |
| 9.0 | CELL_REVERSED | R74 pad 2 (56.44, 8.30) | Q7 pad 3 |
| 22.0…24.5 | POWER_HOLD, FILTER_RAW, FILTER_MURMUR | R12, R31, R32, U12 | Q2 pad 1 (POWER_HOLD); SW2 terminals 1/5, 2/6 |

L5 under these lanes is 3V3 with the VSYS region west of u 33.4; the lanes cross that split. All
of them are static or below 400 kHz, which is why they may; do not put a clock on L6 across u 33.4.
Lay each net with a grid-router job restricted to `"layers": ["F.Cu", "B.Cu"]`, the six expander
lines first (their centre vias exist), then I2C, then the rest. At the rear each lane ends in a via
within 2 mm of its pad; the two I2C vias and the alert via at U4 are those of job 42.

### 7.2 Centre ↔ module: the corridors around the seal land

Between u 62 and u 74 the seal land (Ø10 at 67.3, 18.0: no L6 copper), the L3 keep-out under the
microphone and the insulation keep-outs of H2 (68.3, 31.5) and H3 (68.3, 4.5), Ø8.0 on every layer,
leave four corridors. This is the board's narrowest cross-section; assign it, do not let a router
discover it.

| Corridor | Layer | Extent at u 67 | Lanes (0.45 mm pitch) | Nets |
|---|---|---|---|---|
| North | L6 | v 23.4…27.3 | 9, less the 1V8_MICROPHONE leg at v 24.1…25.0 | Test-point nets to the bottom rows at v 26 and v 29, u 74…89: EXPANDER_INTERRUPT (TP40), CHARGER_FAULT (TP33), CHARGER_STATUS (TP34), USB_POWER_SENSE (TP39), POWER_HOLD (TP32), START_STOP_SWITCH (TP42) at v 25.5…27.3; MICROPHONE_*_1V8 (TP43…45) start east of the corridor |
| North | L3 | v 20.0…27.3 | WS and DATA of the microphone hold v 25.60 and 25.95; 10 lanes free at v 20.0…25.2 and 26.4…27.3 | START_STOP_BUTTON, FILTER_RAW, FILTER_MURMUR, POWER_HOLD, START_STOP_SWITCH to U1 pins 15, 11, 23, 16; they enter and leave west of u 60.6 or cross the microphone loop's verticals only on L6 |
| South | L3 | v 8.7…16.1 | 16 | The 13 long signals (6.7); they pass below the microphone loop |
| South | L6 | v 8.7…12.8 | 9, less the vias at (64.30, 11.00) and (66.05, 12.50): lanes v 9.0, 9.45, 9.9, 10.35 and 11.7, 12.1 | I2C_DATA, I2C_CLOCK east to U1 pins 17, 18 and TP11, TP12 (v 11.7, 12.1); DAC_RESET, DISPLAY_BACKLIGHT, MODULE_ENABLE, BATTERY_TEMPERATURE and CHARGE_ENABLE to TP36, TP37 (v 9.0…10.35) |

The microphone's L3 loop (job 40) walls the area u 60.6…74.25, v 17.25…25.95 on L3: a net that must
enter it uses L6 or L1. If the L3 north corridor is needed for more than the loop leaves, re-lay WS
and DATA (job 40) at v 26.6 and 26.95 before anything else uses L3 there; nothing else in job 40
depends on those two values.

East of u 74 the module side is open: L3 and L6 to the module pins, vias 1.0…1.5 mm in front of
U1's pads; keep Ø8.0 around H4 (95.8, 31.5) and H5 (95.8, 4.5) free on every layer (U1 pins 14 and 27
lie exactly 4.0 mm from them). Bottom test points TP11…TP19, TP27, TP28, TP31 lie at u 80…92,
v 7…14.5; L6 lanes pass between them (pads Ø1.0 on a 3 mm grid).

### 7.3 Centre: who uses what

| Area | L1 | L3 | L6 |
|---|---|---|---|
| U7 south, v 11…14 | pin stubs, C14, C16 | DAC lines east from their vias | 1V8, lanes of 7.1 |
| U7 – U16 strip, u 51…54.5, v 16.5…21 | I2C_CLOCK stub at u 51.22, six fan-out stubs | — (vias only) | six lanes west |
| U16 north, v 21…25.5 | C39, R58, EXPANDER_RESET at u 55.35 and v 25.40, I2C stubs | microphone loop from u 60.6 | EXPANDER_INTERRUPT diagonal to (58.60, 24.55), then east in the north corridor |
| U16 south and east, v 9…16.5 | R42, FB2, U20, TP10, TP35 | long signals | lanes to U14's parts (R41…R45, D7, Q4) |
| U14 window, u 49.9…53.1, v 4.9…8.1 (bottom part) | D7, R41, R65, R66, C35 above it | — | U14's six pads: CHARGE_HOT_SET, CHARGE_COLD_SET, CHARGE_TEMPERATURE_OK, VSYS, GND leave the window on L6; vias outside the window and outside Ø4.9 of the display screw at (58.6, 4.65) |

## 8. Rule table and its check

| Rule | Check |
|---|---|
| Widths per net class; Supply 0.5 mm with necks < 1 mm ending on a pad | `plane_checks.py` (in `board_checks.py`) |
| Clearances, hole and edge clearances, via size, hole to hole | KiCad DRC with the project's `.kicad_pro` and `.kicad_dru` |
| L3 keep-outs, hole keep-outs, seal land, fiducials | DRC (rule areas); `board_checks.py` measures copper to H1…H5 on every layer |
| Tracks at 0, 45, 90 degrees | `octilinear.py`, then `board_checks.py` |
| Planes: one GND island on L2 and L4, ≥ 85 % fill; one island each for 3V3 and VSYS on L5; no track on them | `plane_checks.py`. A row of vias cuts a plane: keep 0.25 mm of plane between two vias (0.85 mm centre to centre) wherever a row is longer than three |
| Decoupling ≤ 2.5 mm (5 mm at U1) | `decoupling_checks.py` |
| 3V3 stubs ≤ 2.0 mm | `plane_checks.py` |
| Return via at every via of a long signal | `long_signal_return_vias.py` |
| USB pair: L1 only, coupled, lengths within 1 mm | `route_usb_pair.py` report; look at it once |
| Parts fixed | `git diff` of `design.py` is empty after routing; `KP board.py` is not run again |

## 9. Traps

- **`board.py` rebuilds the board from nothing.** It deletes all copper. Do not run it once routing
  has started. A placement change after that goes through `replace_parts.py`.
- **Stale plane fill.** `repair_routes.py` does not refill the planes. DRC then reports every new via
  against the old fill ("clearance" and "hole_clearance" against the GND zone, 86 of them after jobs 40
  and 41). Refill before every DRC (5.2).
- **Project file.** `pcbnew.SaveBoard` into another folder writes a default project file there:
  default clearance 0.2 mm, no net classes, no rule severities. DRC on a copy then reports wrong
  clearances and the D2 pads at the light-pipe notch. When working on a copy, copy
  `DigitalStethoscope.kicad_pro` and `.kicad_dru` beside it **after** the save.
- **KiCad adopts the net of touched copper.** A track or via laid with one net onto a pad or track of
  another is a short, not an error at laying time, and interactive tools re-net it silently. Lay copper
  only through job files with the net named, and read "shorting_items" and "clearance" in DRC after
  every job.
- **Seal land.** No via within 5.3 mm of (67.3, 18.0); no L6 copper within 5.0 mm plus clearance.
  U15's bottom pin row lies 5.1 mm from the hole: a via directly below U15 is not possible.
- **L3 keep-outs** under the converter (u 28.5…34.6, v 26.5…30.2), the microphone
  (u 64.5…69.0, v 16.3…19.7) and the DAC outputs (u 44.5…47.0, v 14.0…20.0): vias may pass, tracks not.
- **Hole keep-outs on every layer**: Ø8.0 at H2…H5, Ø4.9 at the display screws. A plane via row
  beside them also narrows the plane; `plane_checks.py` counts islands.
- **Neck-downs**: a Supply piece narrower than 0.5 mm must be shorter than 1 mm *and* end on a pad.
  A neck between two wide pieces fails.
- **Fiducials**: Ø2.6 free of copper on L1 at (8.2, 1.4), (111.5, 2.0), (43.4, 1.4); U6 and C10 are
  2.9 mm from FID3.
- **Crystal Y1** (103.3, 30.2): no L1 copper between its pads (rule area).
- **U16 pin 22** must keep its via at (56.705, 21.55); any 3V3 copper wider than 0.15 mm between the
  pins and C39 closes it in again.
- **Freerouting's optimiser** has no time limit and never writes a session on this board; keep it off.
  Freerouting rewrites its settings file: point `APPDATA` at a copy of `freerouting-home`.
- **`route.py import`** puts back laid copper the session lacks; check the unconnected count before and
  after the import, it must not rise.
- **Silkscreen and stitching** come last (`finish.py`, `silkscreen.py`); `board_checks.py` reports
  about 430 silkscreen findings until then, which are not routing findings.

## 10. Open points for the owner

- **JP4 moved 14 mm**, from (52.47, 19.11) to (39.0, 16.0). That is more than a small move; it is the
  one change that frees the expander's six left-hand pins. It lies under the display harness guide's
  1.0 mm height zone; a bridged solder jumper has no body, but no script checks that zone. Reverting
  it is one line in `design.py`, and the six lanes of 7.1 then have no fan-out.
- **R68 and R70 swapped places** (2.3 mm each). The silkscreen designators move with them.
- The housing fit check and `check_interface.py` need a release and were not run on this placement.


## 11. Execution state

The board file at the head of the branch is the routed, finished board (11.5); the flow of 11.1 and 11.4
rebuilds it from the bare board of 831296f5. Every commit below has KiCad DRC 0 errors after a zone refill.

### 11.1 Laid and verified on the board

Sequence on the bare board of 831296f5 (all from `Product/hardware/kicad/generator`):

```sh
KP converter_copper.py
KP neck_downs.py
KP route_usb_pair.py                 # changed, see 11.3
KP repair_routes.py ../DigitalStethoscope.kicad_pcb repairs/42-fuel-gauge-escapes.json
KP repair_routes.py ../DigitalStethoscope.kicad_pcb repairs/40-microphone-island.json      # changed, see 11.3
KP repair_routes.py ../DigitalStethoscope.kicad_pcb repairs/41-expander-dac-escapes.json
KP repair_routes.py ../DigitalStethoscope.kicad_pcb repairs/43-converter-output.json       # new
KP repair_routes.py ../DigitalStethoscope.kicad_pcb repairs/44-dac-ground-and-reset.json   # new
KP repair_routes.py ../DigitalStethoscope.kicad_pcb repairs/45-charger-and-usb-junction.json  # new, replaces job 31
KP repair_routes.py ../DigitalStethoscope.kicad_pcb repairs/46-supply-pins.json            # new
KP repair_routes.py ../DigitalStethoscope.kicad_pcb repairs/47-ground-ties.json            # new
KP repair_routes.py ../DigitalStethoscope.kicad_pcb repairs/49-vsys-east.json              # new
KP repair_routes.py ../DigitalStethoscope.kicad_pcb repairs/48-long-signal-lanes.json      # new
KP repair_routes.py ../DigitalStethoscope.kicad_pcb repairs/50-vsys-and-u14.json           # new
KP repair_routes.py ../DigitalStethoscope.kicad_pcb repairs/52-status-led-cathodes.json    # new
KP plane_vias.py                                                                         # new
KP route.py lock                                                                         # construction copper fixed
KP route.py export board.dsn                                                             # with the Priority net class
APPDATA=<copy of freerouting-home> java -Xmx14g -jar freerouting.jar -de board.dsn -do board.ses -mp 30
KP route.py import routing/board.ses                                                     # committed session of that run
KP route_cleanup.py                                                                      # new: redundant router copper
KP repair_routes.py ../DigitalStethoscope.kicad_pcb repairs/51-open-after-freerouting.json   # new
KP repair_routes.py ../DigitalStethoscope.kicad_pcb repairs/54-supply-via-pairs.json       # new, see 11.2
```

Result after a zone refill: **closed**. KiCad DRC 0 errors, 0 unconnected, schematic parity 0.
No via lies in a pad except the planned exposed-pad vias of U3 (2) and U7 (5). `plane_checks.py` 0
violations, `decoupling_checks.py` 0 violations. Track widths below the class width are the same as
before Freerouting (construction necks and the planner's jobs 40/41); the session narrows none.

Freerouting 2.6 (session `routing/board.ses`, `freerouting-home`: 30 passes, stagnation limit 8, the
crossing nets of `route.py PRIORITY_NETS` routed first, no vias in or touching pads, optimiser off)
ran 1 h 54 min on 16 cores and 14 GB heap. After stagnating at 3 unrouted it tries its fallback strategies
(continue, direct-first, fanout-retry, short-escape, open-escape, no-fanout, continue-auto-neck) and
keeps the best board: fanout-retry, 2 unrouted by its own count (GND U10.3–R71.2, which KiCad counts as
connected through the plane, and CHARGER_STATUS Q6.2–U3.3). Job 51 closes CHARGER_STATUS and reroutes
CHARGE_LED_CATHODE away from the corner of the edge notch at (1.3, 16.9), where the session's In2 track
kept 0.26 mm instead of 0.3 mm.

### 11.2 New jobs

- `repairs/43-converter-output.json` (block 6.1): 3V3_CONVERTER from C6 to a via below it, on L6 at
  0.5 mm to a via left of R8 and on to C7/R8 on L1, and on L6 to a via left of JP2, then on L1 to JP2
  pad 1 and TP41 along v 32.15; C5 to two VSYS vias at (31.85, 31.2) and (32.55, 31.2) beyond C5;
  BUCK_FEEDBACK from U5 pin 4 west at v 28.0 to R8 and between C7's pads down to R9 (u < 29, away from
  L1); CONVERTER_MODE over JP3 to JP3 pad 2; BUCK_ENABLE and MODULE_ENABLE to vias at (28.3, 29.6) and
  (28.3, 27.4). No via in a switch node region, none under L1.
- `repairs/44-dac-ground-and-reset.json` (block 6.5): the five exposed-pad GND vias of U7 in the gaps
  of its paste windows, the GND pins 1, 11, 16, 18, 20, 25, 29 tied into the pad on L1, DAC_RESET from
  pin 31 to a via at (44.55, 15.08) (the job-41 right headphone track blocks the plan's v 15.68 run).
- `repairs/45-charger-and-usb-junction.json` (block 6.2, replaces job 31):
  - USB junction: D+ B6 + A6 joined at u 8.367 east of the J2 pads, D− A7 + B7 at u 6.613 west of them,
    0.2 mm; U2 pins 3 → 4 and 1 → 6 joined under the body at v 22.55 and 24.45 (the footprint has no
    internal tie); U2 pin 2 to a GND via under the body at (10.4, 23.5); U2 pin 5 to a VBUS via at
    (12.45, 23.5) in the mouth of the pair.
  - CC1 from A5 west to a via at (6.0, 23.5) between RT2's bottom pads, L6 to a via at (8.6, 26.95),
    L1 to R1 and U18. CC2 from B5 west to a via at (5.65, 20.95), L6 to a via at (8.49, 19.6), L1 to R2
    and U19.
  - VBUS: A4/B9 necks east at v 25.9, north at u 10.3 past R1 to D4, D4 to TP1 with a via at
    (9.8, 31.3); A9/B4 neck to a via at (9.0, 21.45), L6 to a via on the upper track at (9.6, 25.9);
    R49/R50 VBUS pads to a via between them at (12.8, 21.25); L6 0.5 mm joins these with U2 pin 5's via
    and a via at (15.15, 29.35), from which a 0.92 mm neck feeds C1 pad 1 and C1 pad 1 feeds U3 pin 10's
    neck (via → capacitor → pin).
  - U3: VSYS neck pin 1 → C2 pad 1, C2 → VSYS via (13.8, 24.55) beyond C2; VBAT neck straight down to a
    via at (16.1, 25.6), L3 0.5 mm to C3's via (21.85, 26.65) beyond C3, to D8 and TP3 (via (15.95,
    31.45) and (12.15, 33.6)), and south at u 17.85 to C4's via (11.92, 15.6) and JP1's via (14.55, 11.6);
    U4 pins 2/3 neck to C4. CHARGER_STATUS from pin 3 straight down at u 16.62 and east at v 24.95 to Q6
    pad 2; CHARGE_ENABLE from pin 4 under pin 5 to a via at (18.25, 26.1); pin 5 into the exposed pad;
    exposed pad to C2's GND pad at v 27.4 and two GND vias in the pad at (16.0, 27.6) and (17.0, 27.6).
    Top row: pins 6, 7, 8 up and east in nested lanes at v 29.15, 29.45, 29.75 to vias at (18.15, 28.7),
    (18.9, 29.15), (19.7, 29.75); pin 9 (CHARGER_FAULT) up to v 30.35, east over C3, down at u 22.45 to
    Q6 pad 1. CHARGER_INPUT_LIMIT on L6 to a via left of R3 (14.3, 23.91); CHARGER_CURRENT_SET on L6 to a
    via below R3/R4 at (15.75, 22.05) and up between R3 and R4 into R4 pad 1. GND vias for R3 pad 2
    (14.3, 22.89) and R4 pad 2 (16.7, 21.95).
  - VBAT_PROTECTED from Q3 pad 2 west and down under Q3's body to a via (8.68, 14.4), L3 0.5 mm past
    R21's ground via to a via (12.21, 10.35) below JP1 pad 1. CELL_POSITIVE J3 pin 1 → under R30 at
    v 14.2 → Q3 pad 3; TP4 is left to Freerouting.

- `repairs/46-supply-pins.json`: supply pins to their capacitors on L1 (U1 pin 2 → C11, C12; U6 pins 1
  and 3 → C9; U11 pin 5 → C42; U12 pin 5 under its body → C43; U17 pin 5 → C36 → VSYS via (38.75, 24.95)
  beyond C36, L6 0.5 mm to a via in the VSYS region at (32.5, 24.95)); U1's nine ground-pad segments
  joined through their centres with four vias at the gap crossings; U4 pins 1, 4, 6 and U16 pins 9, 18
  tied into their exposed pads (no via in their paste); J2's SMD GND pins A1/B12 and A12/B1 tied to the
  shell pads.

- `repairs/47-ground-ties.json`: ground pads with no via site of their own tied to a neighbour (JP3 pad 3
  to U5 pin 3's via, R9 pad 2 to Q2 pad 2, C4 pad 2 to U4 pin 4, C16 pad 2 to a via at (47.7, 11.3)),
  U6 pin 2 to a via under U6's body, R21 pad 2 to a via at (11.35, 12.8), D1 pad 4 (3V3) to a via at
  (9.1, 16.9).
- `repairs/49-vsys-east.json`: VSYS for U14 and C35: a via in the VSYS region at (32.8, 21.2), L1 0.5 mm
  down the display's part-free strip at u 33.9, L6 0.5 mm east at v 8.5 below all L6 lanes of 7.1 to a
  via at (49.5, 7.9), on to C35 and U14 pin 5. R45's VSYS pad is still open (between R66, R67, D7, R41).

- `repairs/48-long-signal-lanes.json`: the four DAC lines as In2 lanes from their vias at u 48.45…50.5 to u 77.0
  through the corridor south of the microphone (DAC_MASTER_CLOCK v 13.1, DAC_BIT_CLOCK 12.4, DAC_WORD_CLOCK
  12.05, DAC_DATA 11.7). The narrowest point is u 63.7 (1V8 via at v 13.65) and H3's keep-out.
- `repairs/50-vsys-and-u14.json`: VSYS for Q1, R10 (L6 under the display screw H7's clearance) and R45 (L3
  to the U14 VSYS via), R65 and R66 and U14 pad 3 to vias outside U14's window.
- `plane_vias.py` (new generator script): one via per GND, 3V3 and VSYS pad island that does not reach its
  plane, on one of the eight directions from the pad centre with a straight stub, as close as clearance
  allows; capacitor pads that decouple an IC pin get their via beyond the capacitor; supply pins with a
  capacitor, exposed pads and through-hole pads get none; no via in U14's window; VSYS and 3V3 vias only
  inside their L5 region with 0.5 mm margin. 111 vias on this board.
- `repairs/52-status-led-cathodes.json`: the three cathodes of the status LED D1, before Freerouting
  (see 11.3). STATUS_RED_CATHODE from pad 1 down into the gap between D1's pad rows, west between R17's
  pads to a via at (7.95, 18.0), L6 east under D1 and U4 and down to a via at (14.85, 14.8), L1 into R28
  pad 2. STATUS_GREEN_CATHODE from pad 2 east and down the strip between D1 and U4 (u 11.27, then 11.355
  past C4), to a via at (10.75, 15.3), L6 west at v 15.3 and up at u 6.0 to a via at (6.0, 17.3), L1 into
  R29 pad 2. STATUS_BLUE_CATHODE from pad 3 straight down to a via at (10.83, 16.1), L3 west at v 15.85
  to a via at (7.4, 15.85), L1 between R30 pad 1 and Q3 pad 3 into R30 pad 2. U4's ground via at
  (13.8, 17.66) east of pin 4.
- `repairs/51-open-after-freerouting.json`: the grid router for the nets Freerouting leaves open, and
  CHARGE_LED_CATHODE rerouted at the edge notch (u 0…3, v 15…19).
- `repairs/54-supply-via-pairs.json` (after job 51): a second via beside single vias that carry a full
  supply current, joined to the first on both layers: VBAT_PROTECTED (12.21, 10.35) + (12.81, 10.35) below
  JP1, VBAT (14.55, 11.6) + (14.55, 11.0) beside JP1, 3V3_CONVERTER (30.2, 32.3) + (30.8, 32.3) before JP2.
  No site keeps the clearances at VBAT_PROTECTED (8.68, 14.4) (HEADPHONE_RIGHT at v 13.39, Q3's pads, the
  green-cathode track at v 15.3), VBAT (16.1, 25.6) at U3's BAT pin, VBUS (15.15, 29.35) before C1 and
  VSYS (15.25, 26.1) at U3's SYS pin (CHARGER_STATUS, CHARGER_FAULT, C1, C2 and U3's pins around them,
  the USB pair behind C1), 3V3_CONVERTER (30.81, 24.8) below C6 (POWER_HOLD on L1, I2C_CLOCK on L6) and
  the 3V3 plane via of JP2 (33.93, 33.4) (USB pair, MODULE_ENABLE on L3). CELL_POSITIVE's cell path J3 →
  Q3 has no via.

### 11.3 Deviations from the plan and why

- **USB pair crossed the converter.** `route_usb_pair.py` ignores existing tracks; on this placement
  its band ran between U5 pin 10 and C5 and removed the VSYS track pin 10 → C5 and the C5 ground track.
  The planner's 387-open state has this defect. Now a `KEEP_OUT` box over the converter.
- **USB pair now leaves U2 straight and runs along the board edge above the charger.** The old 45-degree
  fan-in closed U2 pin 5 (VBUS) in. The band now starts north of U2 at u 12.95 (D+ from pin 4 east at
  v 22.55 and north at u 13.15, D− from pin 6 east at v 24.45 and north at u 12.75), a second `KEEP_OUT`
  keeps it out of the strip above U3 and C3 (u 13.7…22.8, v 27.6…31.4), so it passes north of D8, TP2
  and D6 and dips under TP7. A rectangular bump on D− at (12.75, 27.0) (`match_lengths`) matches the
  lengths: D+ 95.3 mm, D− 95.3 mm.
- **Job 40, TP10 branch moved from L3 to L1** (v 11.0 from the via at (64.30, 11.00) to TP10). On L3
  it left only v 7.1…9.8 for In2 traffic at u 58…64, and the long-signal router then left UART_RECEIVE,
  UART_TRANSMIT, BOOT and STATUS_RED/GREEN/BLUE without a path.
- **Job 40, more changes.** The 1V8 inner-layer run starts at a via (63.7, 13.65) beside U20 pin 5
  instead of at C41's via (64.30, 11.00): the old start closed In2 at u 63.9…64.3 down to v 10.5, and
  with H3's keep-out below that left a 4.6 mm gate that the four DAC lines filled; the second long-signal
  run left eight long signals without a path. The via keeps 5.65 mm from the sound hole. The WS and DATA
  loop on In2 runs at v 26.95 and 26.6 (plan 7.2 allows it), so that C38's ground pad gets a via at
  (67.95, 25.93) between the loop and the USB pair; C38's ground pad had no connection in job 40. U15
  pins 15 and 16 are tied to job 40's ground track between them, which touched neither pin.
- **Job 41:** the 1V8 via below C14/C16 moves from v 11.30 to 10.80 so that C16's ground pad gets a via.
- **Job 40:** C41's and R71's ground leave by L1 to the microphone ring's ground (v 14.99, then up at
  u 70.0) instead of a via at (66.05, 12.50), which sat in the middle of the In2 corridor south of the
  microphone (no via site there keeps 5.3 mm from the sound hole and stays out of that corridor).
- **USB band end** at v 26.7 instead of 26.9, and two more `KEEP_OUT` boxes (below R59; over the UART/BOOT
  test points and R10): the band now runs along the north edge to u 59.6, between H9 and H2 down to
  v 26.55, and east; R59's 3V3 pad gets its via. D+ 95.3 mm, D− 95.3 mm.
- **Long signals other than the DAC lines are routed by Freerouting**, not as In2 lanes. Lanes for all 13
  at 0.3 mm pitch left the nine lower lanes without a way in: neither Freerouting nor the grid router can
  enter a lane end between neighbours at that pitch. With the crossing nets in a Priority class routed
  first, Freerouting closes the board; their layers are reported in 11.4.
- **Long-signal router not used.** Three runs of `long_signal_copper.py` (22 min each) left 6 to 10 of the
  13 nets without a path: its greedy paths fill the corridor south of the microphone in arbitrary order.
  The lanes of job 48 replace it; `long_signal_return_vias.py` still applies after the ends are routed.
- **U4 and U16 exposed pads** have no via of their own (pads fully pasted); their ground pins tie into
  them and carry the vias. U3's exposed pad has two vias in its paste opening, as the plan prescribes.
- **Job 31 replaced by job 45.** Its grid router laid VBAT on L3 at v 25.7 below U3 and under U3's
  exposed pad, taking the sites U3's pins need.
- **U3 bottom-row escape uses the fine-pitch rule.** CHARGER_STATUS runs straight down from pin 3 at
  u 16.62 between the VBAT via and CHARGE_ENABLE; its gap to the VBAT via is 0.145 mm and to
  CHARGE_ENABLE 0.13 mm. The track reaches into U3's courtyard, so the project rule "Fine-pitch supply
  pins" (0.1 mm) applies; outside that rule the Supply clearance would be 0.2 mm. With VSYS, VBAT,
  CHARGER_STATUS and CHARGE_ENABLE on 0.4 mm pitch, VBAT's neck forcing its via within 0.95 mm of the
  pin, there is no layout that keeps 0.2 mm there.
- **U3 exposed-pad vias lie in the paste opening** (the footprint pastes the whole pad), as the plan
  prescribes; they need plugged or tented vias at the fab.
- **Status LED D1: three cathodes laid before Freerouting (job 52), VBAT_PROTECTED's via moved and the
  TP4 stub dropped from job 45.** D1's pads leave only these exits on L1: the gap between its pad rows
  (one 0.15 mm track), the strip between pads 2/3 and U4 (one track; north closed by U19 pad 1, U4 pin 8
  and the I2C_DATA via) and the space below pad 3 between Q3 pad 2 and C4 (1.31 mm wide: one via and one
  track beside it with 0.2 mm to both Supply pads). Pad 1 can only use the row gap, so RED leaves west
  through R17's pads; GREEN takes the strip, BLUE the space below pad 3. Job 45's VBAT_PROTECTED via at
  (10.75, 15.93) and the CELL_POSITIVE stub Q3 pad 3 → TP4 at v 14.98 sat exactly there, and the
  plane via of U4's ground (11.23, 18.08) in the strip. With them, Freerouting and the grid router left
  RED and BLUE open in every run.

### 11.4 Finishing (after the closed state)

On the closed board, in this order (README flow):

```sh
KP long_signal_return_vias.py   # 33 return vias; class clearances, 32 directions, 0.7…1.2 mm, then up to 3 mm
KP octilinear.py                # 4 track pieces bent
KP finish.py                    # GND pours L1/L6, 58 stitching vias off every SMD pad, 28 dangling pieces removed, stack-up
KP silkscreen.py
```

Result: KiCad DRC 0 errors, 0 unconnected, parity 0. Long-signal vias: 54; with `finish.py`'s stitching
vias 33 have a ground via within 1.2 mm, 19 within 1.2…3 mm, and two have none within 3 mm:
DISPLAY_CLOCK (30.72, 17.72) and DISPLAY_DATA (31.56, 17.89), the vias beside J4 pins 4 and 3, where the
In2 lanes pass at 0.17…0.5 mm spacing and leave no via site (J4's ground pin 2 has its plane via 3.4 mm
away). `long_signal_return_vias.py`
tested the board edge against the outline's bounding box and put a via into the edge notch at
(1.09, 15.33); it now tests against the outline.

`board_checks.py`: 0 findings (11.5, silkscreen). No angle finding.

Check sequence on the final state (each commit since runs it; the head's results):

| Check | Result |
| --- | --- |
| KiCad ERC | 0 violations |
| KiCad DRC with schematic parity | 0 errors, 0 unconnected; 1 parity warning: RT2 "Exclude from bill of materials" differs between footprint and symbol, already on the bare board 831296f5 |
| `plane_checks.py` | 0 violations |
| `decoupling_checks.py` | 0 violations (worst U17.4 VSYS 2.48 mm of 2.5) |
| `board_checks.py` | 0 findings |
| `jlcpcb_parts.py` | 64 LCSC numbers, 0 problems |
| `check_interface.py features` | runs; all 221 parts at their 831296f5 positions, FB3/FB4 where R56/R57 stood (the check step needs the release STEP) |
| `simulation/run_simulations.py` | 55 pass (headphone corner into 32 Ω 13.1 / 15.7 / 19.6 Hz with FB3), 7 not run (TPS63802 vendor model absent), 7 information, 1 fail: the documented row "charge current ICHG against the input limit" (ICHG up to 485 mA against the 450 mA minimum input limit) |
| `local_ci.py run static` | passed |

Long signals: 1162 mm, 74 % on L3; 123 mm on L1 and 178 mm on L6, mostly the DAC lines east of u 77
(DAC_BIT_CLOCK 29 mm, DAC_DATA 31 mm on L6) and DISPLAY_DATA (32 mm on L6).

### 11.5 Final state and known deviations

The board of commit 4e429ac2 is the routed board: **closed**, KiCad 0 of 460 connections open, DRC 0
errors. `silkscreen.py` keeps the nearest ground via of every long-signal via out of the stitching vias
that labels may replace; on this board it changes nothing (rebuilt from cde10527 through 11.4, the board
equals 4e429ac2 item for item, 4006 items).

Tried and not adopted: J4's DISPLAY_DATA and DISPLAY_CLOCK vias with a ground via between them laid
before Freerouting (job 53, run 11, 2 h). It closed after a hand-laid fix of a 0.075 mm auto-neck of
CHARGE_TEMPERATURE_OK at R42 and gave every long-signal via a ground via within 3 mm (J4's within
1.2 mm), but routed STATUS_RED entirely on L1/L6 (85.7 mm), UART_RECEIVE with 34 mm on outer layers,
and raised the long signals' outer-layer length from 301 to 326 mm. Job 53 is dropped.

`finish.py` kept its stitching vias clear of other nets only and put one onto the module's GND pad U1.40 at
(113.40, 9.50); it now keeps every stitching via 0.05 mm off all SMD pads, as `plane_vias.py` does.

Headphone outputs: R56 and R57 (0 Ω) are ferrite beads FB3 and FB4 (project designators FBn), Murata
BLM15AX601SN1D, LCSC C76886 (Extended; JLCPCB's Basic library has no 0402 bead, only C14709 in 0603):
600 Ω ± 25 % at 100 MHz, 0.34 Ω DC resistance, 500 mA, on the same R_0402 land; the cheapest qualifying
in-stock part (USD 0.0059, 6,610 in stock, JLCPCB API 2026-12-12 01:09; others 0.0084…0.0435). The
headphone simulations model each bead by its 0.34 Ω (corner 15.7 Hz into 32 Ω, level −0.09 dB). The
session `routing/board.ses` names every part in its placement section; its two lines for R56 and R57 now
name FB3 and FB4, because KiCad's SES import stops at a part the board does not hold.

Ordering note: the via covering of the order is "Epoxy Filled & Capped" (JLCPCB's default for six and more
layers, via diameters 0.15…0.55 mm). It is required: U3's two exposed-pad vias lie in its paste opening and
U7's five in the gaps of its paste windows; only filled and capped vias keep the solder under these pads.
The order options in `Product/hardware/releases/rev-B/README.md` and the rows "DAC exposed pad",
"Thermal vias" and "Vias" of the design notes state it.

Known deviations of the routed board:
- Two long-signal vias without a ground via within 3 mm: DISPLAY_CLOCK (30.72, 17.72) 3.48 mm and
  DISPLAY_DATA (31.56, 17.89) 3.41 mm from J4's ground via (30.75, 21.2). About 15 In2 lanes pass J4 at
  0.17…0.5 mm spacing (v 15.6…20.6); a via site needs one of them moved (DISPLAY_DATA's own lane east
  of its via at v 17.89 frees v 17.27…18.35 for a ground via at about (32.8, 17.6)).
- 19 long-signal vias with their nearest ground via 1.2…3 mm away, 33 within 1.2 mm (54 in total).
- Long signals 1162 mm, 74 % on L3; 123 mm on L1 and 178 mm on L6 (L6 references the L5 power plane).
  The DAC lines run on L6 east of job 48's lanes (u 77): DAC_BIT_CLOCK 29 mm, DAC_DATA 31 mm.
- U3: CHARGER_STATUS keeps 0.145 mm to the VBAT via and 0.13 mm to CHARGE_ENABLE under the
  fine-pitch rule (0.1 mm in U3's courtyard), see 11.3.
- U3's heat: the charger dissipates (VBUS − VBAT) × ICHG ≈ (5.0 − 3.6) V × 0.44 A ≈ 0.6 W (0.9 W from an
  empty cell) through an exposed pad of 0.9 × 1.5 mm with two vias, three ground vias within 3 mm and 30 of
  64 mm² of top ground pour around it; its thermal regulation lowers the charge current when hot, so
  charging takes longer, nothing fails. Not changed.
- DAC lines on L6 east of u 77 change their reference from L4 ground to the L5 3V3 plane at vias whose
  nearest 3V3–ground capacitor lies 8…18 mm away (C42, C11): a modest emission source, no function risk.
  Firmware can clock the DAC's PLL from BCLK and leave MCLK off; R72 (33 Ω at the module) slows MCLK's
  edges if needed. Not changed: moving them to L3 needs a Freerouting run (run 11 moved other long signals
  onto the outer layers instead).
- Detours of the router on slow nets: CELL_PROTECTION_GATE 32.5 mm for a 3.8 mm span, CHARGE_LED_CATHODE
  51 mm for 20 mm, BOOT 157 mm for 100 mm. No electrical effect (static or slow lines). Not changed.
- U3's two exposed-pad vias lie in the paste opening, and U7's five in the gaps of its paste windows; the
  order fills and caps them (ordering note above).
- Silkscreen (`board_checks.py` 0 findings): the bottom label is "USB-C"; J4 carries VCC at pin 1 and BL at
  pin 8 on the silkscreen, while GND, DIN, CLK, CS, DC and RST find no place: KiCad's box of a 1.0 mm text is
  1.70 mm high, above the 1.5 mm pitch of J4's pads, and the rows of pins 2 to 7 hold the display-line,
  VSYS and DISPLAY_SUPPLY vias, so no 3.04 × 1.70 mm (or 2.04 mm for two letters) place lies within 14 mm on
  either side with the label up to 0.3 mm off its row; these six stay on the fabrication layer at their pads,
  so the assembly drawing names all eight. The cell "+" is drawn as two 0.8 mm strokes at (8.35, 15.5)
  beside J3's body at pin 1's height: a text "+" takes KiCad's 1.48 × 1.70 mm box and finds no place
  between the vias at (7.4, 15.85), (8.68, 14.4) and (9.1, 16.9); `board_checks.py` checks the drawn mark.
  No pin-1 dot fits at D1, U18, U19, U4, U8.
- Rule table and board agree (design notes, row Rules; `board.py` NET_CLASSES and the project file): net class
  USB is 0.2 mm with a 0.2 mm gap, as `route_usb_pair.py` lays the pair (full speed: 4…20 ns edges against
  0.6 ns along 95 mm; about 76 Ω differential on the 0.0994 mm prepreg). Power-class pieces: job 40's five
  0.15 mm pieces at U15 (GND, 3V3, 1V8_MICROPHONE) and job 47's 0.2 mm tie C4 → U4 pin 4 are 0.25 mm now;
  the rule allows the two escapes with no room: U16's 3V3 pins 21 and 23 past EXPANDER_INTERRUPT's via
  (0.13 mm at 0.25 mm) and U7's 3V3 and 1V8 between C14 and C16 (0.14 mm at 0.25 mm). Altium's width rules
  exempt locked construction copper, so that check agrees. The DSN that `route.py export` writes now gives
  the USB class 0.2 mm; the committed session comes from the earlier DSN and is imported unchanged.
- DRC parity warning on RT2 ("Exclude from bill of materials" differs between footprint and symbol),
  present since 831296f5.

Helpers on the routing machine (not in the repository), `C:/Users/nicop/pcbwork/round2/`:
`rebuild.sh` (rebuilds the board from 831296f5's bare board through a list of steps), `step.sh`
(refill, DRC, summary), `render.py` (PNG of a board window per layer with pad nets and the ratsnest),
`probe.py` (checks the copper of a job file or of single elements against the board and prints every
clearance, rule-area and hole conflict with the gap found).

The long-signal router (`long_signal_copper.py`) takes about 22 minutes on this board; run it in the
background.
