"""Finishes the open connections with a three-layer maze router that may rip up blocking tracks.

Run with KiCad's Python:  "<KiCad 9>/bin/python.exe" ripup_routes.py [rounds]
Each round runs the KiCad DRC, and for every open connection searches a path from the copper of one
island to the copper of the other over F.Cu, In2.Cu and B.Cu, with vias between them. Pads, vias,
holes, keep-outs and the board edge block the path; tracks of other nets may be crossed at a high
cost and are removed, so the next round reconnects them. The rounds stop when nothing is open.
"""

from __future__ import annotations

import heapq
import json
import math
import pathlib
import subprocess
import sys

import numpy as np
import pcbnew

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import complete_routes as base  # noqa: E402

BOARD_FILE = base.BOARD_FILE
KICAD_CLI = pathlib.Path(sys.executable).parent / "kicad-cli.exe"
GRID = base.GRID
CLEARANCE = 0.16
LAYERS = [pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu]
SOFT_COST = 25.0
VIA_COST = 8.0
VIA_RADIUS = base.VIA_DIAMETER / 2


class Map:
    """Occupancy of the three routing layers for one clearance band: net per cell and a hard flag."""

    def __init__(self, board, extra):
        self.extra = extra
        self.grid = base.Grid(board)
        self.net = {layer: np.zeros((self.grid.ny, self.grid.nx), dtype=np.int32) for layer in LAYERS}
        self.hard = {layer: np.zeros((self.grid.ny, self.grid.nx), dtype=bool) for layer in LAYERS}
        self.core = {layer: np.zeros((self.grid.ny, self.grid.nx), dtype=np.int32) for layer in LAYERS}
        self.hard_net = {layer: np.zeros((self.grid.ny, self.grid.nx), dtype=np.int32) for layer in LAYERS}
        for layer in LAYERS:
            self.hard[layer] |= self.grid.blocked

    def mark(self, layer, net, mask, window, hard):
        j0, j1, i0, i1 = window
        cells = self.net[layer][j0:j1, i0:i1]
        flags = self.hard[layer][j0:j1, i0:i1]
        conflict = mask & (cells != 0) & (cells != net)
        cells[mask & (cells == 0)] = net
        cells[conflict] = -2
        if hard:
            flags[mask] = True
            self.hard_net[layer][j0:j1, i0:i1][mask & (self.hard_net[layer][j0:j1, i0:i1] == 0)] = net
            both = mask & (self.hard_net[layer][j0:j1, i0:i1] != net)
            self.hard_net[layer][j0:j1, i0:i1][both] = -1

    def segment(self, layer, net, a, b, width, hard, extra=None):
        reach = width / 2 + (self.extra if extra is None else extra)
        window = self.grid.window(min(a[0], b[0]) - reach, min(a[1], b[1]) - reach, max(a[0], b[0]) + reach, max(a[1], b[1]) + reach)
        j0, j1, i0, i1 = window
        distance = self.grid.segment_distance(a, b, (self.grid.X[j0:j1, i0:i1], self.grid.Y[j0:j1, i0:i1]))
        self.mark(layer, net, distance <= reach, window, hard)
        self.core[layer][j0:j1, i0:i1][distance <= width / 2] = net

    def polygon(self, layer, net, points, hard):
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        window = self.grid.window(min(xs) - self.extra, min(ys) - self.extra, max(xs) + self.extra, max(ys) + self.extra)
        j0, j1, i0, i1 = window
        sub = (self.grid.X[j0:j1, i0:i1], self.grid.Y[j0:j1, i0:i1])
        mask = self.grid.polygon_mask(points, sub)
        self.core[layer][j0:j1, i0:i1][mask] = net
        distance = np.full(mask.shape, np.inf)
        for k in range(len(points)):
            distance = np.minimum(distance, self.grid.segment_distance(points[k], points[(k + 1) % len(points)], sub))
        mask |= distance <= self.extra
        self.mark(layer, net, mask, window, hard)


def mm(value):
    return pcbnew.ToMM(value)


def build(board, extra, protected=frozenset()):
    occupancy = Map(board, extra)
    for track in board.GetTracks():
        net = track.GetNetCode() or -1
        if isinstance(track, pcbnew.PCB_VIA):
            centre = (mm(track.GetPosition().x), mm(track.GetPosition().y))
            for layer in LAYERS:
                occupancy.segment(layer, net, centre, centre, mm(track.GetWidth(pcbnew.F_Cu)), False)
        elif track.GetLayer() in LAYERS:
            occupancy.segment(track.GetLayer(), net, (mm(track.GetStart().x), mm(track.GetStart().y)),
                              (mm(track.GetEnd().x), mm(track.GetEnd().y)), mm(track.GetWidth()), net in protected)
    for footprint in board.GetFootprints():
        for pad in footprint.Pads():
            net = pad.GetNetCode() or -1
            for layer in LAYERS:
                if not pad.IsOnLayer(layer):
                    continue
                polyset = pcbnew.SHAPE_POLY_SET()
                pad.TransformShapeToPolygon(polyset, layer, 0, pcbnew.FromMM(0.01), pcbnew.ERROR_INSIDE)
                for points in base.shape_points(polyset):
                    occupancy.polygon(layer, net, points, True)
            if pad.HasHole():
                centre = (mm(pad.GetPosition().x), mm(pad.GetPosition().y))
                hole = mm(max(pad.GetDrillSize().x, pad.GetDrillSize().y))
                for layer in LAYERS:
                    occupancy.segment(layer, -1 if net <= 0 else net, centre, centre, hole, True, extra + 0.05)
    for zone in board.Zones():
        if zone.GetIsRuleArea() and (zone.GetDoNotAllowTracks() or zone.GetDoNotAllowVias()):
            points = base.shape_points(zone.Outline())[0]
            for layer in zone.GetLayerSet().Seq():
                if layer in occupancy.net:
                    occupancy.polygon(layer, -1, points, True)
    return occupancy


def item_cells(board, item, occupancy):
    """Grid cells (layer, j, i) covered by the copper of an island item."""
    cells = []
    grid = occupancy.grid

    def add_segment(layer, a, b, width):
        steps = max(1, int(math.dist(a, b) / GRID))
        for k in range(steps + 1):
            x = a[0] + (b[0] - a[0]) * k / steps
            y = a[1] + (b[1] - a[1]) * k / steps
            j, i = grid.index(x, y)
            if 0 <= j < grid.ny and 0 <= i < grid.nx:
                cells.append((layer, j, i))

    if isinstance(item, pcbnew.PCB_VIA):
        centre = (mm(item.GetPosition().x), mm(item.GetPosition().y))
        for layer in LAYERS:
            add_segment(layer, centre, centre, 0)
    elif isinstance(item, pcbnew.PCB_TRACK):
        if item.GetLayer() in LAYERS:
            add_segment(item.GetLayer(), (mm(item.GetStart().x), mm(item.GetStart().y)), (mm(item.GetEnd().x), mm(item.GetEnd().y)), 0)
    elif isinstance(item, pcbnew.PAD):
        centre = (mm(item.GetPosition().x), mm(item.GetPosition().y))
        for layer in LAYERS:
            if item.IsOnLayer(layer):
                add_segment(layer, centre, centre, 0)
    return cells


def item_layers(item):
    if isinstance(item, pcbnew.PCB_VIA):
        return LAYERS + [pcbnew.In1_Cu]
    if isinstance(item, pcbnew.PAD):
        return [layer for layer in LAYERS + [pcbnew.In1_Cu] if item.IsOnLayer(layer)]
    return [item.GetLayer()]


def island(board, item):
    """Copper items of the same net connected to `item` (tracks, vias, pads touching on a shared layer)."""
    net = item.GetNetCode()
    pool = [track for track in board.GetTracks() if track.GetNetCode() == net]
    pool += [pad for footprint in board.GetFootprints() for pad in footprint.Pads() if pad.GetNetCode() == net]
    shapes = {}

    def shape(entry, layer):
        key = (id(entry), layer)
        if key not in shapes:
            shapes[key] = entry.GetEffectiveShape(layer)
        return shapes[key]

    found = [item]
    remaining = [entry for entry in pool if entry.m_Uuid.AsString() != item.m_Uuid.AsString()]
    index = 0
    while index < len(found):
        current = found[index]
        index += 1
        still = []
        for candidate in remaining:
            shared = set(item_layers(current)) & set(item_layers(candidate))
            if any(shape(current, layer).Collide(shape(candidate, layer), 0) for layer in shared if layer != pcbnew.In1_Cu):
                found.append(candidate)
            else:
                still.append(candidate)
        remaining = still
    return found


def search(occupancy, via_map, net, sources, goals):
    """A* over (layer, j, i). Returns the list of states or None."""
    grid = occupancy.grid
    goal_set = set(goals)
    goal_points = np.array([(j, i) for _, j, i in goals[:: max(1, len(goals) // 200)]], dtype=float)
    layer_index = {layer: index for index, layer in enumerate(LAYERS)}

    def heuristic(j, i):
        return float(np.min(np.hypot(goal_points[:, 0] - j, goal_points[:, 1] - i)))

    def cell_cost(layer, j, i):
        if occupancy.core[layer][j, i] == net:
            return 0.0
        if occupancy.hard[layer][j, i] and occupancy.hard_net[layer][j, i] != net:
            return None
        value = occupancy.net[layer][j, i]
        if value in (0, net):
            return 0.0
        return SOFT_COST

    queue = []
    best = {}
    came = {}
    for state in sources:
        best[state] = 0.0
        heapq.heappush(queue, (heuristic(state[1], state[2]), 0.0, state))
    moves = [(-1, 0, 1.0), (1, 0, 1.0), (0, -1, 1.0), (0, 1, 1.0), (-1, -1, 1.414), (-1, 1, 1.414), (1, -1, 1.414), (1, 1, 1.414)]
    expanded = 0
    while queue:
        _, cost, state = heapq.heappop(queue)
        if cost > best.get(state, 1e18):
            continue
        if state in goal_set:
            path = [state]
            while path[-1] in came:
                path.append(came[path[-1]])
            return path[::-1]
        expanded += 1
        if expanded > 2_500_000:
            return None
        layer, j, i = state
        neighbours = []
        for dj, di, step in moves:
            nj, ni = j + dj, i + di
            if 0 <= nj < grid.ny and 0 <= ni < grid.nx:
                extra = cell_cost(layer, nj, ni)
                if extra is not None:
                    neighbours.append(((layer, nj, ni), step + extra))
        for other in LAYERS:
            if other == layer:
                continue
            blocked = False
            extra = 0.0
            for check in LAYERS:
                value = via_map.net[check][j, i]
                if via_map.hard[check][j, i] and via_map.hard_net[check][j, i] != net:
                    blocked = True
                    break
                if value not in (0, net):
                    extra += SOFT_COST
            if not blocked:
                neighbours.append(((other, j, i), VIA_COST * abs(layer_index[other] - layer_index[layer]) + extra))
        for neighbour, step in neighbours:
            new = cost + step
            if new < best.get(neighbour, 1e18):
                best[neighbour] = new
                came[neighbour] = state
                heapq.heappush(queue, (new + heuristic(neighbour[1], neighbour[2]), new, neighbour))
    return None


def rip(board, net, layer, a, b, width, via=False):
    removed = set()
    for track in list(board.GetTracks()):
        if track.GetNetCode() == net or track.GetNetCode() <= 0:
            continue
        if isinstance(track, pcbnew.PCB_VIA):
            centre = (mm(track.GetPosition().x), mm(track.GetPosition().y))
            limit = width / 2 + mm(track.GetWidth(pcbnew.F_Cu)) / 2 + CLEARANCE
            if segment_distance(a, b, centre, centre) < limit:
                removed.add(track.GetNetname())
                board.Remove(track)
            continue
        if not via and track.GetLayer() != layer:
            continue
        s = (mm(track.GetStart().x), mm(track.GetStart().y))
        e = (mm(track.GetEnd().x), mm(track.GetEnd().y))
        limit = width / 2 + mm(track.GetWidth()) / 2 + CLEARANCE
        if segment_distance(a, b, s, e) < limit:
            removed.add(track.GetNetname())
            board.Remove(track)
    return removed


def segment_distance(a, b, c, d):
    def point_segment(p, s, e):
        dx, dy = e[0] - s[0], e[1] - s[1]
        length = dx * dx + dy * dy
        t = 0 if length == 0 else max(0, min(1, ((p[0] - s[0]) * dx + (p[1] - s[1]) * dy) / length))
        return math.hypot(p[0] - s[0] - t * dx, p[1] - s[1] - t * dy)

    return min(point_segment(a, c, d), point_segment(b, c, d), point_segment(c, a, b), point_segment(d, a, b))


def collides(board, net, layer, a, b, width, is_via):
    """True if the new segment or via (in mm) comes closer than the clearance to copper of another net."""
    point_a = pcbnew.VECTOR2I(pcbnew.FromMM(a[0]), pcbnew.FromMM(a[1]))
    point_b = pcbnew.VECTOR2I(pcbnew.FromMM(b[0]), pcbnew.FromMM(b[1]))
    shape = pcbnew.SHAPE_SEGMENT(point_a, point_b, pcbnew.FromMM(width))
    clearance = pcbnew.FromMM(CLEARANCE - 0.005)
    layers = LAYERS if is_via else [layer]
    for footprint in board.GetFootprints():
        for pad in footprint.Pads():
            if pad.GetNetCode() == net and net > 0:
                continue
            for check in layers:
                if pad.IsOnLayer(check) and pad.GetEffectiveShape(check).Collide(shape, clearance):
                    return True
            if pad.HasHole() and is_via:
                hole = pad.GetEffectiveHoleShape()
                if hole.Collide(shape, pcbnew.FromMM(0.2)):
                    return True
    for track in list(board.GetTracks()):
        if track.GetNetCode() == net:
            continue
        if isinstance(track, pcbnew.PCB_VIA):
            centre = (mm(track.GetPosition().x), mm(track.GetPosition().y))
            limit = width / 2 + mm(track.GetWidth(pcbnew.F_Cu)) / 2 + CLEARANCE - 0.005
            if segment_distance(a, b, centre, centre) < limit:
                return True
            continue
        if track.GetLayer() not in layers:
            continue
        s = (mm(track.GetStart().x), mm(track.GetStart().y))
        e = (mm(track.GetEnd().x), mm(track.GetEnd().y))
        if segment_distance(a, b, s, e) < width / 2 + mm(track.GetWidth()) / 2 + CLEARANCE - 0.005:
            return True
    return False


def run_drc(board_file):
    report = board_file.with_suffix(".ripup-drc.json")
    subprocess.run([str(KICAD_CLI), "pcb", "drc", "--format", "json", "-o", str(report), str(board_file)], capture_output=True)
    return json.loads(report.read_text(encoding="utf-8"))


def net_width(board, net_code):
    name = board.FindNet(net_code).GetNetClassName()
    return {"Power": 0.25, "USB": 0.3, "Audio": 0.25}.get(name, 0.15)


def main():
    rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 6
    for round_number in range(rounds):
        report = run_drc(BOARD_FILE)
        open_items = report.get("unconnected_items", [])
        print(f"round {round_number + 1}: {len(open_items)} open")
        if not open_items:
            return
        board = pcbnew.LoadBoard(str(BOARD_FILE))
        maps = {}
        done_nets = set()
        for entry in open_items:
            try:
                first = pcbnew.Cast_to_BOARD_ITEM(board.GetItem(pcbnew.KIID(entry["items"][0]["uuid"]))).Cast()
                second = pcbnew.Cast_to_BOARD_ITEM(board.GetItem(pcbnew.KIID(entry["items"][1]["uuid"]))).Cast()
            except (TypeError, AttributeError):
                continue
            net = first.GetNetCode()
            if net in done_nets:
                continue
            width = net_width(board, net)
            key = round(width, 2)
            if key not in maps:
                maps[key] = build(board, width / 2 + CLEARANCE, frozenset(done_nets))
            if "via" not in maps:
                maps["via"] = build(board, VIA_RADIUS + CLEARANCE, frozenset(done_nets))
            occupancy, via_map = maps[key], maps["via"]
            sources = list({cell for item in island(board, first) for cell in item_cells(board, item, occupancy)})
            goals = list({cell for item in island(board, second) for cell in item_cells(board, item, occupancy)})
            if not sources or not goals:
                continue
            path = search(occupancy, via_map, net, sources, goals)
            if path is None:
                print("  no path", board.FindNet(net).GetNetname())
                continue
            grid = occupancy.grid
            runs = [[path[0]]]
            for state in path[1:]:
                if state[0] != runs[-1][-1][0]:
                    runs.append([state])
                else:
                    runs[-1].append(state)
            plan = []
            for index, run in enumerate(runs):
                layer = run[0][0]
                cells = base.simplify([(state[1], state[2]) for state in run])
                coordinates = [(grid.x0 + i * GRID, grid.y0 + j * GRID) for j, i in cells]
                for a, b in zip(coordinates, coordinates[1:]):
                    plan.append(("track", layer, a, b))
                if index + 1 < len(runs):
                    plan.append(("via", None, coordinates[-1], coordinates[-1]))
            ripped = set()
            for kind, layer, a, b in plan:
                if kind == "track":
                    ripped |= rip(board, net, layer, a, b, width)
                else:
                    ripped |= rip(board, net, None, a, a, base.VIA_DIAMETER, via=True)
            bad = [entry for entry in plan if collides(board, net, entry[1], entry[2], entry[3],
                                                       width if entry[0] == "track" else base.VIA_DIAMETER, entry[0] == "via")]
            if bad:
                print("  rejected path for", board.FindNet(net).GetNetname(), len(bad), "conflicts")
                for kind, layer, a, b in bad:
                    for check in (LAYERS if kind == "via" else [layer]):
                        occupancy.segment(check, -1, a, b, 0.3, True)
                        via_map.segment(check, -1, a, b, 0.3, True)
                maps = {key: value for key, value in maps.items()} if not ripped else {}
                continue
            for kind, layer, a, b in plan:
                if kind == "track":
                    base.add_track(board, net, layer, a, b, width)
                else:
                    base.add_via(board, net, a[0], a[1])
            if ripped:
                maps = {}
            else:
                for occupancy_map in maps.values():
                    for index, run in enumerate(runs):
                        layer = run[0][0]
                        cells = base.simplify([(state[1], state[2]) for state in run])
                        coordinates = [(grid.x0 + i * GRID, grid.y0 + j * GRID) for j, i in cells]
                        for a, b in zip(coordinates, coordinates[1:]):
                            occupancy_map.segment(layer, net, a, b, width, True)
                        if index + 1 < len(runs):
                            for check in LAYERS:
                                occupancy_map.segment(check, net, coordinates[-1], coordinates[-1], base.VIA_DIAMETER, True)
            done_nets.add(net)
            print("  routed", board.FindNet(net).GetNetname(), "ripped", sorted(ripped) if ripped else "-")
        pcbnew.SaveBoard(str(BOARD_FILE), board)
    report = run_drc(BOARD_FILE)
    print(f"after {rounds} rounds: {len(report.get('unconnected_items', []))} open")


if __name__ == "__main__":
    main()
