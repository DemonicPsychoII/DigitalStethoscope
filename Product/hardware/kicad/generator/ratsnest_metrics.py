"""Measures how routable a placement is: ratsnest length, crossings and pin density of the board.

Run with KiCad's Python:  "<KiCad 9>/bin/python.exe" ratsnest_metrics.py [board.kicad_pcb] [--json file]

The ratsnest of a net is its minimum spanning tree over the pad centres. The plane nets (GND, 3V3 and
VSYS) reach their plane through a via beside each pad and are left out. A crossing is a pair of
ratsnest lines of two different nets that intersect away from their ends; every crossing costs a
layer change or a detour. The numbers are reported for the whole board and for each region of
REGIONS, a line counting for the region that holds its middle and a crossing for the region that
holds the intersection point.
"""

from __future__ import annotations

import itertools
import json
import math
import pathlib
import sys

import pcbnew

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import board as board_builder  # noqa: E402

PLANE_NETS = {"GND", "3V3", "VSYS"}
# (name, u0, v0, u1, v1) in board coordinates; the regions tile the board along u.
REGIONS = [
    ("rear: USB, charger, jack", 0.0, 0.0, 22.0, 36.0),
    ("converter and display pads", 22.0, 0.0, 36.0, 36.0),
    ("centre between the display screws", 36.0, 0.0, 62.0, 36.0),
    ("microphone and Start/Stop", 62.0, 0.0, 90.0, 36.0),
    ("module", 90.0, 0.0, 114.3, 36.0),
]
# The area where the autorouter left its open connections.
CONGESTED_CENTRE = ("congested centre u 45…72, v 11…24", 45.0, 11.0, 72.0, 24.0)
CELL_SIZE = 5.0


def board_coordinates(point):
    return (pcbnew.ToMM(point.x) - board_builder.ORIGIN_X, board_builder.ORIGIN_Y - pcbnew.ToMM(point.y))


def pads_by_net(board):
    nets = {}
    for footprint in board.GetFootprints():
        for pad in footprint.Pads():
            net = pad.GetNetname()
            if net:
                u, v = board_coordinates(pad.GetPosition())
                nets.setdefault(net, []).append((u, v, footprint.GetReference(), pad.GetNumber()))
    return nets


def spanning_tree(points):
    """Prim's algorithm; pads of one part that share a net and a position count once."""
    if len(points) < 2:
        return []
    connected = [points[0]]
    remaining = list(points[1:])
    edges = []
    while remaining:
        length, start, end = min(((math.dist(a[:2], b[:2]), a, b) for a in connected for b in remaining),
                                 key=lambda item: item[0])
        edges.append((start, end, length))
        connected.append(end)
        remaining.remove(end)
    return edges


def crossing_point(first, second):
    """Intersection of two segments strictly inside both, or None."""
    (ax, ay), (bx, by) = first
    (cx, cy), (dx, dy) = second
    denominator = (bx - ax) * (dy - cy) - (by - ay) * (dx - cx)
    if abs(denominator) < 1e-12:
        return None
    s = ((cx - ax) * (dy - cy) - (cy - ay) * (dx - cx)) / denominator
    t = ((cx - ax) * (by - ay) - (cy - ay) * (bx - ax)) / denominator
    margin = 1e-6
    if margin < s < 1 - margin and margin < t < 1 - margin:
        return (ax + s * (bx - ax), ay + s * (by - ay))
    return None


def inside(point, region):
    _name, u0, v0, u1, v1 = region
    return u0 <= point[0] < u1 and v0 <= point[1] < v1


def measure(board):
    nets = pads_by_net(board)
    lines = []
    for net, points in sorted(nets.items()):
        if net in PLANE_NETS:
            continue
        for start, end, length in spanning_tree(points):
            lines.append({"net": net, "start": start, "end": end, "length": length,
                          "middle": ((start[0] + end[0]) / 2, (start[1] + end[1]) / 2)})
    crossings = []
    for first, second in itertools.combinations(lines, 2):
        if first["net"] == second["net"]:
            continue
        point = crossing_point((first["start"][:2], first["end"][:2]), (second["start"][:2], second["end"][:2]))
        if point:
            crossings.append({"point": point, "nets": (first["net"], second["net"])})
    pads = [(u, v) for points in nets.values() for u, v, _reference, _number in points]
    signal_pads = [(u, v) for net, points in nets.items() if net not in PLANE_NETS for u, v, _r, _n in points]
    rows = []
    for region in REGIONS + [CONGESTED_CENTRE, ("whole board", 0.0, 0.0, board_builder.design.BOARD_LENGTH + 0.1,
                                                board_builder.design.BOARD_WIDTH + 0.1)]:
        area = (region[3] - region[1]) * (region[4] - region[2]) / 100
        region_lines = [line for line in lines if inside(line["middle"], region)]
        rows.append({
            "region": region[0],
            "pads": sum(inside(pad, region) for pad in pads),
            "signal_pads": sum(inside(pad, region) for pad in signal_pads),
            "pads_per_cm2": sum(inside(pad, region) for pad in pads) / area,
            "lines": len(region_lines),
            "length_mm": sum(line["length"] for line in region_lines),
            "crossings": sum(inside(crossing["point"], region) for crossing in crossings),
        })
    cells = {}
    for crossing in crossings:
        key = (int(crossing["point"][0] // CELL_SIZE), int(crossing["point"][1] // CELL_SIZE))
        cells[key] = cells.get(key, 0) + 1
    per_net = {}
    for crossing in crossings:
        for net in crossing["nets"]:
            per_net[net] = per_net.get(net, 0) + 1
    return {"rows": rows, "lines": lines, "crossings": crossings, "cells": cells, "per_net": per_net}


def report(result):
    print(f"{'region':38} {'pads':>5} {'signal':>6} {'pads/cm2':>8} {'lines':>5} {'length mm':>9} {'crossings':>9}")
    for row in result["rows"]:
        print(f"{row['region']:38} {row['pads']:5d} {row['signal_pads']:6d} {row['pads_per_cm2']:8.1f} {row['lines']:5d} "
              f"{row['length_mm']:9.1f} {row['crossings']:9d}")
    print(f"\ncrossings per {CELL_SIZE:.0f} mm cell (rows v from the top edge down, columns u from the rear):")
    columns = int(board_builder.design.BOARD_LENGTH // CELL_SIZE) + 1
    for row in reversed(range(int(board_builder.design.BOARD_WIDTH // CELL_SIZE) + 1)):
        print(f"v {row * CELL_SIZE:4.0f} " + " ".join(f"{result['cells'].get((column, row), 0):3d}" for column in range(columns)))
    print("u      " + " ".join(f"{column * CELL_SIZE:3.0f}" for column in range(columns)))
    worst = sorted(result["per_net"].items(), key=lambda item: -item[1])[:15]
    print("\nnets with the most crossings: " + ", ".join(f"{net} {count}" for net, count in worst))


def main():
    arguments = sys.argv[1:]
    target = None
    if "--json" in arguments:
        position = arguments.index("--json")
        target = arguments[position + 1]
        del arguments[position:position + 2]
    path = arguments[0] if arguments else str(board_builder.BOARD_FILE)
    result = measure(pcbnew.LoadBoard(path))
    report(result)
    if target:
        pathlib.Path(target).write_text(json.dumps({key: value for key, value in result.items() if key != "cells"},
                                                   indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
