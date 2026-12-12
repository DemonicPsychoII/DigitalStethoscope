"""Gives every surface-mount pad of a plane net its own via into the plane.

Run with KiCad's Python after the routed blocks are laid:  "<KiCad 9>/bin/python.exe" plane_vias.py [--dry-run]

GND reaches the planes on In1 (L2) and In3 (L4), 3V3 and VSYS their regions on In4 (L5). A pad of one of
these nets that has no copper path to a via inside its plane gets a 0.6/0.3 mm via on one of the eight
directions from the pad centre, joined by a straight 0.25 mm stub: first straight away from the part
(along the part's axis for a two-pad part, away from the package for a pin), then at 45 and 90 degrees
to that. The via lies as close to the pad as clearance allows. A capacitor pad that decouples a supply pin
gets its via beyond the capacitor, never between the pin and the capacitor, so the current flows from the
pin through the capacitor pad into the via. Supply pins with such a capacitor are left to the copper
that joins them to their capacitor (repairs/), as are the exposed pads and the pins listed in SKIPPED.
A VSYS stub is a neck-down: shorter than 1 mm and ending on the pad. The vias and stubs are locked.
"""

from __future__ import annotations

import math
import pathlib
import sys

import pcbnew

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import board as board_builder  # noqa: E402
import repair_routes  # noqa: E402

PLANE_NETS = ("GND", "3V3", "VSYS")
VIA_DIAMETER = 0.6
VIA_DRILL = 0.3
STUB_WIDTH = 0.25
HOLE_TO_HOLE = 0.25
HOLE_CLEARANCE = 0.2
EDGE_CLEARANCE = 0.3
CLEARANCE = 0.15
SUPPLY_CLEARANCE = 0.2
FINE_PITCH_CLEARANCE = 0.1
MARGIN = 0.01
GAPS = [0.05 * step for step in range(1, 21)]  # via edge to pad edge, 0.05 to 1.0 mm
DECOUPLING_REACH = 3.0  # a capacitor pad decouples the nearest supply pin of an IC on its net within this distance
PLANE_REGION_MARGIN = 0.5  # via centre to the border of its L5 region
NECK_LIMIT = 0.95  # VSYS stubs, from pad centre to via centre
OWN_PAD_GAP = 0.05  # via ring to the edge of the pad it serves
# Pads that get their plane connection from copper laid by a job of repairs/: exposed pads, IC ground pins tied
# into an exposed pad, and pins whose via would sit in a fine-pitch fan-out.
SKIPPED = set()


def mm(value):
    return pcbnew.ToMM(value)


def uv(x, y):
    return x - board_builder.ORIGIN_X, board_builder.ORIGIN_Y - y


def net_class(name):
    return repair_routes.class_of(name)


def clearance_between(net_a, net_b, fine_pitch):
    if fine_pitch:
        return FINE_PITCH_CLEARANCE
    if net_class(net_a) == "Supply" or net_class(net_b) == "Supply":
        return SUPPLY_CLEARANCE
    return CLEARANCE


class Obstacles:
    """Copper of every net, drill holes, rule areas and the board edge, queried for a via or a stub."""

    def __init__(self, board):
        self.board = board
        self.items = []  # (item, net name, layers, bounding box)
        for footprint in board.GetFootprints():
            for pad in footprint.Pads():
                layers = [layer for layer in board_builder.ALL_COPPER if pad.IsOnLayer(layer)]
                self.items.append((pad, pad.GetNetname(), layers, pad.GetBoundingBox()))
        for track in board.GetTracks():
            layers = board_builder.ALL_COPPER if repair_routes.is_via(track) else [track.GetLayer()]
            self.items.append((track, track.GetNetname(), layers, track.GetBoundingBox()))
        self.holes = []  # (x, y, radius, plated)
        for footprint in board.GetFootprints():
            for pad in footprint.Pads():
                if pad.HasHole():
                    self.holes.append((mm(pad.GetPosition().x), mm(pad.GetPosition().y),
                                       mm(max(pad.GetDrillSize().x, pad.GetDrillSize().y)) / 2,
                                       pad.GetAttribute() == pcbnew.PAD_ATTRIB_PTH))
        for track in board.GetTracks():
            if repair_routes.is_via(track):
                self.holes.append((mm(track.GetPosition().x), mm(track.GetPosition().y),
                                   mm(repair_routes.as_via(track).GetDrill()) / 2, True))
        zones = list(board.Zones()) + [zone for footprint in board.GetFootprints() for zone in footprint.Zones()]
        self.via_keepouts = [zone.Outline() for zone in zones if zone.GetIsRuleArea() and zone.GetDoNotAllowVias()]
        self.track_keepouts = [(zone.Outline(), zone.GetLayerSet()) for zone in zones
                               if zone.GetIsRuleArea() and zone.GetDoNotAllowTracks()]
        # Copper pours on the outer layers (the converter loop) belong to their net like tracks do.
        self.pours = [(zone, zone.GetNetname()) for zone in board.Zones()
                      if not zone.GetIsRuleArea() and zone.GetFirstLayer() in (pcbnew.F_Cu, pcbnew.B_Cu)]
        self.outline = pcbnew.SHAPE_POLY_SET()
        board.GetBoardPolygonOutlines(self.outline)
        self.courtyards = repair_routes.fine_pitch_courtyards(board)

    def net_pads(self, net, layer):
        return [item for item, item_net, layers, _box in self.items
                if item_net == net and isinstance(item, pcbnew.PAD) and layer in layers
                and item.GetAttribute() == pcbnew.PAD_ATTRIB_SMD]

    def add(self, item, net, layers):
        self.items.append((item, net, layers, item.GetBoundingBox()))
        if repair_routes.is_via(item):
            self.holes.append((mm(item.GetPosition().x), mm(item.GetPosition().y), VIA_DRILL / 2, True))

    def fine_pitch(self, point, reach):
        probe = pcbnew.BOX2I(pcbnew.VECTOR2I(point.x - pcbnew.FromMM(reach), point.y - pcbnew.FromMM(reach)),
                             pcbnew.VECTOR2L(pcbnew.FromMM(2 * reach), pcbnew.FromMM(2 * reach)))
        return any(courtyard.BBox().Intersects(probe) and courtyard.Collide(point, pcbnew.FromMM(reach))
                   for courtyard, _layer in self.courtyards)

    def via_free(self, net, x, y):
        point = pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))
        radius = VIA_DIAMETER / 2
        for hx, hy, hole_radius, plated in self.holes:
            if math.hypot(hx - x, hy - y) < hole_radius + VIA_DRILL / 2 + HOLE_TO_HOLE + MARGIN:
                return False
            # copper keeps the hole clearance to an unplated hole; plated holes are pads, checked below
            if not plated and math.hypot(hx - x, hy - y) < hole_radius + radius + HOLE_CLEARANCE + MARGIN:
                return False
        fine = self.fine_pitch(point, radius)
        reach_box = pcbnew.FromMM(radius + SUPPLY_CLEARANCE + 0.1)
        for item, item_net, layers, box in self.items:
            if item_net == net and item_net != "":
                continue
            if not (box.GetLeft() - reach_box <= point.x <= box.GetRight() + reach_box
                    and box.GetTop() - reach_box <= point.y <= box.GetBottom() + reach_box):
                continue
            required = pcbnew.FromMM(radius + clearance_between(net, item_net, fine) + MARGIN)
            for layer in layers:
                if item.GetEffectiveShape(layer).Collide(point, required):
                    return False
        for zone, zone_net in self.pours:
            if zone_net != net and zone.Outline().Collide(point, pcbnew.FromMM(radius + CLEARANCE)):
                return False
        for outline in self.via_keepouts:
            if outline.Collide(point, pcbnew.FromMM(radius)):
                return False
        if not self.outline.Contains(point):
            return False
        if self.outline.Outline(0).PointCount() and self._edge_distance(point) < EDGE_CLEARANCE + radius + MARGIN:
            return False
        return True

    def _edge_distance(self, point):
        best = math.inf
        for index in range(self.outline.OutlineCount()):
            chain = self.outline.Outline(index)
            count = chain.PointCount()
            for k in range(count):
                a, b = chain.CPoint(k), chain.CPoint((k + 1) % count)
                best = min(best, mm(int(pcbnew.SEG(a, b).Distance(point))))
        return best

    def stub_free(self, net, layer, start, end, width, own_pad):
        a = pcbnew.VECTOR2I(pcbnew.FromMM(start[0]), pcbnew.FromMM(start[1]))
        b = pcbnew.VECTOR2I(pcbnew.FromMM(end[0]), pcbnew.FromMM(end[1]))
        segment = pcbnew.SHAPE_SEGMENT(a, b, pcbnew.FromMM(width))
        box = pcbnew.BOX2I(pcbnew.VECTOR2I(min(a.x, b.x), min(a.y, b.y)), pcbnew.VECTOR2L(abs(a.x - b.x), abs(a.y - b.y)))
        box.Inflate(pcbnew.FromMM(width / 2 + SUPPLY_CLEARANCE + 0.1))
        fine = self.fine_pitch(a, width) or self.fine_pitch(b, width)
        for item, item_net, layers, item_box in self.items:
            if item is own_pad or (item_net == net and item_net != "") or layer not in layers:
                continue
            if not box.Intersects(item_box):
                continue
            required = pcbnew.FromMM(clearance_between(net, item_net, fine) + MARGIN)
            if item.GetEffectiveShape(layer).Collide(segment, required):
                return False
        for zone, zone_net in self.pours:
            if zone_net != net and zone.GetFirstLayer() == layer and zone.Outline().Collide(segment, pcbnew.FromMM(CLEARANCE)):
                return False
        for outline, layer_set in self.track_keepouts:
            if layer_set.Contains(layer) and outline.Collide(segment, 0):
                return False
        return True


def plane_region_ok(net, x, y):
    """The via centre lies inside its region of L5 with a margin; GND has the planes everywhere. No via lies in
    the window under the cell where U14 sits on the bottom side: U14's pads leave it on L6."""
    u, v = uv(x, y)
    w0, w1, w2, w3 = board_builder.design.CELL_BAY_SENSOR_WINDOW
    if w0 - VIA_DIAMETER / 2 < u < w2 + VIA_DIAMETER / 2 and w1 - VIA_DIAMETER / 2 < v < w3 + VIA_DIAMETER / 2:
        return False
    if net == "GND":
        return True
    u0, v0 = board_builder.design.VSYS_PLANE[0]
    u1, v1 = board_builder.design.VSYS_PLANE[2]
    inside = u0 + PLANE_REGION_MARGIN <= u <= u1 - PLANE_REGION_MARGIN and v0 + PLANE_REGION_MARGIN <= v <= v1 - PLANE_REGION_MARGIN
    outside = u < u0 - PLANE_REGION_MARGIN or u > u1 + PLANE_REGION_MARGIN or v < v0 - PLANE_REGION_MARGIN or v > v1 + PLANE_REGION_MARGIN
    return inside if net == "VSYS" else outside


def outward_direction(footprint, pad):
    """Unit vector (x, y in KiCad axes) pointing away from the part at this pad."""
    position = pad.GetPosition()
    others = [other for other in footprint.Pads() if other is not pad and other.GetNumber() and not other.HasHole()]
    if len(others) == 1:
        dx, dy = position.x - others[0].GetPosition().x, position.y - others[0].GetPosition().y
    else:
        centre = footprint.GetPosition()
        box = pad.GetBoundingBox()
        dx, dy = position.x - centre.x, position.y - centre.y
        # a pin leaves across its row: along its long side
        if box.GetWidth() > box.GetHeight():
            dy = 0
        elif box.GetHeight() > box.GetWidth():
            dx = 0
    length = math.hypot(dx, dy)
    if length == 0:
        return 0.0, -1.0
    return dx / length, dy / length


def octilinear_directions(outward):
    """The eight directions ordered by their angle to the outward direction."""
    angle = math.atan2(outward[1], outward[0])
    snapped = round(angle / (math.pi / 4)) * (math.pi / 4)
    order = [0, 1, -1, 2, -2, 3, -3, 4]
    return [(math.cos(snapped + step * math.pi / 4), math.sin(snapped + step * math.pi / 4), abs(step)) for step in order]


def ray_exit(pad, direction):
    """Distance from the pad centre to the pad outline along a direction."""
    shape = pcbnew.SHAPE_POLY_SET()
    pad.TransformShapeToPolygon(shape, pcbnew.F_Cu if pad.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu, 0,
                                pcbnew.FromMM(0.005), pcbnew.ERROR_INSIDE)
    centre = pad.GetPosition()
    distance = 0.0
    while distance < 5.0:
        probe = pcbnew.VECTOR2I(int(centre.x + pcbnew.FromMM(distance) * direction[0]),
                                int(centre.y + pcbnew.FromMM(distance) * direction[1]))
        if not shape.Contains(probe):
            return distance
        distance += 0.01
    return distance


def decoupled_pin(board, pad):
    """The IC supply pin a capacitor pad decouples: the nearest IC pad on the same net."""
    footprint = pad.GetParentFootprint()
    if not footprint.GetReference().startswith("C") or pad.GetNetname() == "GND":
        return None
    best = None
    for other_footprint in board.GetFootprints():
        if not other_footprint.GetReference().startswith("U"):
            continue
        for other in other_footprint.Pads():
            if other.GetNetCode() != pad.GetNetCode():
                continue
            distance = mm((other.GetPosition() - pad.GetPosition()).EuclideanNorm())
            if distance <= DECOUPLING_REACH and (best is None or distance < best[0]):
                best = (distance, other)
    return best[1] if best else None


def has_capacitor(board, pad):
    """An IC supply pin whose capacitor lies within the decoupling distance takes its plane through it."""
    if pad.GetNetname() == "GND" or not pad.GetParentFootprint().GetReference().startswith("U"):
        return False
    for footprint in board.GetFootprints():
        if not footprint.GetReference().startswith("C"):
            continue
        for other in footprint.Pads():
            pin = decoupled_pin(board, other) if other.GetNetCode() == pad.GetNetCode() else None
            if pin is not None and pin.m_Uuid.AsString() == pad.m_Uuid.AsString():
                return True
    return False


def open_islands(board):
    """Copper islands of the plane nets that hold pads but do not reach a via inside the plane."""
    result = []
    for net_name in PLANE_NETS:
        code = board.FindNet(net_name).GetNetCode()
        outline = repair_routes.plane_outline(board, net_name)
        for group in repair_routes.islands(board, code, True):
            if any(repair_routes.on_plane(item, net_name, outline) for item in group):
                continue
            pads = [item for item in group if isinstance(item, pcbnew.PAD)]
            if pads:
                result.append(pads)
    return result


EXPOSED_PADS = {"U1.41", "U3.11", "U4.9", "U7.33", "U16.25"}  # thermal and ground pads under the package


def exposed(pad):
    return f"{pad.GetParentFootprint().GetReference()}.{pad.GetNumber()}" in EXPOSED_PADS


def place(board, obstacles, pad):
    footprint = pad.GetParentFootprint()
    net = pad.GetNetname()
    layer = pcbnew.B_Cu if footprint.IsFlipped() else pcbnew.F_Cu
    centre = (mm(pad.GetPosition().x), mm(pad.GetPosition().y))
    pin = decoupled_pin(board, pad)
    width = STUB_WIDTH
    best = None
    for dx, dy, rank in octilinear_directions(outward_direction(footprint, pad)):
        if rank >= 4:
            continue
        exit_distance = ray_exit(pad, (dx, dy))
        for gap in GAPS:
            distance = exit_distance + VIA_DIAMETER / 2 + gap
            x, y = centre[0] + dx * distance, centre[1] + dy * distance
            if net == "VSYS" and distance > NECK_LIMIT:
                break
            if pin is not None:
                pin_position = (mm(pin.GetPosition().x), mm(pin.GetPosition().y))
                # beyond the capacitor: farther from the pin, and on the far side of the capacitor pad
                towards_pin = (pin_position[0] - centre[0], pin_position[1] - centre[1])
                if (x - centre[0]) * towards_pin[0] + (y - centre[1]) * towards_pin[1] > 0:
                    break
            if not plane_region_ok(net, x, y):
                continue
            # the via keeps its ring off every surface-mount pad of its net, so that no solder runs into it
            point = pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))
            if any(other.GetEffectiveShape(layer).Collide(point, pcbnew.FromMM(VIA_DIAMETER / 2 + OWN_PAD_GAP))
                   for other in obstacles.net_pads(net, layer)):
                continue
            if not obstacles.via_free(net, x, y):
                continue
            if not obstacles.stub_free(net, layer, centre, (x, y), width, pad):
                continue
            score = gap + 0.35 * rank
            if best is None or score < best[0]:
                best = (score, x, y)
            break
    if best is None:
        return None
    _, x, y = best
    code = pad.GetNetCode()
    repair_routes.add_track(board, code, layer, centre, (x, y), width)
    repair_routes.add_via(board, code, x, y)
    added = [item for item in board.GetTracks() if item.GetNetCode() == code and (
        (repair_routes.is_via(item) and abs(mm(item.GetPosition().x) - x) < 1e-6 and abs(mm(item.GetPosition().y) - y) < 1e-6)
        or (not repair_routes.is_via(item) and abs(mm(item.GetEnd().x) - x) < 1e-6 and abs(mm(item.GetEnd().y) - y) < 1e-6))]
    for item in added:
        item.SetLocked(True)
        obstacles.add(item, net, board_builder.ALL_COPPER if repair_routes.is_via(item) else [layer])
    return uv(x, y)


def main():
    dry_run = "--dry-run" in sys.argv
    paths = [argument for argument in sys.argv[1:] if not argument.startswith("--")]
    board_file = pathlib.Path(paths[0]) if paths else board_builder.BOARD_FILE
    board = pcbnew.LoadBoard(str(board_file))
    obstacles = Obstacles(board)
    placed, failed, left = [], [], []
    islands = open_islands(board)
    islands.sort(key=lambda pads: min(f"{pad.GetParentFootprint().GetReference()}.{pad.GetNumber()}" for pad in pads))
    for pads in islands:
        labels = [f"{pad.GetParentFootprint().GetReference()}.{pad.GetNumber()}" for pad in pads]
        # The via goes to a capacitor pad that decouples a pin of the island, else to any pad; supply pins
        # with a capacitor, exposed pads and through-hole pads never get one.
        candidates = [pad for pad in pads if not (pad.HasHole() or has_capacitor(board, pad) or exposed(pad))
                      and f"{pad.GetParentFootprint().GetReference()}.{pad.GetNumber()}" not in SKIPPED]
        candidates.sort(key=lambda pad: (decoupled_pin(board, pad) is None, pad.GetParentFootprint().GetReference(),
                                         pad.GetNumber()))
        if not candidates:
            left.append("+".join(labels))
            continue
        site = None
        for pad in candidates:
            site = place(board, obstacles, pad)
            if site is not None:
                placed.append(f"{'+'.join(labels)} {pad.GetNetname()} via at {pad.GetParentFootprint().GetReference()}."
                              f"{pad.GetNumber()} ({site[0]:.2f}, {site[1]:.2f})")
                break
        if site is None:
            failed.append("+".join(labels))
    if not dry_run:
        pcbnew.SaveBoard(str(board_file), board)
    print(f"{len(placed)} plane vias placed")
    for line in placed:
        print("  ", line)
    print(f"left to jobs: {' '.join(left)}")
    print(f"no free site: {' '.join(failed)}")


if __name__ == "__main__":
    main()
