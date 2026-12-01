"""Writes a STEP model of the filter slide switch SW2, C&K JS203011SCQN, which LCSC does not provide.

Run with a Python that has build123d:  python slide_switch_model.py [output.step]
Dimensions from the C&K JS series catalogue, p. I-51: body 13.0 x 3.6 x 3.5 mm, actuator 1.5 x 1.5 mm
standing 2.0 mm above the body with 2.0 mm travel per position, eight gull-wing terminals 0.6 mm
wide and 0.3 mm thick on a 2 / 4 / 2 mm pitch reaching 7.5 mm across. The model shows the
actuator in the middle position; the origin is the footprint origin, the board top at z = 0.
"""

from __future__ import annotations

import pathlib
import sys

from build123d import Box, Location, export_step

BODY = (13.0, 3.6, 3.5)
ACTUATOR = (1.5, 1.5, 2.0)
TERMINAL_X = (-4.0, -2.0, 2.0, 4.0)
TERMINAL_WIDTH = 0.6
TERMINAL_THICKNESS = 0.3
TERMINAL_SPAN = 7.5
DEFAULT_OUTPUT = pathlib.Path(__file__).resolve().parent.parent / "3dmodels" / "JS203011SCQN.step"


def main() -> None:
    output = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUTPUT
    length, width, height = BODY
    switch = Box(length, width, height).moved(Location((0, 0, height / 2)))
    switch += Box(*ACTUATOR).moved(Location((0, 0, height + ACTUATOR[2] / 2)))
    foot_length = (TERMINAL_SPAN - width) / 2
    for x in TERMINAL_X:
        for side in (-1, 1):
            foot = Box(TERMINAL_WIDTH, foot_length, TERMINAL_THICKNESS)
            switch += foot.moved(Location((x, side * (width / 2 + foot_length / 2), TERMINAL_THICKNESS / 2)))
    export_step(switch, str(output))
    box = switch.bounding_box()
    print(f"written {output.name}: x {box.min.X:.2f}..{box.max.X:.2f}, y {box.min.Y:.2f}..{box.max.Y:.2f}, z {box.min.Z:.2f}..{box.max.Z:.2f}")


if __name__ == "__main__":
    main()
