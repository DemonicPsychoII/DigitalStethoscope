# Assembly plan, revision A

An interactive 3D assembly plan of the device: every assembly step with its part moving along its
insertion path, the tools, orientation cues, checks and bill of materials of the step, and a
pre-check of the assembly order. It runs in a desktop or phone browser.

| File | Content |
|---|---|
| [index.html](index.html) | Page source: three.js viewer (pinned to 0.170.0 on jsDelivr), step card, pre-check and bill of materials |
| [plan-data.js](plan-data.js) | Steps, tools, cues, checks, bill of materials and the pre-check with its issues |
| [export_models.py](export_models.py) | Converts the CAD source and the board STEP into the models |
| [build_page.py](build_page.py) | Inlines the data and the models into one file, `dist/index.html` |
| `models/assembly-rev-A.glb` | Every part in its assembled position, one node per reference, decimated (Git LFS) |
| [models/parts.json](models/parts.json) | Reference, name, group, board designators and bounds of every part, and the assembly sequence of the interface |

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
`fast_simplification` for the decimation. The housing CAD and the board release live on their own
branches; check each out as a detached worktree and run from this checkout:

```sh
uv pip install --python ~/venvs/build123d fast_simplification
git worktree add --detach ../mechanics origin/product/mechanics-rev-a
git worktree add --detach ../board origin/product/pcb-rev-a   # Git LFS fetches the board STEP
RELEASE=../board/Product/hardware/releases/rev-B
~/venvs/build123d/Scripts/python Product/production/assembly-plan/export_models.py \
  --mechanical ../mechanics/Product/mechanical \
  --board-step $RELEASE/DigitalStethoscope-revB-board.step.zip \
  --bom $RELEASE/DigitalStethoscope-revB-BOM-JLCPCB.csv \
  --board-checkout ../board
~/venvs/build123d/Scripts/python Product/production/assembly-plan/build_page.py
```

`dist/index.html` is the self-contained page (about 3 MB); open it in a browser or publish it.
`index.html` alone loads `models/` over HTTP, for example from `python -m http.server`.

---

Written by Claude-Opus-5.5 on behalf of Nico Friedrich running in T3 Code through Claude Code.
