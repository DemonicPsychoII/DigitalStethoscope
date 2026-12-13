# Assembly plan, revision B

An interactive 3D assembly plan of the device: every assembly step with its part moving along its
insertion path, the tools, orientation cues, checks and bill of materials of the step, and a
pre-check of the assembly order. It runs in a desktop or phone browser.

| File | Content |
|---|---|
| [index.html](index.html) | The page: three.js viewer, step card, pre-check and bill of materials; it opens as `file://` from a copy of this folder, without a server or network |
| [plan-data.js](plan-data.js) | Steps, tools, cues, checks, bill of materials and the pre-check with its issues |
| [export_models.py](export_models.py) | Converts the CAD source and the board STEP into the models |
| [build_page.py](build_page.py) | Writes the model and the three.js modules as classic scripts, and `dist/index.html` with everything inlined |
| `models/assembly-rev-B.glb` | Every part in its assembled position, one node per reference, decimated (Git LFS) |
| [models/parts.json](models/parts.json) | Reference, name, group, board designators and bounds of every part, and the assembly sequence of the interface |
| `models/assembly-rev-B.js` | parts.json and the GLB as a classic script, which the page loads (Git LFS) |
| [vendor/three-0.170.0](vendor/three-0.170.0/README.md) | three.js 0.170.0 from npm, the four modules the page imports, and `modules.js`, which carries them for the page |

## Sources

| Input | Location |
|---|---|
| Housing, adapter, purchased parts, assembly sequence | `Product/mechanical/cad` and `Product/mechanical/interface` ([electromechanical interface](../../mechanical/electromechanical-interface.md), section 12) |
| Board | `Product/hardware/releases/rev-B`: board STEP and JLCPCB bill of materials |
| Purchased parts | [ordering list](../ordering-list.md) |

The models use the housing coordinates of the interface: x to the front, y to the left, z up,
millimetres. `assembly.py` of the CAD source splits the board STEP into one body per reference
designator, which KiCad writes into the STEP; `export_models.py` cuts the sub-features the steps
point at, such as the jack nose `J1-NOSE`, from their part and names the board parts from the bill
of materials.

## Regenerate

In the build123d environment of [Product/mechanical](../../mechanical/README.md#regenerate), plus
`fast_simplification` for the decimation. Run from this checkout, with the board release checked out as a detached
worktree:

```sh
uv pip install --python ~/venvs/build123d fast_simplification
git worktree add --detach ../board origin/product/pcb-rev-b-round-2   # Git LFS fetches the board STEP
RELEASE=../board/Product/hardware/releases/rev-B
~/venvs/build123d/Scripts/python Product/production/assembly-plan/export_models.py \
  --mechanical Product/mechanical \
  --board-step $RELEASE/DigitalStethoscope-revB-board.step.zip \
  --bom $RELEASE/DigitalStethoscope-revB-BOM-JLCPCB.csv \
  --board-checkout ../board
~/venvs/build123d/Scripts/python Product/production/assembly-plan/build_page.py
```

`build_page.py` needs Node.js on the path: it runs `bomTotals` of `plan-data.js`, which the page uses for its bill
of materials, and stops unless every total equals the quantity of its row in the [ordering list](../ordering-list.md),
the per-device or the buy column as the catalogue entry names it.

`index.html` opens in a browser from a copy of this folder, `file://` included; it needs `plan-data.js`,
`models/assembly-rev-B.js` and `vendor/three-0.170.0/modules.js` beside it. `dist/index.html` is the same page
in one file (about 5 MB) for publishing.

---

Written by Claude-Opus-5.5 on behalf of Nico Friedrich running in T3 Code through Claude Code.
