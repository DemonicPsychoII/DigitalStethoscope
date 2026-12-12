"""Reroutes chosen nets inside boxes of the board and reconnects them with a multi-layer grid router.

Run with KiCad's Python:
    "<KiCad 9>/bin/python.exe" repair_routes.py <board.kicad_pcb> <jobs.json>

Each job is {"nets": [...], "box": [u0, v0, u1, v1]} in board coordinates (u, v) of design.py, or
{"nets": [...]} alone, which reconnects open islands of those nets without ripping anything. A job
may add planned copper ("tracks", "vias") after the rip and before the routing, such as the
fan-out of a fine-pitch part, which a greedy router would otherwise wall in, may delete single
tracks or vias by the start of their UUID ("remove"), may move tracks and vias to another net ("renet"),
may move parts by (du, dv) ("move") and may
limit the routing to some copper layers ("layers"). The
script removes the job's tracks and vias that touch the box, then joins the remaining copper
islands of each net one by one on F.Cu, In2.Cu and B.Cu. Obstacles are the other nets' pads,
tracks and vias inflated by half the track width plus the clearance, the keep-out areas and the
board edge; a via is only placed where its copper clears every routing layer and where it does
not touch a pad. GND islands are complete once they reach a via, because In1.Cu is the GND plane.
"""

from __future__ import annotations

import json
import math
import pathlib
import sys

import numpy as np
import pcbnew
from PIL import Image, ImageDraw

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import board as board_builder  # noqa: E402

GRID = 0.05
CLEARANCE = 0.15
MARGIN = 0.02
VIA_MARGIN = 0.04  # a via centre lies up to half a grid cell's diagonal (0.035 mm) inside a free cell
VIA_DIAMETER = 0.6
VIA_DRILL = 0.3
EDGE_CLEARANCE = 0.3
HOLE_CLEARANCE = 0.2
LAYERS = [pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu]
VIA_STEPS = int(2 * 1.2 / GRID)
CLASS_WIDTH = {"Power": 0.25, "Supply": 0.5, "Audio": 0.25, "USB": 0.2}
SUPPLY_CLEARANCE = 0.2
FINE_PITCH_CLEARANCE = 0.12  # the DRC rule "Fine-pitch supply pins" allows 0.1 mm in these courtyards
FINE_PITCH_PARTS = ("U3", "U4", "U5", "J2")
# Nets with a plane: GND on In1 and In3 everywhere, VSYS and 3V3 in their regions on In4. A copper island
# of such a net is complete once it reaches a via inside the plane.
PLANE_LAYERS = {"GND": pcbnew.In1_Cu, "VSYS": pcbnew.In4_Cu, "3V3": pcbnew.In4_Cu}
DIRECTIONS = [(0, 1, 1.0), (0, -1, 1.0), (1, 0, 1.0), (-1, 0, 1.0),
              (1, 1, math.sqrt(2)), (1, -1, math.sqrt(2)), (-1, 1, math.sqrt(2)), (-1, -1, math.sqrt(2))]


def class_of(net_name):
    """The board file resolves net-class patterns only through the project, so they are read from board.py."""
    for name, nets in board_builder.NET_CLASS_PATTERNS.items():
        if net_name in nets:
            return name
    return "Default"


def plane_outline(board, net_name):
    """Region of the net's plane, or None where the plane covers the whole board (GND)."""
    if net_name == "GND":
        return None
    outline = pcbnew.SHAPE_POLY_SET()
    for zone in board.Zones():
        if not zone.GetIsRuleArea() and zone.GetNetname() == net_name and zone.IsOnLayer(PLANE_LAYERS[net_name]):
            outline.Append(zone.Outline())
    return outline


def on_plane(item, net_name, outline):
    if PLANE_LAYERS[net_name] not in item_layers(item):
        return False
    return outline is None or outline.Contains(item.GetPosition())


def fine_pitch_courtyards(board):
    """Courtyards of the parts whose DRC rule allows the reduced clearance, with their copper layer."""
    footprints = [board.FindFootprintByReference(reference) for reference in FINE_PITCH_PARTS]
    return [(footprint.GetCourtyard(pcbnew.B_CrtYd if footprint.IsFlipped() else pcbnew.F_CrtYd),
             pcbnew.B_Cu if footprint.IsFlipped() else pcbnew.F_Cu) for footprint in footprints if footprint]


def intersects_courtyard(item, courtyards):
    """The DRC condition intersectsCourtyard() for one item."""
    for courtyard, layer in courtyards:
        if not item.GetBoundingBox().Intersects(courtyard.BBox()):
            continue
        shape_layer = item.GetLayer() if item.Type() == pcbnew.PCB_TRACE_T else layer
        if courtyard.Collide(item.GetEffectiveShape(shape_layer)):
            return True
    return False


def is_via(item):
    """GetTracks() hands vias added in this session back as PCB_TRACK proxies, so test the type id."""
    return item.Type() == pcbnew.PCB_VIA_T


def as_via(item):
    return pcbnew.Cast_to_PCB_VIA(item)


def to_board(u, v):
    return board_builder.ORIGIN_X + u, board_builder.ORIGIN_Y - v


def mm(value):
    return pcbnew.ToMM(value)


class Window:
    """Raster of a rectangular board area; cell (j, i) has its centre at (x0 + i * GRID, y0 + j * GRID)."""

    def __init__(self, x_min, y_min, x_max, y_max):
        # cell centres on the 0.05 mm grid of the pad positions, so a track can leave a fine-pitch pad on its axis
        x_min, y_min = math.floor(x_min / GRID) * GRID, math.floor(y_min / GRID) * GRID
        self.x0, self.y0 = x_min, y_min
        self.nx = int(math.ceil((x_max - x_min) / GRID)) + 1
        self.ny = int(math.ceil((y_max - y_min) / GRID)) + 1

    def blank(self):
        return Image.new("1", (self.nx, self.ny), 0)

    def pixel(self, x, y):
        return (x - self.x0) / GRID, (y - self.y0) / GRID

    def centre(self, j, i):
        return self.x0 + i * GRID, self.y0 + j * GRID

    def draw_polyset(self, draw, polyset):
        for index in range(polyset.OutlineCount()):
            chain = polyset.Outline(index)
            points = [self.pixel(mm(chain.CPoint(k).x), mm(chain.CPoint(k).y)) for k in range(chain.PointCount())]
            if len(points) >= 3:
                draw.polygon(points, fill=1, outline=1)
            for hole_index in range(polyset.HoleCount(index)):
                hole = polyset.Hole(index, hole_index)
                points = [self.pixel(mm(hole.CPoint(k).x), mm(hole.CPoint(k).y)) for k in range(hole.PointCount())]
                if len(points) >= 3:
                    draw.polygon(points, fill=0, outline=0)

    def draw_disc(self, draw, x, y, radius):
        cx, cy = self.pixel(x, y)
        r = radius / GRID + 0.5
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=1, outline=1)

    def draw_segment(self, draw, a, b, width):
        pa, pb = self.pixel(*a), self.pixel(*b)
        draw.line([pa, pb], fill=1, width=max(1, int(math.ceil(width / GRID)) + 1))
        self.draw_disc(draw, a[0], a[1], width / 2)
        self.draw_disc(draw, b[0], b[1], width / 2)


def item_polyset(item, layer, inflate):
    polyset = pcbnew.SHAPE_POLY_SET()
    item.TransformShapeToPolygon(polyset, layer, pcbnew.FromMM(inflate), pcbnew.FromMM(0.005), pcbnew.ERROR_OUTSIDE)
    return polyset


def track_ends(track):
    return (mm(track.GetStart().x), mm(track.GetStart().y)), (mm(track.GetEnd().x), mm(track.GetEnd().y))


def segment_touches_box(a, b, box):
    x_min, y_min, x_max, y_max = box
    steps = max(1, int(math.dist(a, b) / 0.05))
    for k in range(steps + 1):
        x = a[0] + (b[0] - a[0]) * k / steps
        y = a[1] + (b[1] - a[1]) * k / steps
        if x_min <= x <= x_max and y_min <= y <= y_max:
            return True
    return False


def ripped_uuids(board, nets, box):
    uuids = set()
    for track in board.GetTracks():
        if track.GetNetname() not in nets:
            continue
        if is_via(track):
            x, y = mm(track.GetPosition().x), mm(track.GetPosition().y)
            hit = box[0] <= x <= box[2] and box[1] <= y <= box[3]
        else:
            hit = segment_touches_box(*track_ends(track), box)
        if hit:
            uuids.add(track.m_Uuid.AsString())
    return uuids


def remove_by_uuid(board_file, uuids):
    """Deletes segments and vias by UUID in the file text. pcbnew's BOARD.Remove() breaks the SWIG
    type table of KiCad 9's Python, after which every further call returns untyped objects."""
    text = board_file.read_text(encoding="utf-8")
    output = []
    position = 0
    removed = 0
    while True:
        starts = [index for index in (text.find("\n\t(segment", position), text.find("\n\t(via", position)) if index >= 0]
        if not starts:
            break
        start = min(starts)
        depth = 0
        index = start + 1
        while True:
            character = text[index]
            if character == "(":
                depth += 1
            elif character == ")":
                depth -= 1
                if depth == 0:
                    break
            index += 1
        block = text[start:index + 1]
        output.append(text[position:start])
        uuid = block.split('(uuid "', 1)[1].split('"', 1)[0] if '(uuid "' in block else ""
        if uuid in uuids:
            removed += 1
        else:
            output.append(block)
        position = index + 1
    output.append(text[position:])
    board_file.write_text("".join(output), encoding="utf-8")
    return removed


def net_items(board, net_code):
    items = []
    for footprint in board.GetFootprints():
        for pad in footprint.Pads():
            if pad.GetNetCode() == net_code:
                items.append(pad)
    for track in board.GetTracks():
        if track.GetNetCode() == net_code:
            items.append(track)
    return items


def item_layers(item):
    if is_via(item):
        return [pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.In3_Cu, pcbnew.In4_Cu, pcbnew.B_Cu]
    if isinstance(item, pcbnew.PAD):
        return [layer for layer in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.In3_Cu, pcbnew.In4_Cu, pcbnew.B_Cu)
                if item.IsOnLayer(layer)]
    return [item.GetLayer()]


def islands(board, net_code, plane_net, exclude=frozenset()):
    """Groups the copper of a net into islands of touching items; for a plane net every via and
    through-hole pad inside its plane belongs to one island. Items whose UUID is in exclude are left out."""
    items = [item for item in net_items(board, net_code) if item.m_Uuid.AsString() not in exclude]
    parent = list(range(len(items)))

    def find(k):
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    shapes = [{layer: item.GetEffectiveShape(layer) for layer in item_layers(item)} for item in items]
    boxes = [item.GetBoundingBox() for item in items]
    for a in range(len(items)):
        for b in range(a + 1, len(items)):
            if not boxes[a].Intersects(boxes[b]):
                continue
            for layer, shape in shapes[a].items():
                other = shapes[b].get(layer)
                if other is not None and shape.Collide(other, 0):
                    parent[find(a)] = find(b)
                    break
    if plane_net:
        net_name = board.GetNetInfo().GetNetItem(net_code).GetNetname()
        outline = plane_outline(board, net_name)
        joined = [k for k, item in enumerate(items) if on_plane(item, net_name, outline)]
        for k in joined[1:]:
            parent[find(k)] = find(joined[0])
    groups = {}
    for k in range(len(items)):
        groups.setdefault(find(k), []).append(items[k])
    return list(groups.values())


def obstacle_maps(board, window, net_code, width, ripped_box=None, include_tracks=True, include_vias=True):
    """Per routing layer: cells where a track centre of this width may not lie; and the via map.
    Supply copper keeps the Supply class clearance to every other net; inside the fine-pitch courtyards
    the clearance is that of the DRC rule for those parts."""
    own_net = board.GetNetInfo().GetNetItem(net_code) if net_code > 0 else None
    own_supply = own_net is not None and class_of(own_net.GetNetname()) == "Supply"
    courtyards = fine_pitch_courtyards(board)

    def clearance(item):
        if intersects_courtyard(item, courtyards):
            return FINE_PITCH_CLEARANCE
        return SUPPLY_CLEARANCE if own_supply or class_of(item.GetNetname()) == "Supply" else CLEARANCE

    track_images = [window.blank() for _ in LAYERS]
    via_image = window.blank()
    track_draws = [ImageDraw.Draw(image) for image in track_images]
    via_draw = ImageDraw.Draw(via_image)
    x_max = window.x0 + window.nx * GRID
    y_max = window.y0 + window.ny * GRID
    area = pcbnew.BOX2I(pcbnew.VECTOR2I(pcbnew.FromMM(window.x0 - 2), pcbnew.FromMM(window.y0 - 2)),
                        pcbnew.VECTOR2L(pcbnew.FromMM(x_max - window.x0 + 4), pcbnew.FromMM(y_max - window.y0 + 4)))

    for footprint in board.GetFootprints():
        if not footprint.GetBoundingBox().Intersects(area):
            continue
        for pad in footprint.Pads():
            own = pad.GetNetCode() == net_code and net_code > 0
            reach = width / 2 + clearance(pad) + MARGIN
            via_reach = VIA_DIAMETER / 2 + clearance(pad) + VIA_MARGIN
            for index, layer in enumerate(LAYERS):
                if not pad.IsOnLayer(layer):
                    continue
                if not own:
                    window.draw_polyset(track_draws[index], item_polyset(pad, layer, reach))
                    window.draw_polyset(via_draw, item_polyset(pad, layer, via_reach))
                elif pad.GetAttribute() == pcbnew.PAD_ATTRIB_SMD:
                    window.draw_polyset(via_draw, item_polyset(pad, layer, VIA_DIAMETER / 2 + 0.05))
            if pad.HasHole():
                x, y = mm(pad.GetPosition().x), mm(pad.GetPosition().y)
                hole = mm(max(pad.GetDrillSize().x, pad.GetDrillSize().y)) / 2
                for index in range(len(LAYERS)):
                    if not own:
                        window.draw_disc(track_draws[index], x, y, hole + HOLE_CLEARANCE + width / 2 + MARGIN)
                # drills keep 0.25 mm hole to hole; a via's copper keeps the hole clearance to an unplated hole
                reach = 0.25 + VIA_DRILL / 2
                if pad.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                    reach = max(reach, HOLE_CLEARANCE + VIA_DIAMETER / 2)
                window.draw_disc(via_draw, x, y, hole + reach + MARGIN)
    for track in board.GetTracks():
        if not track.GetBoundingBox().Intersects(area):
            continue
        own = track.GetNetCode() == net_code
        if not include_tracks and not is_via(track) or not include_vias and is_via(track) and not own:
            continue
        reach = width / 2 + clearance(track) + MARGIN
        via_reach = VIA_DIAMETER / 2 + clearance(track) + VIA_MARGIN
        if is_via(track):
            x, y = mm(track.GetPosition().x), mm(track.GetPosition().y)
            if not own:
                for index in range(len(LAYERS)):
                    window.draw_disc(track_draws[index], x, y, mm(as_via(track).GetWidth(pcbnew.F_Cu)) / 2 + reach)
                window.draw_disc(via_draw, x, y, mm(as_via(track).GetWidth(pcbnew.F_Cu)) / 2 + via_reach)
            else:
                window.draw_disc(via_draw, x, y, mm(as_via(track).GetDrill()) / 2 + 0.25 + VIA_DRILL / 2 + MARGIN)
            continue
        if own or track.GetLayer() not in LAYERS:
            continue
        index = LAYERS.index(track.GetLayer())
        a, b = track_ends(track)
        window.draw_segment(track_draws[index], a, b, mm(track.GetWidth()) + 2 * reach)
        window.draw_segment(via_draw, a, b, mm(track.GetWidth()) + 2 * via_reach)
    # Rule areas of the board and of footprints (the Tag-Connect legs keep vias out under its pads).
    for zone in list(board.Zones()) + [zone for footprint in board.GetFootprints() for zone in footprint.Zones()]:
        if not zone.GetIsRuleArea():
            continue
        outline = zone.Outline()
        for index, layer in enumerate(LAYERS):
            if not zone.GetLayerSet().Contains(layer):
                continue
            if zone.GetDoNotAllowTracks():
                inflated = pcbnew.SHAPE_POLY_SET(outline)
                inflated.Inflate(pcbnew.FromMM(width / 2 + MARGIN), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, pcbnew.FromMM(0.005))
                window.draw_polyset(track_draws[index], inflated)
            if zone.GetDoNotAllowVias():
                inflated = pcbnew.SHAPE_POLY_SET(outline)
                inflated.Inflate(pcbnew.FromMM(VIA_DIAMETER / 2 + MARGIN), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, pcbnew.FromMM(0.005))
                window.draw_polyset(via_draw, inflated)
    for drawing in board.GetDrawings():
        if drawing.GetLayer() == pcbnew.Edge_Cuts:
            polyset = pcbnew.SHAPE_POLY_SET()
            drawing.TransformShapeToPolygon(polyset, pcbnew.Edge_Cuts, pcbnew.FromMM(EDGE_CLEARANCE + width / 2 + MARGIN),
                                            pcbnew.FromMM(0.005), pcbnew.ERROR_OUTSIDE)
            for draw in track_draws:
                window.draw_polyset(draw, polyset)
            polyset = pcbnew.SHAPE_POLY_SET()
            drawing.TransformShapeToPolygon(polyset, pcbnew.Edge_Cuts, pcbnew.FromMM(EDGE_CLEARANCE + VIA_DIAMETER / 2 + MARGIN),
                                            pcbnew.FromMM(0.005), pcbnew.ERROR_OUTSIDE)
            window.draw_polyset(via_draw, polyset)
    outline = pcbnew.SHAPE_POLY_SET()
    board.GetBoardPolygonOutlines(outline)
    inside_image = window.blank()
    window.draw_polyset(ImageDraw.Draw(inside_image), outline)
    inside = np.array(inside_image, dtype=bool)
    blocked = [np.array(image, dtype=bool) | ~inside for image in track_images]
    via_blocked = np.array(via_image, dtype=bool) | ~inside
    return blocked, via_blocked


def island_cells(window, island):
    """Cells per routing layer on which a track may start or end to join the island."""
    images = [window.blank() for _ in LAYERS]
    draws = [ImageDraw.Draw(image) for image in images]
    has_via = False
    for item in island:
        if is_via(item):
            has_via = True
            x, y = mm(item.GetPosition().x), mm(item.GetPosition().y)
            for draw in draws:
                window.draw_disc(draw, x, y, mm(as_via(item).GetWidth(pcbnew.F_Cu)) / 2 - 0.1)
        elif isinstance(item, pcbnew.PAD):
            for index, layer in enumerate(LAYERS):
                if item.IsOnLayer(layer):
                    window.draw_polyset(draws[index], item_polyset(item, layer, -0.06))
        elif item.GetLayer() in LAYERS:
            a, b = track_ends(item)
            window.draw_segment(draws[LAYERS.index(item.GetLayer())], a, b, max(0.05, mm(item.GetWidth()) - 0.12))
    return [np.array(image, dtype=bool) for image in images], has_via


ORTHOGONAL = [(0, 1), (0, -1), (1, 0), (-1, 0)]
DIAGONAL = [(1, 1), (1, -1), (-1, 1), (-1, -1)]
ORTHOGONAL_COST, DIAGONAL_COST = 2, 3


def shifted_union(mask, offsets):
    grown = np.zeros_like(mask)
    for dj, di in offsets:
        target_j = slice(max(dj, 0), mask.shape[0] + min(dj, 0))
        source_j = slice(max(-dj, 0), mask.shape[0] + min(-dj, 0))
        target_i = slice(max(di, 0), mask.shape[1] + min(di, 0))
        source_i = slice(max(-di, 0), mask.shape[1] + min(-di, 0))
        grown[target_j, target_i] |= mask[source_j, source_i]
    return grown


def astar(window, blocked, via_blocked, sources, targets, target_any_via=False, via_goal=None):
    """Wavefront (Lee) search with integer octile costs from the source cells to any target cell,
    or to any via site when target_any_via. F.Cu grows on two of three steps, so the inner and
    bottom layers take the long runs; a layer change costs VIA_STEPS. Returns
    [(layer index, j, i), ...] and, for target_any_via, a final ("via", j, i)."""
    layer_count = len(LAYERS)
    unreached = np.iinfo(np.int32).max // 2
    time = np.full((layer_count, window.ny, window.nx), unreached, dtype=np.int32)
    for layer in range(layer_count):
        time[layer][sources[layer] & ~blocked[layer]] = 0
    via_allowed = ~via_blocked
    goal = []
    for layer in range(layer_count):
        reachable = (targets[layer] & ~sources[layer]) if targets is not None else np.zeros_like(via_allowed)
        via_sites = via_allowed if via_goal is None else via_allowed & via_goal
        goal.append(reachable | via_sites if target_any_via else reachable)
    last_growth = 0
    step = 0
    while step - last_growth <= VIA_STEPS + DIAGONAL_COST + 3 and step < 40000:
        for layer in range(layer_count):
            hit = np.argwhere((time[layer] <= step) & goal[layer])
            if len(hit):
                j, i = (int(value) for value in hit[0])
                path = backtrace(time, via_allowed, layer, j, i)
                if target_any_via and not (targets is not None and targets[layer][j, i]):
                    path.append(("via", j, i))
                return path
        step += 1
        for layer in range(layer_count):
            free = ~blocked[layer] & (time[layer] == unreached)
            grown = np.zeros_like(free)
            if LAYERS[layer] != pcbnew.F_Cu or step % 3:
                grown = (shifted_union(time[layer] <= step - ORTHOGONAL_COST, ORTHOGONAL)
                         | shifted_union(time[layer] <= step - DIAGONAL_COST, DIAGONAL)) & free
            if step >= VIA_STEPS:
                for other in range(layer_count):
                    if other != layer:
                        grown |= (time[other] == step - VIA_STEPS) & via_allowed & free
            time[layer][grown] = step
            if grown.any():
                last_growth = step
    return None


def backtrace(time, via_allowed, layer, j, i):
    path = [(layer, j, i)]
    direction = None
    ny, nx = time.shape[1:]
    moves = [(dj, di, ORTHOGONAL_COST) for dj, di in ORTHOGONAL] + [(dj, di, DIAGONAL_COST) for dj, di in DIAGONAL]
    while time[layer][j, i] > 0:
        current = time[layer][j, i]
        best = None
        for index, (dj, di, cost) in enumerate(moves):
            nj, ni = j + dj, i + di
            if 0 <= nj < ny and 0 <= ni < nx and time[layer][nj, ni] + cost <= current:
                rank = (0 if index == direction else 1, time[layer][nj, ni], index)
                if best is None or rank < best[0]:
                    best = (rank, layer, nj, ni, index)
        if via_allowed[j, i]:
            for other in range(time.shape[0]):
                if other != layer and time[other][j, i] + VIA_STEPS <= current:
                    rank = (2, time[other][j, i], -1)
                    if best is None or rank < best[0]:
                        best = (rank, other, j, i, None)
        _rank, layer, j, i, direction = best
        path.append((layer, j, i))
    path.reverse()
    return path


def simplify(points):
    if len(points) < 3:
        return points
    result = [points[0]]
    for k in range(1, len(points) - 1):
        a, b, c = result[-1], points[k], points[k + 1]
        if (b[0] - a[0]) * (c[1] - b[1]) != (b[1] - a[1]) * (c[0] - b[0]):
            result.append(b)
    result.append(points[-1])
    return result


def add_track(board, net_code, layer, a, b, width):
    if math.dist(a, b) < 1e-6:
        return
    track = pcbnew.PCB_TRACK(board)
    track.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(a[0]), pcbnew.FromMM(a[1])))
    track.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(b[0]), pcbnew.FromMM(b[1])))
    track.SetWidth(pcbnew.FromMM(width))
    track.SetLayer(layer)
    track.SetNetCode(net_code)
    board.Add(track)


def add_via(board, net_code, x, y):
    via = pcbnew.PCB_VIA(board)
    via.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
    via.SetWidth(pcbnew.FromMM(VIA_DIAMETER))
    via.SetDrill(pcbnew.FromMM(VIA_DRILL))
    via.SetNetCode(net_code)
    board.Add(via)


def heal_junctions(board):
    """Turns every touching connection into an anchor-to-anchor one: a track end inside a via moves
    to the via centre, and a track end on the middle of another track of the same net and layer
    splits that track there. KiCad's connectivity accepts either form, but its dangling-track test
    only sees anchors, and a cleanup that trusts that test would otherwise cut real connections."""
    vias = {}
    tracks = {}
    for item in board.GetTracks():
        if is_via(item):
            vias.setdefault(item.GetNetCode(), []).append(
                (mm(item.GetPosition().x), mm(item.GetPosition().y), mm(as_via(item).GetWidth(pcbnew.F_Cu)) / 2))
        else:
            tracks.setdefault((item.GetNetCode(), item.GetLayer()), []).append(item)
    moved = split = 0
    for (net_code, layer), group in tracks.items():
        for track in group:
            for use_start in (True, False):
                point = track.GetStart() if use_start else track.GetEnd()
                x, y = mm(point.x), mm(point.y)
                for vx, vy, radius in vias.get(net_code, []):
                    if 1e-4 < math.dist((x, y), (vx, vy)) <= radius:
                        target = pcbnew.VECTOR2I(pcbnew.FromMM(vx), pcbnew.FromMM(vy))
                        track.SetStart(target) if use_start else track.SetEnd(target)
                        moved += 1
                        break
        changed = True
        while changed:
            changed = False
            ends = [(mm(p.x), mm(p.y)) for track in group for p in (track.GetStart(), track.GetEnd())]
            for other in list(group):
                a, b = track_ends(other)
                dx, dy = b[0] - a[0], b[1] - a[1]
                length = dx * dx + dy * dy
                if length < 1e-8:
                    continue
                half_width = mm(other.GetWidth()) / 2
                for x, y in ends:
                    ratio = ((x - a[0]) * dx + (y - a[1]) * dy) / length
                    if ratio <= 1e-3 or ratio >= 1 - 1e-3:
                        continue
                    projected = (a[0] + ratio * dx, a[1] + ratio * dy)
                    if math.dist(projected, (x, y)) > half_width or math.dist(projected, a) < 0.002 or math.dist(projected, b) < 0.002:
                        continue
                    middle = pcbnew.VECTOR2I(pcbnew.FromMM(projected[0]), pcbnew.FromMM(projected[1]))
                    original_end = other.GetEnd()
                    other.SetEnd(middle)
                    piece = pcbnew.PCB_TRACK(board)
                    piece.SetStart(middle)
                    piece.SetEnd(original_end)
                    piece.SetWidth(other.GetWidth())
                    piece.SetLayer(layer)
                    piece.SetNetCode(net_code)
                    board.Add(piece)
                    group.append(piece)
                    for track in group:
                        for use_start in (True, False):
                            point = track.GetStart() if use_start else track.GetEnd()
                            if track is not other and track is not piece and math.dist((mm(point.x), mm(point.y)), (x, y)) < 1e-4:
                                track.SetStart(middle) if use_start else track.SetEnd(middle)
                    split += 1
                    changed = True
                    break
                if changed:
                    break
    return moved, split


def snap_end(board, net_code, layer, point):
    """Moves a path end that lies in a via onto the via centre and one that lies on a track onto its
    centre line, so the connection is an anchor KiCad recognises and the via is not left dangling."""
    best = None
    for item in board.GetTracks():
        if item.GetNetCode() != net_code:
            continue
        if is_via(item):
            centre = (mm(item.GetPosition().x), mm(item.GetPosition().y))
            distance = math.dist(centre, point)
            if distance <= mm(as_via(item).GetWidth(pcbnew.F_Cu)) / 2 and (best is None or distance < best[0]):
                best = (distance, centre)
        elif item.GetLayer() == layer:
            a, b = track_ends(item)
            dx, dy = b[0] - a[0], b[1] - a[1]
            length = dx * dx + dy * dy
            ratio = 0.0 if length == 0 else max(0.0, min(1.0, ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / length))
            projected = (a[0] + ratio * dx, a[1] + ratio * dy)
            distance = math.dist(projected, point)
            if distance <= mm(item.GetWidth()) / 2 and (best is None or distance < best[0] - 1e-9):
                best = (distance + 1e-6, projected)
    return best[1] if best else point


def commit_path(board, window, net_code, path, width):
    runs = [[path[0]]]
    for state in path[1:]:
        if state[0] == "via":
            runs.append([state])
            continue
        if state[0] != runs[-1][-1][0]:
            runs.append([state])
        else:
            runs[-1].append(state)
    vias = []
    for run in runs:
        if run[0][0] == "via":
            vias.append(window.centre(run[0][1], run[0][2]))
            continue
        layer = LAYERS[run[0][0]]
        points = simplify([(state[1], state[2]) for state in run])
        coordinates = [window.centre(j, i) for j, i in points]
        if run is runs[0]:
            coordinates.insert(0, snap_end(board, net_code, layer, coordinates[0]))
        if run is runs[-1]:
            coordinates.append(snap_end(board, net_code, layer, coordinates[-1]))
        for a, b in zip(coordinates, coordinates[1:]):
            add_track(board, net_code, layer, a, b, width)
    for previous, current in zip(runs, runs[1:]):
        if current[0][0] != "via" and previous[-1][0] != "via":
            vias.append(window.centre(current[0][1], current[0][2]))
    for x, y in vias:
        add_via(board, net_code, x, y)


def route_net(board, net_name, box, layers=None, area=None):
    """Joins the islands of a net. For a plane net only the islands that do not reach the plane, and with
    an area [u0, v0, u1, v1] only those with a pad inside it."""
    net = board.FindNet(net_name)
    code = net.GetNetCode()
    netclass = class_of(net_name)
    widths = [CLASS_WIDTH.get(netclass, 0.15)]
    if widths[0] > 0.15 and netclass != "Supply":
        widths.append(0.15)
    is_plane = net_name in PLANE_LAYERS
    outline = plane_outline(board, net_name) if is_plane else None
    tried = set()
    for _round in range(200 if is_plane else 40):
        groups = islands(board, code, is_plane)
        if is_plane:
            open_groups = [group for group in groups if not any(on_plane(item, net_name, outline) for item in group)]
            if area is not None:
                (x0, y1), (x1, y0) = to_board(area[0], area[1]), to_board(area[2], area[3])
                open_groups = [group for group in open_groups if any(
                    isinstance(item, pcbnew.PAD)
                    and x0 <= mm(item.GetPosition().x) <= x1 and y0 <= mm(item.GetPosition().y) <= y1
                    for item in group)]
            open_groups = [group for group in open_groups if group_key(group) not in tried]
        else:
            open_groups = groups[1:] if len(groups) > 1 else []
        if not open_groups:
            return not tried
        if is_plane:
            source = open_groups[0]
            targets_group = [item for group in groups if any(on_plane(item, net_name, outline) for item in group)
                             for item in group] or None
        else:
            groups.sort(key=len, reverse=True)
            source, targets_group = groups[0], [item for group in groups[1:] for item in group]
        done = False
        for grow in ((2.0, 6.0, 20.0) if box is not None else (20.0, 200.0)):
            items = source + (targets_group or [])
            if box is not None and grow < 20.0:
                x_min, y_min, x_max, y_max = box[0] - grow, box[1] - grow, box[2] + grow, box[3] + grow
                anchor_box = None
            else:
                anchor_box = pcbnew.BOX2I()
                for item in items:
                    anchor_box.Merge(item.GetBoundingBox())
                x_min, y_min = mm(anchor_box.GetLeft()) - grow / 10, mm(anchor_box.GetTop()) - grow / 10
                x_max, y_max = mm(anchor_box.GetRight()) + grow / 10, mm(anchor_box.GetBottom()) + grow / 10
            outline_box = board.GetBoardEdgesBoundingBox()
            x_min, y_min = max(x_min, mm(outline_box.GetLeft())), max(y_min, mm(outline_box.GetTop()))
            x_max, y_max = min(x_max, mm(outline_box.GetRight())), min(y_max, mm(outline_box.GetBottom()))
            window = Window(x_min, y_min, x_max, y_max)
            for width in widths:
                blocked, via_blocked = obstacle_maps(board, window, code, width)
                if layers is not None:
                    for index, layer in enumerate(LAYERS):
                        if board.GetLayerName(layer) not in layers:
                            blocked[index][:] = True
                sources, _ = island_cells(window, source)
                if is_plane:
                    targets = island_cells(window, targets_group)[0] if targets_group else None
                    via_goal = None
                    if outline is not None:
                        image = window.blank()
                        inner = pcbnew.SHAPE_POLY_SET(outline)
                        inner.Deflate(pcbnew.FromMM(VIA_DIAMETER / 2), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS,
                                      pcbnew.FromMM(0.005))
                        window.draw_polyset(ImageDraw.Draw(image), inner)
                        via_goal = np.array(image, dtype=bool)
                    path = astar(window, blocked, via_blocked, sources, targets, target_any_via=True,
                                 via_goal=via_goal)
                else:
                    targets, _ = island_cells(window, targets_group)
                    if not any(cells.any() for cells in targets) or not any(cells.any() for cells in sources):
                        path = None
                    else:
                        path = astar(window, blocked, via_blocked, sources, targets)
                if path:
                    commit_path(board, window, code, path, width)
                    print(f"  {net_name}: joined an island with {len(path)} cells, width {width}")
                    done = True
                    break
            if done:
                break
        if not done:
            print(f"  {net_name}: no path from {group_label(source)}")
            if not is_plane:
                return False
            # A plane net goes on with its other islands; the failed one stays open.
            tried.add(group_key(source))
    return not (is_plane and tried)


def group_key(group):
    return min(item.m_Uuid.AsString() for item in group)


def group_label(group):
    pads = [item for item in group if isinstance(item, pcbnew.PAD)]
    if pads:
        return ", ".join(f"{pad.GetParentFootprint().GetReference()}.{pad.GetNumber()}" for pad in pads[:3])
    x, y = mm(group[0].GetPosition().x), mm(group[0].GetPosition().y)
    return f"({x - board_builder.ORIGIN_X:.2f}, {board_builder.ORIGIN_Y - y:.2f})"


def add_fixed_copper(board, job):
    """Places planned copper before routing, such as the fan-out of a fine-pitch part:
    "tracks": [[net, layer, [[u, v], ...], width], ...] and "vias": [[net, u, v], ...]."""
    for net_name, layer_name, points, width in job.get("tracks", []):
        code = board.FindNet(net_name).GetNetCode()
        layer = board.GetLayerID(layer_name)
        coordinates = [to_board(u, v) for u, v in points]
        for a, b in zip(coordinates, coordinates[1:]):
            add_track(board, code, layer, a, b, width)
    for net_name, u, v in job.get("vias", []):
        add_via(board, board.FindNet(net_name).GetNetCode(), *to_board(u, v))


def job_box(job):
    if "box" not in job:
        return None
    u0, v0, u1, v1 = job["box"]
    (x0, y1), (x1, y0) = to_board(u0, v0), to_board(u1, v1)
    return x0, y0, x1, y1


def main():
    board_file = pathlib.Path(sys.argv[1])
    jobs = json.loads(pathlib.Path(sys.argv[2]).read_text(encoding="utf-8"))
    board = pcbnew.LoadBoard(str(board_file))
    uuids = set()
    for job in jobs:
        if job_box(job) is not None:
            uuids |= ripped_uuids(board, set(job["nets"]), job_box(job))
        prefixes = tuple(job.get("remove", []))
        if prefixes:
            uuids |= {track.m_Uuid.AsString() for track in board.GetTracks() if track.m_Uuid.AsString().startswith(prefixes)}
    del board
    print(f"removed {remove_by_uuid(board_file, uuids)} tracks and vias")
    board = pcbnew.LoadBoard(str(board_file))
    for job in jobs:
        # "renet": [[uuid prefix, net], ...] moves existing tracks and vias to another net, such as a stub
        # whose pad changed its net.
        for prefix, net_name in job.get("renet", []):
            for track in board.GetTracks():
                if track.m_Uuid.AsString().startswith(prefix):
                    track.SetNet(board.FindNet(net_name))
        for reference, du, dv in job.get("move", []):
            board.FindFootprintByReference(reference).Move(pcbnew.VECTOR2I(pcbnew.FromMM(du), pcbnew.FromMM(-dv)))
        add_fixed_copper(board, job)
    failed = []
    for job in jobs:
        for net_name in job["nets"]:
            print(f"job {job.get('box', 'open islands')}: {net_name}")
            if not route_net(board, net_name, job_box(job), layers=job.get("layers"), area=job.get("area")):
                failed.append(net_name)
    pcbnew.SaveBoard(str(board_file), board)
    print("failed:", failed if failed else "none")


if __name__ == "__main__":
    main()
