"""Lays the high-current copper of the TPS63802 (U5) on the top layer before the autorouter runs.

Run with KiCad's Python after board.py:  "<KiCad 9>/bin/python.exe" converter_copper.py
TI's layout guidance for the TPS63802 (SLVSEU9D, section 12) keeps the input capacitor, the inductor and
the output capacitor on the component side next to their pins, with short and wide connections and
the ground returns close to the IC. C5 sits above VIN (pin 10), L1 beside L1 (pin 9) and L2 (pin 7), C6
and C7 below VOUT (pin 6). Each connection leaves the 0.5 mm pitch pad with a 0.3 mm neck and continues
at 0.5 mm under a top-layer pour of its net; GND pins 3 and 8 and the capacitor grounds join vias to the
In1 plane. The tracks are locked, so the autorouter keeps them.
"""

from __future__ import annotations

import pathlib
import sys

import pcbnew

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import board as board_builder  # noqa: E402

NECK = 0.3
WIDE = 0.5
VIA_DIAMETER = 0.6
VIA_DRILL = 0.3


def pad_position(board, reference, number):
    for pad in board.FindFootprintByReference(reference).Pads():
        if pad.GetNumber() == number:
            return (pcbnew.ToMM(pad.GetPosition().x) - board_builder.ORIGIN_X,
                    board_builder.ORIGIN_Y - pcbnew.ToMM(pad.GetPosition().y))
    raise KeyError(f"{reference}.{number}")


def point(position):
    return pcbnew.VECTOR2I(pcbnew.FromMM(board_builder.ORIGIN_X + position[0]), pcbnew.FromMM(board_builder.ORIGIN_Y - position[1]))


def track(board, net, start, end, width):
    item = pcbnew.PCB_TRACK(board)
    item.SetStart(point(start))
    item.SetEnd(point(end))
    item.SetWidth(pcbnew.FromMM(width))
    item.SetLayer(pcbnew.F_Cu)
    item.SetNet(board.FindNet(net))
    item.SetLocked(True)
    board.Add(item)


def via(board, net, position):
    item = pcbnew.PCB_VIA(board)
    item.SetPosition(point(position))
    item.SetWidth(pcbnew.FromMM(VIA_DIAMETER))
    item.SetDrill(pcbnew.FromMM(VIA_DRILL))
    item.SetNet(board.FindNet(net))
    item.SetLocked(True)
    board.Add(item)


def path(board, net, points, neck_length=0.0):
    """Tracks along points; the first piece is the neck when neck_length > 0."""
    for index, (start, end) in enumerate(zip(points, points[1:])):
        track(board, net, start, end, NECK if index == 0 and neck_length else WIDE)


def main() -> None:
    board = pcbnew.LoadBoard(str(board_builder.BOARD_FILE))
    vin = pad_position(board, "U5", "10")
    switch_input = pad_position(board, "U5", "9")
    switch_output = pad_position(board, "U5", "7")
    vout = pad_position(board, "U5", "6")
    ground_inner = pad_position(board, "U5", "8")
    ground_outer = pad_position(board, "U5", "3")
    inductor_input = pad_position(board, "L1", "1")
    inductor_output = pad_position(board, "L1", "2")
    input_capacitor = pad_position(board, "C5", "1")
    output_capacitor = pad_position(board, "C6", "1")
    second_output_capacitor = pad_position(board, "C7", "1")

    # VIN straight up to C5, VOUT straight down to C6 and C7: the capacitor pads sit on the pin column.
    path(board, "VSYS", [vin, (vin[0], vin[1] + 0.6), input_capacitor], neck_length=0.6)
    path(board, "3V3_CONVERTER", [vout, (vout[0], vout[1] - 0.6), output_capacitor, second_output_capacitor], neck_length=0.6)
    # L1 and L2 leave sideways with a neck, then run at 45 degrees onto the inductor pads.
    for start, end, net in ((switch_input, inductor_input, "BUCK_SWITCH_INPUT"),
                            (switch_output, inductor_output, "BUCK_SWITCH_OUTPUT")):
        neck_end = (start[0] + 0.55, start[1])
        corner = (end[0] - abs(end[1] - neck_end[1]), neck_end[1])
        points = [start, neck_end, corner, end]
        path(board, net, points, neck_length=0.55)
    # Each loop section also gets a top-layer pour over its path, so the copper is as wide as the pads allow.
    sections = [("VSYS", [(vin[0], vin[1] + 0.6), input_capacitor]),
                ("3V3_CONVERTER", [(vout[0], vout[1] - 0.6), output_capacitor, second_output_capacitor]),
                ("BUCK_SWITCH_INPUT", [(switch_input[0] + 0.55, switch_input[1]), inductor_input]),
                ("BUCK_SWITCH_OUTPUT", [(switch_output[0] + 0.55, switch_output[1]), inductor_output])]
    for net, points in sections:
        u0, u1 = min(u for u, _ in points) - 0.45, max(u for u, _ in points) + 0.45
        v0, v1 = min(v for _, v in points) - 0.45, max(v for _, v in points) + 0.45
        zone = board_builder.copper_zone(board, net, pcbnew.F_Cu, priority=5, outline=[(u0, v0), (u1, v0), (u1, v1), (u0, v1)])
        zone.SetLocalClearance(pcbnew.FromMM(0.2))
    # Ground: pin 8 joins pin 3 under the package; pin 3 and both capacitor grounds drop to In1.
    track(board, "GND", ground_inner, ground_outer, 0.25)
    ground_via = (ground_outer[0] - 0.85, ground_outer[1])
    track(board, "GND", ground_outer, ground_via, 0.25)
    via(board, "GND", ground_via)
    for reference in ("C5", "C6", "C7"):
        pad = pad_position(board, reference, "2")
        site = (pad[0] - 0.9, pad[1])
        track(board, "GND", pad, site, WIDE)
        via(board, "GND", site)
    pcbnew.SaveBoard(str(board_builder.BOARD_FILE), board)
    print("converter copper laid")


if __name__ == "__main__":
    main()
