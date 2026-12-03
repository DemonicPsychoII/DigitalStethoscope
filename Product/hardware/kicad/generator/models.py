"""Simple STEP bodies for parts whose maker or LCSC model is not available, in footprint coordinates.

Run with build123d (see Product/mechanical/interface/README.md for the environment):
    python models.py <output folder>
"""

from __future__ import annotations

import pathlib
import sys

from build123d import Align, Axis, Box, Cylinder, Location, Pos, export_step


def box(x_min, x_max, y_min, y_max, z_min, z_max):
    return Pos((x_min + x_max) / 2, (y_min + y_max) / 2, (z_min + z_max) / 2) * Box(x_max - x_min, y_max - y_min, z_max - z_min)


def tl1240():
    """E-Switch TL1240: 6.0 × 6.0 body, actuator top 7.20 above the board (catalogue p. 42)."""
    body = box(-3.0, 3.0, -3.0, 3.0, 0.0, 3.8)
    actuator = box(-2.25, 2.25, -2.25, 2.25, 3.8, 7.2)
    leads = [box(x - 0.35, x + 0.35, y - 0.15, y + 0.15, -3.4, 0.0) for x, y in ((2.25, -3.25), (2.25, 3.25), (-2.25, -3.25), (-2.25, 3.25))]
    leds = [box(x - 0.25, x + 0.25, -0.25, 0.25, -3.4, 0.0) for x in (2.7, -2.7)]
    result = body + actuator
    for part in leads + leds:
        result += part
    return result


def sj3524():
    """Same Sky SJ-3524-SMT: body 14.5 × 6 × 5, nose Ø5.0 × 2.5, plug axis 2.5 above the board, Ø3.6 opening.

    Footprint origin: front face at x −9.1, nose towards −x.
    """
    body = box(-9.1, 5.4, -3.0, 3.0, 0.0, 5.0)
    nose = Location((-10.35, 0, 2.5), (0, 90, 0)) * Cylinder(2.5, 2.5)
    opening = Location((-8.0, 0, 2.5), (0, 90, 0)) * Cylinder(1.8, 8.0)
    return body + nose - opening


def ti_dpy():
    """TI DPY0002A (X1SON-2) 1.0 × 0.6 × 0.4."""
    return box(-0.5, 0.5, -0.3, 0.3, 0.0, 0.4)


def usb4105():
    """GCT USB4105-GF-A: 8.94 × 7.35 × 3.31, opening 8.34 × 2.56 centred 1.73 above the board (drawing rev. B4).

    Model coordinates (y up = towards the footprint's −y): front face at y −4.97, rear at y +2.38.
    """
    shell = box(-4.47, 4.47, -4.97, 2.38, 0.0, 3.31)
    opening = box(-4.17, 4.17, -5.5, 1.5, 1.73 - 1.28, 1.73 + 1.28)
    tongue = box(-3.3, 3.3, -4.0, 1.5, 1.73 - 0.35, 1.73 + 0.35)
    tabs = [box(x - 0.3, x + 0.3, y - 0.6, y + 0.6, -0.95, 0.0) for x in (-4.32, 4.32) for y in (1.81, -2.37)]
    result = shell - opening + tongue
    for tab in tabs:
        result += tab
    return result


def ltst_s270():
    """Lite-On LTST-S270KGKT side-view LED: body 1.6 × 0.68 × 0.6 with the lens 0.47 in front (datasheet p. 1).

    Model coordinates: body from y −0.33 to +0.35, lens towards +y up to +0.82 (footprint −y).
    """
    body = box(-0.8, 0.8, -0.33, 0.35, 0.0, 0.6)
    lens = box(-0.35, 0.35, 0.35, 0.82, 0.05, 0.55)
    return body + lens


def main() -> None:
    folder = pathlib.Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    export_step(tl1240(), str(folder / "TL1240.step"))
    export_step(sj3524(), str(folder / "SJ-3524-SMT.step"))
    export_step(ti_dpy(), str(folder / "Texas_DPY0002A.step"))
    export_step(usb4105(), str(folder / "USB4105-GF-A.step"))
    export_step(ltst_s270(), str(folder / "LTST-S270KGKT.step"))


if __name__ == "__main__":
    main()
