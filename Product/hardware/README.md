# Custom PCB

| Folder | Content |
|---|---|
| `altium/` | Altium Designer project: one `.PrjPcb` with its schematics, PCB and output job |
| `libraries/` | Project component libraries (`.SchLib`, `.PcbLib`) with 3D models |
| `datasheets/` | Datasheets of the parts on the board, named by manufacturer part number |
| `releases/` | One folder per board revision, such as `rev-A/`, with Gerber or ODB++, drill, pick-and-place, BOM, schematic PDF and the STEP model for `mechanical/` |

The board replaces the development kit and the carrier of the MVP: ESP32-S3 module, INMP441 or
its successor, PCM5102A or a codec with headphone driver, controls, status light and power
supply. The pin assignment follows the board definition in
[firmware/boards](../firmware/README.md), and the board is brought up with the procedure in
[verification](../verification/README.md).

A release folder is written once from the output job and is not edited afterwards; a change
gives a new revision.
