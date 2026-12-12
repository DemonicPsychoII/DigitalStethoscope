"""Copper of a board release around given points, read from its Gerber files.

The copper of each layer is rebuilt from its graphic objects in file order, dark objects added and
clear objects removed, and measured as the distance from each point to the nearest copper.
"""

from __future__ import annotations

from pathlib import Path

import gerbonara.graphic_primitives as primitives
from gerbonara import GerberFile
from gerbonara.utils import MM
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

def copper_layer_names(layer_count: int) -> list[str]:
    """KiCad names of the copper layers of a board with ``layer_count`` layers, top to bottom."""
    return ["F_Cu"] + [f"In{index}_Cu" for index in range(1, layer_count - 1)] + ["B_Cu"]
ARC_SEGMENTS = 32


def arc_points(start, end, centre, clockwise: bool) -> list[tuple[float, float]]:
    import math

    start_angle = math.atan2(start[1] - centre[1], start[0] - centre[0])
    end_angle = math.atan2(end[1] - centre[1], end[0] - centre[0])
    radius = math.hypot(start[0] - centre[0], start[1] - centre[1])
    sweep = end_angle - start_angle
    if clockwise and sweep > 0:
        sweep -= 2 * math.pi
    if not clockwise and sweep < 0:
        sweep += 2 * math.pi
    if abs(sweep) < 1e-9:
        sweep = -2 * math.pi if clockwise else 2 * math.pi
    return [(centre[0] + radius * math.cos(start_angle + sweep * step / ARC_SEGMENTS), centre[1] + radius * math.sin(start_angle + sweep * step / ARC_SEGMENTS)) for step in range(ARC_SEGMENTS + 1)]


def geometry_of(primitive):
    if isinstance(primitive, primitives.Circle):
        return Point(primitive.x, primitive.y).buffer(primitive.r, ARC_SEGMENTS)
    if isinstance(primitive, primitives.Line):
        return LineString([(primitive.x1, primitive.y1), (primitive.x2, primitive.y2)]).buffer(primitive.width / 2, ARC_SEGMENTS)
    if isinstance(primitive, primitives.Arc):
        points = arc_points((primitive.x1, primitive.y1), (primitive.x2, primitive.y2), (primitive.cx, primitive.cy), primitive.clockwise)
        return LineString(points).buffer(primitive.width / 2, ARC_SEGMENTS)
    if isinstance(primitive, primitives.Rectangle):
        shape = box(-primitive.w / 2, -primitive.h / 2, primitive.w / 2, primitive.h / 2)
        shape = affinity.rotate(shape, primitive.rotation, origin=(0, 0), use_radians=True)
        return affinity.translate(shape, primitive.x, primitive.y)
    if isinstance(primitive, primitives.ArcPoly):
        outline = list(primitive.outline)
        centres = list(primitive.arc_centers or [])
        points = []
        for index, start in enumerate(outline):
            end = outline[(index + 1) % len(outline)]
            arc = centres[index] if index < len(centres) else None
            if arc:
                clockwise, centre = arc
                points += arc_points(start, end, centre, clockwise)[:-1]
            else:
                points.append(start)
        return Polygon(points).buffer(0) if len(points) >= 3 else None
    return None


def layer_copper(path: Path, window):
    copper = None
    for graphic in GerberFile.open(path).objects:
        for primitive in graphic.to_primitives(unit=MM):
            shape = geometry_of(primitive)
            if shape is None or shape.is_empty or not shape.intersects(window):
                continue
            shape = shape.intersection(window)
            if primitive.polarity_dark:
                copper = shape if copper is None else unary_union([copper, shape])
            elif copper is not None:
                copper = copper.difference(shape)
    return copper


def copper_distances(gerber_folder: Path, points: dict[str, tuple[float, float]], layer_count: int, reach: float = 6.0) -> dict[str, dict[str, float]]:
    """Distance from each point (u, v in PCB coordinates) to the nearest copper of each layer.

    The folder must hold exactly one Gerber file for each copper layer of a ``layer_count`` board and
    no other copper layer; anything else raises, so that a missing layer cannot pass unseen.
    """
    expected = copper_layer_names(layer_count)
    found: dict[str, list[Path]] = {}
    for path in sorted(gerber_folder.glob("*_Cu.*")):
        found.setdefault(path.stem.rsplit("-", 1)[-1], []).append(path)
    missing = [layer for layer in expected if layer not in found]
    extra = [layer for layer in found if layer not in expected]
    doubled = [layer for layer, paths in found.items() if len(paths) > 1]
    if missing or extra or doubled:
        raise ValueError(f"copper layers in {gerber_folder}: missing {missing or 'none'}, unexpected {extra or 'none'}, more than one file {doubled or 'none'}")
    files = {layer: found[layer][0] for layer in expected}
    window = unary_union([Point(u, v).buffer(reach) for u, v in points.values()])
    result: dict[str, dict[str, float]] = {name: {} for name in points}
    for layer, path in files.items():
        copper = layer_copper(path, window)
        for name, (u, v) in points.items():
            result[name][layer] = reach if copper is None or copper.is_empty else min(reach, Point(u, v).distance(copper))
    return result
