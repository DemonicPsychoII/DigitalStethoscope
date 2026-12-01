# Custom PCB

| Folder or file | Content |
|---|---|
| [design-notes.md](design-notes.md) | Block diagram, power tree, pin map, design decisions with their data-sheet references, differences from the housing interface |
| `altium/` | Altium Designer project `DigitalStethoscope.PrjPcb`: five schematic sheets, PCB, `DigitalStethoscope.SchLib` and `DigitalStethoscope.PcbLib` with 3D models, output job `DigitalStethoscope.OutJob` |
| [altium/scripts/](altium/scripts/) | Script that builds the Altium project from the KiCad design inside Altium Designer 26 |
| `kicad/` | Source design in KiCad 9: schematic, PCB, project library, 3D models |
| [kicad/generator/](kicad/generator/) | Generator scripts; `design.py` holds every part, net and position |
| [releases/rev-A/](releases/rev-A/README.md) | JLCPCB order files of revision A |

The board replaces the development kit and the carrier of the MVP: ESP32-S3 module, ICS-43434
microphone, TLV320DAC3100 headphone DAC, charger, fuel gauge, 3.3 V buck-boost, controls and
status light. The pin assignment is in [design-notes.md](design-notes.md) and in the board
overlay in [firmware/boards](../firmware/boards/digital_stethoscope_rev_a.overlay); the board is
brought up with the procedure in [verification](../verification/README.md).

A release folder is written once from the design and is not edited afterwards; a change gives a
new revision.

## Regenerate

Tools: KiCad 9.0 (its `python.exe` and `kicad-cli.exe`), Java 25 with Freerouting 2.6, Python 3.12
with build123d for the 3D bodies, Altium Designer 26 for the Altium project. `KICAD` stands for the
KiCad 9 installation folder.

```sh
cd Product/hardware/kicad/generator
$KICAD/bin/python.exe board.py                       # outline, parts, nets, keep-outs from design.py
python schematic.py                                  # schematic sheets
$KICAD/bin/kicad-cli.exe sch erc ../DigitalStethoscope.kicad_sch
$KICAD/bin/python.exe route.py export board.dsn      # Specctra export for Freerouting
java -jar freerouting.jar -de board.dsn -do board.ses -mp 14
$KICAD/bin/python.exe route.py import board.ses
$KICAD/bin/kicad-cli.exe pcb drc --format json -o drc.json ../DigitalStethoscope.kicad_pcb
$KICAD/bin/python.exe complete_routes.py drc.json    # completes the open connections
$KICAD/bin/python.exe finish.py                      # pours, stitching vias, zone fill
$KICAD/bin/python.exe release.py                     # releases/rev-A
$KICAD/bin/python.exe altium_export.py altium-data.txt
python ../../altium/scripts/altium_project.py          # PrjPcb and OutJob
python ../../altium/scripts/run_altium.py altium-data.txt   # Altium libraries, schematics, PCB, compile, outputs
```

`library.py` and `models.py` rebuild the project library from the LCSC parts (easyeda2kicad
output) and KiCad's library; the library is committed, so they run only when a part changes.
`check_interface.py` compares the board STEP with the housing interface.
