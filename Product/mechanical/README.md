# Mechanical design

| Folder or file | Content |
|---|---|
| [electromechanical-interface.md](electromechanical-interface.md) | Interface between the PCB and the housing: coordinate system, envelope, PCB outline, fastening, stack-up and part positions |
| [interface/](interface/README.md) | Envelope model of that interface and its checks |
| [cad/](cad/) | Parametric CAD source of revision A (build123d): every part, the fit check, the exports and the slicing |
| [chestpiece-adapter/](chestpiece-adapter/) | Chestpiece values the adapter is built from ([chestpiece-parameters.json](chestpiece-adapter/chestpiece-parameters.json)) and the Fusion archive of the adapter |
| [housing/](housing/) | Fusion archive of the housing assembly |
| [fusion/](fusion/DigitalStethoscopeRevA/DigitalStethoscopeRevA.py) | Fusion script that builds both Fusion designs |
| [exports/rev-A/](exports/rev-A/) | STEP of every part and of the assembly, STL and 3MF per part in print orientation, print plates and sliced print files |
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
| CAP1 | Start/Stop cap | PETG translucent | touch face on the plate | 3 |
| PAD1 | Chestpiece support pad | TPU 95A | flat | 4 |
| GASKET1 | Acoustic seal ring Ø6.0 / Ø2.5 | silicone sheet 1.0, Shore 40A | cut, not printed | — |

Purchased parts: 5 × ISO 7045 M2.5 × 16 and 1 × M2.5 × 6 (A2), 2 × ISO 7045 M2 × 6, 6 × ruthex
RX-M2.5x5.7, 2 × ruthex RX-M2x4, Bivar PLP2-375 and PLP2-100-D light pipes.

PETG resists the alcohol and quaternary-ammonium wipes used on medical devices better than PLA
and stays dimensionally stable in a car or a warm room; the shells need no enclosure heat, unlike
ASA. The Start/Stop cap is translucent so the red LED of the TL1240RQ lights the whole cap. The
support pad is TPU, so the steel chestpiece rests on an elastomer.

## Regenerate

build123d on Python 3.12 in a virtual environment outside the repository (see
[interface/README.md](interface/README.md)), plus the packages of the fit check:

```sh
uv pip install --python ~/venvs/build123d build123d trimesh manifold3d scipy shapely networkx rtree
cd cad
~/venvs/build123d/Scripts/python fit_check.py --report ../exports/rev-A/fit-check.md   # exit code 1 if a check fails
~/venvs/build123d/Scripts/python export.py           # STEP, STL, 3MF and plates into exports/rev-A
~/venvs/build123d/Scripts/python slice_plates.py     # Bambu Studio command line, .gcode.3mf per plate
```

`fit_check.py --pcb-step board.step` checks against a board STEP in PCB coordinates (u, v, board
bottom at z 0) instead of the envelope PCB. Then run the Fusion script (below) to refresh the
`.f3d` archives.

The part STEP files carry the debossed markings; `assembly_rev-A.step` leaves them out, because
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
| `stem_bore_allowance` | 0.0 | print process | fit test: raise in 0.05 steps until the stem goes in by hand and seals |

The adapter carries its bore diameter debossed on the neck, so a printed test series stays
identifiable. The diaphragm Ø44, the rim Ø52 and the bell rim Ø38 come from the Riester
catalogue.

## Fit check

[fit_check.py](cad/fit_check.py) loads the shells, the cover, the adapter, the wheels, the cap,
the knob, the pad, the cell, the chestpiece, the PCB and its parts and checks:

- interference of every designed part with every other part in the assembled position;
- the clearances of the interface and the print process, including the knob in all three filter
  positions;
- the assembly and removal paths: PCB with wheels into the bottom shell, top shell with cap, knob
  and light pipe onto it, charge light pipe from the rear, adapter from below, chestpiece stem out
  of the adapter, cell and plug out through the cover opening, battery cover swung out about its
  hooks;
- the open acoustic channel from the stem tip to the acoustic hole;
- the build volume, the wall thickness (voxel analysis, 1.2 minimum) and the overhangs
  (45° limit, bridges and designed supports) of every printed part.

Results: [exports/rev-A/fit-check.md](exports/rev-A/fit-check.md).

## Assembly

1. Press the heat-set inserts: five RX-M2.5x5.7 into the top-shell bosses, one into the
   cover-screw boss of the bottom shell, two RX-M2x4 into the adapter bosses from below. The insert
   holes have a 0.4 lead-in chamfer.
2. Break off the two support tubes under the rear bosses of the bottom shell.
3. Press the status light pipe PLP2-375 into the top shell from outside; put the Start/Stop cap
   and the knob extender into the top shell from inside.
4. Push the wheels onto the encoders of the PCB; lay the PCB into the bottom shell.
5. Lower the top shell over it and set the filter slide to the knob position; fasten the five
   M2.5 × 16 screws from below.
6. Press the charge light pipe PLP2-100-D into the rear wall.
7. Bond the gasket into the seal rim of the adapter; screw the adapter on with two M2 × 6.
8. Bond the support pad under the front end; press the chestpiece stem into the adapter with the
   diaphragm down.
9. Plug the cell, lay it into the bay with its leads to the rear, hook the cover in at the front,
   swing it up and fasten the screw.

## Print settings

[slice_plates.py](cad/slice_plates.py) resolves the Bambu Studio system profiles and writes the
complete settings it uses into [exports/rev-A/print/profiles/](exports/rev-A/print/profiles/).
Bambu Lab P1S, 0.4 mm nozzle, textured PEI plate. Slicer supports are off; the models carry
their designed supports. Elephant-foot compensation 0.15; thick bridges on.

| Plate | Parts | Filament profile | Process | Time | Filament |
|---|---|---|---|---|---|
| [plate-1-shells](exports/rev-A/print/plate-1-shells.gcode.3mf) | HSG-T, HSG-B, BC1 | Bambu PETG HF @BBL P1S 0.4 nozzle | 0.20mm Strength | 1 h 43 min | 46.8 g |
| [plate-2-small-parts](exports/rev-A/print/plate-2-small-parts.gcode.3mf) | W1 × 2, KNOB1, AD1 | Bambu PETG HF @BBL P1S 0.4 nozzle | 0.12mm Fine, brim | 31 min | 4.4 g |
| [plate-3-start-stop-cap](exports/rev-A/print/plate-3-start-stop-cap.gcode.3mf) | CAP1 | Bambu PETG Translucent | 0.12mm Fine | 7 min | 0.5 g |
| [plate-4-support-pad](exports/rev-A/print/plate-4-support-pad.gcode.3mf) | PAD1 | Bambu TPU 95A HF @BBL P1S | 0.20mm Standard | 3 min | 1.5 g |

Times and weights are the slicer's estimates in the sliced files. TPU prints from the external
spool holder, not through the AMS. The plate models without slicing are in
[exports/rev-A/plates/](exports/rev-A/plates/).

## Fusion

The [Fusion script](fusion/DigitalStethoscopeRevA/DigitalStethoscopeRevA.py) builds two designs:

- **Chestpiece adapter:** rebuilt from Fusion features. The chestpiece values are user
  parameters (Modify > Change Parameters); the bore, the neck and the channel follow them. The
  flange, the column and the screw positions are the fixed interface.
- **Housing:** the STEP files of `exports/rev-A/step` as components in their assembly position;
  the second wheel is the first one moved to y −14.5.

Run it under Utilities > Add-Ins > Scripts and Add-Ins: add the folder `fusion/DigitalStethoscopeRevA`
with +, select it, Run. It saves `housing/housing-rev-A.f3d` and
`chestpiece-adapter/chestpiece-adapter-rev-A.f3d`.

The Fusion adapter has the same geometry as the CAD source apart from the R1 flange corners, the
bore chamfer and the debossed bore mark (5.4 mm³ of 3491 mm³); with `stem_outer_diameter` 5.2
and `head_height` 20 both give the same neck and a volume within the same 5 mm³.

The archived `housing-rev-A.f3d` holds the parts as mesh bodies, because the Fusion installation
it was built with runs without an active subscription and refuses STEP import. Running the script
in Fusion with an active subscription replaces them with solid bodies from the STEP files. The
adapter archive is fully parametric either way.

## Product details

| Detail | Design | Reason |
|---|---|---|
| Filter positions | R, M, B (Raw, Murmur, BPM) debossed 0.4 beside the slot with a tick at each knob position, rear to front | The position reads without the app; the firmware maps the three positions in the same order |
| Volume direction | "+" at the front end and "–" at the rear end of each wheel slot, debossed 0.4 | Rolling the rim forwards raises the volume on either side; the firmware follows the same direction |
| Rear symbols | "USB" and a headphone pictogram debossed under the openings | Jack and USB-C sit side by side on the rear face |
| Cell orientation | "CELL LEADS" and an arrow to the rear debossed inside the cover | Shows how the cell goes in; the keyed JST PH plug fixes the polarity, so no polarity mark is needed |
| Device label | Recess 39 × 22 × 0.2 on the outer face of the battery cover for a 38.1 × 21.2 label (CE, UDI, serial number, ISO 15223-1 symbols, WEEE bin) | The cover is the only flat face outside the hand and patient contact zones that is large enough for a standard label; the serial number also belongs on the PCB silkscreen, because the cover is replaceable |
| Traceability | Part reference and revision debossed inside each shell and the cover; bore diameter on the adapter | A loose part identifies itself |
| One way only | Cover: hooks at the front, screw at the rear. Adapter: column and screws asymmetric in x. Wheels: shaft on one face only. Knob: stem fits the slot in one orientation. Cap: rectangular socket on the rectangular plunger. Shells: H1 boss and lip asymmetric, so the top shell does not close turned round | Each part assembles only the right way |
| Cell lead | The leads fold in the rear zone; a strip of polyimide tape under the cell serves as pull tab | The bay floor is the removable cover, so a printed lead clip would leave with it; the tab keeps hands off the leads |
| Cover screw | ISO 7045 pan head flush in a counterbore; held captive by a Ø2.2 ring in the cover that the M2.5 thread passes once | The screw does not get lost when the cell is changed; a Phillips driver opens it |
| Edges | R3 on all outer edges, R8 plan corners; 0.4 chamfers on the cap hole, the knob slot, the wheel windows, the jack opening and the screw counterbores; 0.5 chamfer on the cap, 0.4 on the knob, 0.3 on the wheel rims | No sharp edge under the hand; chamfered openings wipe clean |
| Crevices | The shell split is a flush 0.15 joint over a 1.5 lip; no grooves, no lanyard hole | Wipe disinfection reaches every outer face |
| Split seal | The lip is a labyrinth: liquid running along the joint meets the lip before the PCB | The cleaning requirement is wiping, not immersion, so a labyrinth suffices and keeps the shells screw-only |
| Alignment | 1.5 lip of the bottom shell inside the top-shell wall, five through-screws into inserts | Lip and screws locate the shells; separate pins add nothing |
| Wheels | 36 knurl grooves, encoder detents (12 per turn) | Grip with a wet glove and a defined step per detent |
| Start/Stop | Ø7 × 0.3 tactile dish in the cap, cap 0.6 proud; the 20 mm thumb dish over the chestpiece is larger and flat | The thumb tells button and thumb rest apart without looking |
| Light pipes | PLP2 press fit with crush ribs; Ø6 shroud from the top wall down to 3.0 above the PCB around the status LED | The panel hole holds the pipe; the shroud keeps the RGB light out of the slots and the cap ring |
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
