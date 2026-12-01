"""Writes the 3D model of SW2 as assembled: leads cut to 0.5 mm below the PCB bottom, actuator in the
middle position (Murmur).

Run with a Python that has build123d:  python trimmed_models.py
SW2 (OS103011MS8QP1) is a through-hole part over the cell bay; the electromechanical interface allows
lead ends, solder included, at most 0.5 mm below the PCB. The LCSC model has its stand-offs at
z = -2.25 mm and its leads down to z = -5.65 mm; the footprint lifts it by MODEL_LIFT so the
stand-offs sit on the board top, and the cut keeps everything above 1.6 mm + 0.5 mm below that.
The LCSC model shows the actuator in position 1, 1.86 mm towards terminal 1; the housing is checked
with the knob in the middle position, so the actuator moves there.
"""

from __future__ import annotations

import pathlib

from build123d import Box, Location, export_step, import_step

MODELS = pathlib.Path(__file__).resolve().parent.parent / "3dmodels"
SOURCE = MODELS / "SW-TH_OS103011MS8QP1.step"
TARGET = MODELS / "SW-TH_OS103011MS8QP1-leads-cut.step"
MODEL_LIFT = 2.25
BOARD_THICKNESS = 1.6
LEAD_BELOW_BOARD = 0.5
BODY_TOP = 1.75  # model z of the top face of the switch body
ACTUATOR_SHIFT = 1.86  # from position 1 to the middle position, along +x (towards terminal 4)


def main() -> None:
    switch = import_step(str(SOURCE))
    cut_plane = -MODEL_LIFT - BOARD_THICKNESS - LEAD_BELOW_BOARD
    keep = Box(40, 40, 40).moved(Location((0, 0, cut_plane + 20)))
    trimmed = switch & keep
    actuator_region = Box(4.0, 6.0, 10.0).moved(Location((-1.86, 0, BODY_TOP + 5.0)))
    actuator = trimmed & actuator_region
    trimmed = (trimmed - actuator_region) + actuator.moved(Location((ACTUATOR_SHIFT, 0, 0)))
    export_step(trimmed, str(TARGET))
    box = trimmed.bounding_box()
    print(f"written {TARGET.name}: z {box.min.Z:.2f}..{box.max.Z:.2f} in model coordinates")


if __name__ == "__main__":
    main()
