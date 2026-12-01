"""Adds the copper pours and the ground stitching vias after routing, then fills all zones.

Run with KiCad's Python:  "<KiCad 9>/bin/python.exe" finish.py
GND pours on the top and bottom layers and a 3V3 pour on In2 fill the space the tracks leave.
Track pieces that end in nothing once the pours are filled are deleted afterwards.
Ground vias follow the board edge every 2.5 mm, 0.9 mm inside the outline, wherever they keep
clearance to every other net.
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
    """UUIDs of the tracks and vias that KiCad's DRC reports as dangling."""
    import json
    import subprocess

    cli = pathlib.Path(sys.executable).parent / "kicad-cli.exe"
    report_file = board_file.with_suffix(".dangling.json")
    subprocess.run([str(cli), "pcb", "drc", "--format", "json", "-o", str(report_file), str(board_file)], capture_output=True)
    report = json.loads(report_file.read_text(encoding="utf-8"))
    report_file.unlink(missing_ok=True)
    return [item["uuid"] for violation in report["violations"] if violation["type"] in ("track_dangling", "via_dangling")
            for item in violation["items"]]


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
    return removed + trim_overhangs(board_file)


def trim_overhangs(board_file):
    """Shortens the dangling tracks that carry a junction in their middle: the open end moves back
    to the junction nearest to it, if the net keeps its number of copper islands."""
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
        if covered(start) == covered(end):
            continue
        open_end, fixed_end = (start, end) if not covered(start) else (end, start)
        anchors = [point for other in same
                   for point in ([other.GetPosition()] if other.Type() == pcbnew.PCB_VIA_T else [other.GetStart(), other.GetEnd()])
                   if track.HitTest(point, 0)]
        anchors = [point for point in anchors if (point - fixed_end).EuclideanNorm() > pcbnew.FromMM(0.01)
                   and (point - open_end).EuclideanNorm() > pcbnew.FromMM(0.001)]
        if not anchors:
            continue
        plane = board.FindNet("GND").GetNetCode() == net_code
        baseline = len(repair_routes.islands(board, net_code, plane))
        nearest = min(anchors, key=lambda point: (point - open_end).EuclideanNorm())
        set_open = track.SetStart if open_end == start else track.SetEnd
        set_open(nearest)
        if len(repair_routes.islands(board, net_code, plane)) > baseline:
            set_open(open_end)
        else:
            trimmed += 1
    pcbnew.SaveBoard(str(board_file), board)
    return trimmed


def main():
    board = pcbnew.LoadBoard(str(BOARD_FILE))
    refresh_models(board)
    for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
        board_builder.copper_zone(board, "GND", layer)
    board_builder.copper_zone(board, "3V3", pcbnew.In2_Cu)
    gnd = board.FindNet("GND").GetNetCode()
    grid = complete_routes.build_grid(board, complete_routes.VIA_DIAMETER / 2 + 0.2)
    placed = 0
    avoid = [(pcbnew.ToMM(item.GetPosition().x), pcbnew.ToMM(item.GetPosition().y), 0.9) for item in board.GetTracks() if isinstance(item, pcbnew.PCB_VIA)]
    avoid += [(pcbnew.ToMM(footprint.GetPosition().x), pcbnew.ToMM(footprint.GetPosition().y), 2.0)
              for footprint in board.GetFootprints() if footprint.GetReference().startswith("FID")]
    for x, y in stitch_sites(outline_points(board)):
        if complete_routes.via_blocked({"via": grid}, gnd, x, y):
            continue
        if any(math.hypot(x - ax, y - ay) < distance for ax, ay, distance in avoid):
            continue
        avoid.append((x, y, 0.9))
        complete_routes.add_via(board, gnd, x, y)
        for layer in (pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu):
            grid.add_segment(layer, gnd, (x, y), (x, y), complete_routes.VIA_DIAMETER, complete_routes.VIA_DIAMETER / 2 + 0.2)
        placed += 1
    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())
    pcbnew.SaveBoard(str(BOARD_FILE), board)
    del board
    removed = remove_dangling(BOARD_FILE)
    board = pcbnew.LoadBoard(str(BOARD_FILE))
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(str(BOARD_FILE), board)
    print(f"{placed} stitching vias, {removed} dangling tracks and vias removed")


if __name__ == "__main__":
    main()
