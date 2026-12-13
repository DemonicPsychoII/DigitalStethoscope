"""Checks that every supply pin of an IC has a decoupling capacitor next to it.

Run with KiCad's Python:  "<KiCad 9>/bin/python.exe" decoupling_checks.py [board.kicad_pcb]
board_checks.py runs the same check.

For each IC pad on a supply net, the distance from the pad centre to the nearest pad of a capacitor on
the same net must stay within DECOUPLING_LIMIT. TI asks for the decoupling capacitors "as close as
possible" to the supply pins (TLV320DAC3100 SLAS671C §10, TPS63802 SLVSEU9D §12, BQ25185 SLUSF65B
§7.4); 2.5 mm keeps a 0402 or 0603 capacitor beside its pin with its own via. The module's supply pin
(ESP32-S3-WROOM-1) and the parts without a local capacitor in their datasheet use MODULE_LIMIT.

The ground pad of every capacitor reaches a GND via or plated GND hole through the copper of its own layer, a
pour piece or a track, within GROUND_VIA_LIMIT of the pad centre, except the pads of GROUND_VIA_EXCEPTIONS.
"""

from __future__ import annotations

import math
import pathlib
import sys

import pcbnew

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import board as board_builder  # noqa: E402
import plane_checks  # noqa: E402

SUPPLY_NETS = {"3V3", "3V3_AUDIO", "1V8", "3V3_MICROPHONE", "1V8_MICROPHONE", "VSYS", "VBUS", "VBAT",
               "DISPLAY_SUPPLY", "3V3_CONVERTER"}
DECOUPLING_LIMIT = 2.5
MODULE_LIMIT = 5.0
MODULES = {"U1"}
# Pins that are inputs on a supply net rather than supply pins (enable, sense and set inputs).
NOT_SUPPLY_PINS = {("U5", "1"), ("U6", "3"), ("U20", "3"), ("U2", "5"), ("U15", "5"), ("U17", "5"), ("U3", "2")}
# The farthest a capacitor's ground pad may stand from the GND via that its copper reaches, in mm.
GROUND_VIA_LIMIT = 2.64
# Ground pads that reach their via farther away, with the reason.
GROUND_VIA_EXCEPTIONS = {
    "C41.2": "the In2 DAC lines, the B.Cu tracks and the seal land keep-out leave no via place within the limit; "
             "C27 decouples 1V8_MICROPHONE at the microphone with its via 0.99 mm from its pad",
}


def ground_items(board, layer):
    """The GND copper of an outer layer as (shape, box, position of a via or plated hole or None, pad name or None)."""
    ground = board.FindNet("GND").GetNetCode()
    items = []
    for track in board.GetTracks():
        if track.GetNetCode() != ground or not track.IsOnLayer(layer):
            continue
        stitch = track.GetPosition() if track.Type() == pcbnew.PCB_VIA_T else None
        shape = track.GetEffectiveShape(layer) if track.Type() == pcbnew.PCB_VIA_T else track.GetEffectiveShape()
        items.append((shape, track.GetBoundingBox(), stitch, None))
    for footprint in board.GetFootprints():
        for pad in footprint.Pads():
            if pad.GetNetCode() == ground and pad.IsOnLayer(layer) and pad.FlashLayer(layer):
                items.append((pad.GetEffectiveShape(layer), pad.GetBoundingBox(), pad.GetPosition() if pad.HasHole() else None,
                              f"{footprint.GetReference()}.{pad.GetNumber()}"))
    for piece, _stitches, _points in plane_checks.ground_islands(board, layer):
        items.append((piece, piece.BBox(), None, None))
    return items


def joined(first, second):
    shape, box = first[:2]
    other_shape, other_box = second[:2]
    if not box.Intersects(other_box):
        return False
    if isinstance(shape, pcbnew.SHAPE_POLY_SET):
        return shape.Collide(other_shape, 0) if not isinstance(other_shape, pcbnew.SHAPE_POLY_SET) else False
    if isinstance(other_shape, pcbnew.SHAPE_POLY_SET):
        return other_shape.Collide(shape, 0)
    return shape.Collide(other_shape, 0)


def ground_via_distances(board):
    """(distance or None, pad name) for the GND pad of every capacitor: the nearest via or plated hole that the
    pad reaches through the GND copper of its layer."""
    rows = []
    for layer in plane_checks.OUTER_LAYERS:
        items = ground_items(board, layer)
        parent = list(range(len(items)))

        def root(index):
            while parent[index] != index:
                parent[index] = parent[parent[index]]
                index = parent[index]
            return index

        for first in range(len(items)):
            for second in range(first + 1, len(items)):
                if root(first) != root(second) and joined(items[first], items[second]):
                    parent[root(first)] = root(second)
        stitches = {}
        pad_index = {name: index for index, (_shape, _box, _stitch, name) in enumerate(items) if name}
        for index, (_shape, _box, stitch, _name) in enumerate(items):
            if stitch is not None:
                stitches.setdefault(root(index), []).append(stitch)
        for footprint in board.GetFootprints():
            if not footprint.GetReference().startswith("C"):
                continue
            for pad in footprint.Pads():
                if pad.GetNetname() != "GND" or not pad.IsOnLayer(layer) or not pad.FlashLayer(layer) or pad.HasHole():
                    continue
                index = pad_index[f"{footprint.GetReference()}.{pad.GetNumber()}"]
                position = pad.GetPosition()
                reach = [pcbnew.ToMM(math.hypot(position.x - stitch.x, position.y - stitch.y)) for stitch in stitches.get(root(index), [])]
                rows.append((min(reach) if reach else None, f"{footprint.GetReference()}.{pad.GetNumber()}"))
    return rows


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
    violations = [f"{reference} pin {pin} ({net}) has its nearest capacitor {distance:.2f} mm away, more than {limit} mm"
                  for distance, limit, reference, pin, net in rows if distance > limit]
    ground = sorted(ground_via_distances(board), key=lambda row: -(row[0] if row[0] is not None else math.inf))
    if report:
        print("capacitor ground pads, farthest five from their via: "
              + "; ".join(f"{name} {'no via' if distance is None else f'{distance:.2f} mm'}" for distance, name in ground[:5]))
    for distance, name in ground:
        if name in GROUND_VIA_EXCEPTIONS:
            continue
        if distance is None:
            violations.append(f"capacitor pad {name} reaches no GND via through its layer's copper")
        elif distance > GROUND_VIA_LIMIT:
            violations.append(f"capacitor pad {name} reaches its nearest GND via {distance:.2f} mm away, "
                              f"more than {GROUND_VIA_LIMIT} mm")
    return violations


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
