# Custom PCB

| Folder or file | Content |
|---|---|
| [design-notes.md](design-notes.md) | Block diagram, power tree, pin map, design decisions with their data-sheet references, differences from the housing interface |
| `altium/` | Altium Designer project `DigitalStethoscope.PrjPcb`: five schematic sheets, PCB, `DigitalStethoscope.SchLib` and `DigitalStethoscope.PcbLib`, output job `DigitalStethoscope.OutJob`. The PCB embeds the module's 3D model and every model under 1 MB except those of the chip resistors, capacitors and inductors; the complete board model is the release STEP |
| [altium/scripts/](altium/scripts/) | Scripts that build the Altium project from the KiCad design inside Altium Designer 26 and export its copper |
| `kicad/` | Source design in KiCad 9: schematic, PCB, project library, 3D models |
| [kicad/generator/](kicad/generator/) | Generator scripts; `design.py` holds every part, net and position |
| [releases/rev-B/](releases/rev-B/README.md) | JLCPCB order files of revision B |

The board replaces the development kit and its carrier board: ESP32-S3 module, T5848
microphone, TLV320DAC3100 headphone DAC, charger, fuel gauge, 3.3 V buck-boost, controls and
status light. The pin assignment is in [design-notes.md](design-notes.md) and in the board
overlay in [firmware/boards](../firmware/boards/digital_stethoscope_rev_b.overlay); the board is
brought up with the procedure in [verification](../verification/README.md).

A release folder is written once from the design and is not edited afterwards; a change gives a
new revision. The order options are in the release folder's README; under "Mark on PCB" the order
selects Remove Mark, so JLCPCB prints no order number on the board.

## Regenerate

Tools: KiCad 9.0 (its `python.exe` and `kicad-cli.exe`), Java 25 with Freerouting 2.6, Python 3.12
with build123d for the 3D bodies, Altium Designer 26 for the Altium project. `KICAD` stands for the
KiCad 9 installation folder.

```sh
cd Product/hardware/kicad/generator
$KICAD/bin/python.exe board.py                       # outline, parts, nets, keep-outs from design.py
python schematic.py                                  # schematic sheets
$KICAD/bin/kicad-cli.exe sch erc ../DigitalStethoscope.kicad_sch
$KICAD/bin/python.exe converter_copper.py            # TPS63802 input, inductor and output copper on the top layer
$KICAD/bin/python.exe neck_downs.py                  # 0.25 mm stubs from fine-pitch pads of the 0.5 mm supply nets
$KICAD/bin/python.exe route_usb_pair.py              # coupled, length-matched USB pair on the top layer
for job in 42-fuel-gauge-escapes 40-microphone-island 41-expander-dac-escapes 43-converter-output \
           44-dac-ground-and-reset 45-charger-and-usb-junction 46-supply-pins 47-ground-ties 49-vsys-east \
           48-long-signal-lanes 50-vsys-and-u14 52-status-led-cathodes; do
  $KICAD/bin/python.exe repair_routes.py ../DigitalStethoscope.kicad_pcb repairs/$job.json   # planned copper, block by block
done
$KICAD/bin/python.exe plane_vias.py                  # a via into its plane for every GND, 3V3 and VSYS pad
$KICAD/bin/python.exe route.py lock                  # fixes all copper laid so far
$KICAD/bin/python.exe route.py export board.dsn      # Specctra export; In1, In3, In4 are planes, laid copper is fixed, crossing nets in class Priority
rm -rf $TEMP/freerouting-home && cp -r freerouting-home $TEMP/ && APPDATA=$TEMP/freerouting-home java -Xmx14g -jar freerouting.jar -de board.dsn -do board.ses -mp 30   # settings below
$KICAD/bin/python.exe route.py import routing/board.ses   # the committed session of that run; keeps the fixed copper
$KICAD/bin/python.exe route_cleanup.py               # duplicate tracks and redundant narrow supply tracks of the session
$KICAD/bin/python.exe repair_routes.py ../DigitalStethoscope.kicad_pcb repairs/51-open-after-freerouting.json   # nets the session leaves open
$KICAD/bin/python.exe repair_routes.py ../DigitalStethoscope.kicad_pcb repairs/54-supply-via-pairs.json   # a second via on the cell and converter-output paths
$KICAD/bin/python.exe long_signal_return_vias.py     # a ground via beside every via of a long signal
$KICAD/bin/python.exe octilinear.py                  # bends every track piece onto 0, 45 or 90 degrees
$KICAD/bin/python.exe finish.py                      # unused-pad nets, pours, stitching vias, dangling copper, stack-up
$KICAD/bin/python.exe debug_uart_resistors.py        # R79 and R80 in the UART lines of J5, assembly class of every part
$KICAD/bin/python.exe straight_pad_entries.py        # straight entries into J4 pads 1, 3, 4 and RT2 pad 1
$KICAD/bin/python.exe thermal_relief.py              # relief spokes on the ground pads of design.THERMAL_RELIEF
$KICAD/bin/python.exe teardrops.py                   # teardrops at the wire, header, switch and test-point pads
$KICAD/bin/python.exe silkscreen.py                  # silkscreen layout for JLCPCB
$KICAD/bin/python.exe ground_stitching_vias.py      # a second GND via at the far end of long outer GND pour pieces
$KICAD/bin/python.exe board_checks.py                # track angles, silkscreen, antenna area, planes and GND pour pieces, decoupling and its ground vias, pour clearance
python pinout_checks.py                              # pin functions of every polarised part against its data sheet
$KICAD/bin/kicad-cli.exe pcb drc --schematic-parity ../DigitalStethoscope.kicad_pcb
python jlcpcb_parts.py                               # LCSC numbers against the JLCPCB library
uv run --python 3.12 --with build123d python slide_switch_model.py   # SW2 3D model from the C&K catalogue
$KICAD/bin/python.exe release.py                     # releases/rev-B, with the Gerber outline check
$KICAD/bin/python.exe check_interface.py features features.json
uv run --python 3.12 --with build123d python check_interface.py check features.json ../../releases/rev-B/DigitalStethoscope-revB-board.step.zip
$KICAD/bin/python.exe strip_copper.py               # only to route by hand: removes all routed copper, keeps the planes
$KICAD/bin/python.exe altium_export.py altium-data.txt
python ../../altium/scripts/altium_project.py        # PrjPcb and OutJob
python ../../altium/scripts/run_altium.py altium-data.txt   # Altium libraries, schematics, PCB, rules, compile, outputs, output comparison
python ../../altium/scripts/run_altium.py altium-data.txt verify,drc   # rule tests and design rule check of the PCB
```

Freerouting reads its settings from `%APPDATA%\freerouting\freerouting.json` and writes them back with its
defaults; pointing `APPDATA` at a copy of `generator/freerouting-home` uses the project's settings: optimiser off,
the nets of the class `Priority` first, no via in or touching a pad. Freerouting's optimiser has no time limit,
and on this board it runs for hours without writing a session. The router needs about 14 GB of Java heap on this
board (`-Xmx14g`). For a given `board.dsn` its result is reproducible; `routing/board.ses` is the session the
board is built from. The session's placement section names every part; a reference renamed in `design.py`
is renamed there as well, because KiCad's session import stops at a part the board does not hold.

`library.py` and `models.py` rebuild the project library from the LCSC parts (easyeda2kicad
output) and KiCad's library; the library is committed, so they run only when a part changes.
The Altium PCB carries the rules of `board.py` and the `.kicad_dru` file: the clearances of the net classes and
of the custom rules (the fine-pitch exception as a rule on the pads, tracks and vias of U3, U4, U5 and J2, not on
the pours), the hole and edge clearances, the class track widths with neck-downs shorter than 1 mm, vias, holes
and the keep-outs. Its online and batch design rule checks test only these rules. Each copper pour of the KiCad
board is a set of solid regions of its net, the pieces of KiCad's fill, so that both tools put out the same
copper; a pour changes on the KiCad board. L2, L4 and L5 are internal planes; the VSYS split line on L5 runs on
the outline of the VSYS zone and is as wide as KiCad's gap between the two zones, and the keep-outs that hold no
copper on every layer are voids in them. Copper laid by construction is locked.
`altium_output_checks.py`, which `run_altium.py` runs after the outputs, compares the Altium fabrication and
assembly files with the KiCad release: every hole, the copper of each layer with the connection of every via and
plated hole to its plane, and the placements and BOM designators. It runs through `uv` with gerbonara, numpy,
scipy and Pillow and exits with 1 on a difference.
Copper routed in Altium comes back onto the KiCad board with one command. The PcbDoc's tracks, arcs and vias
replace those of the KiCad board; its polygon pours, solid regions and fills on Top, MID1 and Bottom replace
the KiCad copper zones on these layers, except the regions that are pieces of a zone's fill, and the planes stay. A part placed differently in the PcbDoc stops the
import. It then runs the KiCad DRC with schematic parity and
`board_checks.py` and prints the findings the new copper adds:

```sh
$KICAD/bin/python.exe altium_copper_import.py      # Altium must be closed; reads ../../altium/DigitalStethoscope.PcbDoc
```

`board_checks.py` fails on any track piece that is not at a multiple of 45 degrees, on silkscreen text
that does not read from the bottom or the right edge, on silkscreen text that overlaps another text,
a solder-mask opening, a via without solder mask, a part body or the edge zone, on a part of
`design.SILKSCREEN_REQUIRED` without its designator, on copper in the antenna area of the module, and on a pour
whose fill comes closer to the copper of another net than the pour's own clearance (`pour_clearance_checks.py`,
which measures every fill against the pads, tracks, vias and fills of the other nets on its layer, outside a named
list of exceptions); `release.py` runs it first. `pinout_checks.py` compares the pin functions of every polarised part, as its data
sheet names them, with its symbol, its footprint pads and the nets of `design.py`.
`check_interface.py` compares the board STEP with the positions, heights and keep-outs of the
housing interface. When a part changes its footprint or position in `design.py`,
`replace_parts.py <reference> …` updates the routed board (`--refresh` after a library footprint changed) and
`repair_routes.py` reconnects it with a job file under `repairs/`.
The housing fit check takes the unzipped board STEP:
`uv run --python 3.12 --with build123d --with trimesh --with manifold3d --with scipy --with shapely --with networkx --with rtree --with pillow --with gerbonara python ../mechanical/cad/fit_check.py --pcb-step <board.step>`.
