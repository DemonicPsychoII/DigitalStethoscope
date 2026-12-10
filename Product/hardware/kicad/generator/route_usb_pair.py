"""Routes USB D+ and D- from the USBLC6 (U2) to the 22 ohm resistors at the module as a coupled pair on
the top layer, over the unbroken GND plane on In1.

Run with KiCad's Python:  "<KiCad 9>/bin/python.exe" route_usb_pair.py
The ESP32-S3 USB runs at full speed, 12 Mbit/s, whose edges need no controlled impedance on a run of
this length: the pair runs as a short, length-matched, coupled pair, 0.2 mm wide with a 0.2 mm gap, over
the ground plane on In1. The router
finds one centre line on F.Cu for a band as wide as both tracks and the gap, straightened to the fewest
pieces along 0, 45 and 90 degrees in line of sight; D+ and D- are its two offsets, so they stay coupled along the whole run and need no
via. Short fan-outs join the band to the U2 pins and to the resistor pads. The existing copper of both nets
between U2 and the resistors is removed first; the junction from the connector to U2 stays.
"""

from __future__ import annotations

import json
import math
import pathlib
import sys

import numpy as np
import pcbnew

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import board as board_builder  # noqa: E402
import repair_routes  # noqa: E402

WIDTH = 0.2
GAP = 0.20
PITCH = WIDTH + GAP
BAND = 2 * WIDTH + GAP
POSITIVE, NEGATIVE = "USB_DATA_PLUS", "USB_DATA_MINUS"
BAND_ENTRY = (12.6, 23.5)  # centre of the band where the 45-degree fan-in from the U2 pins ends, (u, v)
START = (14.0, 23.5)       # the band runs straight from BAND_ENTRY to START, then the router takes over
END = (88.0, 26.9)         # the router ends here; the band runs straight on to BAND_EXIT
BAND_EXIT = (89.3, 26.9)   # centre of the band where the 45-degree fan-out to the resistor pads begins
JUNCTION_END_U = 11.6      # just past the module-side pins of U2: copper of the pair left of it belongs to the connector junction
# Areas the band keeps clear, (u0, v0, u1, v1): room for the via below the VBAT pin of the charger U3,
# whose neighbours VSYS and CHARGE_LED_CATHODE leave its pin no other way out; and the switching loops of
# the converter U5 with C5, C6, L1, their ground vias and the VSYS via beyond C5, which the band must not
# split.
KEEP_OUT = [(15.3, 25.5, 17.0, 26.3), (27.9, 24.9, 34.3, 31.9)]
SEARCH_AHEAD = 400         # raster cells the straightening looks past its last clear reach


def uv_to_xy(point):
    return board_builder.ORIGIN_X + point[0], board_builder.ORIGIN_Y - point[1]


def offset_polyline(points, distance):
    """Parallel polyline at a signed distance to the left of the travel direction (u, v frame)."""
    lines = []
    for (u1, v1), (u2, v2) in zip(points, points[1:]):
        length = math.hypot(u2 - u1, v2 - v1)
        normal = (-(v2 - v1) / length, (u2 - u1) / length)
        lines.append(((u1 + normal[0] * distance, v1 + normal[1] * distance), (u2 + normal[0] * distance, v2 + normal[1] * distance)))
    result = [lines[0][0]]
    for (a1, a2), (b1, b2) in zip(lines, lines[1:]):
        da = (a2[0] - a1[0], a2[1] - a1[1])
        db = (b2[0] - b1[0], b2[1] - b1[1])
        cross = da[0] * db[1] - da[1] * db[0]
        if abs(cross) < 1e-9:
            result.append(a2)
            continue
        t = ((b1[0] - a1[0]) * db[1] - (b1[1] - a1[1]) * db[0]) / cross
        result.append((a1[0] + t * da[0], a1[1] + t * da[1]))
    result.append(lines[-1][1])
    return result


def clear_line(a, b, blocked):
    """True if the straight line between two raster cells crosses only free cells."""
    steps = int(max(abs(b[0] - a[0]), abs(b[1] - a[1])) * 2) + 1
    for k in range(steps + 1):
        j = int(round(a[0] + (b[0] - a[0]) * k / steps))
        i = int(round(a[1] + (b[1] - a[1]) * k / steps))
        if blocked[j, i]:
            return False
    return True


def octilinear_corner(a, b, diagonal_first):
    """Corner of the two-piece path from cell a to cell b that runs only along 0, 45 and 90 degrees."""
    dj, di = b[0] - a[0], b[1] - a[1]
    diagonal = min(abs(dj), abs(di))
    sign_j, sign_i = (dj > 0) - (dj < 0), (di > 0) - (di < 0)
    if diagonal_first:
        return a[0] + sign_j * diagonal, a[1] + sign_i * diagonal
    return b[0] - sign_j * diagonal, b[1] - sign_i * diagonal


def octilinear_pull(cells, blocked):
    """Replaces the stair-stepped raster path by the fewest pieces along 0, 45 and 90 degrees in clear line
    of sight: each step reaches as far along the path as a straight piece or a two-piece bend allows."""
    result = [cells[0]]
    index = 0
    while index < len(cells) - 1:
        best = (index + 1, None)
        for reach in range(index + 1, len(cells)):
            if reach - best[0] > SEARCH_AHEAD:
                break
            a, b = cells[index], cells[reach]
            for diagonal_first in (True, False):
                corner = octilinear_corner(a, b, diagonal_first)
                if clear_line(a, corner, blocked) and clear_line(corner, b, blocked):
                    best = (reach, corner)
                    break
        reach, corner = best
        if corner is not None and corner != cells[index] and corner != cells[reach]:
            result.append(corner)
        result.append(cells[reach])
        index = reach
    return repair_routes.simplify(result)


def main():
    board_file = board_builder.BOARD_FILE
    board = pcbnew.LoadBoard(str(board_file))
    nets = {POSITIVE, NEGATIVE}
    uuids = {track.m_Uuid.AsString() for track in board.GetTracks()
             if track.GetNetname() in nets and max(pcbnew.ToMM(track.GetStart().x), pcbnew.ToMM(track.GetEnd().x))
             > board_builder.ORIGIN_X + JUNCTION_END_U}
    del board
    print(f"removed {repair_routes.remove_by_uuid(board_file, uuids)} tracks and vias of the pair")
    board = pcbnew.LoadBoard(str(board_file))
    outline = board.GetBoardEdgesBoundingBox()
    window = repair_routes.Window(pcbnew.ToMM(outline.GetLeft()), pcbnew.ToMM(outline.GetTop()),
                                  pcbnew.ToMM(outline.GetRight()), pcbnew.ToMM(outline.GetBottom()))
    blocked, via_blocked = repair_routes.obstacle_maps(board, window, -2, BAND, include_tracks=False, include_vias=False)
    blocked[1][:] = True
    blocked[2][:] = True
    via_blocked[:] = True
    reach = BAND / 2 + repair_routes.CLEARANCE
    for u0, v0, u1, v1 in KEEP_OUT:
        (x0, y1), (x1, y0) = uv_to_xy((u0 - reach, v0 - reach)), uv_to_xy((u1 + reach, v1 + reach))
        rows = slice(int((y0 - window.y0) / repair_routes.GRID), int((y1 - window.y0) / repair_routes.GRID) + 2)
        columns = slice(int((x0 - window.x0) / repair_routes.GRID), int((x1 - window.x0) / repair_routes.GRID) + 2)
        blocked[0][rows, columns] = True
    sources = [np.zeros_like(blocked[0]) for _ in blocked]
    targets = [np.zeros_like(blocked[0]) for _ in blocked]
    for cells, point in ((sources, START), (targets, END)):
        x, y = uv_to_xy(point)
        j, i = int(round((y - window.y0) / repair_routes.GRID)), int(round((x - window.x0) / repair_routes.GRID))
        cells[0][j, i] = True
        if blocked[0][j, i]:
            raise SystemExit(f"band end {point} lies on an obstacle")
    path = repair_routes.astar(window, blocked, via_blocked, sources, targets)
    if not path:
        raise SystemExit("no path for the pair on F.Cu")
    cells = octilinear_pull([(state[1], state[2]) for state in path], blocked[0])
    centre = [window.centre(j, i) for j, i in cells]
    centre_uv = [(x - board_builder.ORIGIN_X, board_builder.ORIGIN_Y - y) for x, y in centre]
    centre_uv[0], centre_uv[-1] = START, END
    centre_uv = [BAND_ENTRY] + centre_uv + [BAND_EXIT]
    # D- runs on the left of the travel direction (towards +v), D+ on the right: the order of the
    # USBLC6 pins 6 (D-) and 4 (D+) and of the resistors R15 (D-) above R16 (D+).
    positive = offset_polyline(centre_uv, -PITCH / 2)
    negative = offset_polyline(centre_uv, PITCH / 2)
    pads = {}
    for footprint in board.GetFootprints():
        for pad in footprint.Pads():
            if pad.GetNetname() in nets and footprint.GetReference() in ("U2", "R15", "R16"):
                u = pcbnew.ToMM(pad.GetPosition().x) - board_builder.ORIGIN_X
                v = board_builder.ORIGIN_Y - pcbnew.ToMM(pad.GetPosition().y)
                pads[(footprint.GetReference(), pad.GetNumber())] = (u, v)
    def fan(pin, band_point, sense):
        """Pin -> short straight piece -> 45-degree run onto the band point (sense +1 leaves the pin)."""
        du = band_point[1] - pin[1]
        corner = (band_point[0] - sense * abs(du), pin[1])
        return [pin, corner, band_point] if sense > 0 else [band_point, corner, pin]

    fan_out = {
        POSITIVE: fan(pads[("U2", "4")], positive[0], 1)[:-1] + positive + fan(pads[("R16", "1")], positive[-1], -1)[1:],
        NEGATIVE: fan(pads[("U2", "6")], negative[0], 1)[:-1] + negative + fan(pads[("R15", "1")], negative[-1], -1)[1:],
    }
    length = {}
    for name, points in fan_out.items():
        code = board.FindNet(name).GetNetCode()
        total = 0.0
        for a, b in zip(points, points[1:]):
            repair_routes.add_track(board, code, pcbnew.F_Cu, uv_to_xy(a), uv_to_xy(b), WIDTH)
            total += math.dist(a, b)
        length[name] = total
    # Tracks and vias of other nets that the band crosses give way: their UUIDs are removed and the nets are
    # joined again by repair_routes.py, mostly on the inner layers.
    band = pcbnew.SHAPE_POLY_SET()
    for name in fan_out:
        for track in board.GetTracks():
            if track.GetNetname() == name and not repair_routes.is_via(track):
                track.TransformShapeToPolygon(band, pcbnew.F_Cu, pcbnew.FromMM(0.15), pcbnew.FromMM(0.005), pcbnew.ERROR_OUTSIDE)
    crossing = set()
    displaced = set()
    for track in board.GetTracks():
        if track.GetNetname() in fan_out or not track.IsOnLayer(pcbnew.F_Cu):
            continue
        if band.Collide(track.GetEffectiveShape(pcbnew.F_Cu), 0):
            crossing.add(track.m_Uuid.AsString())
            displaced.add(track.GetNetname())
    pcbnew.SaveBoard(str(board_file), board)
    del board
    repair_routes.remove_by_uuid(board_file, crossing)
    (pathlib.Path(__file__).resolve().parent / "repairs" / "06-usb-pair-displaced.json").write_text(
        json.dumps([{"nets": sorted(displaced)}], indent=1) + "\n", encoding="utf-8")
    print(f"{len(crossing)} crossing tracks of {len(displaced)} nets removed: {' '.join(sorted(displaced))}")
    print(f"pair routed on F.Cu: {len(centre_uv) - 1} segments; D+ {length[POSITIVE]:.1f} mm, D- {length[NEGATIVE]:.1f} mm "
          f"from U2 to the resistors")


if __name__ == "__main__":
    main()
