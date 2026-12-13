"""Completes the connections the autorouter left open, with a grid maze router on B.Cu and In2.Cu.

Run with KiCad's Python after route.py import:  "<KiCad 9>/bin/python.exe" complete_routes.py <drc.json>
The DRC report (kicad-cli pcb drc --format json) lists the open connections. For each one the script
drops a via next to every surface-mount end (short top-layer stub), then searches a path between
the two vias on the bottom layer or In2, honouring copper of other nets, the
keep-out areas and the board edge. Each path becomes tracks of the net's class width.
"""

from __future__ import annotations

import heapq
import json
import math
import pathlib
import sys

import numpy as np
import pcbnew

HERE = pathlib.Path(__file__).resolve().parent
BOARD_FILE = HERE.parent / "DigitalStethoscope.kicad_pcb"
GRID = float(__import__("os").environ.get("ROUTE_GRID", "0.1"))  # mm
CLEARANCE = 0.16
WIDE_CLEARANCE_CLASSES = {}
TRACK = 0.15
VIA_DIAMETER = 0.6
VIA_DRILL = 0.3
EDGE = 0.35
ROUTE_LAYERS = [pcbnew.B_Cu, pcbnew.In2_Cu]
ALL_COPPER = [pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.In3_Cu, pcbnew.In4_Cu, pcbnew.B_Cu]


def mm(value):
    return pcbnew.ToMM(value)


class Grid:
    def __init__(self, board):
        box = board.GetBoardEdgesBoundingBox()
        self.x0, self.y0 = mm(box.GetLeft()), mm(box.GetTop())
        self.nx = int(math.ceil(mm(box.GetWidth()) / GRID)) + 1
        self.ny = int(math.ceil(mm(box.GetHeight()) / GRID)) + 1
        xs = self.x0 + np.arange(self.nx) * GRID
        ys = self.y0 + np.arange(self.ny) * GRID
        self.X, self.Y = np.meshgrid(xs, ys)
        self.maps = {layer: np.zeros((self.ny, self.nx), dtype=np.int32) for layer in ALL_COPPER}
        outline = pcbnew.SHAPE_POLY_SET()
        board.GetBoardPolygonOutlines(outline)
        self.inside = np.zeros((self.ny, self.nx), dtype=bool)
        for j in range(self.ny):
            for i in range(0, self.nx):
                pass
        chain = outline.Outline(0)
        points = [(mm(chain.CPoint(k).x), mm(chain.CPoint(k).y)) for k in range(chain.PointCount())]
        self.inside = self.polygon_mask(points)
        # board edge clearance: cells closer than EDGE to the outline are blocked
        edge = np.full((self.ny, self.nx), np.inf)
        for k in range(len(points)):
            edge = np.minimum(edge, self.segment_distance(points[k], points[(k + 1) % len(points)]))
        self.blocked = ~self.inside | (edge < EDGE)

    def index(self, x, y):
        return int(round((y - self.y0) / GRID)), int(round((x - self.x0) / GRID))

    def segment_distance(self, a, b, window=None):
        X, Y = (self.X, self.Y) if window is None else window
        ax, ay = a
        bx, by = b
        dx, dy = bx - ax, by - ay
        length = dx * dx + dy * dy
        if length == 0:
            return np.hypot(X - ax, Y - ay)
        t = np.clip(((X - ax) * dx + (Y - ay) * dy) / length, 0, 1)
        return np.hypot(X - (ax + t * dx), Y - (ay + t * dy))

    def polygon_mask(self, points, window=None):
        X, Y = (self.X, self.Y) if window is None else window
        inside = np.zeros(X.shape, dtype=bool)
        n = len(points)
        for k in range(n):
            x1, y1 = points[k]
            x2, y2 = points[(k + 1) % n]
            crosses = ((y1 > Y) != (y2 > Y)) & (X < (x2 - x1) * (Y - y1) / ((y2 - y1) if y2 != y1 else 1e-12) + x1)
            inside ^= crosses
        return inside

    def window(self, xmin, ymin, xmax, ymax):
        i0 = max(0, int((xmin - self.x0) / GRID) - 1)
        i1 = min(self.nx, int((xmax - self.x0) / GRID) + 2)
        j0 = max(0, int((ymin - self.y0) / GRID) - 1)
        j1 = min(self.ny, int((ymax - self.y0) / GRID) + 2)
        return j0, j1, i0, i1

    def mark(self, layer, net, j0, j1, i0, i1, mask):
        area = self.maps[layer][j0:j1, i0:i1]
        conflict = mask & (area != 0) & (area != net)
        area[mask & (area == 0)] = net
        area[conflict] = -1

    def add_segment(self, layer, net, a, b, width, extra):
        reach = width / 2 + extra
        j0, j1, i0, i1 = self.window(min(a[0], b[0]) - reach, min(a[1], b[1]) - reach, max(a[0], b[0]) + reach, max(a[1], b[1]) + reach)
        window = (self.X[j0:j1, i0:i1], self.Y[j0:j1, i0:i1])
        mask = self.segment_distance(a, b, window) <= reach
        self.mark(layer, net, j0, j1, i0, i1, mask)

    def add_polygon(self, layer, net, points, extra):
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        j0, j1, i0, i1 = self.window(min(xs) - extra, min(ys) - extra, max(xs) + extra, max(ys) + extra)
        window = (self.X[j0:j1, i0:i1], self.Y[j0:j1, i0:i1])
        mask = self.polygon_mask(points, window)
        if extra > 0:
            distance = np.full(mask.shape, np.inf)
            for k in range(len(points)):
                distance = np.minimum(distance, self.segment_distance(points[k], points[(k + 1) % len(points)], window))
            mask |= distance <= extra
        self.mark(layer, net, j0, j1, i0, i1, mask)


def shape_points(polyset):
    result = []
    for index in range(polyset.OutlineCount()):
        chain = polyset.Outline(index)
        result.append([(mm(chain.CPoint(k).x), mm(chain.CPoint(k).y)) for k in range(chain.PointCount())])
    return result


def build_grid(board, base_extra):
    grid = Grid(board)

    def extra_for(item):
        return base_extra + WIDE_CLEARANCE_CLASSES.get(item.GetNetClassName(), 0.0)

    for track in board.GetTracks():
        net = track.GetNetCode() or -1
        extra = extra_for(track)
        if isinstance(track, pcbnew.PCB_VIA):
            centre = (mm(track.GetPosition().x), mm(track.GetPosition().y))
            for layer in ALL_COPPER:
                if layer == pcbnew.In1_Cu:
                    continue
                grid.add_segment(layer, net, centre, centre, mm(track.GetWidth(pcbnew.F_Cu)), extra)
        else:
            if track.GetLayer() not in grid.maps:
                continue
            grid.add_segment(track.GetLayer(), net, (mm(track.GetStart().x), mm(track.GetStart().y)),
                             (mm(track.GetEnd().x), mm(track.GetEnd().y)), mm(track.GetWidth()), extra)
    for footprint in board.GetFootprints():
        for pad in footprint.Pads():
            net = pad.GetNetCode() or -1
            extra = extra_for(pad)
            for layer in ALL_COPPER:
                if layer == pcbnew.In1_Cu or not pad.IsOnLayer(layer):
                    continue
                polyset = pcbnew.SHAPE_POLY_SET()
                pad.TransformShapeToPolygon(polyset, layer, 0, pcbnew.FromMM(0.01), pcbnew.ERROR_INSIDE)
                for points in shape_points(polyset):
                    grid.add_polygon(layer, net, points, extra)
            if pad.HasHole():
                centre = (mm(pad.GetPosition().x), mm(pad.GetPosition().y))
                hole = mm(max(pad.GetDrillSize().x, pad.GetDrillSize().y))
                for layer in ALL_COPPER:
                    if layer != pcbnew.In1_Cu:
                        grid.add_segment(layer, -1 if net <= 0 else net, centre, centre, hole, extra + 0.1)
    extra = base_extra
    for zone in board.Zones():
        if not zone.GetIsRuleArea():
            continue
        points = shape_points(zone.Outline())[0]
        for layer in zone.GetLayerSet().Seq():
            if layer in grid.maps and (zone.GetDoNotAllowTracks() or zone.GetDoNotAllowVias()):
                grid.add_polygon(layer, -1, points, extra)
                if zone.GetDoNotAllowVias():
                    for other in ALL_COPPER:
                        pass
    for layer in ALL_COPPER:
        grid.maps[layer][grid.blocked] = -1
    return grid


def via_blocked(grids, net, x, y):
    for layer in (pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu):
        grid = grids["via"]
        j, i = grid.index(x, y)
        if not (0 <= j < grid.ny and 0 <= i < grid.nx):
            return True
        value = grid.maps[layer][j, i]
        if value not in (0, net):
            return True
    return False


def stub_free(grids, net, a, b):
    grid = grids["stub"]
    steps = max(2, int(math.dist(a, b) / (GRID / 2)))
    for k in range(steps + 1):
        x = a[0] + (b[0] - a[0]) * k / steps
        y = a[1] + (b[1] - a[1]) * k / steps
        j, i = grid.index(x, y)
        value = grid.maps[pcbnew.F_Cu][j, i]
        if value not in (0, net):
            return False
    return True


def find_via_sites(grids, net, x, y, count=6):
    """Breadth-first search on the top layer from (x, y); returns up to `count` via sites as
    (via x, via y, top-layer points from the pad to the via), nearest first and at least 0.8 mm apart."""
    grid = grids["stub"]
    sj, si = grid.index(x, y)
    passable = (grid.maps[pcbnew.F_Cu] == 0) | (grid.maps[pcbnew.F_Cu] == net)
    limit = int(6.0 / GRID)
    came = {(sj, si): None}
    queue = [(sj, si)]
    head = 0
    sites = []
    while head < len(queue) and len(sites) < count:
        j, i = queue[head]
        head += 1
        cx, cy = grid.x0 + i * GRID, grid.y0 + j * GRID
        if math.hypot(cx - x, cy - y) >= 0.55 and not via_blocked(grids, net, cx, cy)                 and all(math.hypot(cx - s[0], cy - s[1]) >= 0.8 for s in sites):
            path = [(j, i)]
            while came[path[-1]] is not None:
                path.append(came[path[-1]])
            points = [(grid.x0 + pi * GRID, grid.y0 + pj * GRID) for pj, pi in simplify(path[::-1])]
            points[0] = (x, y)
            sites.append((cx, cy, points))
        for dj, di in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)):
            nj, ni = j + dj, i + di
            if (nj, ni) in came or abs(nj - sj) > limit or abs(ni - si) > limit:
                continue
            if not (0 <= nj < grid.ny and 0 <= ni < grid.nx) or not passable[nj, ni]:
                continue
            came[(nj, ni)] = (j, i)
            queue.append((nj, ni))
    return sites


def component_labels(grid, layer, net):
    """Labels the 4-connected free regions of a layer for one net (0 = blocked)."""
    from collections import deque

    free = (grid.maps[layer] == 0) | (grid.maps[layer] == net)
    labels = np.zeros(free.shape, dtype=np.int32)
    current = 0
    for j0, i0 in zip(*np.nonzero(free)):
        if labels[j0, i0]:
            continue
        current += 1
        labels[j0, i0] = current
        queue = deque([(j0, i0)])
        while queue:
            j, i = queue.popleft()
            for nj, ni in ((j + 1, i), (j - 1, i), (j, i + 1), (j, i - 1)):
                if 0 <= nj < grid.ny and 0 <= ni < grid.nx and free[nj, ni] and not labels[nj, ni]:
                    labels[nj, ni] = current
                    queue.append((nj, ni))
    return labels


def label_at(grid, labels, point):
    j, i = grid.index(*point)
    values = labels[max(0, j - 1):j + 2, max(0, i - 1):i + 2].ravel()
    values = values[values > 0]
    return set(values.tolist())


def astar(grid, layer, net, start, goal):
    passable = (grid.maps[layer] == 0) | (grid.maps[layer] == net)
    sj, si = grid.index(*start)
    gj, gi = grid.index(*goal)
    passable[sj, si] = passable[gj, gi] = True
    neighbours = [(-1, 0, 1.0), (1, 0, 1.0), (0, -1, 1.0), (0, 1, 1.0), (-1, -1, 1.414), (-1, 1, 1.414), (1, -1, 1.414), (1, 1, 1.414)]
    cost = {(sj, si): 0.0}
    came = {}
    queue = [(0.0, sj, si, -1)]
    while queue:
        _, j, i, direction = heapq.heappop(queue)
        if (j, i) == (gj, gi):
            path = [(j, i)]
            while (j, i) in came:
                j, i = came[(j, i)]
                path.append((j, i))
            return path[::-1]
        base = cost[(j, i)]
        for index, (dj, di, step) in enumerate(neighbours):
            nj, ni = j + dj, i + di
            if not (0 <= nj < grid.ny and 0 <= ni < grid.nx) or not passable[nj, ni]:
                continue
            new = base + step + (0.3 if direction not in (-1, index) else 0.0)
            if new < cost.get((nj, ni), 1e18):
                cost[(nj, ni)] = new
                came[(nj, ni)] = (j, i)
                heapq.heappush(queue, (new + math.hypot(nj - gj, ni - gi), nj, ni, index))
    return None


def simplify(path):
    if len(path) < 3:
        return path
    result = [path[0]]
    for k in range(1, len(path) - 1):
        a, b, c = result[-1], path[k], path[k + 1]
        if (b[0] - a[0]) * (c[1] - b[1]) != (b[1] - a[1]) * (c[0] - b[0]):
            result.append(b)
    result.append(path[-1])
    return result


def add_track(board, net, layer, a, b, width):
    track = pcbnew.PCB_TRACK(board)
    track.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(a[0]), pcbnew.FromMM(a[1])))
    track.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(b[0]), pcbnew.FromMM(b[1])))
    track.SetWidth(pcbnew.FromMM(width))
    track.SetLayer(layer)
    track.SetNetCode(net)
    board.Add(track)


def add_via(board, net, x, y):
    for existing in board.GetTracks():
        if isinstance(existing, pcbnew.PCB_VIA) and existing.GetNetCode() == net:
            if math.hypot(mm(existing.GetPosition().x) - x, mm(existing.GetPosition().y) - y) < 0.35:
                return
    via = pcbnew.PCB_VIA(board)
    via.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
    via.SetWidth(pcbnew.FromMM(VIA_DIAMETER))
    via.SetDrill(pcbnew.FromMM(VIA_DRILL))
    via.SetNetCode(net)
    board.Add(via)


def endpoint(board, item):
    """Returns (x, y, layer or None for any) of a DRC item."""
    x, y = item["pos"]["x"], item["pos"]["y"]
    description = item["description"]
    layer = None
    for name, value in (("F.Cu", pcbnew.F_Cu), ("In2.Cu", pcbnew.In2_Cu), ("B.Cu", pcbnew.B_Cu), ("In1.Cu", pcbnew.In1_Cu)):
        if f"on {name}" in description:
            layer = value
    if description.startswith("Via"):
        layer = "via"
    return x, y, layer, description


def main():
    report = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
    board_file = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else BOARD_FILE
    board = pcbnew.LoadBoard(str(board_file))
    routed = failed = 0
    widths = (0.15, 0.25, 0.3, 0.5)
    grid_extras = {width: width / 2 + CLEARANCE for width in widths}
    grid_extras["via"] = VIA_DIAMETER / 2 + CLEARANCE
    all_grids = {key: build_grid(board, extra) for key, extra in grid_extras.items()}
    for entry in report.get("unconnected_items", []):
        first, second = entry["items"][:2]
        net_name = first["description"].split("[", 1)[1].split("]", 1)[0]
        net = board.FindNet(net_name)
        if net is None:
            continue
        code = net.GetNetCode()
        classes = {"Power": 0.25, "Supply": 0.5, "USB": 0.3, "Audio": 0.25}
        width = 0.15
        netclass = net.GetNetClassName()
        width = classes.get(netclass, width)
        grids = {"track": all_grids[width], "via": all_grids["via"], "stub": all_grids[0.15]}
        grids = {"track": all_grids[width], "via": all_grids["via"], "stub": all_grids[0.15]}
        top_ends = [endpoint(board, item) for item in (first, second)]
        if all(end[2] in (pcbnew.F_Cu, None) or "PTH" in end[3] for end in top_ends):
            path = astar(all_grids[0.15], pcbnew.F_Cu, code, top_ends[0][:2], top_ends[1][:2])
            if path is not None:
                coordinates = [(all_grids[0.15].x0 + i * GRID, all_grids[0.15].y0 + j * GRID) for j, i in simplify(path)]
                coordinates[0] = top_ends[0][:2]
                coordinates[-1] = top_ends[1][:2]
                for a, b in zip(coordinates, coordinates[1:]):
                    add_track(board, code, pcbnew.F_Cu, a, b, 0.15)
                    for grid, extra in ((all_grids[key], grid_extras[key]) for key in grid_extras):
                        grid.add_segment(pcbnew.F_Cu, code, a, b, 0.15, extra)
                routed += 1
                print("routed", net_name, "on F.Cu")
                continue
        candidates = []
        for item in (first, second):
            x, y, layer, description = endpoint(board, item)
            if layer in ("via", pcbnew.B_Cu, pcbnew.In2_Cu) and "Pad" not in description:
                candidates.append([(x, y, layer)])
            elif "Pad" in description and "PTH" in description:
                candidates.append([(x, y, "via")])
            else:
                sites = find_via_sites(grids, code, x, y, count=25)
                candidates.append([(site[0], site[1], "new", site[2]) for site in sites])
        if not candidates[0] or not candidates[1]:
            print("no via site for", net_name, first["description"], "|", second["description"])
            failed += 1
            continue
        done = False
        labels = {layer: component_labels(grids["track"], layer, code) for layer in ROUTE_LAYERS}
        pairs = []
        for layer in ROUTE_LAYERS:
            for start in candidates[0]:
                start_labels = label_at(grids["track"], labels[layer], start[:2])
                for goal in candidates[1]:
                    if start_labels & label_at(grids["track"], labels[layer], goal[:2]):
                        pairs.append((math.dist(start[:2], goal[:2]), layer, start, goal))
        pairs.sort(key=lambda entry: entry[0])
        for _, layer, start, goal in pairs[:3]:
            if done:
                break
            for _unused in (0,):
                for _unused2 in (0,):
                    path = astar(grids["track"], layer, code, start[:2], goal[:2])
                    if path is None:
                        continue
                    for end in (start, goal):
                        if len(end) == 4:
                            add_via(board, code, end[0], end[1])
                            for grid, extra in ((all_grids[key], grid_extras[key]) for key in grid_extras):
                                for copper in (pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu):
                                    grid.add_segment(copper, code, end[:2], end[:2], VIA_DIAMETER, extra)
                            for a, b in zip(end[3], end[3][1:]):
                                add_track(board, code, pcbnew.F_Cu, a, b, 0.15)
                                for grid, extra in ((all_grids[key], grid_extras[key]) for key in grid_extras):
                                    grid.add_segment(pcbnew.F_Cu, code, a, b, 0.15, extra)
                    coordinates = [(grids["track"].x0 + i * GRID, grids["track"].y0 + j * GRID) for j, i in simplify(path)]
                    coordinates[0] = start[:2]
                    coordinates[-1] = goal[:2]
                    for a, b in zip(coordinates, coordinates[1:]):
                        add_track(board, code, layer, a, b, width)
                        for grid, extra in ((all_grids[key], grid_extras[key]) for key in grid_extras):
                            grid.add_segment(layer, code, a, b, width, extra)
                    done = True
                    routed += 1
                    print("routed", net_name, "on", board.GetLayerName(layer))
                    break
                if done:
                    break
            if done:
                break
        if not done:
            failed += 1
            print("no path for", net_name, first["description"], "|", second["description"])
    pcbnew.SaveBoard(str(board_file), board)
    print(f"routed {routed}, failed {failed}")


if __name__ == "__main__":
    main()
