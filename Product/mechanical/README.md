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
| BC1 | Battery cover | PETG | outer face on the plate | 1 |
| W1, W2 | Volume wheel (same part twice) | PETG | top face on the plate, hex shaft up | 2 |
| KNOB1 | Filter knob extender | PETG | socket opening on the plate | 2 |
| AD1 | Chestpiece adapter | PETG | standing on its rear face, stem bore vertical | 2 |
| DSPG | Display harness guide: rear spacers and cross bar | PETG | spacer tops and cross bar on the plate | 2 |
| DSPF | Display spacers, two | PETG | standing | 2 |
| CAP1 | Start/Stop cap | PETG translucent | touch face on the plate | 3 |
| PAD1 | Chestpiece support pad | TPU 95A | bonded face on the plate, half ring up | 4 |
| GASKET1 | Acoustic seal ring Ø6.0 / Ø2.5 | silicone sheet 1.0, Shore 40A | cut, not printed | — |
| FIX1 | Assembly nest (fixture, not part of the device) | PETG | outer floor on the plate, rim and pockets up | 5 |
| TST1 | Rear plug fit test section: the rear wall with stand-ins for the jack nose and the USB-C receptacle | PETG | base plate on the plate | 6 |
| TST2 | Thumb dish bridge test section, cut from the top shell | PETG | as the top shell | 6 |
| TST3 | Label recess bridge test section, cut from the battery cover | PETG | as the battery cover | 6 |

Purchased parts: 1 × ISO 7045 M2.5 × 16 (A2) at H1, 4 × M2.5 × 16 pan head in polyamide 66 at
H2 to H5, 1 × ISO 7045 M2.5 × 6 (A2), 2 × ISO 7045 M2 × 6, 4 × M2 × 6 ultra-low head (Misumi
CBSTSE2-6, or NBK SETS-M2-6 from a lot that measures at most 6.0), 6 × ruthex
RX-M2.5x5.7, 2 × ruthex RX-M2x4, Bivar PLP2-375 and PLP2-100-D light pipes, Loctite 406 instant
adhesive with Loctite SF 770 primer, polyimide tape, the Waveshare 1.28inch LCD Module (SKU 19192)
with eight 16 mm wires Cooner AS155-30 for its harness, a Ø35.8 × 0.7 soda-lime glass lens and a ring
of 3M 467MP for it, the leaded NTC TDK B57861S0103F040, and Parker Chomerics THERM-A-GAP GEL 35VT
(10 cc syringe) for U14. The
[ordering list](../production/ordering-list.md) names the shops.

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
z 0) instead of the envelope PCB; it takes the zipped STEP of the board release directly. Then run the Fusion script (below) to refresh the
`.f3d` archives.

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
  from every part on the PCB; its spacers, screws and harness clear of the PCB parts; the screws
  clamping before they bottom in 2.4 of usable thread and holding with 0.70 of full thread over
  every tolerance, their heads at most 0.6 below the PCB bottom, the cell 0.8 from them; the spacers
  shifted by their hole and print play keep 0.2 to the PCB parts and 0.5 to S4; each of the eight
  wires over its route from its module pin to its J4 pad, its turns at the wire bend radius, its
  slack stored in the drop, and the module able to tilt up about its rear edge with the harness
  soldered;
- the Start/Stop cap at the corners of the switch's 7.20 ± 0.25 height, its 0.15 to 0.45 travel
  and the top boss tolerance: clear of the top shell in free return at the high corner, proud at
  rest and free through the full travel at the low corner, and centred in its opening with the
  plunger off axis;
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
- the leaded NTC on the rear face of the cell and its wire channel are free; the gel on U14 reaches
  the thinnest new cell at the widest gap and, squeezed at the narrowest, stays clear of the other
  parts under the PCB; the microphone sound hole, measured on the PCB, is Ø0.6 inside the gasket
  bore;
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

The metal chestpiece is the only part that touches the patient. The housing is designed so that two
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
| Screws and inserts on no net | the H2 to H5 screws are polyamide 66, the H1 screw is steel and lies outside every path; each metal part bridges a path, the gaps along a chain add, and a gap under 1.5 after the tolerance counts as zero. The standard's rule for such parts is not confirmed from its text | CAD, fit check; non-plated holes from the board drill file |
| Copper around the mounting holes | read from the Gerber files beside the board STEP, all six layers | fit check |
| Acoustic bore, dry | 25.5 along the centre line of the channel, 23.4 along its wall round the inner corner, nominal | CAD, fit check |
| Shell seam, dry | 10.7 to the seam and 0.9 from the seam inside, nominal | CAD, fit check |
| Acoustic bore and shell seam wet after cleaning or condensation | no barrier other than their length | test |
| Solid insulation, dielectric strength, leakage current | the printed adapter, bottom wall and pad in series with the air paths; FDM porosity unknown | test on the assembled device with the intended supply |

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

The charge-temperature sensors RT1 and U14 measure the board: RT1 on the PCB top, U14 on the PCB
bottom over the cell at x 53.2, y −11.5, inside a zone the interface keeps for it (x 20…55, y ±15, at
most 0.7 below the PCB). A blob of Parker Chomerics THERM-A-GAP GEL 35VT [11], Ø4.5 × 2.6 and
about 30 mm³, sits on U14, so that U14 follows the face of the cell. The gel is pre-cured and does
not cure further; it is tacky, insulating (8 kV/mm) and conducts 3.5 W/(m·K). U14 and the cell are
2.20 apart at the widest, with the thinnest new cell (9.8) and both printed heights 0.15 off, and 0.40
at the narrowest, after cycling with the heights the other way round. The blob is taller than the
widest gap, so it meets every cell; as the gap closes it flows aside instead of springing back, and
at 0.40 it covers Ø9.8 around U14, clear of the display screw heads. The data sheet gives no figure
for the pressure the gel exerts on the cell.

The leaded NTC TDK B57861S0103F040 (bead Ø2.41 × 6.5, 50 mm AWG 30 leads [12]) is soldered to two
wire pads on the PCB bottom and taped upright to the rear face of the cell beside its leads, leads
up, in x 7.4…10.0, y +3.0…+8.0, z 3.0…10.0; it touches every cell whatever its thickness. Its leads
run up in x 2.5…10.0, y +3.0…+8.0 to the pads at x 6.25, y +5.5 and fold there; the fit check keeps
both zones free. Whether the charge cutoff follows the cell temperature is shown only by a test with
a heated and a cooled cell.

[11] Parker Chomerics, *THERM-A-GAP GEL 35VT*, data sheet CHODS1061, November 2026.
https://www.parker.com/content/dam/Parker-com/Literature/Chomerics/datasheets/Parker-Chomerics-THERM-A-GAP-GEL-35VT-Datasheet-CHODS1061.pdf,
accessed 2026-12-12.
[12] TDK Electronics, *NTC thermistors for temperature measurement, Miniature sensors with bendable
wires, Series B57861S*, data sheet,
https://product.tdk.com/system/files/dam/doc/product/sensor/ntc/ntc_element/data_sheet/50/db/ntc/ntc_mini_sensors_s861.pdf;
bead and leads as listed by Mouser for B57861S0103F040,
https://www.mouser.com/ProductDetail/EPCOS-TDK/B57861S0103F040; both accessed 2026-12-12.

## Display

The Waveshare 1.28inch LCD Module (SKU 19192) lies behind Start/Stop and the wheels, its centre at
x 51.0 on the centre line, its display face up and its board tab towards the front. At x 51.0 the
board keeps 0.8 to the H2 and H3 top bosses and to the Start/Stop cap; further forward it touches
them. The outline and the stack come from Waveshare's 3D model of the module [6]: a Ø37.5 × 1.6
board with a tab to 21.7, the Ø35.5 × 2.0 display glass in front of it and four M2 standoffs,
3.5 × 2.5, behind it at the vendor's mounting points.

- **Mount:** the module is screwed to the PCB. Four M2 × 6 screws with an ultra-low head, Misumi
  CBSTSE2-6 (head Ø4.0 × 0.5, length 5.6 to 6.0 under the head [9]) or NBK SETS-M2-6 from a lot that
  measures at most 6.0 (NBK states no length tolerance), come up through plain Ø2.2 holes in the PCB
  and printed PETG spacers, 2.59 long, into the standoffs. The heads stand at most 0.6 below the PCB
  bottom, within the cell-bay allowance, and the cell after cycling keeps 0.8 to them.
  Waveshare's model shows the standoff bores Ø1.7 and 2.5 deep, blind at the module board, without
  thread, and Waveshare states no thread depth; the design takes 2.4 of usable thread. The screw goes
  1.81 into the standoff, 1.10 to 2.12 with the screw length, the PCB thickness (±0.16) and the spacer
  length (±0.15) at their worst: the tip stays 0.28 or more short of the usable thread, so the
  spacers clamp before the screw bottoms, and 0.70 of full thread, beyond a one-pitch lead-in, holds.
  Measure the usable thread depth d of one standoff of the delivered module before printing the
  spacers, with a depth gauge or a screw marked at the PCB face: d of 2.32 or more takes the screws
  as they are; for d from 1.82 to 2.32, file each screw tip back to a length of d + 3.68 under the
  head; below 1.82 the stack does not close. The rear spacers are joined by a cross bar at
  x 42.0…43.5, the harness guide DSPG; the one at −y is a half ring open towards S4. The front
  spacers DSPF are half rings on the side towards the board centre line up to the cross-bar height.
  Each spacer may shift by 0.49 (the screw in its hole with the drill tolerance, the spacer bore on
  the screw, the print tolerance); it then keeps 0.2 or more to every PCB part and 2.0 to S4. The
  module carries no load from the housing: its glass stays 0.71 below the top wall, 0.05 at the
  worst case of the top boss and spacer lengths (±0.15 each) and the module stack. Waveshare
  publishes no tolerances for the module; the budget takes ±0.36 for its board, glass and standoffs.
  Drop loads go from the module through its standoffs and the screws into the PCB, which the bosses
  clamp. No allowed load on the display glass is published, and none is applied.
- **Window and lens:** a Ø33.6 window through the top wall over the Ø32.4 active area, 0.6 per side
  for the module's lateral tolerance on the PCB and the PCB's in the housing, and a Ø36.0 × 0.76
  pocket around it in the top face. A soda-lime glass lens, Ø35.8 × 0.7, lies in the pocket on a
  ring of 3M 467MP transfer adhesive outside the window [7] and stays flush with the top face. Glass
  takes alcohol and disinfectant wipes without crazing. A printed ring carries the pocket floor while
  the top shell prints face down and breaks out before the lens goes in.
- **Harness:** the module's vertical PH2.0 connector ends 0.2 above the PCB, so no plug fits it. The
  connector is removed, and eight wires Cooner AS155-30 (30 AWG, silicone, Ø0.81 [8]), each
  23.0 ± 0.3 between its joints, are soldered to its pins and to the eight wire pads of J4 at 1.5
  pitch, which lie on the PCB top just behind the rear edge of the module board, x 30.8…32.1,
  pad 1 at y +4.70 to pad 8 at y −5.80. J4 pad k connects to module pin 9 − k, and the module's pin 1
  (BL) lies at +y with the display face up and its tab towards the front, so the harness reverses
  its order: the wires run as a flat band along the module back, held there by the cross bar of
  DSPG, gather into a round bundle (Ø2.7) behind the module board in the drop x 32.1…36.2,
  y −7.0…+6.0, which stays free of parts, and fan out onto the pads, each bend 1.8 or more on its
  centre line (AS155 has no published bend radius; 1.8 is about 2.2 times the wire diameter, and each
  wire is bent once, at assembly). The routes run from 14.7 to 22.0 pad by pad; the remaining length
  of each wire lies in the drop. With J4 soldered and the screws out, the module tilts up about its
  rear edge. Because module and PCB go into the housing together, closing the shells puts no load on
  the joints. The wires and joints count as conductors in the patient-protection distances and as
  metal in the antenna clearance.
- **PCB under the module:** parts at most 4.5 high; under the harness at most 2.2 and under the guide
  cross bar (x 42.0…43.5) at most 1.0; pads Ø5.0 around the four screw holes free of parts.
- **Model:** the fit check places Waveshare's model of the module [6], kept in
  [vendor/waveshare-1.28inch-lcd-module](vendor/waveshare-1.28inch-lcd-module), with its connector
  removed.

[6] Waveshare, *1.28inch LCD Module*, wiki and 3D drawing 0508.stp.
https://www.waveshare.com/wiki/1.28inch_LCD_Module and
https://files.waveshare.com/upload/4/49/1.28inch_LCD_Module_3D_Drawing.zip, accessed 2026-12-03.
[7] 3M, *467MP Adhesive Transfer Tape*, technical data sheet, June 2024.
https://www.customfabricate.com/media/asset/s/p/spec_sheet_-_3m467mp_adhesive_transfer_tape.pdf,
accessed 2026-12-03.
[8] Cooner Wire, *Silicone Wire – AS155*, product data. https://www.coonerwire.com/silicone-wire-as/,
accessed 2026-12-03.
[9] MISUMI, *CBSTSE2-6* product data, catalogue p. 2-196,
https://de.misumi-ec.com/vona2/detail/110300244240/?HissuCode=CBSTSE2-6; NBK, *SETS-M2* product data,
https://www.nbk1560.com/en-US/products/specialscrew/nedzicom/ornament/SETS/SETS-M2/; both accessed
2026-12-12.
[10] ISO 4759-1:2000, *Tolerances for fasteners — Part 1: Bolts, screws, studs and nuts — Product
grades A, B and C*.

## Assembly

The housing goes together upside down, so that the cap, the knob and the wheels rest in the top
shell until the PCB holds them; the order is that of the interface, section 12. Face down, the
top shell lies in the assembly nest FIX1 (plate 5). Its rim leaves the wheel guard ribs free. Its
pockets keep the bench off the Start/Stop cap, the status light pipe and the filter knob, which
sit on their switches; on a flat bench the
force of the shell screws would go into the TL1240RQ's end stop (0.25 travel) and push the slide
actuator. A foam mat at least 3 thick serves when no nest is at hand.

1. Flash the firmware over USB-C and run the function test on the open board, where BOOT and
   RESET are still reachable: status light, Start/Stop, the filter switch in its three positions,
   both encoders, headphone output, microphone, and charging with a cell plugged in.
2. Break off the two support tubes under the rear bosses of the bottom shell first: the H1 tube's
   Ø3.6 bore would stop the Ø5.0 head of the H1 screw. Then press the heat-set inserts: five
   RX-M2.5x5.7 into the top-shell bosses; into the loose bottom shell one RX-M2.5x5.7 into the
   cover-screw boss and two RX-M2x4 flush into the adapter bosses from below. The insert holes
   have a 0.4 lead-in chamfer.
3. With the top shell face up, press the status light pipe PLP2-375 in from outside. Break the
   printed support ring out of the lens pocket, put a ring of 3M 467MP on the pocket floor around the
   window and press the glass lens in flush. Then lay the top shell face down into the nest.
4. Put the Start/Stop cap and the knob extender, in its middle position, into their openings from
   inside.
5. Lay the wheels, hex shaft up, onto their bearing collars; the rims drop into the slots from
   the open split side.
6. Mount the display on the PCB: solder the eight 23 mm wires to the former connector pins of the
   module and tape them flat beside the joints with polyimide tape. Set the harness guide and the
   two front spacers on the PCB over the screw holes, lay the module on them, the wires over the
   guide cross bar, and drive the four M2 × 6 ultra-low-head screws in from the PCB bottom until the
   heads sit on the board. Gather the wires behind the module board and solder them to the J4 pads,
   pad k to module pin 9 − k (pad 1 to pin 8, VCC; pad 8 to pin 1, BL), and tape them flat. Set the
   filter slide to its middle position and lay the PCB in face down; turn each wheel until its hex
   enters the encoder.
7. Lay the bottom shell on, its tongues into the jack notch and the wheel slots; fasten the five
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
12. Dispense a Ø4.5 × 2.6 blob of THERM-A-GAP GEL 35VT, about 30 mm³, onto U14. Tape the leaded NTC,
    soldered to its two pads on the PCB bottom, upright to the rear face of the cell beside its leads
    with polyimide tape, leads up; plug the cell and lay it into the bay with its leads to the rear,
    on the polyimide pull tab. To change the cell, peel the NTC off the old cell and tape
    it to the new one; it stays with the device.
    Cell check: without the USB-C cable the device starts from the cell; with the cable the charge
    light comes on.
13. Hook the cover in at the front, swing it up and fasten the screw.

Loctite 406 bonds the TPU pad and the PETG directly; the silicone gasket gets the SF 770 primer,
which for Loctite 401 on silicone rubber raises the shear strength about threefold (Henkel, *Design Guide for Bonding Rubber and
Thermoplastic Elastomers*, LT-2662A, 2011, pp. 62–63). A spare cell is a service part with its
PHR-2 plug already crimped on, so changing the cell needs only the cover screwdriver.

## Print settings

[slice_plates.py](cad/slice_plates.py) resolves the Bambu Studio system profiles and writes the
complete settings it uses into [exports/rev-B/print/profiles/](exports/rev-B/print/profiles/).
Bambu Lab P1S, 0.4 mm nozzle, textured PEI plate. Slicer supports are off; the models carry
their designed supports. Elephant-foot compensation 0.15; thick bridges on. The PETG Basic profile
(Bambu's system profile for the P1S 0.4 nozzle) runs with the overhang fan at 100 % instead of its
50 %, because the bridged recesses and ceilings need full cooling.

| Plate | Parts | Filament profile | Process | Time | Filament |
|---|---|---|---|---|---|
| [plate-1-shells](exports/rev-B/print/plate-1-shells.gcode.3mf) | HSG-T, HSG-B, BC1 | Bambu PETG Basic @BBL X1C | 0.20mm Strength | 1 h 47 min | 43.8 g |
| [plate-2-small-parts](exports/rev-B/print/plate-2-small-parts.gcode.3mf) | W1 × 2, KNOB1, AD1, DSPG, DSPF | Bambu PETG Basic @BBL X1C | 0.12mm Fine, brim | 39 min | 4.8 g |
| [plate-3-start-stop-cap](exports/rev-B/print/plate-3-start-stop-cap.gcode.3mf) | CAP1 | Bambu PETG Translucent | 0.12mm Fine | 7 min | 0.5 g |
| [plate-4-support-pad](exports/rev-B/print/plate-4-support-pad.gcode.3mf) | PAD1 | Bambu TPU 95A HF @BBL P1S | 0.20mm Standard | 3 min | 1.6 g |
| [plate-5-assembly-nest](exports/rev-B/print/plate-5-assembly-nest.gcode.3mf) | FIX1 | Bambu PETG Basic @BBL X1C | 0.20mm Standard | 30 min | 20.0 g |
| [plate-6-test-sections](exports/rev-B/print/plate-6-test-sections.gcode.3mf) | TST1, TST2, TST3 | Bambu PETG Basic @BBL X1C | 0.20mm Strength | 20 min | 6.3 g |

Times and weights are the slicer's estimates in the sliced files. TPU prints from the external
spool holder, not through the AMS. The plate models without slicing are in
[exports/rev-B/plates/](exports/rev-B/plates/).

## Fusion

The [Fusion script](fusion/DigitalStethoscopeRevB/DigitalStethoscopeRevB.py) builds two designs:

- **Chestpiece adapter:** rebuilt from Fusion features. The chestpiece values are user
  parameters (Modify > Change Parameters); the bore, the neck and the channel follow them. The
  flange, the column and the screw positions are the fixed interface.
- **Housing:** the STEP files of `exports/rev-B/step` as components in their assembly position;
  the second wheel is the first one moved to y −14.5.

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
| Device label | Recess 39 × 22 × 0.2 on the outer face of the battery cover for a 38.1 × 21.2 label (CE, UDI, serial number, ISO 15223-1 symbols, WEEE bin) | The cover is the only flat face outside the hand and patient contact zones that is large enough for a standard label; the serial number also belongs on the PCB silkscreen, because the cover is replaceable |
| Traceability | Part reference and revision debossed inside each shell and the cover; bore diameter on the adapter | A loose part identifies itself |
| One way only | Cover: hooks at the front, screw at the rear. Adapter: column and screws asymmetric in x. Wheels: shaft on one face only. Knob: stem fits the slot in one orientation; its lower stem takes the top 1.5 of the slide-switch actuator in a socket, and its skirt rises at 45° from the lower stem, so it prints socket down without support. Cap: rectangular socket on the rectangular plunger. Shells: H1 boss and lip asymmetric, so the top shell does not close turned round | Each part assembles only the right way |
| Cell lead | The leads fold in the rear zone; a strip of polyimide tape under the cell serves as pull tab | The bay floor is the removable cover, so a printed lead clip would leave with it; the tab keeps hands off the leads |
| Cover screw | ISO 7045 pan head flush in a counterbore; held captive by a Ø2.2 ring in the cover that the M2.5 thread passes once | The screw does not get lost when the cell is changed; a Phillips driver opens it |
| Rear edge over the cell bay | The battery cover forms the rear R3 edge up to the bottom-wall top; four feet of the bottom shell come down to the underside through notches in the cover's rear edge, at y −19.5…−16.3, −7.7…+0.5, +9.45…+11.1 and +17.9…+19.5. The foot at y −7.7…+0.5 lies under the cell connector and ends at x 2.0, under the rear wall, so the plug comes out downwards past it; the others reach x 4.5. The nail notch for opening the cover sits between two feet, at y +1…+9 | The rear wall of the bottom shell ends 1.4 thick above the cover instead of in a feather edge, and it stands on the print plate at the feet, so it spans at most 9 mm in the air; the gaps between the feet keep the cell plug, the cover-screw pad and the support tubes free |
| Edges | R3 on all outer edges, R8 plan corners; 0.4 chamfers on the cap hole, the knob slot, the wheel windows, the jack counterbore and the screw counterbores; 0.5 chamfer on the cap, 0.4 on the knob, 0.3 on the wheel rims | No sharp edge under the hand; chamfered openings wipe clean |
| Crevices | The shell split is an open 0.5 joint over a 1.5 lip; no grooves, no lanyard hole | Wipe disinfection reaches every outer face |
| Board clamp | The screws clamp the PCB between the bosses of both shells; the bottom shell ends 0.5 below the split, so the split stays open from 0.04 to 0.96 for a 1.6 ± 0.16 board and boss heights ± 0.15 | One stop only: the board, not the split, sets how far the shells close. After the board is measured, `SPLIT_GAP` in the interface model sets the gap for the next print |
| PCB edge | The walls have a 0.4 relief around the board edge, 0.2 deep into the rear wall | A board at the maximum outline tolerance, shifted by the screw play, still clears the walls without preload |
| Cell seat | The cell lies in a 0.4 recess of the cover's inside face; 1.6 of cover remains under it | The cell after cycling keeps 1.0 to the PCB and 0.4 to U14 and the display screw heads at the worst case of the printed heights |
| Chestpiece support | The pad is widened to Ø42 over the rear half and carries a 0.8 high half ring around the rear half of the bell, 0.2 from its flank; the front half is open. Pad and ring are trimmed to the flat underside, so all of them are bonded | A side or rearward blow on the head goes into the pad and the housing instead of the stem and the adapter neck; the head still slides onto the pad along its stem. The pad is reprinted to fit the measured head |
| Patient protection | Polyamide 66 screws at H2 to H5; adapter inserts at y ±10.5, clear of the SW1 leads; non-plated mounting holes, with no copper within Ø8.0 around H2 to H5 on the board | The design target is 8.0 from the chestpiece to every conductor of the electronics; the tests on the assembled device decide whether it may be used on a patient while USB-C is connected |
| Test sections | Plate 6: the rear wall with the jack and USB-C openings and stand-ins at the board positions of the jack nose and the receptacle face; the thumb dish and the label recess cut from their parts | Printed before the shells with the shells' settings: real plugs show whether they seat fully, and the two long bridges show their surface |
| Split seal | The lip is a labyrinth: liquid running along the joint meets the lip before the PCB | The cleaning requirement is wiping, not immersion, so a labyrinth suffices and keeps the shells screw-only |
| Alignment | 1.5 lip of the bottom shell inside the top-shell wall, five through-screws into inserts | Lip and screws locate the shells; separate pins add nothing |
| Wheels | Ø18.8 on axes at y ±15.5, rim 2.9 beyond the side wall; 36 knurl grooves, encoder detents (12 per turn); Ø11.0 × 0.3 relief in the underside over the encoder, the hex shaft rising from its floor; the wheel turns on the Ø5.0 collar of the top shell | Grip with a wet glove and a defined step per detent; the relief keeps 0.6 between the wheel and the 2.8 encoder top; the Ø5.0 collar takes side load on the rim with about 15 times the bending strength of a Ø2.0 pin |
| Start/Stop | Ø7 × 0.3 tactile dish in the cap, cap 0.6 proud; the 20 mm thumb dish over the chestpiece is larger and flat; socket 4.7 × 6.2 × 1.4 over the plunger prongs and their snap hooks | The thumb tells button and thumb rest apart without looking; the rectangular socket keeps the round cap from turning |
| Light pipes | PLP2 press fit with crush ribs; Ø6 shroud from the top wall down to 0.4 above the USB-C receptacle beside the status LED at x 12 | The panel hole holds the pipe; the shroud keeps the RGB light out of the slots and the cap ring |
| Adapter mounting | Column free in its opening, flange screwed to the underside, gasket at the PCB | The microphone sits on the PCB, which the housing clamps; a soft adapter mount would not break that path. The acoustic test of each adapter revision measures handling noise |
| Lanyard | None | A lanyard and its eyelet are hard to disinfect |
| Insert bosses | 1.6 wall around every insert, ribs from the top bosses to the side walls, Ø8.4 bases around the underside counterbores, 0.4 lead-in at every insert hole | Inserts stay straight when pressed and do not twist out under torque |
| Printing | Plate faces chamfered or filleted and elephant-foot compensation in the profile; no print-in-place parts; press fits carry their print allowance (holes +0.1, pins −0.05) | First layers keep their size, and every fit is adjustable in one constant |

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
