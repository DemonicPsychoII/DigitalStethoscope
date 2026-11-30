# Mechanical design

| Folder | Content |
|---|---|
| `housing/` | Fusion design of the housing around the PCB, controls and battery |
| `chestpiece-adapter/` | Fusion design of the adapter that couples the chestpiece to the microphone |
| `concept/` | [Concept render](concept/concept-render.html) of the target device ([image](concept/concept-render.png)) |
| `exports/` | Released STEP for exchange and STL or 3MF for printing, one folder per part revision |

Fusion keeps the live design in its cloud project. The repository holds the `.f3d` or `.f3z`
archive of every released revision and its exports, so a revision can be rebuilt and printed
without access to the cloud project. The housing imports the PCB STEP from
`hardware/releases/`.

The adapter matters for the sound path: its cavity volume, seal and material change the
frequency response of the chestpiece. Each adapter revision is measured with the acoustic test
in [verification](../verification/README.md) before it is used.

## Concept

The concept is a handle with the chestpiece under its front end. The thumb rests on the
Start/Stop button directly above the chestpiece and presses it onto the patient; the filter
switch and the RGB status light sit behind the button, and an endless volume wheel on each side
lies under the thumb of either hand. The 3.5 mm jack, USB-C and the charge LED are on the rear end, away from the
patient. The cell sits under a battery cover that forms the rear underside, held by one screw, so that
the end user can replace it. The concept sizes follow from the cell and the PCB; the Fusion
design replaces them once both are chosen.
