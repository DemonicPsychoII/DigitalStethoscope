"""Checks that every supply pin of an IC has a decoupling capacitor next to it.

Run with KiCad's Python:  "<KiCad 9>/bin/python.exe" decoupling_checks.py [board.kicad_pcb]
board_checks.py runs the same check.

For each IC pad on a supply net, the distance from the pad centre to the nearest pad of a capacitor on
the same net must stay within DECOUPLING_LIMIT. TI asks for the decoupling capacitors "as close as
possible" to the supply pins (TLV320DAC3100 SLAS671C §10, TPS63802 SLVSEU9D §12, BQ25185 SLUSF65B
§7.4); 2.5 mm keeps a 0402 or 0603 capacitor beside its pin with its own via. The module's supply pin
(ESP32-S3-WROOM-1) and the parts without a local capacitor in their datasheet use MODULE_LIMIT.
"""

from __future__ import annotations

import math
import pathlib
import sys

import pcbnew

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import board as board_builder  # noqa: E402

SUPPLY_NETS = {"3V3", "3V3_AUDIO", "1V8", "3V3_MICROPHONE", "1V8_MICROPHONE", "VSYS", "VBUS", "VBAT",
               "DISPLAY_SUPPLY", "3V3_CONVERTER"}
DECOUPLING_LIMIT = 2.5
MODULE_LIMIT = 5.0
MODULES = {"U1"}
# Pins that are inputs on a supply net rather than supply pins (enable, sense and set inputs).
NOT_SUPPLY_PINS = {("U5", "1"), ("U6", "3"), ("U20", "3"), ("U2", "5"), ("U15", "5"), ("U17", "5"), ("U3", "2")}


def decoupling_distances(board):
    capacitor_pads = {}
    for footprint in board.GetFootprints():
        if footprint.GetReference().startswith("C"):
            for pad in footprint.Pads():
                capacitor_pads.setdefault(pad.GetNetname(), []).append(pad.GetPosition())
    rows = []
    for footprint in board.GetFootprints():
        reference = footprint.GetReference()
        if not reference.startswith("U"):
            continue
        for pad in footprint.Pads():
            net = pad.GetNetname()
            if net not in SUPPLY_NETS or (reference, pad.GetNumber()) in NOT_SUPPLY_PINS:
                continue
            position = pad.GetPosition()
            distance = min((pcbnew.ToMM(math.hypot(position.x - other.x, position.y - other.y))
                            for other in capacitor_pads.get(net, [])), default=math.inf)
            limit = MODULE_LIMIT if reference in MODULES else DECOUPLING_LIMIT
            rows.append((distance, limit, reference, pad.GetNumber(), net))
    return sorted(rows, reverse=True)


def decoupling_violations(board, report=False):
    rows = decoupling_distances(board)
    if report:
        print("decoupling, worst five: " + "; ".join(f"{reference}.{pin} {net} {distance:.2f} mm (≤ {limit})"
                                                    for distance, limit, reference, pin, net in rows[:5]))
    return [f"{reference} pin {pin} ({net}) has its nearest capacitor {distance:.2f} mm away, more than {limit} mm"
            for distance, limit, reference, pin, net in rows if distance > limit]


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else str(board_builder.BOARD_FILE)
    board = pcbnew.LoadBoard(path)
    violations = decoupling_violations(board, report=True)
    for violation in violations:
        print(violation)
    print(f"decoupling checks: {len(violations)} violations")
    if violations:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
