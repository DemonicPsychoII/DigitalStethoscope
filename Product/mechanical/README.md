# Mechanical design

| Folder or file | Content |
|---|---|
| [electromechanical-interface.md](electromechanical-interface.md) | Interface between the PCB and the housing: coordinate system, envelope, PCB outline, fastening, stack-up and part positions |
| [interface/](interface/README.md) | Envelope model of that interface and its checks |
| [cad/](cad/) | Parametric CAD source of revision B (build123d): every part, the fit check, the exports and the slicing |
| [chestpiece-adapter/](chestpiece-adapter/) | Chestpiece values the adapter is built from ([chestpiece-parameters.json](chestpiece-adapter/chestpiece-parameters.json)) and the Fusion archive of the adapter |
| [fusion/](fusion/DigitalStethoscopeRevB/DigitalStethoscopeRevB.py) | Fusion script that builds both Fusion designs |
| [exports/rev-B/](exports/rev-B/) | STEP of every part and of the assembly, STL and 3MF per part in print orientation, print plates and sliced print files |
| [concept/](concept/) | [Concept render](concept/concept-render.html) of the target device ([image](concept/concept-render.png)) |

The CAD source in `cad/` is the source of truth. The Fusion archives, the STEP, STL and 3MF files
and the print files are generated from it. Fusion opens the STEP files and the `.f3d` archives.

## Parts

| Ref | Part | Material | Print orientation | Plate |
|---|---|---|---|---|
| HSG-T | Top shell | PETG | outer top face on the plate | 1 |
| HSG-B | Bottom shell | PETG | underside on the plate, two designed support tubes under the rear bosses | 1 |
| BC1 | Battery cover with the pocket of the cell cutoff, one piece | PETG | inner face on the plate, the screw boss and the pocket up | 1 |
| W1, W2 | Volume wheel (same part twice) | PETG | top face on the plate, hex shaft up | 2 |
| KNOB1 | Filter knob extender | PETG | socket opening on the plate | 2 |
| AD1 | Chestpiece adapter | PETG | standing on its rear face, stem bore vertical | 2 |
| DSPF | Display spacer frame: four spacer columns joined by bars | PETG | column tops and bars on the plate | 2 |
| CAP1 | Start/Stop cap | PETG translucent | standing on its socket walls, touch face up | 3 |
| PAD1 | Chestpiece support pad | TPU 95A | bonded face on the plate, half ring up | 4 |
| GASKET1 | Acoustic seal ring Ø6.0 / Ø2.5 | silicone sheet 1.0, Shore 40A | cut, not printed | — |
| FIX1 | Assembly nest (fixture, not part of the device) | PETG | outer floor on the plate, rim and pockets up | 5 |
| FIX2 | U14 gel gauge (fixture, not part of the device) | PETG | flat on the plate | 5 |
| TST1 | Rear plug fit test section: the rear wall with stand-ins for the jack nose and the USB-C receptacle | PETG | base plate on the plate | 6 |
| TST2 | Thumb dish bridge test section, cut from the top shell | PETG | as the top shell | 6 |
| TST3 | Cutoff pocket test section, cut from the battery cover | PETG | as the battery cover | 6 |
| FIX3 | Validation cover (fixture, not part of the device): the battery cover with an exit for the wires of the charge cut-off validation and a groove for its thermocouples | PETG | as the battery cover | 6 |

Purchased parts: 1 × ISO 7045 M2.5 × 16 (A2) at H1, 4 × M2.5 × 16 pan head in polyamide 66 at
H2 to H5, 1 × ISO 7045 M2.5 × 6 (A2), 2 × ISO 7045 M2 × 6, 4 × M2 × 6 ultra-low head Misumi
CBSTSE2-6 and an M2 nut for filing them, 6 × ruthex RX-M2.5x5.7, 2 × ruthex RX-M2x4, Bivar PLP2-375
and PLP2-100-D light pipes, Loctite 406 instant adhesive with Loctite SF 770 primer, polyimide tape,
the Waveshare 1.28inch LCD Module (SKU 19192) with eight 30 AWG silicone wires of 17.5 to 27.0 for its
harness, a Ø36.0 × 1.0 mineral watch glass as lens and a ring of 3M 467MP for it, the leaded NTC TDK
B57861S0103F040 with the cell cutoff Sensata Airpax 67L040 in its lead and 2.4/1.2 heat-shrink sleeve for its
joints, and Parker Chomerics THERM-A-GAP GEL 35VT (10 cc syringe) for U14. The
[ordering list](../production/ordering-list.md) names the shops, the
[print file index](exports/rev-B/print/README.md) the printed parts.

PETG resists the alcohol and quaternary-ammonium wipes used on medical devices better than PLA
and stays dimensionally stable in a car or a warm room; the shells need no enclosure heat, unlike
ASA. The Start/Stop cap is translucent so the red LED of the TL1240RQ lights the whole cap. The
support pad is TPU, so the steel chestpiece rests on an elastomer.

## Regenerate

build123d on Python 3.12 in a virtual environment outside the repository (see
[interface/README.md](interface/README.md)), plus the packages of the fit check:

```sh
uv pip install --python ~/venvs/build123d build123d trimesh manifold3d scipy shapely networkx rtree gerbonara
cd cad
~/venvs/build123d/Scripts/python fit_check.py --report ../exports/rev-B/fit-check.md   # exit code 1 if a check fails
~/venvs/build123d/Scripts/python export.py           # STEP, STL, 3MF and plates into exports/rev-B
~/venvs/build123d/Scripts/python slice_plates.py     # Bambu Studio command line, .gcode.3mf per plate
```

`fit_check.py --pcb-step` checks against a board STEP in PCB coordinates (u, v, board bottom at
z 0) instead of the envelope PCB; it takes the zipped STEP of the board release directly. It reads
the copper of the patient-protection check from the release's `gerber/` folder beside the STEP: run
it on the STEP inside a checkout of the board release (`Product/hardware/releases/rev-B/`, with
`DigitalStethoscope-revB-board.step.zip` and `gerber/` side by side), not on a copy of the zip alone,
which reports the copper as unknown and fails that check. Then run the Fusion script (below) to
refresh the `.f3d` archives.

```sh
~/venvs/build123d/Scripts/python fit_check.py --pcb-step ../../hardware/releases/rev-B/DigitalStethoscope-revB-board.step.zip --report ../exports/rev-B/fit-check-board.md
```

The part STEP files carry the debossed markings; `assembly_rev-B.step` leaves them out, because
the glyph outlines would double its size, and adds the purchased parts, the envelope PCB and the
chestpiece.

## Tooling

| Tool | Use | Reason |
|---|---|---|
| build123d on OpenCascade | Parametric CAD source | A Python script builds every part without a GUI, so the design is reviewed as a diff and regenerated identically; build123d shares the envelope model's API, has exact B-rep booleans, chamfers, fillets, text and STEP export. CadQuery runs on the same kernel, but its fluent workplane style is harder to read for parts built from many named positions, and the envelope model already uses build123d |
| JSON parameter file | Chestpiece values | One file feeds the CAD source, the fit check and the Fusion user parameters, so a measurement changes one place |
| OpenCascade distance and boolean queries | Clearances, containment, acoustic channel | Exact distances between B-rep solids |
| manifold3d and trimesh | Interference, assembly sweeps, overhangs, voxel wall thickness | Mesh booleans are fast enough to test every pair and every 0.25 mm step of a removal path; the voxel distance transform finds thin regions that a face-pair query misses |
| Fusion API, run by a startup add-in | Fusion archives, parametric adapter | The API builds features with user-parameter expressions, which UI automation cannot do reliably; a temporary add-in runs the script without a person at the screen. The adapter built in Fusion is compared with the CAD source by volume and by a parameter change |
| Bambu Studio command line | Print files | Slices with the printer's own system profiles, so the `.gcode.3mf` files print on the P1S unchanged; the resolved profiles are stored next to them |

## Chestpiece values and the measurements that replace them

The Riester 13231 has no published stem or height dimensions. The adapter, the chestpiece model
in the fit check and the Fusion user parameters all read
[chestpiece-parameters.json](chestpiece-adapter/chestpiece-parameters.json); a measured value
changes that file only, and the scripts above regenerate the adapter.

| Parameter | Value | Source | Replaced by |
|---|---|---|---|
| `stem_outer_diameter` | 4.8 | US 4,598,417 (3/16 in) | caliper measurement of the stem |
| `stem_length_beyond_head_body` | 9.5 | interface section 9 | head body to stem tip along the stem |
| `stem_axis_above_diaphragm` | 12.5 | interface section 9 | stem axis height above the diaphragm plane |
| `head_height` | 22.0 | interface section 9 | diaphragm plane to bell-side face |
| `head_body_diameter` | 47.0 | interface section 9 | head body diameter at the stem |
| `stem_bore_allowance` | 0.0 | print process: the bore prints vertical and comes out about 0.1 undersize, which makes the press fit | fit test: raise in 0.05 steps until the stem goes in by hand and seals |

The adapter carries its bore diameter debossed on the neck, so a printed test series stays
identifiable. The diaphragm Ø44, the rim Ø52 and the bell rim Ø38 come from the Riester
catalogue.

## Fit check

[fit_check.py](cad/fit_check.py) loads the shells, the cover, the adapter, the wheels, the cap,
the knob, the pad, the cell, the chestpiece, the PCB and its parts and checks:

- interference of every designed part with every other part in the assembled position;
- the clearances of the interface and the print process, including the knob in all three filter
  positions;
- the assembly order of the [interface](electromechanical-interface.md), section 12: each step
  moves its parts along their path, in 0.25 mm steps, against every part placed before it; then
  the cell and its plug out through the cover opening and the battery cover swung out about its
  hooks;
- the open acoustic channel from the stem tip to the acoustic hole;
- the plugs in the rear openings: a 12.85 × 7.0 USB-C overmould, the largest of the USB Type-C
  specification (Release 2.5, Figure 3-3), mated with its front 1.85 in front of the receptacle
  face (GCT USB4105 drawing), and a Ø9.5 3.5 mm plug body seated on the jack nose, each 0.05 or more
  from the housing (Figure 3-82 of the specification);
- the display: the glass 0.05 or more below the top wall over the top boss, spacer and module
  tolerances; the module clear of the top shell, the cap, the wheels and the knob, and at least 0.3
  from every part on the PCB; its spacer frame, screws and harness clear of the PCB parts; the
  spacer frame, shifted 0.49 in 16 directions by its screw and print play and printed 0.15 low,
  against every PCB part within 1.0 of that shift, 0.2 or more and 0.5 to S4; the screw rule over
  every standoff bore from 1.2 to 2.5, PCB, frame column and screw length, each caliper reading 0.03
  off and a filed screw anywhere in its tolerance: the tip 0.2 or more short of the bore bottom and
  1.0 or more in; the heads at most 0.6 below the PCB bottom, the cell 0.8 from them; the harness
  bundle turning down through the drop at the wire bend radius; each wire, cut from the length table
  for a pad row anywhere in x 45.5 to 49.5 measured to ± 0.2, keeping 1.5 to 3.5 beyond its route and
  storing it as a sideways bow in the drop; the module tilting up 30° or more about its rear edge with
  every wire at its shortest, measured in a straight line from pin to pad;
- the Start/Stop cap at the corners of the switch's 7.20 ± 0.25 height, its 0.15 to 0.45 travel,
  the top boss tolerance and the cap's own height tolerance (± 0.15): at the high corner, pushed
  sideways anywhere up to the wall of its opening, 0.05 or more from the top shell, so that the shell
  never presses the switch; at the low corner, pressed through the full travel, the touch face at or
  above the top face and 0.2 or more from the switch body and the PCB parts; centred in its opening
  with the plunger off axis;
- the controls: the wheel rims 1.0 to 3.0 beyond the side wall and 0.2 inside their guard ribs,
  each wheel sagged 0.5 on its hex until the shaft end meets the PCB, the cap and knob heights,
  and the knob skirt covering the filter slot in all three positions;
- the tolerances of the board: an outline 0.2 larger on every edge (JLCPCB regular tolerance),
  shifted 0.1 towards each wall by the play of the screws in the holes, keeps 0.05 to the shells;
  with a board 1.6 ± 0.16 thick and both printed boss heights 0.15 off the split between the
  shells stays open, so the bosses clamp the board; the cell after cycling keeps 1.0 to the PCB and
  0.4 to U14 and the display screw heads with both printed heights 0.15 off;
- patient protection, as a design target: every path from the chestpiece, its stem and the adapter
  screws and inserts to a conductor of the electronics, through any chain of screws and inserts on
  no net, counts 8.0 or more; the copper around the mounting holes comes from the interface
  requirement, or from the Gerber files beside a board STEP (see Patient protection);
- the leaded NTC on the rear face of the cell and its wire channel are free; the gel dose of the
  gauge FIX2, on the shortest printed gauge, reaches a 9.0 cell at the widest printed heights with
  0.3 or more to spare; the largest dose, squeezed by the cell after cycling at the narrowest heights
  into the gap under U14 and the wider one under the PCB, stays 1.0 or more from every part under
  the PCB but U14 and the display screw heads; the gauge lies on the PCB bottom clear of U14 and the
  screw heads; the microphone sound hole, measured on the PCB, is Ø0.6 inside the gasket bore;
- the cell cutoff at its largest with its tape, its sleeved joints and its wires on the cell 0.25 or
  more from the battery cover's pocket wherever the cell's travel in its bay, for the accepted cell
  sizes, and the placement on the cell put them, the pocket's ceiling 0.55 or more below them and its
  45° chamfers 0.31 or more from them, nothing of the cover above the cell
  seat, the bracket inside the cell's outline, the two joints apart, the wire from RT2's pad long
  enough for a cell change and the room for the folded spare wire free; the pocket's wall 1.2 or
  thicker, and the cutoff 8.0 or more from every opening of the cover and from the cover screw; the
  cell with the cutoff and its joints out through the cover opening; the battery cover swung out
  about its hooks, clear of the bottom shell and the cell, its pocket 0.25 or more from the cutoff, its
  joints and wires over the whole path, measured exactly at the closest positions; its hooks 0.2 or
  more over the bottom wall's lip with the cover at its rear stop and the hook and lip tips each 0.15
  short, and still over it with both rear stops at their limits as well;
- the wires of the charge cut-off validation, from RT2's wire pad 1, from TP37, from the adapter lead
  at J3 and the cell's leads, and from the four thermocouples, each along its path out of the closed
  housing through the exit of the validation cover FIX3, clear of every part;
- a region of a check that a board leaves empty passes only for the J3 body, which a board may place
  elsewhere; every other empty region fails;
- the assembly nest: the top shell rests on it, no other part enters it, and the cap, the knob in
  its three positions and the status light pipe keep 0.5 to it, seated and while still loose;
- the build volume, the wall thickness (voxel analysis, 1.2 minimum) and the overhangs of every
  printed part. A downward face steeper than 45° passes if it lies on the plate or belongs to an
  outer edge fillet that reaches the plate, has a designed support below, is a bridge up to 12 mm,
  a ceiling up to 2 mm wide between two walls, or a ledge of one extrusion width (0.5). A low
  sloped face that does not reach the plate fails: the part would start in the air.

Results: [exports/rev-B/fit-check.md](exports/rev-B/fit-check.md).

With a board STEP, every footprint instance becomes a part of its reference designator, and the
unnamed instance becomes the PCB. Each clearance then measures against the board part it names:
the jack nose is the part of J1 in front of its body, the slide-switch body is SW2 below its
actuator, and the cell connector is the J3 header with the PHR-2 plug of the envelope, which the
board STEP does not contain. The microphone is U10 on the board. The Start/Stop cap lies loose
on the plunger, so it is seated on the plunger top of SW1 in the STEP. A board STEP also models
the encoder bore, so the check measures that the bore of E1 and E2 lies on the wheel axis.

Results against the board STEP of the release rev B:
[exports/rev-B/fit-check-board.md](exports/rev-B/fit-check-board.md). The footprints C29 to C32 stay
empty and are left out. A clearance to a board part is measured from the bounding boxes beyond 2 mm,
where they give a lower bound, and closer with OCCT's distance, whose zero between parts whose boxes
lie apart falls back to the box gap.

- The footprint of the EC05E1220401 matches the land pattern of Alps drawing No. 3: the shaft
  axis runs through the centres of the two mounting-tab lands, 2.7 from the two Ø0.62 locating
  holes [1]. The interface puts that axis at x 84.0, y ±15.5, the wheel axis. The wheel hex, 1.65
  across flats, fits the bore hex of 1.72 +0.03/−0.02 across flats [1].
- KiCad exports only the laminate of the board, 1.52 thick; the copper and mask layers make up
  the rest of the 1.6 board, on which the components stand. The PCB rests on the top-shell
  bosses, so in the STEP a gap of under 0.1 remains there.

[1] Alps Alpine, *Encoders, 5mm Size Hollow Shaft Type EC05E Series*, catalogue, update 2510,
drawing No. 3, dimensions and mounting hole and land dimensions.
https://tech.alpsalpine.com/cms.media/product_catalog_ec_03_ec05e_en_2ceb5ed543.pdf, accessed
2026-12-03.

## Patient protection

The metal chestpiece is the applied part, and the housing around it can touch the patient as well. The housing is designed so that two
means of patient protection (2 × MOPP) for a working voltage of 250 V rms separate it from the
electronics while a USB-C supply charges the device. This is a design target. The values are those
that published summaries [2][3] quote from IEC 60601-1, not values read from the standard's text:
creepage 8.0 and air clearance 5.0 (Table 12), a dielectric test at 4000 V (Table 6), patient
leakage of a type BF applied part 100 µA in normal condition and 500 µA in single fault (Table 3)
[2][4]. Two means of patient protection are shown only when the assembled device passes the
dielectric-strength and leakage tests; until then the device is not used on a patient while USB-C
is connected.

| Path from the patient to the electronics | Distance or barrier | Shown by |
|---|---|---|
| Chestpiece metal to the PCB copper | 15.0 | CAD, fit check |
| Chestpiece metal to the microphone | 16.6 | CAD, fit check |
| Adapter screws and inserts, counted with the chestpiece, to the electronics | 9.8 nominal, adapter insert to SW1; 9.41 with every gap 0.35 shorter: screw play in the PCB holes 0.1, print tolerance 0.15, insert seat 0.1. The inserts are modelled at their knurl diameter, Ø3.6 for RX-M2x4 and Ø4.6 for RX-M2.5x5.7 [5] | CAD, fit check |
| Cell cutoff and its joints, a conductor in the cell bay, to the outside of the battery cover | the pocket's wall, one piece with the cover, 1.2 or thicker, without a seam: 1.45 or more of air and wall from the metal; along any path at least 8.32 to the cover's edge gap and the gaps round the rear feet, 8.35 to the seam under the rear wall and 10.32 to the cover screw, wherever the cell's travel and the placement put the cutoff | CAD, fit check; the knock test of the pocket, the access check of the closed cover, and the dielectric-strength and leakage tests of the assembled device (assembly plan, Q1 and Q3) |
| Screws and inserts on no net | the H2 to H5 screws are polyamide 66, the H1 screw is steel and lies outside every path; each metal part bridges a path, the gaps along a chain add, and a gap under 1.5 after the tolerance counts as zero. The standard's rule for such parts is not confirmed from its text | CAD, fit check; non-plated holes from the board drill file |
| Copper around the mounting holes | read from the Gerber files beside the board STEP, all six layers | fit check |
| Acoustic bore, dry | 25.5 along the centre line of the channel, 23.4 along its wall round the inner corner, nominal | CAD, fit check |
| Shell seam, dry | 10.7 to the seam and 0.9 from the seam inside, nominal | CAD, fit check |
| Acoustic bore and shell seam wet after cleaning or condensation | no barrier other than their length | test |
| Solid insulation, dielectric strength, leakage current | the printed adapter, bottom wall and pad in series with the air paths; FDM porosity unknown | test on the assembled device with the intended supply |

The battery cover lies on the underside behind the chestpiece and can touch the patient while the
chestpiece is applied. In the cell bay behind it, the cell cutoff's contacts lie between GND and the TS
pin of the charger, at 0 to 5.5 V, and its bracket floats; with USB-C connected GND is the USB supply's
return (board release README, Conditions of use). The cutoff therefore keeps the distances of the target
to every opening of the cover and to the cover screw, the one metal part reachable from outside there,
straight lines that no surface path undercuts, added to the length of the opening itself.

The fit check measures straight lines between conductors, which no air or surface path undercuts;
it shows the dry geometry only, nominal and with the tolerances above. The interface also asks for
no copper on any layer within Ø8.0 around H2 to H5, so that the target holds if a steel screw
replaces a polyamide one; the board release rev B keeps that ring free on all six layers. Its
shortest path, adapter insert to SW1, is 9.8 nominal and 9.41 with every gap 0.35 shorter.

The four polyamide 66 screws clamp the PCB and join the shells with the steel one at H1. The thumb
force reaches the support pad through the bosses in compression; a drop on the chestpiece pulls the
shells apart and loads the screws in tension. No clamp force, tensile strength or creep figure for
M2.5 polyamide 66 screws has been found from a supplier, so the clamp and a drop test on the
assembled device show whether they hold.

[2] Biersach, B., *IEC 60601-1:2012 (Ed 3.1) MECA Evaluation Package*, beta, Medical Equipment
Compliance Associates, 2018-11-24, p. 3 (Tables 3, 6 and 12) and pp. 29–30 (subclause 8.8.2).
https://60601-1.com/wp-content/uploads/2019/04/meca-60601-1-ed3.1-evaluation-package-beta-2018-11-24.pdf,
accessed 2026-12-03.
[3] Marwat, S., *Distance Through Insulation: How Digital Isolators Meet Certification
Requirements*, Texas Instruments, SLLA563, June 2021, Tables 5-2 and 5-3. https://www.ti.com/lit/pdf/slla563,
accessed 2026-12-03.
[4] Delta Electronics, *Leakage Current Considerations for Medical Power Supplies*, 2026.
https://psu.deltaww.com/uploads_delta/698ec66eab0aaLeakageCurrentConsiderationsforMedicalPowerSupplies.pdf,
accessed 2026-12-03.
[5] 3DJake, *ruthex Threaded Insert M2 (70 pieces)* and *ruthex Threaded Insert M2.5 (70 pieces)*,
dimension tables (M2: D1 3.6, D3 3.2, L 4.0; M2.5: D1 4.6, D3 4.0, L 5.7).
https://www.3djake.com/ruthex/threaded-insert-m2-70-pieces and
https://www.3djake.com/ruthex/threaded-insert-m25-70-pieces, accessed 2026-12-03.

## Cell temperature

Four limits stop charging, each on its own path; the board release README ("Charge cut-off at the
cell") derives them, and gives the checks and the measures if one fails. The cell's charge range is 0 to
45 °C. At the cell, the cell cutoff in RT2's lead, a Sensata Airpax 67L040 bimetal thermostat, normally
closed, opens at 40 ± 5 °C and closes again at least 4 °C lower and not below 20 °C [14]; open, it takes
RT2 off the charger's TS input, and charging stops. RT2, a leaded NTC taped to the cell, stops charging
below 1.9 to 6.3 °C and above 50.8 to 58.8 °C. On the board, U14 stops it through the charger's enable
at 38 ± 1.5 °C; it sits on the PCB bottom over the cell at x 53.2, y −11.5, inside a zone the interface
keeps for it (x 20…55, y ±15, at most 0.7 below the PCB), and, soldered to the board, it reads at most
about half of the cell's temperature through the gel. Parker Chomerics THERM-A-GAP GEL 35VT [11] joins U14 to the face of the
cell. Its data sheet calls the gel "fully cured", with "no secondary curing required"; it is tacky, insulating (8 kV/mm), conducts
3.5 W/(m·K), resists slump in vertical application and is reworkable. The printed gauge FIX2 sets
its dose: it lies on the PCB bottom in the open cell bay, its holes over the two display screw heads
at y −13.35, and its top face stands 4.3 above the PCB bottom around a Ø8.0 window over U14. Gel
dispensed onto U14 inside the window, clear of its wall, and drawn off flat along the gauge top forms
a dome of about 60 to 220 mm³.

Jauch gives only a maximum thickness for a new cell, so the assembly measures each cell and takes
cells of 9.0 to 10.0. With a 9.0 cell and both printed heights 0.15 off, 3.70 lie between the PCB
bottom and the cell, 0.45 less than the dome on the shortest printed gauge. After cycling, with the
heights the other way round, 0.40 remain under U14 and 1.10 under the PCB around it; the largest
dose then spreads over Ø16.1 onto the nearer display screw head and the bare PCB bottom. The data
sheet calls the gel's compression force very low and gives no figure.

A trial closing shows the contact before the device is closed for good: with the cover on and off
again, the cell leaves a flat imprint, Ø3.0 or more, on the gel over U14. The same cell goes back
in the same place, where the gel joins again. A new cell needs a new dose: the gel parts between the
old cell and U14 when the cell comes out, so it is wiped off U14 and the PCB with a lint-free swab
and dosed again with the gauge, followed by the trial closing.

What the U14 tests show: its electrical trip test on the open board shows that U14, Q4 and R45 stop
charging; the trial closing shows that the gel touches the cell over U14. No test of this assembly
shows how closely U14 follows the cell; the cell cutoff and RT2 set the limits at the cell.

Charging follows the release state of each board and device (board release README, Release states).
Every board arrives in the bench state: JLCPCB does not place R3, which sets the charger's 4.2 V and its
input limit, and without it the charger does not charge. Before any cell is charged, the cutoff soldered
into RT2's lead is shown to open on the unpowered board: warmed alone, it takes the reading from TP36 to
GND from RT2's value to above 1 MΩ or open, and cooled, back; a bridged cutoff fails here. That
the closed contact conducts at the real sensor current is shown powered, by TP36 in bring-up item 4. Bring-up item 2 proves the
bench state, item 3 solders R3 and enters attended charging, and item 4 checks the TS paths; items 3 and 4
and the device validation charge in the attended exception, with a person at the bench and USB unplugged
at once when a reading leaves its range. The validation of the board release README, on the closed device
with its cell and its cutoff mount, releases the device for charging without a person present; a cell
change, or the cutoff's tape lifted or renewed, takes it back to attended charging until it has passed
again. A protection that did not act when it had to, in bring-up items 3 and 4, in the validation or in
its closing check, puts the board or device into the bench state, R3 off its pads, which needs the board
out of the housing; where the protection acted and only a criterion of the enclosure was missed, the
device stays in attended charging (board release README, If a check fails). Conditions of use: charging and use follow the release state; charge at room
temperature, not in direct sun or on a warm surface; no use on a patient while USB-C is connected until
the assembled device has passed the dielectric-strength and leakage tests with the intended supply.

**The cell cutoff.** Its TO-220 package, 10.16 ± 0.13 wide, 4.70 ± 0.25 thick and 15.24 ± 0.74 long from
its leads to the end of its copper bracket [14], does not fit on the cell's rear face beside J3, nor
between the cell and the PCB or the bay walls. It lies under the cell: its bracket flat on the cell's
underside at x 13.0…28.2, y 0.4…10.6, its leads towards the cell's rear face, held by a strip of
polyimide tape across its body. The underside is the face that a warm surface or the sun on the battery
cover heats first, the case in which the cell runs hotter than the board and U14 lags; the bracket reaches
to 4 from the middle of the cover, and the validation measures how much hotter the face under the middle
runs.

The battery cover carries a pocket for it, printed in one piece with the cover; the cover prints with its
flat inner face on the plate, so the pocket stands up and its ceiling is bridged. The cell rests on the
cover's inner face around the pocket and touches only the flat bracket, so nothing presses the cutoff
against the pouch at any cell thickness: swelling moves the cell's top face. The assembly measures each
cell's length and width and takes cells of 51.5 to 52.0 by 34.0 to 34.5; a shorter or narrower cell travels
further in its bay, since the cutoff is placed from the cell's rear face and +y side. The pocket leaves room
for the largest part, 15.98 × 10.42 × 4.95 under its 0.06 tape, wherever the cell's travel and the 0.3
within which the cutoff is placed on the cell put it, 0.8 to 1.3 from its nominal place: 0.25 at the worst
position, for a printed wall 0.15 off and 0.1 more, and 0.55 or more below it, for a printed height of 0.15,
a sag of the bridged ceiling of 0.3 and 0.1 more. The 45° chamfers along the ceiling's edges, 0.69 wide,
keep the bridged part of the ceiling within 12 and keep 0.31 to the part's lower edges, for a printed wall
and a printed height together, (0.15 + 0.15) / √2, and 0.1; the ceiling therefore lies 0.88 below the
part. The pocket's end walls stand 0.25 further back for the cover's swing. Its walls and floor are 1.2
thick, without a seam; it stands 5.49 below the cover's outer face over the body and 4.14 over its lead
room behind the cell. The test section TST3 of the pocket, printed first, shows the bridge and takes the
real cutoff (assembly plan, Q1).

The leads are cut to 4. Each lead with its joint lies in its own heat-shrink sleeve, the sleeves 2.68
apart, in the pocket's lead room behind the cell's rear face. The two wires turn up out of the lead room
and are taped to the cell's rear face, one on either side of RT2, so that the cell, the cutoff, its joints
and its wires move together and no movement presses the joints together; they then run with RT2's leads
to the wire pads. The wire to pad 1 is 60 long, enough for the cell to come 30 out of the bay with both
sensors on it; its spare length and that of RT2's second lead lie folded between the rear wall and RT2,
x 2.5…7.0, y 2.5…8.5, below the PCB. The cover comes off without touching them: its rear swings down 10°
about the hooks, and it slides 3 back, its pocket keeping 0.25 to the cutoff, its joints and wires over the
whole path. As a conductor in the cell bay, the cutoff keeps the distances of
patient protection to every opening of the cover (Patient protection). The cutoff and RT2 move to a new
cell together; their joints and wires are looked at for damage at every cell change.

The leaded NTC TDK B57861S0103F040 (bead Ø2.41 × 6.5, 50 mm AWG 30 leads [12]) is soldered to two
wire pads on the PCB bottom and taped upright to the rear face of the cell beside its leads, leads
up, in x 7.4…10.0, y +3.0…+8.0, z 3.0…10.0; it touches every cell whatever its thickness. Its leads
run up in x 2.5…10.0, y +3.0…+8.0 to the pads at x 6.25, y +5.5 and fold there; the fit check keeps
both zones free. Soldering limits: iron at most 360 °C for at most 2 s, at least 6 mm from the bead
[12].

[11] Parker Chomerics, *THERM-A-GAP GEL 35VT*, data sheet CHODS1061, November 2026.
https://www.parker.com/content/dam/Parker-com/Literature/Chomerics/datasheets/Parker-Chomerics-THERM-A-GAP-GEL-35VT-Datasheet-CHODS1061.pdf,
accessed 2026-12-12.
[12] TDK Electronics, *NTC thermistors for temperature measurement, Miniature sensors with bendable
wires, Series B57861S*, data sheet, January 2018, mounting instructions p. 7,
https://www.tdk-electronics.tdk.com/inf/50/db/ntc/NTC_Mini_sensors_S861.pdf;
bead and leads as listed by Mouser for B57861S0103F040,
https://www.mouser.com/ProductDetail/EPCOS-TDK/B57861S0103F040; both accessed 2026-12-12.
[14] Sensata, *Airpax 6700 Series, TO-220 Subminiature Bimetal Disc Thermostat*, data sheet, Rev.
05/14/2025, pp. 2–4 (dimensions p. 3).
https://www.sensata.com/sites/default/files/a/sensata-6700-series-subminiature-bimetal-disc-thermostats-datasheet.pdf,
accessed 2026-12-12.

## Display

The Waveshare 1.28inch LCD Module (SKU 19192) lies behind Start/Stop and the wheels, its centre at
x 51.0 on the centre line, its display face up and its board tab towards the front. At x 51.0 the
board keeps 0.8 to the H2 and H3 top bosses and to the Start/Stop cap; further forward it touches
them. The outline and the stack come from Waveshare's 3D model of the module [6]: a Ø37.5 × 1.6
board with a tab to 21.7, the Ø35.5 × 2.0 display glass in front of it and four M2 standoffs,
3.5 × 2.5, behind it at the vendor's mounting points.

- **Mount:** the module is screwed to the PCB. Four M2 × 6 screws with an ultra-low head and a Torx
  T4 drive, Misumi CBSTSE2-6 (head Ø4.0 × 0.5, length 5.6 to 6.0 under the head [9]), come up through
  plain Ø2.2 holes in the PCB and the printed spacer frame DSPF, 2.59 high, into the standoffs. The
  heads stand at most 0.6 below the PCB bottom, within the cell-bay allowance, and the cell after
  cycling keeps 0.8 to them. The frame is one part: four spacer columns, Ø4.6 with a Ø2.2 bore,
  joined by a 1.5 × 1.2 bar along each side and a cross bar at the front posts, below the standoff
  ends; on four screws it cannot turn. The rear column at −y is a half ring open towards S4; at the
  foot of each column, up to 1.0 above the PCB, the quadrants towards C10, R10, R59 and the board
  centre line stay open. Shifted 0.49 in any direction (the screw in its hole with the drill
  tolerance, the column bore on the screw, the print tolerance) and printed 0.15 low, the frame
  keeps 0.2 or more to every part on the PCB and 0.5 to S4.
- **Screws by measurement:** Waveshare's model shows the standoff bores Ø1.7, as deep as the 2.5
  standoffs, and Waveshare states no thread depth. Before the module goes on, measure with a caliper
  that reads to within 0.03: the bore depth b of each standoff, with a Ø1.0 pin pushed to the bottom;
  the PCB thickness t beside each hole; the height s of each frame column; the length L of each screw
  under the head. The screw goes in by i = L − t − s. For 1.12 ≤ i ≤ b − 0.32 the screw goes in as it
  is; above b − 0.32 it is filed to t + s + b − 0.42, and measured 0.1 shorter at most, with an M2 nut
  screwed on past the cut that re-forms the thread start when it comes off over the filed and 0.3 ×
  45° chamfered tip; below 1.12 a longer screw of the lot takes its place; with b below 1.64 no screw
  fits and the module is not used. With every reading 0.03 off, the tip stays 0.2 or more short of
  the bore bottom, so the screw never bottoms in the soldered standoff, and it goes in 1.0 or more,
  the one-pitch lead-in and 1.5 pitches of full thread. Drive the screws with a precision Torx T4
  driver until the head sits on the board, no further.
- **Glass gap:** the module carries no load from the housing: its glass stays 0.71 below the top
  wall, 0.05 at the worst case of the top boss and frame heights (±0.15 each) and the module stack.
  Waveshare publishes no tolerances for the module; the budget takes ±0.36 for its board, glass and
  standoffs. Drop loads go from the module through its standoffs and the screws into the PCB, which
  the bosses clamp. No allowed load on the display glass is published, and none is applied.
- **Window and lens:** a Ø33.6 window through the top wall over the Ø32.4 active area, 0.6 per side
  for the module's lateral tolerance on the PCB and the PCB's in the housing, and a Ø36.3 × 0.76
  pocket around it in the top face, which leaves 1.24 of top wall around the window. A flat mineral
  watch glass, Ø36.0 ± 0.1 × 1.0 [13], lies in the pocket on a ring of 3M 467MP transfer adhesive
  outside the window [7] and stands 0.30 proud of the top face; the assembly nest has a pocket for it. Glass takes alcohol and disinfectant wipes without crazing. A printed ring carries the pocket
  floor while the top shell prints face down and breaks out before the lens goes in.
- **Harness:** the module's vertical PH2.0 connector ends 0.2 above the PCB, so no plug fits it. The
  connector is unsoldered, and eight 30 AWG silicone wires, Ø0.80 to 0.81 [8], are soldered to its
  pads on the module back and to the eight wire pads of J4 at 1.5 pitch, which lie on the PCB top just
  behind the rear edge of the module board, x 30.8…32.1, pad 1 at y +4.70 to pad 8 at y −5.80. J4 pad
  k connects to module pin 9 − k, and the module's pin 1 (BL) lies at +y with the display face up and
  its tab towards the front, so the wires cross: they run as a flat band along the module back, taped
  to it, gather into a round bundle (Ø2.67) in the drop x 32.1…41.0, y −6.0…+7.0, which stays free of
  parts, turn down in two arcs of 2.73 on the bundle's centre line, so that its inner wire keeps 1.8,
  and fan out onto the pads (no bend radius is published for these wires; 1.8 is about 2.2 times the
  wire diameter, and each wire is bent once, at assembly). Waveshare gives no position for the
  connector pads; scaled from its dimensioned back view [6] they lie at x 46.0 to 49.0, and the harness
  space covers x 45.5 to 49.5. Before the connector comes off, measure on the module back the
  distance from the axis of the two standoffs next to the connector to the middle of its solder joints
  and add 41.7; outside x 45.5 to 49.5 after a second reading, the module stays unchanged and goes back
  for replacement. After the connector is off, measure again on the bare pads, and cut each wire to the
  length of the table row nearest to that x, joint centre to joint centre, ± 0.3. Each wire then keeps 1.5 to 3.5
  beyond its route, stored as a sideways bow in the drop, and with the screws out the module tilts up
  37° or more about the rear edge of its board. Because module and PCB go into the housing together,
  closing the shells puts no load on the joints. The wires and joints count as conductors in the
  patient-protection distances and as metal in the antenna clearance.

  | Pad row x | Pad 1 | Pad 2 | Pad 3 | Pad 4 | Pad 5 | Pad 6 | Pad 7 | Pad 8 |
  |---|---|---|---|---|---|---|---|---|
  | 45.5 | 23.5 | 21.0 | 18.5 | 17.5 | 17.5 | 19.0 | 21.5 | 24.5 |
  | 46.0 | 23.5 | 21.0 | 19.0 | 18.0 | 18.0 | 19.5 | 22.0 | 24.5 |
  | 46.5 | 24.0 | 21.5 | 19.5 | 18.5 | 18.5 | 20.0 | 22.5 | 25.0 |
  | 47.0 | 24.5 | 22.0 | 20.0 | 19.0 | 19.0 | 20.5 | 22.5 | 25.5 |
  | 47.5 | 24.5 | 22.0 | 20.5 | 19.5 | 19.5 | 21.0 | 23.0 | 25.5 |
  | 48.0 | 25.0 | 22.5 | 20.5 | 20.0 | 20.0 | 21.5 | 23.5 | 26.0 |
  | 48.5 | 25.5 | 23.0 | 21.0 | 20.5 | 20.5 | 22.0 | 24.0 | 26.5 |
  | 49.0 | 25.5 | 23.5 | 21.5 | 21.0 | 21.0 | 22.5 | 24.5 | 27.0 |
  | 49.5 | 26.0 | 23.5 | 22.0 | 21.5 | 21.5 | 23.0 | 25.0 | 27.0 |

- **PCB under the module:** parts at most 4.5 high; under the harness, x 41.0…50.5, y ±8.0, at most
  2.2; under the bars of the spacer frame at most 1.0; the drop free of parts; pads Ø5.0 around the
  four screw holes free of parts.
- **Model:** the fit check places Waveshare's model of the module [6], kept in
  [vendor/waveshare-1.28inch-lcd-module](vendor/waveshare-1.28inch-lcd-module), with its connector
  removed.

[6] Waveshare, *1.28inch LCD Module*, wiki and 3D drawing 0508.stp.
https://www.waveshare.com/wiki/1.28inch_LCD_Module and
https://files.waveshare.com/upload/4/49/1.28inch_LCD_Module_3D_Drawing.zip, accessed 2026-12-03;
product page with the dimensioned back view, https://www.waveshare.com/1.28inch-lcd-module.htm,
accessed 2026-12-12.
[7] 3M, *467MP Adhesive Transfer Tape*, technical data sheet, June 2024.
https://www.customfabricate.com/media/asset/s/p/spec_sheet_-_3m467mp_adhesive_transfer_tape.pdf,
accessed 2026-12-03.
[8] Cooner Wire, *Silicone Wire – AS155*, product data (AS155-30: Ø0.81).
https://www.coonerwire.com/silicone-wire-as/, accessed 2026-12-03; LightingWill, *30 AWG silicone
wire, 8 colours × 10 m*, product data (11 × 0.08 mm, Ø0.8), https://www.amazon.de/dp/B0DMSP9RR1,
accessed 2026-12-12.
[9] MISUMI, *CBSTSE2-6* product data, catalogue p. 2-196,
https://de.misumi-ec.com/vona2/detail/110300244240/?HissuCode=CBSTSE2-6, accessed 2026-12-12.
[10] ISO 4759-1:2000, *Tolerances for fasteners — Part 1: Bolts, screws, studs and nuts — Product
grades A, B and C*.
[13] Master Watch Parts, *Uhrenglas Mineralglas flach 1 mm, Ø31–50 mm*, product data (variant
Ø36.00, ± 0.1 mm). https://master-watch-parts.com/produkt/mineralglas-fuer-armbanduhren-1mm/,
accessed 2026-12-12.

## Assembly

The housing goes together upside down, so that the cap, the knob and the wheels rest in the top
shell until the PCB holds them; the order is that of the interface, section 12. Face down, the
top shell lies in the assembly nest FIX1 (plate 5). Its rim leaves the wheel guard ribs free. Its
pockets keep the bench off the Start/Stop cap, the status light pipe and the filter knob, which
sit on their switches; on a flat bench the
force of the shell screws would go into the TL1240RQ's end stop (0.25 travel) and push the slide
actuator. A foam mat at least 3 thick serves when no nest is at hand.

0. Measure the bought parts before any of them is changed: the display module's pad row and
   standoff bores (Display), the cell's thickness, length and width, the lens, and each cell cutoff in the part check of
   the board release README (opens at a reading of 35.0 to 39.3 °C and closes again at a reading of
   27.7 °C or above, two cycles, read with a class 1 type K thermocouple and a UNI-T UT320D or a
   thermometer of at least its accuracy). A module, cell, lens or cutoff
   outside its range stays unchanged and goes back.
1. Solder SW1, J3, U14, the J2 stakes, RT2 and the cell cutoff in RT2's lead by hand; R3 stays off the
   board (bench state). Cut the cutoff's leads to 4, slide a 2.4/1.2 heat-shrink sleeve over each lead,
   solder the wires and shrink each sleeve over its own joint, from the body to 2 past the joint. Before
   any cell is connected, show that the installed cutoff opens: unpowered, TP36 to GND reads RT2 through
   it, about 10 kΩ at 25 °C; warmed alone, RT2 and the board shielded with a card, the cutoff opens and
   the reading rises to above 1 MΩ or open; cooled, it comes back. A cutoff that does not open is replaced. Flash the
   firmware over USB-C and run the bring-up of the board release README on the open board, where BOOT,
   RESET and the test points of both sides are still reachable: the start-up peak of item 11 at the first
   power, item 2 with the blank module and the proof of the bench state, item 3 solders R3 and enters
   attended charging, item 4 checks the TS paths, item 13 the programming pads J5. A jumper cut for a bring-up check
   is bridged again before the board goes into the housing.
2. Break off the two support tubes under the rear bosses of the bottom shell first: the H1 tube's
   Ø3.6 bore would stop the Ø5.0 head of the H1 screw. Then press the heat-set inserts: five
   RX-M2.5x5.7 into the top-shell bosses; into the loose bottom shell one RX-M2.5x5.7 into the
   cover-screw boss and two RX-M2x4 flush into the adapter bosses from below. The insert holes
   have a 0.4 lead-in chamfer.
3. With the top shell face up, press the status light pipe PLP2-375 in from outside. Break the
   printed support ring out of the lens pocket, lay a ring of 3M 467MP on the pocket floor around the
   window, cut in arcs from the 12 mm tape, and press the watch glass onto it, 0.30 proud. Then lay the
   top shell face down into the nest.
4. Put the Start/Stop cap and the knob extender, in its middle position, into their openings from
   inside.
5. Lay the wheels, hex shaft up, onto their bearing collars; the rims drop into the slots from
   the open split side.
6. Mount the display on the PCB (Display): test-fit the spacer frame on the module with four screws
   through its columns; it lies on all four without force or is reprinted. Measure the PCB beside H6 to
   H9, the four frame columns and the screws, and choose or file each screw by the rule, with the bores
   measured in step 0. Unsolder the PH2.0 connector from the module, cut the eight wires to the lengths
   of the table row for the pad row, solder them to the module pads, the wire for J4 pad k to module pin
   9 − k (pad 1 to pin 8, VCC; pad 8 to pin 1, BL), and tape the band flat to the module back with
   polyimide tape. Set the spacer frame on the PCB over H6 to H9, lay the module on it and drive the
   screws in from the PCB bottom with the Torx T4 driver until the heads sit on the board; a screw that
   stops before its head sits comes out again and is not forced. Gather the wires behind the module
   board, solder them to the J4 pads and tape them flat beside the pads. Check: the display shows its
   test pattern. Set the filter slide to its middle position and lay the PCB in face down; turn each
   wheel until its hex enters the encoder.
7. Lead RT2 and the cutoff with their wires out through the cell-bay opening of the bottom shell and lay the shell on,
   its tongues into the jack notch and the wheel slots; fasten the five
   M2.5 × 16 screws from the underside: steel at H1, polyamide 66 at H2 to H5.
8. USB check: connect a USB-C cable. The device runs, and Start/Stop, the filter knob in its three
   positions and both wheels act through the housing.
9. Leave the housing upside down and press the charge light pipe PLP2-100-D horizontally into the
   rear wall.
10. Wipe a film of Loctite SF 770 onto the silicone gasket and let it dry, then bond the gasket
    into the seal rim of the adapter with a drop of Loctite 406. Screw the adapter on with two
    M2 × 6.
11. Bond the support pad under the front end with Loctite 406; press the chestpiece stem into the
    adapter with the diaphragm down.
12. Measure the cell's voltage at its plug (3.6 to 3.9 V on the device to be validated). Lay the gel
    gauge FIX2 on the PCB bottom in the open bay, its holes over the two display screw heads at
    y −13.35; dispense THERM-A-GAP GEL 35VT onto U14 inside the window, clear of its wall, until the dome
    stands above the gauge, draw a straight edge along the gauge top and lift the gauge straight off.
    With the cell beside the housing, tape the leaded NTC upright to the rear face of the cell beside its
    leads, leads up, and the cutoff's bracket flat to the cell's underside with a strip of polyimide tape
    across its body: its lead exit 3.0 from the cell's rear face and its edge 6.7 from the cell's +y side.
    Measure both with the caliper; outside 0.3, tape it again. Tape the two wires to the rear face on
    either side of the NTC and fold their spare length between the rear wall and the NTC. On the device to
    be validated, fit the thermocouples of the board release README (assembly plan, M15). Plug the cell and
    lay it into the bay with its leads to the rear, on the polyimide pull tab, the cutoff over the cover's
    pocket and its sleeves over the lead room.
13. Trial closing: hook the cover in at the front, swing it up and fasten the screw; then take the
    cover and the cell out again. The gel shows a flat imprint of the cell, Ø3.0 or more, over U14;
    with less, add gel with the gauge and repeat. Put the same cell back in the same place, hook the
    cover in, swing it up and fasten the screw. Cell check: without the USB-C cable the device starts
    from the cell; with the cable the charge light comes on. On the device to be validated, the
    validation of the board release README follows with the validation cover FIX3 in place of the
    battery cover, its wires out through the cover's exit (assembly plan, V1); then the device is
    restored, closed with its own cover and checked once more: warmed over the pocket from outside,
    charging stops with the firmware's CHARGER_FAULT low, which identifies the cutoff, and stays off until
    the cover has cooled 3.8 K below its reading at the stop; cooled further, it resumes.

Loctite 406 bonds the TPU pad and the PETG directly; the silicone gasket gets the SF 770 primer,
which for Loctite 401 on silicone rubber raises the shear strength about threefold (Henkel, *Design Guide for Bonding Rubber and
Thermoplastic Elastomers*, LT-2662A, 2011, pp. 62–63). A spare cell is a service part with its
PHR-2 plug already crimped on. Changing the cell takes the cover screwdriver, the NTC and the cell
cutoff moved over to the new cell, placed and measured as in step 12, their joints and wires looked at
for damage, and a new gel dose with the gauge FIX2 and its trial closing (Cell temperature). The device
then charges only with a person present until it has passed the validation again with the new cell
(board release README, Release states).

## Print settings

[slice_plates.py](cad/slice_plates.py) resolves the Bambu Studio system profiles and writes the
complete settings it uses into [exports/rev-B/print/profiles/](exports/rev-B/print/profiles/).
Bambu Lab P1S, 0.4 mm nozzle, textured PEI plate. Slicer supports are off; the models carry
their designed supports. Elephant-foot compensation 0.15; thick bridges on. The PETG Basic profile
(Bambu's system profile for the P1S 0.4 nozzle) runs with the overhang fan at 100 % instead of its
50 %, because the bridged recesses and ceilings need full cooling.

| Plate | Parts | Filament profile | Process | Time | Filament |
|---|---|---|---|---|---|
| [plate-1-shells](exports/rev-B/print/plate-1-shells.gcode.3mf) | HSG-T, HSG-B, BC1 | Bambu PETG Basic @BBL X1C | 0.20mm Strength | 1 h 49 min | 44.1 g |
| [plate-2-small-parts](exports/rev-B/print/plate-2-small-parts.gcode.3mf) | W1 × 2, KNOB1, AD1, DSPF | Bambu PETG Basic @BBL X1C | 0.12mm Fine, brim | 39 min | 4.8 g |
| [plate-3-start-stop-cap](exports/rev-B/print/plate-3-start-stop-cap.gcode.3mf) | CAP1 | Bambu PETG Translucent | 0.12mm Fine | 7 min | 0.6 g |
| [plate-4-support-pad](exports/rev-B/print/plate-4-support-pad.gcode.3mf) | PAD1 | Bambu TPU 95A HF @BBL P1S | 0.20mm Standard | 3 min | 1.6 g |
| [plate-5-assembly-nest](exports/rev-B/print/plate-5-assembly-nest.gcode.3mf) | FIX1, FIX2 | Bambu PETG Basic @BBL X1C | 0.20mm Standard | 33 min | 20.5 g |
| [plate-6-test-sections](exports/rev-B/print/plate-6-test-sections.gcode.3mf) | TST1, TST2, TST3, FIX3 | Bambu PETG Basic @BBL X1C | 0.20mm Strength | 27 min | 10.2 g |

Times and weights are the slicer's estimates in the sliced files. TPU prints from the external
spool holder, not through the AMS. The plate models without slicing are in
[exports/rev-B/plates/](exports/rev-B/plates/).

## Fusion

The [Fusion script](fusion/DigitalStethoscopeRevB/DigitalStethoscopeRevB.py) builds two designs:

- **Chestpiece adapter:** rebuilt from Fusion features. The chestpiece values are user
  parameters (Modify > Change Parameters); the bore, the neck and the channel follow them. The
  flange, the column and the screw positions are the fixed interface.
- **Housing:** the STEP files of `exports/rev-B/step` as components in their assembly position,
  the display spacer frame among them; the second wheel is the first one moved from y +15.5 to
  y −15.5.

Run it under Utilities > Add-Ins > Scripts and Add-Ins: add the folder `fusion/DigitalStethoscopeRevB`
with +, select it, Run. It saves `housing/housing-rev-B.f3d` and
`chestpiece-adapter/chestpiece-adapter-rev-B.f3d`.

The Fusion adapter has the same geometry as the CAD source apart from the R1 flange corners, the
bore chamfer and the debossed bore mark (5.4 mm³ of 3491 mm³); with `stem_outer_diameter` 5.2
and `head_height` 20 both give the same neck and a volume within the same 5 mm³.

With an active Fusion subscription the housing parts come in as solid bodies from the STEP
files; without one, Fusion refuses STEP import and the script adds them as mesh bodies from the STL
files. The adapter archive is fully parametric either way.

## Product details

| Detail | Design | Reason |
|---|---|---|
| Filter positions | R, M, B (Raw, Murmur, BPM), 3.2 high and 0.6 deep, with a tick at each knob position, rear to front; R and B on the right of the slot, M on the left | The position reads without the app. Staggering the letters gives each 4 mm along the slot instead of the 2 mm between positions, and the deep floors stay in shadow against the face; strokes of 0.5 and more wipe clean. The interface, section 10, maps the positions to the switch terminals in the same order |
| Filter knob | Stem 4.0 × 3.6, 2.0 proud, 0.4 top chamfer, in an 8.5 × 4.0 slot; a 13.0 × 6.0 skirt under the top wall covers the slot in every position | The side faces give the fingertip a 1.6 high push face against the detent of the switch; a taller knob would sit under the palm and switch by accident. The skirt keeps liquid and dust that pass the slot off the switch and the PCB |
| Wheel guards | Ribs along the upper and lower edge of each wheel window, 0.2 beyond the rim, 3.1 beyond the side wall; a 4.5 high channel between them; the upper rib's 45° face runs up to the top face | A flat surface or the palm against the side wall rests on the ribs, so it does not turn a wheel whose detent holds with as little as 0.03 N at the rim; the thumb pad reaches the rim between the ribs. In a fall on the side the ribs take the impact instead of the rim |
| Rear openings | Jack in a Ø10.0 × 0.4 counterbore, USB-C in a 13.2 × 7.4 × 0.4 recess | A plug body up to Ø9.9 reaches the jack nose, and the largest USB-C overmould of the specification stays clear of the housing, so both plugs mate fully |
| Volume direction | "+" at the front end and "–" at the rear end of each wheel slot, 4.0 high, debossed 0.6 | Rolling the rim forwards raises the volume on either side; the two encoders then turn in opposite senses, and the interface, section 10, gives the sign of each |
| Rear symbols | "USB" and a headphone pictogram debossed under the openings | Jack and USB-C sit side by side on the rear face |
| Cell orientation | "CELL LEADS" and an arrow to the rear debossed inside the cover | Shows how the cell goes in; the keyed JST PH plug fixes the polarity, so no polarity mark is needed |
| Device label | Recess 30.3 × 20.8 × 0.2 on the outer face of the battery cover, x 32.3…62.6, in front of the cutoff pocket, for a 30 × 20 label (CE, UDI, serial number, ISO 15223-1 symbols, WEEE bin) | The cover is the only flat face outside the hand zone that is large enough for a label; the serial number also belongs on the PCB silkscreen, because the cover is replaceable |
| Traceability | Part reference and revision debossed inside each shell and the cover; bore diameter on the adapter | A loose part identifies itself |
| One way only | Cover: hooks at the front, screw at the rear. Adapter: column and screws asymmetric in x. Wheels: shaft on one face only. Knob: stem fits the slot in one orientation; its lower stem takes the top 1.5 of the slide-switch actuator in a socket, and its skirt rises at 45° from the lower stem, so it prints socket down without support. Cap: rectangular socket on the rectangular plunger. Shells: H1 boss and lip asymmetric, so the top shell does not close turned round | Each part assembles only the right way |
| Cell lead | The leads fold in the rear zone; a strip of polyimide tape under the cell serves as pull tab | The bay floor is the removable cover, so a printed lead clip would leave with it; the tab keeps hands off the leads |
| Cover hooks | Two tabs at the cover's front edge, at y ±10.5…18.0 beside the adapter flange, end in hooks 1.3 in front of the edge, 0.8 thick, over a lip of the bottom wall 0.65 thick; with the cover at its rear stop, 0.15 back, and the hook and lip tips each printed 0.15 short, 0.40 of hook stays over the lip; with the faces of the feet stop, the screw's clearance hole and insert hole (0.15 each) and the insert's seat in its hole (0.1) at their limits as well, the rear stop reaches 0.45 and 0.10 stays over the lip. The cover has no opening aid: with the screw out, a finger on the pocket swings its rear down about the hooks | The cover prints inner face down and the bottom shell outer face down, so the hook's flat underside and the lip's top print as top surfaces, and an outward pull presses the hook straight onto the lip without pushing the cover rearwards. Taken as a beam fixed at its root, 7.8 wide and 0.65 thick and loaded 0.65 from the root, the lip reaches the bending strength of PETG Basic in the layer plane, 75 MPa [15], at about 60 N per hook; the pull test of the assembly plan presses the cover outwards with 20 N beside each hook in turn |
| Cover screw | ISO 7045 pan head flush in a counterbore of a Ø7.6 boss, 1.9 proud of the cover's outer face; held captive by a Ø2.2 ring at the cover's inner face that the M2.5 thread passes once; the bottom-shell boss stands on the inner face | The screw does not get lost when the cell is changed; a Phillips driver opens it |
| Rear edge over the cell bay | The battery cover forms the rear R3 edge up to its inner face, and the rear wall of the bottom shell comes down to 0.15 above it; four feet of the bottom shell come down to the underside through notches in the cover's rear edge, at y −19.5…−16.3, −7.7…+0.5, +9.45…+11.1 and +17.9…+19.5. The foot at y −7.7…+0.5 lies under the cell connector and ends at x 2.0, under the rear wall, so the plug comes out downwards past it; the foot at y +9.45…+11.1 beside the cutoff's lead room ends there as well; the others reach x 4.5 | The rear wall of the bottom shell ends 1.4 thick above the cover instead of in a feather edge, and it stands on the print plate at the feet, so it spans at most 9 mm in the air; the gaps between the feet keep the cell plug, the cover-screw boss and the support tubes free |
| Edges | R3 on all outer edges, R8 plan corners; 0.4 chamfers on the cap hole, the knob slot, the wheel windows, the jack counterbore and the screw counterbores; 0.5 chamfer on the cap, 0.4 on the knob, 0.3 on the wheel rims | No sharp edge under the hand; chamfered openings wipe clean |
| Crevices | The shell split is an open 0.5 joint over a 1.5 lip; no grooves, no lanyard hole | Wipe disinfection reaches every outer face |
| Board clamp | The screws clamp the PCB between the bosses of both shells; the bottom shell ends 0.5 below the split, so the split stays open from 0.04 to 0.96 for a 1.6 ± 0.16 board and boss heights ± 0.15 | One stop only: the board, not the split, sets how far the shells close. After the board is measured, `SPLIT_GAP` in the interface model sets the gap for the next print |
| PCB edge | The walls have a 0.4 relief around the board edge, 0.2 deep into the rear wall | A board at the maximum outline tolerance, shifted by the screw play, still clears the walls without preload |
| Cell seat | The cell lies on the cover's flat inner face, 0.4 below the bottom wall's inner face; 1.6 of cover remains under it, and the rear wall comes down to 0.15 above it | The cell after cycling keeps 1.0 to the PCB and 0.4 to U14 and the display screw heads at the worst case of the printed heights |
| Chestpiece support | The pad is widened to Ø42 over the rear half and carries a 0.8 high half ring around the rear half of the bell, 0.2 from its flank; the front half is open. Pad and ring are trimmed to the flat underside, so all of them are bonded | A side or rearward blow on the head goes into the pad and the housing instead of the stem and the adapter neck; the head still slides onto the pad along its stem. The pad is reprinted to fit the measured head |
| Patient protection | Polyamide 66 screws at H2 to H5; adapter inserts at y ±10.5, clear of the SW1 leads; non-plated mounting holes, with no copper within Ø8.0 around H2 to H5 on the board | The design target is 8.0 from the chestpiece to every conductor of the electronics; the tests on the assembled device decide whether it may be used on a patient while USB-C is connected |
| Test sections | Plate 6: the rear wall with the jack and USB-C openings and stand-ins at the board positions of the jack nose and the receptacle face; the thumb dish and the cutoff pocket cut from their parts | Printed before the shells with the shells' settings: real plugs show whether they seat fully, the thumb dish shows its long bridge, and the pocket its bridged ceiling and the fit of the real cutoff |
| Split seal | The lip is a labyrinth: liquid running along the joint meets the lip before the PCB | The cleaning requirement is wiping, not immersion, so a labyrinth suffices and keeps the shells screw-only |
| Alignment | 1.5 lip of the bottom shell inside the top-shell wall, five through-screws into inserts | Lip and screws locate the shells; separate pins add nothing |
| Wheels | Ø18.8 on axes at y ±15.5, rim 2.9 beyond the side wall; 36 knurl grooves, encoder detents (12 per turn); Ø11.0 × 0.3 relief in the underside over the encoder, the hex shaft rising from its floor; the wheel turns on the Ø5.0 collar of the top shell | Grip with a wet glove and a defined step per detent; the relief keeps 0.6 between the wheel and the 2.8 encoder top; the Ø5.0 collar takes side load on the rim with about 15 times the bending strength of a Ø2.0 pin |
| Start/Stop | Ø7 × 0.3 tactile dish in the cap, cap 1.0 proud; the 20 mm thumb dish over the chestpiece is larger and flat; socket 4.9 × 6.4 × 1.1 over the plunger prongs and their snap hooks; a flat-topped flange 0.75 under the top wall | The thumb tells button and thumb rest apart without looking; the rectangular socket keeps the round cap from turning; the flat flange keeps its gap to the wall wherever the cap sits sideways, so the shell never presses the switch |
| Light pipes | PLP2 press fit with crush ribs; Ø6 shroud from the top wall down to 0.4 above the USB-C receptacle beside the status LED at x 12 | The panel hole holds the pipe; the shroud keeps the RGB light out of the slots and the cap ring |
| Adapter mounting | Column free in its opening, flange screwed to the underside, gasket at the PCB | The microphone sits on the PCB, which the housing clamps; a soft adapter mount would not break that path. The acoustic test of each adapter revision measures handling noise |
| Lanyard | None | A lanyard and its eyelet are hard to disinfect |
| Insert bosses | 1.6 wall around every insert, ribs from the top bosses to the side walls, Ø8.4 bases around the underside counterbores, 0.4 lead-in at every insert hole | Inserts stay straight when pressed and do not twist out under torque |
| Printing | Plate faces chamfered or filleted and elephant-foot compensation in the profile; no print-in-place parts; press fits carry their print allowance (holes +0.1, pins −0.05) | First layers keep their size, and every fit is adjustable in one constant |

[15] Bambu Lab, *PETG Basic Technical Data Sheet*, V3.0, p. 2 (bending strength in the X-Y plane
75 ± 3 MPa, along Z 56 ± 4 MPa, ISO 178).
https://store.bblcdn.com/s1/default/cb94589bf7994fdcbfa833badefae9cd/Bambu_PETG_Basic_Technical_Data_Sheet.pdf,
accessed 2026-12-13.

## Concept

The concept is a handle with the chestpiece under its front end. The thumb rests on a fixed dish
directly above the chestpiece and presses it onto the patient; the Start/Stop button with its red
ring, the RGB status light and the filter switch follow behind it on the centre line. An endless
volume wheel stands out of each side wall high up, between the thumb rest and the button, under
the thumb of either hand. The 3.5 mm jack, USB-C and the charge light are on the rear end, away
from the patient. The cell sits under a battery cover that forms the rear underside, held by one
screw, so that the end user can replace it.

The adapter matters for the sound path: its cavity volume, seal and material change the
frequency response of the chestpiece. Each adapter revision is measured with the acoustic test
in [verification](../verification/README.md) before it is used.

---

Written by Claude-Opus-5.5 on behalf of Nico Friedrich running in T3 Code through Claude Code.
