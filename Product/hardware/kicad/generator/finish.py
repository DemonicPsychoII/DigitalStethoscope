"""Adds the copper pours and the ground stitching vias after routing, fills all zones and writes the stack-up.

Run with KiCad's Python:  "<KiCad 9>/bin/python.exe" finish.py
GND pours on the top and bottom layers fill the space the tracks leave; the planes come from board.py.
Track pieces that end in nothing once the pours are filled are deleted afterwards.
Ground vias follow the board edge every 2.5 mm, 0.9 mm inside the outline, wherever they keep
clearance to every other net. Every piece of the top and bottom GND pours that holds no ground via
or through-hole ground pad gets a via to the In1 ground plane, as near to its centre as clearance allows.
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

BOARD_FILE = board_builder.BOARD_FILE
STITCH_PITCH = 2.5
STITCH_INSET = 0.9
PAD_GAP = 0.05  # a stitching via keeps off every surface-mount pad, its own net's too, so no solder wicks into it
HOLE_TO_HOLE = 0.25  # JLCPCB's minimum spacing between drilled holes, also to holes of its own net


def smd_pad_shapes(board):
    return [(pad, layer) for footprint in board.GetFootprints() for pad in footprint.Pads()
            if pad.GetAttribute() == pcbnew.PAD_ATTRIB_SMD for layer in (pcbnew.F_Cu, pcbnew.B_Cu) if pad.IsOnLayer(layer)]


def touches_pad(pads, x, y):
    """True where a via at (x, y) in board millimetres would touch a surface-mount pad."""
    circle = pcbnew.SHAPE_CIRCLE(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)),
                                 pcbnew.FromMM(repair_routes.VIA_DIAMETER / 2 + PAD_GAP))
    return any(pad.GetEffectiveShape(layer).Collide(circle, 0) for pad, layer in pads)


def drilled_holes(board):
    return [pad.GetEffectiveHoleShape() for footprint in board.GetFootprints() for pad in footprint.Pads() if pad.HasHole()]


def touches_hole(holes, x, y):
    """True where the drill of a via at (x, y) in board millimetres would come within HOLE_TO_HOLE of a pad's hole."""
    circle = pcbnew.SHAPE_CIRCLE(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)),
                                 pcbnew.FromMM(repair_routes.VIA_DRILL / 2))
    return any(hole.Collide(circle, pcbnew.FromMM(HOLE_TO_HOLE)) for hole in holes)


def outline_points(board):
    outline = pcbnew.SHAPE_POLY_SET()
    board.GetBoardPolygonOutlines(outline)
    chain = outline.Outline(0)
    return [(pcbnew.ToMM(chain.CPoint(k).x), pcbnew.ToMM(chain.CPoint(k).y)) for k in range(chain.PointCount())]


def stitch_sites(points):
    sites = []
    count = len(points)
    area = sum(points[k][0] * points[(k + 1) % count][1] - points[(k + 1) % count][0] * points[k][1] for k in range(count))
    sign = 1 if area > 0 else -1
    carry = 0.0
    for k in range(count):
        (x1, y1), (x2, y2) = points[k], points[(k + 1) % count]
        length = math.hypot(x2 - x1, y2 - y1)
        if length < 1e-6:
            continue
        nx, ny = -(y2 - y1) / length * sign, (x2 - x1) / length * sign
        position = carry
        while position < length:
            t = position / length
            sites.append((x1 + t * (x2 - x1) + nx * STITCH_INSET, y1 + t * (y2 - y1) + ny * STITCH_INSET))
            position += STITCH_PITCH
        carry = position - length
    return sites


def stitch_islands(board):
    """Adds a GND via to each filled piece of the outer GND pours that has no via or through-hole
    GND pad of its own, so that the piece reaches the In1 plane. The zones must be filled."""
    import numpy as np

    gnd = board.FindNet("GND").GetNetCode()
    pads = smd_pad_shapes(board)
    holes = drilled_holes(board)
    anchors = [item.GetPosition() for item in board.GetTracks() if repair_routes.is_via(item) and item.GetNetCode() == gnd]
    anchors += [pad.GetPosition() for footprint in board.GetFootprints() for pad in footprint.Pads()
                if pad.GetNetCode() == gnd and pad.HasHole()]
    placed = 0
    for zone in board.Zones():
        if zone.GetIsRuleArea() or zone.GetNetCode() != gnd:
            continue
        for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
            if not zone.GetLayerSet().Contains(layer):
                continue
            fill = zone.GetFilledPolysList(layer)
            for index in range(fill.OutlineCount()):
                piece = pcbnew.SHAPE_POLY_SET()
                piece.AddOutline(fill.Outline(index))
                for hole in range(fill.HoleCount(index)):
                    piece.AddHole(fill.Hole(index, hole))
                if any(piece.Contains(anchor) for anchor in anchors):
                    continue
                core = pcbnew.SHAPE_POLY_SET(piece)
                core.Deflate(pcbnew.FromMM(repair_routes.VIA_DIAMETER / 2 + 0.01), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS,
                             pcbnew.FromMM(0.005))
                if core.OutlineCount() == 0:
                    continue
                bounds = piece.BBox()
                window = repair_routes.Window(pcbnew.ToMM(bounds.GetLeft()), pcbnew.ToMM(bounds.GetTop()),
                                              pcbnew.ToMM(bounds.GetRight()), pcbnew.ToMM(bounds.GetBottom()))
                _, via_blocked = repair_routes.obstacle_maps(board, window, gnd, 0.15)
                centre = bounds.Centre()
                best = None
                for j, i in zip(*np.nonzero(~via_blocked)):
                    x, y = (float(value) for value in window.centre(j, i))
                    point = pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))
                    if not core.Contains(point):
                        continue
                    distance = math.hypot(x - pcbnew.ToMM(centre.x), y - pcbnew.ToMM(centre.y))
                    if (best is None or distance < best[0]) and not touches_pad(pads, x, y) and not touches_hole(holes, x, y):
                        best = (distance, x, y)
                if best is None:
                    continue
                repair_routes.add_via(board, gnd, best[1], best[2])
                anchors.append(pcbnew.VECTOR2I(pcbnew.FromMM(best[1]), pcbnew.FromMM(best[2])))
                placed += 1
    return placed


def refresh_models(board):
    """Copies the 3D model references of the library footprints into the placed footprints."""
    for footprint in board.GetFootprints():
        library = pcbnew.FootprintLoad(board_builder.PRETTY, footprint.GetFPID().GetLibItemName().wx_str())
        if library is None:
            continue
        footprint.Models().clear()
        for model in library.Models():
            footprint.Models().push_back(model)


def dangling_items(board_file):
    """UUIDs of the tracks and vias that KiCad's DRC reports as dangling, and of tracks shorter than 0.01 mm."""
    import json
    import subprocess

    cli = pathlib.Path(sys.executable).parent / "kicad-cli.exe"
    report_file = board_file.with_suffix(".dangling.json")
    subprocess.run([str(cli), "pcb", "drc", "--format", "json", "-o", str(report_file), str(board_file)], capture_output=True)
    report = json.loads(report_file.read_text(encoding="utf-8"))
    report_file.unlink(missing_ok=True)
    uuids = [item["uuid"] for violation in report["violations"] if violation["type"] in ("track_dangling", "via_dangling")
             for item in violation["items"]]
    # A track of almost zero length joins nothing, but it makes the via or spur it touches look connected.
    board = pcbnew.LoadBoard(str(board_file))
    uuids += [track.m_Uuid.AsString() for track in board.GetTracks()
              if track.Type() != pcbnew.PCB_VIA_T and track.GetLength() < pcbnew.FromMM(0.01)]
    del board
    return uuids


def remove_dangling(board_file):
    """Deletes the dangling tracks and vias the routing left behind. KiCad's dangling check only
    compares anchors, so it also reports a piece that another track meets in the middle; a candidate
    is therefore deleted only if its net keeps the same number of copper islands without it."""
    removed = 0
    for _ in range(20):
        candidates = set(dangling_items(board_file))
        if not candidates:
            break
        board = pcbnew.LoadBoard(str(board_file))
        by_net = {}
        for item in board.GetTracks():
            if item.m_Uuid.AsString() in candidates:
                by_net.setdefault(item.GetNetCode(), []).append(item.m_Uuid.AsString())
        detached = set()
        for net_code, uuids in by_net.items():
            plane = board.FindNet("GND").GetNetCode() == net_code
            excluded = set()
            baseline = len(repair_routes.islands(board, net_code, plane))
            for uuid in uuids:
                if len(repair_routes.islands(board, net_code, plane, excluded | {uuid})) <= baseline:
                    excluded.add(uuid)
            detached |= excluded
        del board
        if not detached:
            break
        removed += repair_routes.remove_by_uuid(board_file, detached)
    return removed


def remove_spurs(board_file):
    """Deletes dead-end copper: a track or via whose copper touches at most one other item of its net
    (track, via, pad or filled zone). Such a spur carries no current; KiCad's anchor-based check misses
    it when it ends in a via with a short stub. Each removal must keep the net's number of islands."""
    removed = 0
    for _ in range(20):
        board = pcbnew.LoadBoard(str(board_file))
        layers = tuple(board_builder.ALL_COPPER)
        items_by_net = {}
        for track in board.GetTracks():
            items_by_net.setdefault(track.GetNetCode(), []).append(track)
        pads_by_net = {}
        for footprint in board.GetFootprints():
            for pad in footprint.Pads():
                pads_by_net.setdefault(pad.GetNetCode(), []).append(pad)
        zones_by_net = {}
        for zone in board.Zones():
            if not zone.GetIsRuleArea():
                zones_by_net.setdefault(zone.GetNetCode(), []).append(zone)
        spurs = set()
        for net_code, items in items_by_net.items():
            if net_code <= 0:
                continue
            others = items + pads_by_net.get(net_code, [])
            for item in items:
                touches = 0
                for layer in layers:
                    if not item.IsOnLayer(layer):
                        continue
                    shape = item.GetEffectiveShape(layer)
                    box = item.GetBoundingBox()
                    for other in others:
                        if other is item or not other.IsOnLayer(layer) or not box.Intersects(other.GetBoundingBox()):
                            continue
                        if shape.Collide(other.GetEffectiveShape(layer), 0):
                            touches += 1
                    for zone in zones_by_net.get(net_code, []):
                        if zone.IsOnLayer(layer) and zone.HasFilledPolysForLayer(layer):
                            fill = zone.GetFilledPolysList(layer)
                            if fill.Collide(shape, 0):
                                touches += 1
                if touches <= 1:
                    spurs.add((net_code, item.m_Uuid.AsString()))
        detached = set()
        for net_code in {net for net, _ in spurs}:
            plane = board.FindNet("GND").GetNetCode() == net_code
            baseline = len(repair_routes.islands(board, net_code, plane))
            excluded = set()
            for _, uuid in sorted(spur for spur in spurs if spur[0] == net_code):
                if len(repair_routes.islands(board, net_code, plane, excluded | {uuid})) <= baseline:
                    excluded.add(uuid)
            detached |= excluded
        del board
        if not detached:
            break
        removed += repair_routes.remove_by_uuid(board_file, detached)
    return removed


def clean_dangling(board_file):
    """Alternates deleting dangling copper and spurs and trimming overhangs until nothing changes."""
    total = 0
    for _ in range(6):
        changed = remove_dangling(board_file) + remove_spurs(board_file) + trim_overhangs(board_file)
        total += changed
        if not changed:
            break
    return total


def trim_overhangs(board_file):
    """Shortens the dangling tracks that carry a junction in their middle: the open end moves back
    to the junction nearest to it. A track end that only overlaps the copper of another track moves
    onto that track's centre line (at most 0.15 mm). Each change must keep the net's number of
    copper islands."""
    candidates = set(dangling_items(board_file))
    if not candidates:
        return 0
    board = pcbnew.LoadBoard(str(board_file))
    pads = [pad for footprint in board.GetFootprints() for pad in footprint.Pads()]
    tracks = list(board.GetTracks())
    trimmed = 0
    for track in tracks:
        if track.m_Uuid.AsString() not in candidates or track.Type() == pcbnew.PCB_VIA_T:
            continue
        net_code, layer = track.GetNetCode(), track.GetLayer()
        same = [other for other in tracks if other is not track and other.GetNetCode() == net_code and other.IsOnLayer(layer)]
        own_pads = [pad for pad in pads if pad.GetNetCode() == net_code and pad.IsOnLayer(layer)]

        def covered(point):
            return any(other.HitTest(point, 0) for other in same) or any(pad.HitTest(point, 0, layer) for pad in own_pads)

        start, end = track.GetStart(), track.GetEnd()
        snapped = False
        for use_start, point in ((True, start), (False, end)):
            if covered(point):
                continue
            for other in same:
                if other.Type() == pcbnew.PCB_VIA_T:
                    continue
                projected = pcbnew.SEG(other.GetStart(), other.GetEnd()).NearestPoint(point)
                reach = (track.GetWidth() + other.GetWidth()) // 2
                if 0 < (projected - point).EuclideanNorm() <= min(reach, pcbnew.FromMM(0.15)):
                    plane = board.FindNet("GND").GetNetCode() == net_code
                    baseline = len(repair_routes.islands(board, net_code, plane))
                    (track.SetStart if use_start else track.SetEnd)(projected)
                    if len(repair_routes.islands(board, net_code, plane)) > baseline:
                        (track.SetStart if use_start else track.SetEnd)(point)
                    else:
                        trimmed += 1
                        snapped = True
                        break
        if snapped or covered(start) == covered(end):
            continue
        open_end, fixed_end = (start, end) if not covered(start) else (end, start)
        centre_line = pcbnew.SEG(start, end)
        anchors = []
        for other in same:
            if other.Type() == pcbnew.PCB_VIA_T:
                if track.HitTest(other.GetPosition(), 0):
                    anchors.append((other.GetPosition(), None, None))
                continue
            for use_start, point in ((True, other.GetStart()), (False, other.GetEnd())):
                projected = centre_line.NearestPoint(point)
                if (projected - point).EuclideanNorm() <= (track.GetWidth() + other.GetWidth()) // 2:
                    anchors.append((projected, other, use_start))
        anchors = [anchor for anchor in anchors if (anchor[0] - fixed_end).EuclideanNorm() > pcbnew.FromMM(0.01)
                   and (anchor[0] - open_end).EuclideanNorm() > pcbnew.FromMM(0.001)]
        if not anchors:
            continue
        plane = board.FindNet("GND").GetNetCode() == net_code
        baseline = len(repair_routes.islands(board, net_code, plane))
        nearest, other, use_start = min(anchors, key=lambda anchor: (anchor[0] - open_end).EuclideanNorm())
        set_open = track.SetStart if open_end == start else track.SetEnd
        set_open(nearest)
        other_point = None
        if other is not None:
            other_point = other.GetStart() if use_start else other.GetEnd()
            (other.SetStart if use_start else other.SetEnd)(nearest)
        if len(repair_routes.islands(board, net_code, plane)) > baseline:
            set_open(open_end)
            if other is not None:
                (other.SetStart if use_start else other.SetEnd)(other_point)
        else:
            trimmed += 1
    pcbnew.SaveBoard(str(board_file), board)
    return trimmed


def name_unconnected_pads(board):
    """Gives each unused pad the net the schematic gives its pin, unconnected-(...), so the board and
    the schematic agree in the DRC parity check."""
    import re
    import subprocess
    import tempfile

    cli = pathlib.Path(sys.executable).parent / "kicad-cli.exe"
    netlist = pathlib.Path(tempfile.mkdtemp()) / "netlist.net"
    subprocess.run([str(cli), "sch", "export", "netlist", "-o", str(netlist),
                    str(board_builder.PROJECT / f"{board_builder.NAME}.kicad_sch")], check=True, capture_output=True)
    text = netlist.read_text(encoding="utf-8")
    named = 0
    pattern = r'\(net \(code "\d+"\) \(name "(unconnected-[^"]+)"\)[^\n]*\n\s*\(node \(ref "([^"]+)"\) \(pin "([^"]+)"\)'
    for name, reference, pin in re.findall(pattern, text):
        footprint = board.FindFootprintByReference(reference)
        if footprint is None:
            continue
        for pad in footprint.Pads():
            if pad.GetNumber() == pin and pad.GetNetCode() == 0:
                pad.SetNet(board_builder.net_item(board, name))
                named += 1
    return named


def main():
    board = pcbnew.LoadBoard(str(BOARD_FILE))
    title_block = board.GetTitleBlock()
    title_block.SetTitle(board_builder.design.BOARD_NAME)
    title_block.SetRevision(board_builder.design.REVISION)
    print(f"{name_unconnected_pads(board)} unused pads named as in the schematic")
    refresh_models(board)
    poured = {(zone.GetNetname(), zone.GetFirstLayer()) for zone in board.Zones() if not zone.GetIsRuleArea()}
    for net, layer in (("GND", pcbnew.F_Cu), ("GND", pcbnew.B_Cu)):
        if (net, layer) not in poured:
            board_builder.copper_zone(board, net, layer)
    if ("3V3", board_builder.POWER_LAYER) not in poured:
        board_builder.supply_planes(board)
    gnd = board.FindNet("GND").GetNetCode()
    grid = complete_routes.build_grid(board, complete_routes.VIA_DIAMETER / 2 + 0.2)
    placed = 0
    avoid = [(pcbnew.ToMM(item.GetPosition().x), pcbnew.ToMM(item.GetPosition().y), 0.9) for item in board.GetTracks() if isinstance(item, pcbnew.PCB_VIA)]
    avoid += [(pcbnew.ToMM(footprint.GetPosition().x), pcbnew.ToMM(footprint.GetPosition().y), 2.0)
              for footprint in board.GetFootprints() if footprint.GetReference().startswith("FID")]
    sites = list(stitch_sites(outline_points(board)))
    # A ring of ground vias around the converter and around the DAC ties the top and bottom pours to In1
    # next to their return currents.
    for reference in ("U5", "U7"):
        centre = board.FindFootprintByReference(reference).GetPosition()
        for radius in (3.5, 4.5):
            count = int(2 * math.pi * radius / 1.2)
            for index in range(count):
                angle = 2 * math.pi * index / count
                sites.append((pcbnew.ToMM(centre.x) + radius * math.cos(angle), pcbnew.ToMM(centre.y) + radius * math.sin(angle)))
    pads = smd_pad_shapes(board)
    holes = drilled_holes(board)
    for x, y in sites:
        if complete_routes.via_blocked({"via": grid}, gnd, x, y) or touches_pad(pads, x, y) or touches_hole(holes, x, y):
            continue
        if any(math.hypot(x - ax, y - ay) < distance for ax, ay, distance in avoid):
            continue
        avoid.append((x, y, 0.9))
        complete_routes.add_via(board, gnd, x, y)
        for layer in board_builder.SIGNAL_LAYERS:
            grid.add_segment(layer, gnd, (x, y), (x, y), complete_routes.VIA_DIAMETER, complete_routes.VIA_DIAMETER / 2 + 0.2)
        placed += 1
    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())
    placed += stitch_islands(board)
    filler.Fill(board.Zones())
    pcbnew.SaveBoard(str(BOARD_FILE), board)
    del board
    removed = clean_dangling(BOARD_FILE)
    board = pcbnew.LoadBoard(str(BOARD_FILE))
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(str(BOARD_FILE), board)
    del board
    board_builder.write_stackup(BOARD_FILE)
    print(f"{placed} stitching vias, {removed} dangling tracks and vias removed")


if __name__ == "__main__":
    main()
