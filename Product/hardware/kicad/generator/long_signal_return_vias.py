"""Puts a ground via next to every via of a long signal.

Run with KiCad's Python after the long signals are routed:  "<KiCad 9>/bin/python.exe" long_signal_return_vias.py [board]
A long signal changes between the outer layers and In2 at its vias. Its return current changes planes
there too; a ground via within RETURN_DISTANCE gives it a short path between the ground planes In1 and In3.
Where no ground via fits within RETURN_DISTANCE and none lies within RETURN_DISTANCE_LIMIT, the script
places the nearest one that fits within RETURN_DISTANCE_LIMIT.
"""

from __future__ import annotations

import math
import pathlib
import sys

import pcbnew

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import board as board_builder  # noqa: E402
import complete_routes  # noqa: E402
import repair_routes  # noqa: E402

RETURN_DISTANCE = 1.2
RETURN_DISTANCE_LIMIT = 3.0
VIA_DIAMETER = 0.6
VIA_DRILL = 0.3
HOLE_TO_HOLE = 0.25
CLEARANCE = 0.15
SUPPLY_CLEARANCE = 0.2
HOLE_CLEARANCE = 0.2
EDGE_DISTANCE = 0.6  # via radius and the 0.3 mm edge clearance
NEAR_RADII = tuple(round(0.7 + 0.05 * index, 2) for index in range(11))
FAR_RADII = tuple(round(1.25 + 0.05 * index, 2) for index in range(36))
ANGLE_STEPS = 32


def edge_distance(outline, point):
    """Distance in mm from the point to the nearest edge of the board outline, its cut-outs included."""
    nearest = math.inf
    for index in range(outline.OutlineCount()):
        chains = [outline.Outline(index)] + [outline.Hole(index, hole) for hole in range(outline.HoleCount(index))]
        for chain in chains:
            count = chain.PointCount()
            for k in range(count):
                segment = pcbnew.SEG(chain.CPoint(k), chain.CPoint((k + 1) % count))
                nearest = min(nearest, pcbnew.ToMM(int(segment.Distance(point))))
    return nearest


def via_blocked(board, net, x, y, copper, keepouts, outline):
    """True where a via of the net would touch other copper, come within EDGE_DISTANCE of the board edge or
    lie in a rule area that forbids vias."""
    point = pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))
    for item, layers, clearance in copper:
        if isinstance(item, pcbnew.PCB_VIA):
            # Drills keep the 0.25 mm hole-to-hole distance whatever their net.
            centre = item.GetPosition()
            if ((centre.x - point.x) ** 2 + (centre.y - point.y) ** 2) ** 0.5 < pcbnew.FromMM(VIA_DRILL + HOLE_TO_HOLE):
                return True
        if item.GetNetCode() == net:
            continue
        reach = pcbnew.FromMM(VIA_DIAMETER / 2 + clearance)
        for layer in layers:
            if item.GetEffectiveShape(layer).Collide(point, reach):
                return True
    if not outline.Contains(point) or edge_distance(outline, point) < EDGE_DISTANCE:
        return True
    return any(outline.Collide(point, pcbnew.FromMM(VIA_DIAMETER / 2)) for outline in keepouts)


def long_signal_nets():
    return set(board_builder.design.LONG_SIGNALS)


def item_clearance(item):
    """Clearance a ground via keeps to the item: the Supply class clearance, the hole clearance to a hole
    without a net, otherwise the default clearance."""
    if isinstance(item, pcbnew.PAD) and item.HasHole() and not item.GetNetname():
        return HOLE_CLEARANCE
    return SUPPLY_CLEARANCE if repair_routes.class_of(item.GetNetname()) == "Supply" else CLEARANCE


def nearby(copper, x, y, reach):
    """The copper items whose bounding box lies within reach (mm) of the point."""
    box = pcbnew.BOX2I(pcbnew.VECTOR2I(pcbnew.FromMM(x - reach), pcbnew.FromMM(y - reach)),
                       pcbnew.VECTOR2L(pcbnew.FromMM(2 * reach), pcbnew.FromMM(2 * reach)))
    return [entry for entry in copper if entry[0].GetBoundingBox().Intersects(box)]


def main() -> None:
    board_file = sys.argv[1] if len(sys.argv) > 1 else str(board_builder.BOARD_FILE)
    board = pcbnew.LoadBoard(board_file)
    ground = board.FindNet("GND").GetNetCode()
    layers = list(board_builder.ALL_COPPER)
    copper = [(item, [layer for layer in layers if item.IsOnLayer(layer)], item_clearance(item))
              for item in list(board.GetTracks()) + [pad for footprint in board.GetFootprints() for pad in footprint.Pads()]]
    zones = list(board.Zones()) + [zone for footprint in board.GetFootprints() for zone in footprint.Zones()]
    keepouts = [zone.Outline() for zone in zones if zone.GetIsRuleArea() and zone.GetDoNotAllowVias()]
    outline = pcbnew.SHAPE_POLY_SET()
    board.GetBoardPolygonOutlines(outline)
    nets = long_signal_nets()
    signal_vias = [item for item in board.GetTracks() if isinstance(item, pcbnew.PCB_VIA) and item.GetNetname() in nets]
    ground_vias = [item for item in board.GetTracks() if isinstance(item, pcbnew.PCB_VIA) and item.GetNetCode() == ground]
    added = 0
    missing = []
    distant = []
    for via in signal_vias:
        x, y = pcbnew.ToMM(via.GetPosition().x), pcbnew.ToMM(via.GetPosition().y)
        nearest = min((math.hypot(pcbnew.ToMM(other.GetPosition().x) - x, pcbnew.ToMM(other.GetPosition().y) - y)
                       for other in ground_vias), default=math.inf)
        if nearest <= RETURN_DISTANCE:
            continue
        radii = NEAR_RADII if nearest <= RETURN_DISTANCE_LIMIT else NEAR_RADII + FAR_RADII
        local = nearby(copper, x, y, RETURN_DISTANCE_LIMIT + 2.0)
        placed = None
        for radius in radii:
            for step in range(ANGLE_STEPS):
                angle = 2 * math.pi * step / ANGLE_STEPS
                candidate = (x + radius * math.cos(angle), y + radius * math.sin(angle))
                if not via_blocked(board, ground, *candidate, local, keepouts, outline):
                    placed = candidate
                    break
            if placed:
                break
        location = (via.GetNetname(), round(x - board_builder.ORIGIN_X, 2), round(board_builder.ORIGIN_Y - y, 2))
        if not placed:
            if nearest > RETURN_DISTANCE_LIMIT:
                missing.append(location)
            else:
                distant.append(location + (round(nearest, 2),))
            continue
        if math.hypot(placed[0] - x, placed[1] - y) > RETURN_DISTANCE + 1e-6:
            distant.append(location + (round(math.hypot(placed[0] - x, placed[1] - y), 2),))
        complete_routes.add_via(board, ground, *placed)
        position = pcbnew.VECTOR2I(pcbnew.FromMM(placed[0]), pcbnew.FromMM(placed[1]))
        new_via = next(item for item in board.GetTracks()
                       if isinstance(item, pcbnew.PCB_VIA) and item.GetPosition() == position)
        copper.append((new_via, layers, CLEARANCE))
        ground_vias.append(new_via)
        added += 1
    pcbnew.SaveBoard(board_file, board)
    print(f"{added} return vias added; {len(signal_vias)} long-signal vias")
    print(f"return via between {RETURN_DISTANCE} and {RETURN_DISTANCE_LIMIT} mm (net, u, v, distance): {distant}")
    print(f"no return via within {RETURN_DISTANCE_LIMIT} mm: {missing}")


if __name__ == "__main__":
    main()
