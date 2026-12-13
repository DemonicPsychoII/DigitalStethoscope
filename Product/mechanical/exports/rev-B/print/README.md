# Print files of revision B

Every printed part of one device and the two fixtures, on a Bambu Lab P1S with a 0.4 mm nozzle and the
textured PEI plate. Each plate is sliced into the `.gcode.3mf` of this folder, which the printer runs as
it is; the complete settings of each plate are in [profiles/](profiles/), and the plate models without
slicing in [../plates/](../plates/). The single parts in print orientation are in [../3mf/](../3mf/) and
[../stl/](../stl/), the parts in their assembled position in [../step/](../step/).

| Part | Ref | Quantity | Plate file | Material, filament profile | Process |
|---|---|---|---|---|---|
| Top shell | HSG-T | 1 | [plate-1-shells](plate-1-shells.gcode.3mf) | PETG, Bambu PETG Basic @BBL X1C | 0.20mm Strength @BBL X1C |
| Bottom shell | HSG-B | 1 | [plate-1-shells](plate-1-shells.gcode.3mf) | PETG, Bambu PETG Basic @BBL X1C | 0.20mm Strength @BBL X1C |
| Battery cover | BC1 | 1 | [plate-1-shells](plate-1-shells.gcode.3mf) | PETG, Bambu PETG Basic @BBL X1C | 0.20mm Strength @BBL X1C |
| Volume wheel | W1, W2 | 2 | [plate-2-small-parts](plate-2-small-parts.gcode.3mf) | PETG, Bambu PETG Basic @BBL X1C | 0.12mm Fine @BBL X1C, 3 mm brim |
| Filter knob extender | KNOB1 | 1 | [plate-2-small-parts](plate-2-small-parts.gcode.3mf) | PETG, Bambu PETG Basic @BBL X1C | 0.12mm Fine @BBL X1C, 3 mm brim |
| Chestpiece adapter | AD1 | 1 | [plate-2-small-parts](plate-2-small-parts.gcode.3mf) | PETG, Bambu PETG Basic @BBL X1C | 0.12mm Fine @BBL X1C, 3 mm brim |
| Display spacer frame | DSPF | 1 | [plate-2-small-parts](plate-2-small-parts.gcode.3mf) | PETG, Bambu PETG Basic @BBL X1C | 0.12mm Fine @BBL X1C, 3 mm brim |
| Start/Stop cap | CAP1 | 1 | [plate-3-start-stop-cap](plate-3-start-stop-cap.gcode.3mf) | PETG translucent, Bambu PETG Translucent @BBL X1C | 0.12mm Fine @BBL X1C |
| Chestpiece support pad | PAD1 | 1 | [plate-4-support-pad](plate-4-support-pad.gcode.3mf) | TPU 95A, Bambu TPU 95A HF @BBL P1S, external spool holder | 0.20mm Standard @BBL X1C |
| Assembly nest (fixture) | FIX1 | 1 | [plate-5-assembly-nest](plate-5-assembly-nest.gcode.3mf) | PETG, Bambu PETG Basic @BBL X1C | 0.20mm Standard @BBL X1C |
| U14 gel gauge (fixture) | FIX2 | 1 | [plate-5-assembly-nest](plate-5-assembly-nest.gcode.3mf) | PETG, Bambu PETG Basic @BBL X1C | 0.20mm Standard @BBL X1C |
| Test sections: rear plugs, thumb dish, cutoff pocket | TST1, TST2, TST3 | 1 each | [plate-6-test-sections](plate-6-test-sections.gcode.3mf) | PETG, Bambu PETG Basic @BBL X1C | 0.20mm Strength @BBL X1C |
| Validation cover (fixture): the battery cover with the wire exit of the charge cut-off validation | FIX3 | 1 | [plate-6-test-sections](plate-6-test-sections.gcode.3mf) | PETG, Bambu PETG Basic @BBL X1C | 0.20mm Strength @BBL X1C |

Print plate 6 first, and plate 1 once its sections have passed: they try the real plugs in the rear
openings, the thumb-dish bridge, and the bridged ceiling of the cutoff pocket with the real cutoff, all
with the shells' settings, and the pocket section takes the knock of the steel ball (assembly plan, Q1).
The validation cover FIX3 prints with them, with the battery cover's settings. The shells carry designed supports (two tubes under the rear bosses of the bottom
shell, a ring in the lens pocket of the top shell), which break out before assembly; the slicer adds
none.

At 0.2 mm layers the bottom shell's 0.65 mm lip under each hook of the battery cover prints as 0.6 mm,
while the hook's underside, 0.8 from the cover's inner face, falls on a layer; the gap under the hook is then
0.2 mm instead of 0.15, and the cover's front edge can stand up to 0.2 mm proud of the bottom face.

No printed part of the device comes in variants. The values measured at assembly change bought parts only: the display
screws (used as they are, filed or exchanged), the lengths of the display wires and the cell's gel dose.

The acoustic gasket GASKET1 is cut from silicone sheet, not printed.

The fit-check reports beside this folder come from `cad/fit_check.py`: against the contract envelope,
and with `--pcb-step` against the board STEP of the release. For the board run, point `--pcb-step` at
`DigitalStethoscope-revB-board.step.zip` inside a checkout of the board release, where the `gerber/`
folder lies beside it; without that folder the copper check reports the copper as unknown and fails
(mechanics README, Regenerate).

---

Written by Claude-Opus-5.5 on behalf of Nico Friedrich running in T3 Code through Claude Code.
