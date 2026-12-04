"""Puts a ground via next to every via of a long signal.

Run with KiCad's Python after the long signals are routed:  "<KiCad 9>/bin/python.exe" long_signal_return_vias.py
A long signal changes between the outer layers and In2 at its vias. Its return current changes planes
there too; a ground via within RETURN_DISTANCE gives it a short path between the ground planes In1 and In3.
"""

from __future__ import annotations

import math
import pathlib
import sys

import pcbnew

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import board as board_builder  # noqa: E402
import complete_routes  # noqa: E402

RETURN_DISTANCE = 1.2
VIA_DIAMETER = 0.6
VIA_DRILL = 0.3
HOLE_TO_HOLE = 0.25
CLEARANCE = 0.2


def via_blocked(board, net, x, y, copper, keepouts):
    """True where a via of the net would touch other copper or lie in a rule area that forbids vias."""
    point = pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))
    reach = pcbnew.FromMM(VIA_DIAMETER / 2 + CLEARANCE)
    for item, layers in copper:
        if isinstance(item, pcbnew.PCB_VIA):
            # Drills keep the 0.25 mm hole-to-hole distance whatever their net.
            centre = item.GetPosition()
            if ((centre.x - point.x) ** 2 + (centre.y - point.y) ** 2) ** 0.5 < pcbnew.FromMM(VIA_DRILL + HOLE_TO_HOLE):
                return True
        if item.GetNetCode() == net:
            continue
        for layer in layers:
            if item.GetEffectiveShape(layer).Collide(point, reach):
                return True
    edge = board.GetBoardEdgesBoundingBox()
    if not edge.Contains(point) or min(abs(point.x - edge.GetLeft()), abs(point.x - edge.GetRight()),
                                       abs(point.y - edge.GetTop()), abs(point.y - edge.GetBottom())) < pcbnew.FromMM(0.6):
        return True
    return any(outline.Collide(point, pcbnew.FromMM(VIA_DIAMETER / 2)) for outline in keepouts)


def long_signal_nets():
    return set(board_builder.design.LONG_SIGNALS)


def main() -> None:
    board = pcbnew.LoadBoard(str(board_builder.BOARD_FILE))
    ground = board.FindNet("GND").GetNetCode()
    layers = list(board_builder.ALL_COPPER)
    copper = [(item, [layer for layer in layers if item.IsOnLayer(layer)])
              for item in list(board.GetTracks()) + [pad for footprint in board.GetFootprints() for pad in footprint.Pads()]]
    zones = list(board.Zones()) + [zone for footprint in board.GetFootprints() for zone in footprint.Zones()]
    keepouts = [zone.Outline() for zone in zones if zone.GetIsRuleArea() and zone.GetDoNotAllowVias()]
    nets = long_signal_nets()
    signal_vias = [item for item in board.GetTracks() if isinstance(item, pcbnew.PCB_VIA) and item.GetNetname() in nets]
    ground_vias = [item for item in board.GetTracks() if isinstance(item, pcbnew.PCB_VIA) and item.GetNetCode() == ground]
    added = 0
    missing = []
    for via in signal_vias:
        x, y = pcbnew.ToMM(via.GetPosition().x), pcbnew.ToMM(via.GetPosition().y)
        if any(math.hypot(pcbnew.ToMM(other.GetPosition().x) - x, pcbnew.ToMM(other.GetPosition().y) - y) <= RETURN_DISTANCE
               for other in ground_vias):
            continue
        placed = None
        for radius in (0.75, 0.9, 1.05, 1.2):
            for step in range(16):
                angle = 2 * math.pi * step / 16
                candidate = (x + radius * math.cos(angle), y + radius * math.sin(angle))
                if not via_blocked(board, ground, *candidate, copper, keepouts):
                    placed = candidate
                    break
            if placed:
                break
        if not placed:
            missing.append((via.GetNetname(), round(x - board_builder.ORIGIN_X, 2), round(board_builder.ORIGIN_Y - y, 2)))
            continue
        complete_routes.add_via(board, ground, *placed)
        position = pcbnew.VECTOR2I(pcbnew.FromMM(placed[0]), pcbnew.FromMM(placed[1]))
        new_via = next(item for item in board.GetTracks()
                       if isinstance(item, pcbnew.PCB_VIA) and item.GetPosition() == position)
        copper.append((new_via, layers))
        ground_vias.append(new_via)
        added += 1
    pcbnew.SaveBoard(str(board_builder.BOARD_FILE), board)
    print(f"{added} return vias added; {len(signal_vias)} long-signal vias; without a return via: {missing}")


if __name__ == "__main__":
    main()
