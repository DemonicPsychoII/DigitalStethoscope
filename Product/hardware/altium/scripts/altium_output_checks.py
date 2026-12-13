"""Compares the Altium fabrication and assembly outputs with the KiCad release files.

    uv run --python 3.12 --with gerbonara --with numpy --with scipy --with pillow python altium_output_checks.py [release folder]

The KiCad files of releases/rev-<revision> (gerber/ and the JLCPCB placement file) are the reference, the
files of releases/rev-<revision>/altium-outputs are compared with them. Both use the drill origin.

1. Drill: every plated and non-plated hole and every plated slot of one output has a hole of the same
   diameter and plating within POSITION_TOLERANCE in the other.
2. Copper, layer by layer: each copper Gerber is drawn on a grid of PIXEL mm. Altium's negative plane files
   (file polarity Negative) are copper inside the board outline wherever they draw nothing. The layers pair
   by their position in the stack. Copper inside a non-plated hole is left out, as the drill removes it, and
   so are the pieces of an inner layer that consist of pad flashes alone, lands that connect to nothing,
   which a negative plane cannot show. Every plated hole and every pad flash of the KiCad layer is an
   anchor. Copper must lie at an anchor in both outputs or in neither, and the anchors that share its piece of
   copper must be the same in both. This compares the plane connection of every via and plated hole and
   the connections that each track and pour makes. The area that only one output covers, beyond EDGE_PIXELS
   of drawing tolerance, is printed per layer and must stay below DIFFERENCE_LIMIT; on a plane it leaves out
   the surroundings of the plated holes, where Altium cuts a round antipad from the hole and draws no land
   and KiCad keeps its clearance from the pad and draws the land, and a band along the split lines and the
   edge. Before that, a plane
   loses the copper that KiCad's fill rules remove and a negative plane keeps between antipads that lie close
   together: copper narrower than the zones' minimum width and the pieces this leaves without an anchor. That
   copper is printed apart.
3. Assembly: the Altium pick-and-place file has the designators, sides, positions and rotations of the KiCad
   placement file, and the Altium BOM lists the same designators.

The exit code is 1 if any comparison differs, and also if an input file is missing or a compared set is empty.
"""

from __future__ import annotations

import collections
import csv
import dataclasses
import json
import math
import pathlib
import re
import sys
import zipfile

import numpy
from gerbonara import ExcellonFile, GerberFile
from gerbonara import graphic_primitives as primitives
from gerbonara.graphic_objects import Flash
from gerbonara.utils import MM, approximate_arc
from PIL import Image, ImageDraw
from scipy import ndimage

HERE = pathlib.Path(__file__).resolve().parent
HARDWARE = HERE.parent.parent
sys.path.insert(0, str(HARDWARE / "kicad" / "generator"))
import design  # noqa: E402

RELEASE = HARDWARE / "releases" / f"rev-{design.REVISION}"
# Altium rounds to 0.1 um in its drill files and to 0.01 um in its Gerbers, KiCad to 1 um.
POSITION_TOLERANCE = 0.005
# Altium keeps a hole diameter in whole mils where the millimetre value lies within 0.5 um of one.
DIAMETER_TOLERANCE = 0.001
PIXEL = 0.01
# Two outputs that draw the same edge may place it one pixel apart; a difference narrower than twice this
# number of pixels is drawing tolerance.
EDGE_PIXELS = 2
DIFFERENCE_LIMIT = 0.05
MILS_PER_MM = 1 / 0.0254
# Altium places a part by the middle of its pads, KiCad by the footprint origin; the two differ where the
# origin is not the middle of the pads.
PLACEMENT_TOLERANCE = 0.05
# A pad flash closer than this to a plated hole is the land of that hole.
LAND_DISTANCE = 0.02
# Beyond the pad or the hole, whichever reaches further: KiCad's 0.25 mm plane clearance from the pad and
# Altium's 0.4 mm from the hole both lie within it.
ANTIPAD_ALLOWANCE = 0.45
# On each side of an Altium split line: the line runs on the split zone's outline, KiCad's gap of the same width
# lies just outside it and bends further out around the vias beside it.
SPLIT_BAND = 0.25
# KiCad's fill removes copper narrower than the zones' minimum width; a negative plane keeps such slivers between
# antipads that lie close together.
MINIMUM_WIDTH = 0.2
LIST_LIMIT = 20


def require(condition, message: str) -> None:
    """Stops the check with exit code 1: a comparison of missing or empty inputs would pass on nothing."""
    if not condition:
        raise SystemExit(f"altium_output_checks: {message}")


def single(paths, description: str) -> pathlib.Path:
    """The one file of a kind; none or several would leave the comparison open to the wrong file."""
    paths = sorted(paths)
    require(len(paths) == 1, f"{len(paths)} {description} files instead of one: {[path.name for path in paths]}")
    return paths[0]


class Release:
    """The files of one release folder that the comparisons read."""

    def __init__(self, folder: pathlib.Path):
        self.kicad_gerber = folder / "gerber"
        self.altium_gerber = folder / "altium-outputs" / "Fabrication" / "Gerber"
        self.altium_drill = folder / "altium-outputs" / "Fabrication" / "NC Drill"
        self.kicad_placement = single(folder.glob("*-CPL-JLCPCB.csv"), f"KiCad placement in {folder}")
        self.altium_placement = folder / "altium-outputs" / "Assembly" / "Pick Place" / "Pick Place for DigitalStethoscope.txt"
        self.altium_bom = folder / "altium-outputs" / "Assembly" / "BOM" / "Bill of Materials-DigitalStethoscope.xlsx"
        for path in (self.kicad_gerber, self.altium_gerber, self.altium_drill, self.altium_placement, self.altium_bom):
            require(path.exists(), f"{path} is missing")


def drill_holes(paths: list[tuple[pathlib.Path, bool]]) -> list[tuple]:
    """(plated, diameter, x1, y1, x2, y2) of every hole; a round hole has the same start and end."""
    holes = []
    for path, plated in paths:
        drill = ExcellonFile.open(path)
        for item in drill.objects:
            diameter = item.tool.unit.convert_to(MM, item.tool.diameter)
            if isinstance(item, Flash):
                x, y = (item.unit.convert_to(MM, value) for value in (item.x, item.y))
                holes.append((plated, diameter, x, y, x, y))
            else:
                start = [item.unit.convert_to(MM, value) for value in (item.x1, item.y1)]
                end = [item.unit.convert_to(MM, value) for value in (item.x2, item.y2)]
                if (end[0], end[1]) < (start[0], start[1]):
                    start, end = end, start
                holes.append((plated, diameter, *start, *end))
    return holes


def unmatched(holes: list[tuple], others: list[tuple]) -> list[tuple]:
    remaining = list(others)
    missing = []
    for hole in holes:
        for index, other in enumerate(remaining):
            if hole[0] == other[0] and abs(hole[1] - other[1]) <= DIAMETER_TOLERANCE \
                    and all(abs(a - b) <= POSITION_TOLERANCE for a, b in zip(hole[2:], other[2:])):
                del remaining[index]
                break
        else:
            missing.append(hole)
    return missing


def compare_drill(release: Release) -> list[str]:
    kicad = drill_holes([(path, not path.name.endswith("-NPTH.drl")) for path in release.kicad_gerber.glob("*.drl")])
    altium = drill_holes([(path, "NonPlated" not in path.name) for path in release.altium_drill.glob("*.TXT")])
    print(f"drill: KiCad {len(kicad)} holes, Altium {len(altium)} holes")
    require(kicad and altium, "a drill set is empty")
    findings = []
    for name, holes, others in (("KiCad", kicad, altium), ("Altium", altium, kicad)):
        for plated, diameter, x1, y1, x2, y2 in unmatched(holes, others)[:LIST_LIMIT]:
            kind = "plated" if plated else "non-plated"
            place = f"({x1:.4f}, {y1:.4f})" + ("" if (x1, y1) == (x2, y2) else f" to ({x2:.4f}, {y2:.4f})")
            findings.append(f"drill: {kind} {diameter:.4f} mm hole at {place} only in {name}")
    return findings


class Canvas:
    """A layer drawn on the board's pixel grid, row 0 at the top edge of the board."""

    def __init__(self, left: float, top: float, columns: int, rows: int):
        self.left, self.top = left, top
        self.image = Image.new("L", (columns, rows), 0)
        self.draw = ImageDraw.Draw(self.image)

    def pixel(self, x: float, y: float) -> tuple[float, float]:
        return (x - self.left) / PIXEL, (self.top - y) / PIXEL

    def polygon(self, points: list[tuple[float, float]], value: int) -> None:
        if len(points) > 2:
            self.draw.polygon([self.pixel(x, y) for x, y in points], fill=value)

    def disc(self, x: float, y: float, radius: float, value: int) -> None:
        column, row = self.pixel(x, y)
        reach = radius / PIXEL
        self.draw.ellipse([column - reach, row - reach, column + reach, row + reach], fill=value)

    def stroke(self, points: list[tuple[float, float]], width: float, value: int) -> None:
        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            length = math.dist((x1, y1), (x2, y2))
            if length > 0:
                normal_x, normal_y = -(y2 - y1) / length * width / 2, (x2 - x1) / length * width / 2
                self.polygon([(x1 + normal_x, y1 + normal_y), (x2 + normal_x, y2 + normal_y),
                              (x2 - normal_x, y2 - normal_y), (x1 - normal_x, y1 - normal_y)], value)
        for x, y in points:
            self.disc(x, y, width / 2, value)

    def primitive(self, item, value: int) -> None:
        if isinstance(item, primitives.Circle):
            self.disc(item.x, item.y, item.r, value)
        elif isinstance(item, primitives.Line):
            self.stroke([(item.x1, item.y1), (item.x2, item.y2)], item.width, value)
        elif isinstance(item, primitives.Arc):
            if item.is_circle:
                radius = math.dist((item.x1, item.y1), (item.cx, item.cy))
                points = [(item.cx + radius * math.cos(step * math.pi / 180), item.cy + radius * math.sin(step * math.pi / 180))
                          for step in range(0, 361, 2)]
            else:
                points = list(approximate_arc(item.cx, item.cy, item.x1, item.y1, item.x2, item.y2, item.clockwise,
                                              max_error=PIXEL / 4))
            self.stroke(points, item.width, value)
        elif isinstance(item, primitives.Rectangle):
            cosine, sine = math.cos(item.rotation), math.sin(item.rotation)
            corners = [(sign_x * item.w / 2, sign_y * item.h / 2) for sign_x, sign_y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            self.polygon([(item.x + dx * cosine - dy * sine, item.y + dx * sine + dy * cosine) for dx, dy in corners], value)
        elif isinstance(item, primitives.ArcPoly):
            self.polygon(item.approximate_arcs(max_error=PIXEL / 4).outline, value)
        else:
            raise SystemExit(f"no drawing for {type(item).__name__}")

    def mask(self) -> numpy.ndarray:
        return numpy.asarray(self.image) > 0


def negative(path: pathlib.Path) -> bool:
    return "TF.FilePolarity,Negative" in path.read_text(encoding="latin-1")


def draw_layer(gerber: GerberFile, frame: tuple, with_flashes: bool = True) -> Canvas:
    canvas = Canvas(*frame)
    for item in gerber.objects:
        if with_flashes or not isinstance(item, Flash):
            for shape in item.to_primitives(unit=MM):
                canvas.primitive(shape, 255 if shape.polarity_dark else 0)
    return canvas


def without_unconnected_pads(copper: numpy.ndarray, gerber: GerberFile, frame: tuple) -> numpy.ndarray:
    """The copper without the pieces that consist of pad flashes alone: inner-layer lands that connect to nothing."""
    joined = draw_layer(gerber, frame, with_flashes=False).mask() & copper
    labels, _ = ndimage.label(copper)
    kept = numpy.unique(labels[joined])
    return numpy.isin(labels, kept[kept > 0])


def pad_reach(gerber: GerberFile, x: float, y: float) -> float:
    """Largest distance from (x, y) to the bounding box corners of the pad flashes at that point."""
    reach = 0.0
    for item in gerber.objects:
        if isinstance(item, Flash) and math.dist((item.unit.convert_to(MM, item.x), item.unit.convert_to(MM, item.y)), (x, y)) <= LAND_DISTANCE:
            for shape in item.to_primitives(unit=MM):
                (left, bottom), (right, top) = shape.bounding_box()
                reach = max(reach, *(math.dist((x, y), corner) for corner in ((left, bottom), (right, top), (left, top), (right, bottom))))
    return reach


def board_area(release: Release, frame: tuple) -> numpy.ndarray:
    outline = draw_layer(GerberFile.open(single(release.kicad_gerber.glob("*-Edge_Cuts.gm1"), "KiCad outline")), frame)
    return ndimage.binary_fill_holes(outline.mask())


def copper_layer_count(release: Release) -> int:
    """The number of copper layers of the board, from KiCad's Gerber job file."""
    job = json.loads(single(release.kicad_gerber.glob("*-job.gbrjob"), "KiCad Gerber job").read_text(encoding="utf-8"))
    count = job.get("GeneralSpecs", {}).get("LayerNumber")
    require(isinstance(count, int) and count > 0, "the KiCad Gerber job names no copper layer count")
    return count


def kicad_layers(release: Release) -> dict[int, pathlib.Path]:
    """Copper Gerbers of KiCad by position in the stack, from their file function Copper,L<n>."""
    layers = {}
    for path in release.kicad_gerber.glob("*_Cu.g*"):
        match = re.search(r"TF\.FileFunction,Copper,L(\d+)", path.read_text(encoding="latin-1"))
        require(match, f"{path.name} names no copper layer")
        require(int(match.group(1)) not in layers, f"{path.name} and {layers.get(int(match.group(1)), path).name} are both copper layer {match.group(1)}")
        layers[int(match.group(1))] = path
    return layers


def altium_layers(release: Release) -> dict[int, pathlib.Path]:
    """Copper Gerbers of Altium by position in the stack, from the comment Layer_Physical_Order=<n>."""
    layers = {}
    for path in release.altium_gerber.iterdir():
        if re.fullmatch(r"\.(GTL|GBL|G\d+|GP\d+)", path.suffix):
            match = re.search(r"Layer_Physical_Order=(\d+)", path.read_text(encoding="latin-1"))
            require(match, f"{path.name} names no physical layer")
            require(int(match.group(1)) not in layers, f"{path.name} and {layers.get(int(match.group(1)), path).name} are both physical layer {match.group(1)}")
            layers[int(match.group(1))] = path
    return layers


def flashes(gerber: GerberFile) -> list[tuple[float, float]]:
    return [(item.unit.convert_to(MM, item.x), item.unit.convert_to(MM, item.y)) for item in gerber.objects if isinstance(item, Flash)]


def disc(radius: int) -> numpy.ndarray:
    rows, columns = numpy.ogrid[-radius:radius + 1, -radius:radius + 1]
    return rows * rows + columns * columns <= radius * radius


def floating(mask: numpy.ndarray, cells: list[tuple[int, int]]) -> numpy.ndarray:
    """The pieces of copper that hold no anchor."""
    labels, _ = ndimage.label(mask)
    anchored = numpy.unique([labels[row, column] for row, column in cells])
    return mask & ~numpy.isin(labels, anchored[anchored > 0])


def split_band(gerber: GerberFile, frame: tuple) -> numpy.ndarray:
    """The strokes of a negative plane file, its split lines and edge pull-back, widened by SPLIT_BAND."""
    band = Canvas(*frame)
    for item in gerber.objects:
        if type(item).__name__ in ("Line", "Arc"):
            for shape in item.to_primitives(unit=MM):
                band.primitive(dataclasses.replace(shape, width=shape.width + 2 * SPLIT_BAND), 255)
    return band.mask()


def shared_anchors(mask: numpy.ndarray, cells: list[tuple[int, int]]) -> list[tuple[bool, frozenset]]:
    """For each anchor, whether copper lies at it and the other anchors on the same piece of copper."""
    labels, _ = ndimage.label(mask)
    anchor_labels = [int(labels[row, column]) for row, column in cells]
    pieces = collections.defaultdict(set)
    for index, label in enumerate(anchor_labels):
        if label:
            pieces[label].add(index)
    pieces = {label: frozenset(members) for label, members in pieces.items()}
    return [(True, pieces[label] - {index}) if label else (False, frozenset()) for index, label in enumerate(anchor_labels)]


def compare_copper(release: Release) -> list[str]:
    outline = single(release.kicad_gerber.glob("*-Edge_Cuts.gm1"), "KiCad outline")
    plated = drill_holes([(path, True) for path in release.kicad_gerber.glob("*-PTH.drl")])
    kicad, altium = kicad_layers(release), altium_layers(release)
    require(plated and kicad and altium, "the plated holes or a copper layer set is missing")
    edge = GerberFile.open(outline).bounding_box(unit=MM)
    (left, bottom), (right, top) = edge
    frame = (left - 1, top + 1, int((right - left + 2) / PIXEL) + 1, int((top - bottom + 2) / PIXEL) + 1)
    inside = board_area(release, frame)
    holes = numpy.array([((x1 + x2) / 2, (y1 + y2) / 2) for _, _, x1, y1, x2, y2 in plated])
    via_drill = min(diameter for _, diameter, *_ in plated)
    # The drill removes any copper inside a non-plated hole.
    drilled = Canvas(*frame)
    for _, diameter, x1, y1, x2, y2 in drill_holes([(path, False) for path in release.kicad_gerber.glob("*-NPTH.drl")]):
        drilled.stroke([(x1, y1), (x2, y2)], diameter, 255)
    kept = ~drilled.mask()
    expected = list(range(1, copper_layer_count(release) + 1))
    if sorted(kicad) != expected or sorted(altium) != expected:
        return [f"copper: KiCad layers {sorted(kicad)}, Altium layers {sorted(altium)}, the board has layers {expected}"]
    findings = []
    for position in sorted(kicad):
        kicad_gerber = GerberFile.open(kicad[position])
        altium_gerber = GerberFile.open(altium[position])
        inner = position not in (min(kicad), max(kicad))
        kicad_copper = draw_layer(kicad_gerber, frame).mask() & kept
        altium_copper = draw_layer(altium_gerber, frame).mask()
        plane = negative(altium[position])
        if plane:
            altium_copper = inside & ~altium_copper
        altium_copper &= kept
        # Lands that connect to nothing carry no current; an Altium plane has none.
        if inner:
            kicad_copper = without_unconnected_pads(kicad_copper, kicad_gerber, frame)
            if not plane:
                altium_copper = without_unconnected_pads(altium_copper, altium_gerber, frame)
        # A via's land is a flash at its hole; the hole stands for both.
        pads = [(x, y) for x, y in flashes(kicad_gerber)
                if numpy.hypot(holes[:, 0] - x, holes[:, 1] - y).min() > LAND_DISTANCE]
        anchors = [tuple(hole) for hole in holes] + pads
        kinds = ["hole"] * len(holes) + ["pad"] * len(pads)
        cells = []
        for x, y in anchors:
            column, row = Canvas(*frame).pixel(x, y)
            cells.append((int(row), int(column)))
        kicad_shared = shared_anchors(kicad_copper, cells)
        altium_shared = shared_anchors(altium_copper, cells)
        differing = [index for index in range(len(anchors)) if kicad_shared[index] != altium_shared[index]]
        if plane:
            # KiCad's fill removes copper narrower than the zones' minimum width and the pieces that this leaves
            # without a connection; a negative plane keeps both between antipads that lie close together.
            filled = ndimage.binary_opening(altium_copper, structure=disc(round(MINIMUM_WIDTH / 2 / PIXEL)))
            filled &= ~floating(filled, cells)
            removed = altium_copper & ~filled & ~kicad_copper
            print(f"L{position}: copper of the negative plane that KiCad's fill rules remove: {removed.sum() * PIXEL * PIXEL:.4f} mm2")
            altium_copper = (altium_copper & ~removed)
        difference = ndimage.binary_opening(kicad_copper ^ altium_copper, iterations=EDGE_PIXELS)
        # Around a plated hole a plane differs by convention: Altium cuts a round antipad at its plane
        # clearance from the hole and draws no land, KiCad keeps its clearance from the pad and draws the land.
        exempt = Canvas(*frame)
        if plane:
            for (_, diameter, x1, y1, x2, y2), (x, y) in zip(plated, holes):
                reach = pad_reach(kicad_gerber, x, y)
                if diameter > via_drill:
                    hole_reach = math.dist((x1, y1), (x2, y2)) / 2 + diameter / 2
                    exempt.disc(x, y, max(reach, hole_reach) + ANTIPAD_ALLOWANCE, 255)
                else:
                    exempt.disc(x, y, reach / math.sqrt(2) + 2 * PIXEL, 255)
        difference &= ~exempt.mask()
        if plane:
            difference &= ~split_band(altium_gerber, frame)
        area = difference.sum() * PIXEL * PIXEL
        connected_holes = sum(1 for index in range(len(holes)) if kicad_shared[index][1])
        print(f"L{position} {kicad[position].name} / {altium[position].name}: {len(anchors)} anchors, "
              f"{connected_holes} of {len(holes)} plated holes on shared copper, "
              f"{len(differing)} anchors connect differently, area in one output only {area:.4f} mm2")
        for index in differing[:LIST_LIMIT]:
            x, y = anchors[index]
            (kicad_copper_here, kicad_others), (altium_copper_here, altium_others) = kicad_shared[index], altium_shared[index]
            if kicad_copper_here != altium_copper_here:
                findings.append(f"copper L{position}: {kinds[index]} at ({x:.3f}, {y:.3f}) has copper in "
                                f"{'KiCad' if kicad_copper_here else 'Altium'} only")
                continue
            findings.append(f"copper L{position}: {kinds[index]} at ({x:.3f}, {y:.3f}) shares copper with "
                            f"{len(kicad_others)} anchors in KiCad and {len(altium_others)} in Altium "
                            f"({len(kicad_others - altium_others)} only in KiCad, {len(altium_others - kicad_others)} only in Altium)")
        if len(differing) > LIST_LIMIT:
            findings.append(f"copper L{position}: {len(differing) - LIST_LIMIT} more anchors connect differently")
        if area > DIFFERENCE_LIMIT:
            findings.append(f"copper L{position}: {area:.4f} mm2 of copper in one output only")
            labels, count = ndimage.label(difference)
            sizes = ndimage.sum(difference, labels, range(1, count + 1))
            for label in numpy.argsort(sizes)[::-1][:5]:
                rows, columns = numpy.nonzero(labels == label + 1)
                x = frame[0] + columns.mean() * PIXEL
                y = frame[1] - rows.mean() * PIXEL
                side = "KiCad" if kicad_copper[rows[0], columns[0]] else "Altium"
                findings.append(f"copper L{position}: {sizes[label] * PIXEL * PIXEL:.4f} mm2 only in {side} around ({x:.3f}, {y:.3f})")
    return findings


def altium_placements(release: Release) -> dict[str, tuple]:
    lines = release.altium_placement.read_text(encoding="latin-1").splitlines()
    header_index = next(index for index, line in enumerate(lines) if line.startswith("Center-X"))
    header = lines[header_index]
    starts = [match.start() for match in re.finditer(r"\S+", header)]
    names = header.split()
    placements = {}
    for line in lines[header_index + 1:]:
        if not line.strip():
            continue
        fields = {name: line[start:end].strip() for name, start, end in zip(names, starts, starts[1:] + [len(line)])}
        x = float(fields["Center-X(mil)"]) / MILS_PER_MM
        y = float(fields["Center-Y(mil)"]) / MILS_PER_MM
        side = "Top" if fields["Layer"] == "TopLayer" else "Bottom"
        placements[fields["Designator"]] = (side, x, y, float(fields["Rotation"]) % 360)
    return placements


def kicad_placements(release: Release) -> dict[str, tuple]:
    placements = {}
    with release.kicad_placement.open(encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            placements[row["Designator"]] = (row["Layer"], float(row["Mid X"].removesuffix("mm")),
                                             float(row["Mid Y"].removesuffix("mm")), float(row["Rotation"]) % 360)
    return placements


def altium_bom_designators(release: Release) -> set[str]:
    with zipfile.ZipFile(release.altium_bom) as workbook:
        strings = [re.sub(r"<[^>]+>", "", item) for item in
                   re.findall(r"<si>(.*?)</si>", workbook.read("xl/sharedStrings.xml").decode("utf-8"), re.S)]
        sheet = workbook.read("xl/worksheets/sheet1.xml").decode("utf-8")
    rows = collections.defaultdict(dict)
    for attributes, value in re.findall(r"<c ([^>]*?)(?:/>|>(?:<v>([^<]*)</v>)?)", sheet):
        column, row = re.search(r'r="([A-Z]+)(\d+)"', attributes).groups()
        shared = 't="s"' in attributes
        rows[int(row)][column] = strings[int(value)] if shared and value else value
    designator_column = next(column for column, value in rows[1].items() if value == "Designator")
    designators = set()
    for row, values in rows.items():
        if row > 1 and values.get(designator_column):
            designators.update(part.strip() for part in values[designator_column].split(","))
    return designators


def compare_assembly(release: Release) -> list[str]:
    kicad, altium = kicad_placements(release), altium_placements(release)
    bom = altium_bom_designators(release)
    print(f"assembly: KiCad {len(kicad)} placements, Altium {len(altium)} placements, Altium BOM {len(bom)} designators")
    require(kicad and altium and bom, "a placement list or the BOM is empty")
    findings = []
    for designator in sorted(set(altium) - set(kicad)):
        findings.append(f"assembly: {designator} placed by Altium only")
    for designator in sorted(set(kicad) - set(altium)):
        findings.append(f"assembly: {designator} placed by KiCad only")
    for designator in sorted(bom ^ set(kicad)):
        findings.append(f"assembly: {designator} {'in the Altium BOM only' if designator in bom else 'missing from the Altium BOM'}")
    for designator in sorted(set(kicad) & set(altium)):
        side, x, y, rotation = kicad[designator]
        other_side, other_x, other_y, other_rotation = altium[designator]
        if side != other_side or abs(x - other_x) > PLACEMENT_TOLERANCE or abs(y - other_y) > PLACEMENT_TOLERANCE \
                or abs((rotation - other_rotation + 180) % 360 - 180) > 0.01:
            findings.append(f"assembly: {designator} KiCad {side} ({x:.3f}, {y:.3f}) {rotation:g}, "
                            f"Altium {other_side} ({other_x:.3f}, {other_y:.3f}) {other_rotation:g}")
    return findings


def main() -> int:
    release = Release(pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else RELEASE)
    findings = compare_drill(release) + compare_copper(release) + compare_assembly(release)
    for finding in findings:
        print(finding)
    print(f"{len(findings)} differences")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
