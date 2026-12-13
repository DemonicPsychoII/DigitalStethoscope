"""Lays out the silkscreen of the routed board for JLCPCB.

Run with KiCad's Python after finish.py:  "<KiCad 9>/bin/python.exe" silkscreen.py

- Footprint silkscreen that touches a solder-mask opening or lies within 0.3 mm of the board edge
  moves to the fabrication layer, where it still shows in the assembly drawings. A line thinner than
  JLCPCB's 0.15 mm minimum gets that width first.
- Each reference designator takes the first free place around its part (above, below, left, right,
  then turned), 1.0 mm high with a 0.17 mm stroke; where no place is free it is hidden on the
  silkscreen. The assembly drawings and the test-point map of release.py print every designator.
  Test points carry their number alone ("36" for TP36) as a board text. Order: the parts of
  design.SILKSCREEN_REQUIRED, the parts soldered by hand first, then by free_places(); then the other
  test points; then design.SILKSCREEN_PREFERRED; then the other jumpers, connectors, ICs, transistors and
  diodes; then the large parts; then the small passives. Required designators may also stand up to
  REQUIRED_REACH from their part. Function labels, test-point numbers and designators may stand over vias
  that the solder mask covers on that side, where no other place is free. The silkscreen removes no via.
- A designator farther than REFERENCE_REACH from its part gets a leader, a line of at most LEADER_SEGMENTS
  straight pieces through free silkscreen to the part; a designator that is not required and gets no
  leader is hidden.
- A filled dot marks pin 1 of every diode, transistor and IC, where it keeps DOT_TO_MASK from the pads and
  pin 1 is the pad nearest to it.
- Board texts: the labels of design.SILKSCREEN_LABELS (name and revision, serial-number field,
  function labels), the pin-1 mark of J5 and the short pad labels of design.PIN_LABELS, each level
  with its pad. Other board texts are deleted. The "+" of the cell connector J3 is drawn as two
  strokes at CELL_MARK; its label goes to the fabrication layer.
- Texts read from the bottom edge (0 degrees) or from the right edge (90 degrees), the two reading
  directions IPC-7351B allows for reference designators, and keep clear of solder-mask openings, vias
  without solder mask, the board edge and the bodies of the parts. board_checks.py verifies this.
"""

from __future__ import annotations

import math
import pathlib
import re
import sys

import numpy as np
import pcbnew
from PIL import Image, ImageDraw

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import board as board_builder  # noqa: E402
import design  # noqa: E402
import sexp  # noqa: E402

TEXT_HEIGHT = 1.0  # JLCPCB minimum legend text height
TEXT_THICKNESS = 0.17  # JLCPCB minimum line width 0.15 mm; its preferred width-to-height ratio of 1:6
LINE_MINIMUM = 0.15  # JLCPCB minimum silkscreen line width; thinner footprint and board lines get this width
SILK_TO_MASK = 0.2  # JLCPCB 0.15 mm, plus room for the Altium stroke font, which reaches below its anchor
SILK_TO_SILK = 0.1
SILK_TO_EDGE = 0.3
SILK_TO_VIA = 0.1
MASK_EXPANSION = 0.05
READING_ANGLES = (0.0, 90.0)
RASTER = 0.05  # cell size of the free-space search
SEARCH_STEP = 0.1  # spacing of the text positions the search tries
PLACEMENT_MARGIN = 0.05  # KiCad computes text boxes slightly differently after the board is saved and loaded
REFERENCE_REACH = 1.5  # largest gap between a designator and its part body
TEST_POINT_REACH = 2.5  # largest gap between a test-point number and its pad
REQUIRED_REACH = 3.0  # a designator that must stand on the silkscreen may stand this far from its part
DISTANT_GAP = 1.0  # a required designator farther than this from its part reads as belonging to its neighbour
REQUIRED_PREFIXES = ("TP", "JP", "J", "U", "Q", "D", "SW", "RT")
MARK_REACH = 3.0
LABEL_REACH = 6.0
LABEL_FALLBACK_REACH = 15.0  # a label of a part that finds no place within LABEL_REACH
BOARD_LABEL_REACH = 60.0  # a label that names no part, such as the board name, may go anywhere on its side
CELL_LABEL = "CELL + 1  2 -"  # board.py label at J3; the silkscreen keeps the "+" at pin 1
# (u, v) of the drawn "+": beside J3's body on the bottom, level with pin 1 (pad v 14.47 to 15.67); pin 2 lies
# 2 mm lower. A text "+" takes the 1.5 x 1.7 mm cell of the font and finds no place between the vias there.
CELL_MARK = (8.35, 15.5)
CELL_MARK_ARM = 0.4  # half length of each stroke
PIN_LABEL_SHIFT = 0.3  # a pad label's centre may sit this far off its pad's centre line; the pads are 1.5 mm apart
PIN_LABEL_GAP = 0.3  # least distance from a pad to its label
PIN_LABEL_REACH = 6.0  # farthest a pad label sits from its pad along the pad's row
PIN_LEGENDS = {"1:3V3 2:EN 3:GND", "4:IO0 5:TX 6:RX"}  # Tag-Connect pin-out; the silkscreen keeps the pin-1 mark
# (u, v) of each pin legend on the fabrication layer: below J5's lower row and above R79/R80, clear of both.
# The legend of pins 4 to 6 stands between J5's pins and R79/R80, clear of U1's pads; at 0.5 mm it fits
# between R64 and J5's alignment hole.
PIN_LEGEND_PLACES = {"1:3V3 2:EN 3:GND": (106.0, 1.0), "4:IO0 5:TX 6:RX": (104.8, 5.62)}
PIN_LEGEND_HEIGHTS = {"4:IO0 5:TX 6:RX": 0.5}
LEADER_GAP = 0.15  # a leader starts and ends this far from its designator and its part


def mm(value):
    return pcbnew.ToMM(value)


def box_mm(item_box):
    return (mm(item_box.GetLeft()), mm(item_box.GetTop()), mm(item_box.GetRight()), mm(item_box.GetBottom()))


def grow(box, amount):
    return (box[0] - amount, box[1] - amount, box[2] + amount, box[3] + amount)


def overlaps(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


class Silkscreen:
    def __init__(self, board):
        self.board = board
        outline = pcbnew.SHAPE_POLY_SET()
        board.GetBoardPolygonOutlines(outline)
        self.outline = outline
        self.mask = {pcbnew.F_SilkS: [], pcbnew.B_SilkS: []}
        for footprint in board.GetFootprints():
            for pad in footprint.Pads():
                for silk, copper in ((pcbnew.F_SilkS, pcbnew.F_Cu), (pcbnew.B_SilkS, pcbnew.B_Cu)):
                    if pad.IsOnLayer(copper) or pad.HasHole():
                        mask_layer = pcbnew.F_Mask if silk == pcbnew.F_SilkS else pcbnew.B_Mask
                        expansion = max(MASK_EXPANSION, mm(pad.GetSolderMaskExpansion(mask_layer)))
                        self.mask[silk].append(grow(box_mm(pad.GetBoundingBox()), expansion + SILK_TO_MASK))
        vias = [item for item in board.GetTracks() if item.Type() == pcbnew.PCB_VIA_T]
        self.vias = [grow(box_mm(via.GetBoundingBox()), SILK_TO_VIA) for via in vias]
        self.open_vias = {silk: [grow(box_mm(via.GetBoundingBox()), SILK_TO_VIA) for via in vias if not via.IsTented(mask)]
                          for silk, mask in ((pcbnew.F_SilkS, pcbnew.F_Mask), (pcbnew.B_SilkS, pcbnew.B_Mask))}
        self.update_bodies()
        self.placed = {pcbnew.F_SilkS: [], pcbnew.B_SilkS: []}
        self.spaces = {}

    def update_bodies(self):
        """Part bodies from the fabrication layer; again after footprint silkscreen moved there."""
        self.bodies = {pcbnew.F_SilkS: [], pcbnew.B_SilkS: []}
        for footprint in self.board.GetFootprints():
            silk = pcbnew.B_SilkS if footprint.IsFlipped() else pcbnew.F_SilkS
            self.bodies[silk].append((footprint.GetReference(), body_box(footprint)))
        self.spaces = {}

    def near_edge(self, box):
        """True if any corner or edge midpoint of the box lies outside the outline shrunk by SILK_TO_EDGE."""
        x0, y0, x1, y1 = box
        points = [(x0, y0), (x1, y0), (x0, y1), (x1, y1), ((x0 + x1) / 2, y0), ((x0 + x1) / 2, y1), (x0, (y0 + y1) / 2), (x1, (y0 + y1) / 2)]
        for x, y in points:
            point = pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))
            if not self.outline.Contains(point):
                return True
            if self.outline.COutline(0).SquaredDistance(point, True) < pcbnew.FromMM(SILK_TO_EDGE) ** 2:
                return True
        return False

    def touches_mask(self, layer, box):
        return any(overlaps(box, other) for other in self.mask[layer])

    def touches_via(self, box):
        return any(overlaps(box, other) for other in self.vias)

    def touches_open_via(self, layer, box):
        """True if the box overlaps a via that the solder mask leaves open on this side."""
        return any(overlaps(box, other) for other in self.open_vias[layer])

    def under_part(self, layer, box, owner=None):
        """True if the box overlaps the body of a part on this side other than the owner."""
        return any(overlaps(box, body) for reference, body in self.bodies[layer] if reference != owner)

    def blocked(self, layer, box, owner=None):
        return (self.touches_mask(layer, box) or self.near_edge(box) or self.touches_via(box)
                or self.under_part(layer, box, owner))

    def blocked_over_vias(self, layer, box, owner=None):
        """blocked(), but vias that the solder mask covers on this side do not block."""
        return (self.touches_mask(layer, box) or self.near_edge(box) or self.touches_open_via(layer, box)
                or self.under_part(layer, box, owner))

    def free_over_vias(self, layer, box, owner=None):
        return (not self.blocked_over_vias(layer, box, owner)
                and not any(overlaps(grow(box, SILK_TO_SILK), other) for other in self.placed[layer]))

    def free(self, layer, box, owner=None):
        return (not self.blocked(layer, box, owner)
                and not any(overlaps(grow(box, SILK_TO_SILK), other) for other in self.placed[layer]))

    def claim(self, layer, box):
        self.placed[layer].append(box)
        for (space_layer, _over_vias), space in self.spaces.items():
            if space_layer == layer:
                space.take(grow(box, SILK_TO_SILK))

    def space(self, layer, over_vias=False):
        if (layer, over_vias) not in self.spaces:
            self.spaces[layer, over_vias] = FreeSpace(self, layer, over_vias)
        return self.spaces[layer, over_vias]


class FreeSpace:
    """Raster of one silkscreen side in which a cell is taken where no text may reach: solder-mask openings,
    vias (with over_vias only those the solder mask leaves open), part bodies, the edge zone and the texts
    placed so far. A summed-area table answers for many text positions at once whether a box covers only
    free cells."""

    def __init__(self, silk, layer, over_vias=False):
        outline = silk.outline.BBox()
        self.x0, self.y0 = mm(outline.GetLeft()) - 1, mm(outline.GetTop()) - 1
        self.nx = int(math.ceil((mm(outline.GetRight()) + 1 - self.x0) / RASTER))
        self.ny = int(math.ceil((mm(outline.GetBottom()) + 1 - self.y0) / RASTER))
        inside = pcbnew.SHAPE_POLY_SET(silk.outline)
        inside.Deflate(pcbnew.FromMM(SILK_TO_EDGE + RASTER), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, pcbnew.FromMM(0.005))
        image = Image.new("1", (self.nx, self.ny), 0)
        draw = ImageDraw.Draw(image)
        for index in range(inside.OutlineCount()):
            chain = inside.Outline(index)
            draw.polygon([((mm(chain.CPoint(k).x) - self.x0) / RASTER, (mm(chain.CPoint(k).y) - self.y0) / RASTER)
                          for k in range(chain.PointCount())], fill=1)
        self.taken = ~np.array(image, dtype=bool)
        vias = silk.open_vias[layer] if over_vias else silk.vias
        for box in silk.mask[layer] + vias + [body for _reference, body in silk.bodies[layer]]:
            self.mark(box)
        for box in silk.placed[layer]:
            self.mark(grow(box, SILK_TO_SILK))
        self.update()

    def cells(self, x0, y0, x1, y1):
        """Index ranges of the cells a box touches."""
        return (np.clip(np.floor((x0 - self.x0) / RASTER).astype(int), 0, self.nx),
                np.clip(np.floor((y0 - self.y0) / RASTER).astype(int), 0, self.ny),
                np.clip(np.ceil((x1 - self.x0) / RASTER).astype(int), 0, self.nx),
                np.clip(np.ceil((y1 - self.y0) / RASTER).astype(int), 0, self.ny))

    def mark(self, box):
        i0, j0, i1, j1 = (int(value[0]) for value in self.cells(*(np.array([value]) for value in box)))
        self.taken[j0:j1, i0:i1] = True

    def update(self):
        self.integral = np.zeros((self.ny + 1, self.nx + 1), dtype=np.int32)
        self.integral[1:, 1:] = self.taken.cumsum(0).cumsum(1)

    def take(self, box):
        self.mark(box)
        self.update()

    def free(self, x0, y0, x1, y1):
        """For arrays of boxes: True where the box covers only free cells and lies on the raster."""
        i0, j0, i1, j1 = self.cells(x0, y0, x1, y1)
        inside = (x0 >= self.x0) & (y0 >= self.y0) & (i1 < self.nx) & (j1 < self.ny)
        integral = self.integral
        count = integral[j1, i1] - integral[j0, i1] - integral[j1, i0] + integral[j0, i0]
        return inside & (count == 0)


def gap(x0, y0, x1, y1, target):
    """Distance between boxes (arrays) and a target box; 0 where they touch or overlap."""
    dx = np.maximum(0, np.maximum(target[0] - x1, x0 - target[2]))
    dy = np.maximum(0, np.maximum(target[1] - y1, y0 - target[3]))
    return np.hypot(dx, dy)


def find_place(silk, item, layer, target, reach, angles=READING_ANGLES, over_vias=False):
    """The free place nearest to the target box within reach for a text in one of the reading directions,
    as (score, angle, x, y), or None, and the number of free places. The score counts the gap to the
    target and, less, the offset from the target's centre. With over_vias the text may stand over vias
    that the solder mask covers on its side. The text keeps its place and angle."""
    space = silk.space(layer, over_vias)
    best, count = None, 0
    original_angle = item.GetTextAngleDegrees()
    centre = ((target[0] + target[2]) / 2, (target[1] + target[3]) / 2)
    for angle in angles:
        item.SetTextAngleDegrees(angle)
        position = item.GetPosition()
        box = text_box(item)
        offset = (box[0] - mm(position.x), box[1] - mm(position.y))
        width, height = box[2] - box[0], box[3] - box[1]
        xs = np.arange(target[0] - reach - width, target[2] + reach, SEARCH_STEP)
        ys = np.arange(target[1] - reach - height, target[3] + reach, SEARCH_STEP)
        x0, y0 = (array.ravel() for array in np.meshgrid(xs, ys))
        x1, y1 = x0 + width, y0 + height
        margin = PLACEMENT_MARGIN
        free = space.free(x0 - margin, y0 - margin, x1 + margin, y1 + margin) & (gap(x0, y0, x1, y1, target) <= reach)
        count += int(np.count_nonzero(free))
        distance = gap(x0, y0, x1, y1, target)
        off_centre = np.hypot((x0 + x1) / 2 - centre[0], (y0 + y1) / 2 - centre[1])
        score = np.where(free, distance + 0.2 * off_centre, np.inf)
        index = int(np.argmin(score))
        if np.isfinite(score[index]) and (best is None or score[index] < best[0] - 1e-9):
            best = (float(score[index]), angle, float(x0[index] - offset[0]), float(y0[index] - offset[1]))
    item.SetTextAngleDegrees(original_angle)
    return best, count


def place_text(silk, item, layer, target, reach, angles=READING_ANGLES, over_vias=False):
    """Moves a text to the place find_place() finds and claims it; True if one was found. Otherwise the
    text keeps its place and angle."""
    best, _count = find_place(silk, item, layer, target, reach, angles, over_vias)
    if best is None:
        return False
    _score, angle, x, y = best
    item.SetTextAngleDegrees(angle)
    item.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
    silk.claim(layer, text_box(item))
    return True


def body_box(footprint):
    """Box of the part body: the outline on the fabrication layer of its side, or its pads if it has none."""
    fabrication = pcbnew.B_Fab if footprint.IsFlipped() else pcbnew.F_Fab
    boxes = [box_mm(item.GetBoundingBox()) for item in footprint.GraphicalItems()
             if item.GetLayer() == fabrication and item.GetClass() == "PCB_SHAPE"]
    if not boxes:
        boxes = [box_mm(pad.GetBoundingBox()) for pad in footprint.Pads()]
    if not boxes:
        return box_mm(footprint.GetBoundingBox(False, False))
    return (min(box[0] for box in boxes), min(box[1] for box in boxes),
            max(box[2] for box in boxes), max(box[3] for box in boxes))


def reading_angle(text):
    """Direction in which a text reads on the board, 0 to 360 degrees, after KiCad keeps it upright."""
    angle = text.GetDrawRotation().AsDegrees() % 360
    if text.IsKeepUpright() and 90 < angle <= 270:
        angle -= 180
    return angle % 360


def text_box(text):
    """Box of the strokes of a text in KiCad, which its DRC and the Gerber files draw, joined with the box
    of the same text in Altium's stroke font, whose characters each take one text height along the line
    and whose strokes reach 0.19 of the height beyond the glyph cell. altium_export.text_anchor centres
    the Altium text on the centre of KiCad's text box, which also leaves room for descenders and line
    spacing that a designator does not use."""
    left, top, right, bottom = box_mm(text.GetEffectiveTextShape().BBox())
    height = mm(text.GetTextSize().y)
    length = (len(text.GetText()) + 0.04) * height
    across = 1.38 * height
    half_x, half_y = (length / 2, across / 2) if int(round(text.GetTextAngleDegrees())) % 180 == 0 else (across / 2, length / 2)
    kicad_box = box_mm(text.GetBoundingBox())
    centre_x, centre_y = (kicad_box[0] + kicad_box[2]) / 2, (kicad_box[1] + kicad_box[3]) / 2
    return min(left, centre_x - half_x), min(top, centre_y - half_y), max(right, centre_x + half_x), max(bottom, centre_y + half_y)


def footprint_graphics(silk, footprint):
    """Moves footprint silkscreen that touches a mask opening or the edge zone to the fabrication layer;
    marks such as the anode "+" first try a free place nearby."""
    moved = 0
    for item in footprint.GraphicalItems():
        layer = item.GetLayer()
        if layer not in (pcbnew.F_SilkS, pcbnew.B_SilkS) or is_pin_one_dot(item):
            continue
        box = box_mm(item.GetBoundingBox())
        if item.GetClass() == "PCB_TEXT":
            item.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(TEXT_HEIGHT), pcbnew.FromMM(TEXT_HEIGHT)))
            item.SetTextThickness(pcbnew.FromMM(TEXT_THICKNESS))
            if not place_text(silk, item, layer, box_mm(item.GetBoundingBox()), MARK_REACH):
                item.SetLayer(pcbnew.F_Fab if layer == pcbnew.F_SilkS else pcbnew.B_Fab)
                moved += 1
            continue
        if not item.IsFilled() and item.GetWidth() < pcbnew.FromMM(LINE_MINIMUM):
            item.SetWidth(pcbnew.FromMM(LINE_MINIMUM))
            box = box_mm(item.GetBoundingBox())
        if silk.touches_mask(layer, box) or silk.near_edge(box):
            item.SetLayer(pcbnew.F_Fab if layer == pcbnew.F_SilkS else pcbnew.B_Fab)
            moved += 1
        else:
            silk.claim(layer, box)
    return moved


def required(reference):
    return reference in design.SILKSCREEN_REQUIRED or reference.rstrip("0123456789") in REQUIRED_PREFIXES


def designator(board, footprint):
    """The text that names a part on the silkscreen, sized and on the part's side: a new board text with
    the number alone for a test point ("36" for TP36), whose reference stays hidden; otherwise the
    reference."""
    layer = pcbnew.B_SilkS if footprint.IsFlipped() else pcbnew.F_SilkS
    reference = footprint.GetReference()
    if reference.startswith("TP"):
        footprint.Reference().SetVisible(False)
        text = board_builder.silkscreen_text(board, reference[2:], 0.0, 0.0, TEXT_HEIGHT, layer=layer)
        text.SetPosition(footprint.GetPosition())
    else:
        text = footprint.Reference()
        text.SetLayer(layer)
        text.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(TEXT_HEIGHT), pcbnew.FromMM(TEXT_HEIGHT)))
        text.SetKeepUpright(True)
    text.SetTextThickness(pcbnew.FromMM(TEXT_THICKNESS))
    return text, layer


def designator_levels(reference):
    """(reach, over_vias) in the order a designator tries them; the last is the widest."""
    if reference.startswith("TP"):
        return ((REFERENCE_REACH, False), (REFERENCE_REACH, True), (TEST_POINT_REACH, False), (TEST_POINT_REACH, True))
    if required(reference):
        return ((REFERENCE_REACH, False), (REFERENCE_REACH, True), (REQUIRED_REACH, False), (REQUIRED_REACH, True))
    return ((REFERENCE_REACH, False), (REFERENCE_REACH, True))


def place_designator(silk, footprint, text, layer):
    """Places the designator at its first level with a free place; True if it found one. A designator
    without a place is hidden, a test-point number moves to the fabrication layer."""
    body = body_box(footprint)
    placed = any(place_text(silk, text, layer, body, reach, over_vias=over_vias)
                 for reach, over_vias in designator_levels(footprint.GetReference()))
    if footprint.GetReference().startswith("TP"):
        if not placed:
            text.SetLayer(pcbnew.B_Fab if footprint.IsFlipped() else pcbnew.F_Fab)
    else:
        text.SetVisible(placed)
    return placed


def body_gap(footprint, text):
    """Distance in mm between a designator's box and its part body."""
    body = body_box(footprint)
    box = box_mm(text.GetBoundingBox())
    return math.hypot(max(body[0] - box[2], box[0] - body[2], 0), max(body[1] - box[3], box[1] - body[3], 0))


def text_state(text):
    return text.GetPosition(), text.GetTextAngle(), text.GetLayer(), text.IsVisible(), text.IsMirrored(), text.GetHorizJustify()


def restore_text(text, state):
    position, angle, layer, visible, mirrored, justify = state
    text.SetLayer(layer)
    text.SetMirrored(mirrored)
    text.SetHorizJustify(justify)
    text.SetTextAngle(angle)
    text.SetPosition(position)
    text.SetVisible(visible)


def free_places(silk, footprint, text, layer):
    """Order of a designator among the required ones: first those with the fewest free places within
    REFERENCE_REACH, so that one with few near places is not crowded out by a neighbour that has more; a
    designator without any near place goes last, as it stands farther out anyway."""
    body = body_box(footprint)
    near = find_place(silk, text, layer, body, REFERENCE_REACH, over_vias=True)[1]
    reach, over_vias = designator_levels(footprint.GetReference())[-1]
    far = find_place(silk, text, layer, body, reach, over_vias=over_vias)[1]
    return near == 0, near, far


LAYER_NAMES = {pcbnew.F_SilkS: "F.SilkS", pcbnew.B_SilkS: "B.SilkS"}


def label_layer(side):
    return pcbnew.B_SilkS if side == design.BOTTOM_SIDE else pcbnew.F_SilkS


def label_layers():
    """(text, layer) of every label; a text may stand on both sides."""
    return {(text, label_layer(side)) for text, _u, _v, _size, _bold, _near, side in design.SILKSCREEN_LABELS}


PIN_ONE_MARK_REACH = 5.0  # the pin-1 mark "1" of J5 stands within this distance of J5; a test point's "1" does not


def near_programming_pads(position):
    if position is None:
        return True
    u, v = next(item.place[:2] for item in design.PARTS if item.reference == "J5")
    return math.hypot(position[0] - (board_builder.ORIGIN_X + u), position[1] - (board_builder.ORIGIN_Y - v)) <= PIN_ONE_MARK_REACH


def is_kept_text(text, layer_name, position=None):
    """A board text that stays: a label on its side, a Tag-Connect pin legend, the pin-1 mark of J5 or
    the cell connector's "+". Test-point numbers are laid out afresh on every run."""
    return (any(text == label and layer_name == LAYER_NAMES[layer] for label, layer in label_layers()) or text in PIN_LEGENDS
            or text == "1" and layer_name == "F.SilkS" and near_programming_pads(position)
            or text in (CELL_LABEL, "+") and layer_name == "B.SilkS")


def delete_blocks(board_file, kind, delete):
    """Deletes the top-level blocks of one kind, such as gr_text or via, for which delete(block) is true,
    in the file text, because deleting through pcbnew breaks the SWIG type table of KiCad 9's Python.
    Returns their number."""
    text = board_file.read_text(encoding="utf-8")
    kept, position, deleted = [], 0, 0
    opening = re.compile(rf"\n\t\({kind}\s")
    while True:
        match = opening.search(text, position)
        if match is None:
            break
        start = match.start()
        depth, index = 0, start + 1
        while True:
            if text[index] == "(":
                depth += 1
            elif text[index] == ")":
                depth -= 1
                if depth == 0:
                    break
            index += 1
        kept.append(text[position:start])
        if delete(sexp.parse(text[start + 1:index + 1])):
            deleted += 1
        else:
            kept.append(text[start:index + 1])
        position = index + 1
    kept.append(text[position:])
    board_file.write_text("".join(kept), encoding="utf-8")
    return deleted


def delete_stale_texts(board_file):
    """Deletes every board text that is_kept_text() does not keep, before pcbnew loads the board."""
    def position(block):
        at = sexp.find(block, "at")
        return (float(at[1]), float(at[2])) if at else None

    return delete_blocks(board_file, "gr_text",
                         lambda block: not is_kept_text(block[1], sexp.find(block, "layer")[1], position(block)))


def place_pin_legend(drawing):
    """A Tag-Connect pin legend on the fabrication layer at its place of PIN_LEGEND_PLACES."""
    text = drawing.GetText()
    drawing.SetLayer(pcbnew.F_Fab)
    u, v = PIN_LEGEND_PLACES[text]
    drawing.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(board_builder.ORIGIN_X + u), pcbnew.FromMM(board_builder.ORIGIN_Y - v)))
    if text in PIN_LEGEND_HEIGHTS:
        height = PIN_LEGEND_HEIGHTS[text]
        drawing.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(height), pcbnew.FromMM(height)))
        drawing.SetTextThickness(pcbnew.FromMM(height * 0.15))


def board_texts(silk, board):
    """Puts the labels of design.SILKSCREEN_LABELS at their anchors, adds the pin-1 mark of J5 and
    moves each text to the nearest free place, after the pad labels have taken theirs. delete_stale_texts()
    has removed every other text. Returns the texts that find no place."""
    labels = {(text, label_layer(side)): (u, v, size, bold, near) for text, u, v, size, bold, near, side in design.SILKSCREEN_LABELS}
    programming = board.FindFootprintByReference("J5")
    cell = board.FindFootprintByReference("J3")
    existing = {(drawing.GetText(), drawing.GetLayer()) for drawing in board.GetDrawings() if drawing.GetClass() == "PCB_TEXT"}
    for (text, layer), (u, v, size, bold, _near) in labels.items():
        if (text, layer) not in existing:
            board_builder.silkscreen_text(board, text, u, v, size, layer=layer, bold=bold)
    if programming is not None and not any(text == "1" for text, _layer in existing):
        board_builder.silkscreen_text(board, "1", 0.0, 0.0, TEXT_HEIGHT)
    for drawing in board.GetDrawings():
        if drawing.GetClass() != "PCB_TEXT":
            continue
        text = drawing.GetText()
        if (text, drawing.GetLayer()) in labels:
            u, v, size, bold, _near = labels[text, drawing.GetLayer()]
            drawing.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(board_builder.ORIGIN_X + u), pcbnew.FromMM(board_builder.ORIGIN_Y - v)))
            drawing.SetTextAngleDegrees(0)
            drawing.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(size), pcbnew.FromMM(size)))
            drawing.SetTextThickness(pcbnew.FromMM(size * 0.2 if bold else TEXT_THICKNESS))
        elif text in PIN_LEGENDS:
            place_pin_legend(drawing)
        elif text in (CELL_LABEL, "+") and cell is not None:
            pad = next(pad for pad in cell.Pads() if pad.GetNumber() == "1")
            pad = next(pad for pad in cell.Pads() if pad.GetNumber() == "1")
            drawing.SetText("+")
            drawing.SetTextAngleDegrees(0)
            drawing.SetPosition(pad.GetPosition())
            drawing.SetLayer(pcbnew.B_Fab)
        elif text == "1" and programming is not None:
            pad = next(pad for pad in programming.Pads() if pad.GetNumber() == "1")
            drawing.SetTextAngleDegrees(0)
            drawing.SetPosition(pad.GetPosition() - pcbnew.VECTOR2I(pcbnew.FromMM(1.2), 0))
    on_silkscreen = [drawing for drawing in board.GetDrawings() if drawing.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS)]
    cell_strokes = {stroke.m_Uuid.AsString() for stroke in cell_mark_strokes(board)}
    for drawing in on_silkscreen:
        if drawing.GetClass() != "PCB_TEXT" and drawing.m_Uuid.AsString() not in cell_strokes:
            if not drawing.IsFilled() and drawing.GetWidth() < pcbnew.FromMM(LINE_MINIMUM):
                drawing.SetWidth(pcbnew.FromMM(LINE_MINIMUM))
            silk.claim(drawing.GetLayer(), box_mm(drawing.GetBoundingBox()))
    # The pad labels, which must stand level with their pad, take their places before the labels that
    # may stand anywhere within their reach.
    unplaced = pad_labels(silk, board)
    order = list(labels)
    def key(drawing):
        return drawing.GetText(), drawing.GetLayer()

    texts = sorted((drawing for drawing in on_silkscreen if drawing.GetClass() == "PCB_TEXT"),
                   key=lambda drawing: order.index(key(drawing)) if key(drawing) in labels else len(order))
    for drawing in texts:
        layer = drawing.GetLayer()
        size = max(TEXT_HEIGHT, mm(drawing.GetTextHeight()))
        drawing.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(size), pcbnew.FromMM(size)))
        drawing.SetTextThickness(pcbnew.FromMM(max(TEXT_THICKNESS, mm(drawing.GetTextThickness()))))
        near = labels[key(drawing)][4] if key(drawing) in labels else ()
        if near:
            boxes = [body_box(board.FindFootprintByReference(reference)) for reference in near]
            target = (min(box[0] for box in boxes), min(box[1] for box in boxes),
                      max(box[2] for box in boxes), max(box[3] for box in boxes))
        else:
            target = box_mm(drawing.GetBoundingBox())
        if key(drawing) not in labels:
            if not place_text(silk, drawing, layer, target, MARK_REACH):
                unplaced.append(drawing.GetText())
        elif not (place_text(silk, drawing, layer, target, LABEL_REACH)
                  or place_text(silk, drawing, layer, target, LABEL_REACH, over_vias=True)
                  or place_text(silk, drawing, layer, target, LABEL_FALLBACK_REACH if near else BOARD_LABEL_REACH,
                                over_vias=True)):
            unplaced.append(drawing.GetText())
    if cell is not None and not cell_mark(silk, board):
        unplaced.append("+")
    return unplaced


def cell_mark_box():
    """Box of the drawn cell \"+\" in board millimetres, strokes included."""
    x, y = board_builder.ORIGIN_X + CELL_MARK[0], board_builder.ORIGIN_Y - CELL_MARK[1]
    reach = CELL_MARK_ARM + TEXT_THICKNESS / 2
    return x - reach, y - reach, x + reach, y + reach


def cell_mark_points():
    x, y = (pcbnew.FromMM(value) for value in (board_builder.ORIGIN_X + CELL_MARK[0], board_builder.ORIGIN_Y - CELL_MARK[1]))
    arm = pcbnew.FromMM(CELL_MARK_ARM)
    return [((x - arm, y), (x + arm, y)), ((x, y - arm), (x, y + arm))]


def cell_mark_strokes(board):
    """The strokes of the drawn cell \"+\" that the board holds on the bottom silkscreen."""
    wanted = set(cell_mark_points())
    return [item for item in board.GetDrawings() if item.GetClass() == "PCB_SHAPE" and item.GetLayer() == pcbnew.B_SilkS
            and ((item.GetStart().x, item.GetStart().y), (item.GetEnd().x, item.GetEnd().y)) in wanted]


def cell_mark(silk, board):
    """Draws the cell \"+\" at CELL_MARK if its place is free and claims it; True if it stands there."""
    box = cell_mark_box()
    if not silk.free(pcbnew.B_SilkS, box):
        return False
    if not cell_mark_strokes(board):
        for start, end in cell_mark_points():
            stroke = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_SEGMENT)
            stroke.SetLayer(pcbnew.B_SilkS)
            stroke.SetWidth(pcbnew.FromMM(TEXT_THICKNESS))
            stroke.SetStart(pcbnew.VECTOR2I(*start))
            stroke.SetEnd(pcbnew.VECTOR2I(*end))
            board.Add(stroke)
    silk.claim(pcbnew.B_SilkS, box)
    return True


def place_level(silk, item, layer, pad_box):
    """Moves a text, read from the bottom edge, level with a pad to the nearest free place on either side
    within PIN_LABEL_REACH and claims it; it may stand over vias the solder mask covers. True if one was found."""
    item.SetTextAngleDegrees(0)
    position = item.GetPosition()
    box = text_box(item)
    offset = (box[0] - mm(position.x), box[1] - mm(position.y))
    width, height = box[2] - box[0], box[3] - box[1]
    level = (pad_box[1] + pad_box[3]) / 2 - height / 2
    steps = np.arange(0.0, PIN_LABEL_REACH + 1e-9, SEARCH_STEP)
    shifts = np.arange(-PIN_LABEL_SHIFT, PIN_LABEL_SHIFT + 1e-9, SEARCH_STEP / 2)
    step_grid, shift_grid = (array.ravel() for array in np.meshgrid(steps, shifts))
    lefts = np.concatenate([pad_box[2] + PIN_LABEL_GAP + step_grid, pad_box[0] - PIN_LABEL_GAP - width - step_grid])
    tops = np.concatenate([level + shift_grid, level + shift_grid])
    scores = np.concatenate([step_grid, step_grid]) + 3 * np.abs(np.concatenate([shift_grid, shift_grid]))
    order = np.argsort(scores, kind="stable")
    for over_vias in (False, True):
        space = silk.space(layer, over_vias)
        margin = PLACEMENT_MARGIN
        free = space.free(lefts - margin, tops - margin, lefts + width + margin, tops + height + margin)
        for index in order:
            if free[index]:
                item.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(float(lefts[index] - offset[0])), pcbnew.FromMM(float(tops[index] - offset[1]))))
                silk.claim(layer, text_box(item))
                return True
    return False


def pad_labels(silk, board):
    """The short labels of design.PIN_LABELS, each level with its pad; returns those that find no place."""
    missing = []
    for reference, names in design.PIN_LABELS.items():
        footprint = board.FindFootprintByReference(reference)
        layer = pcbnew.B_SilkS if footprint.IsFlipped() else pcbnew.F_SilkS
        for number, text in names.items():
            pad = next(pad for pad in footprint.Pads() if pad.GetNumber() == number)
            label = board_builder.silkscreen_text(board, text, 0.0, 0.0, TEXT_HEIGHT, layer=layer)
            label.SetTextThickness(pcbnew.FromMM(TEXT_THICKNESS))
            label.SetPosition(pad.GetPosition())
            if not place_level(silk, label, layer, box_mm(pad.GetBoundingBox())):
                missing.append(f"{text} ({reference} pad {number})")
                label.SetLayer(pcbnew.F_Fab if layer == pcbnew.F_SilkS else pcbnew.B_Fab)
    return missing


PIN_ONE_RADIUS = 0.1  # filled dot, 0.37 mm across with the 0.17 mm line
PIN_ONE_FAR_GAPS = (0.35, 0.5, 0.7, 0.9, 1.1)  # distance of the dot from pad 1 where it may stand over vias
DOT_TO_MASK = 0.15  # JLCPCB's pad-to-silkscreen distance; the room of SILK_TO_MASK for Altium's font concerns text only


def is_pin_one_dot(item):
    return (item.GetClass() == "PCB_SHAPE" and item.GetShape() == pcbnew.SHAPE_T_CIRCLE and item.IsFilled()
            and abs(mm(item.GetRadius()) - PIN_ONE_RADIUS) < 0.001)


def pin_one_marks(silk, board):
    """A filled dot next to pin 1 of every diode, transistor and IC (the module has its own outline),
    in the first free place outside the part; it is part of the footprint and moves with it."""
    unmarked = []
    for footprint in board.GetFootprints():
        reference = footprint.GetReference()
        if reference[:1] not in ("D", "Q", "U") or reference == "U1":
            continue
        pad = next((pad for pad in footprint.Pads() if pad.GetNumber() == "1"), None)
        if pad is None:
            continue
        layer = pcbnew.B_SilkS if footprint.IsFlipped() else pcbnew.F_SilkS
        dot = next((item for item in footprint.GraphicalItems() if is_pin_one_dot(item)), None)
        if dot is None:
            dot = pcbnew.PCB_SHAPE(footprint, pcbnew.SHAPE_T_CIRCLE)
            dot.SetFilled(True)
            dot.SetWidth(pcbnew.FromMM(TEXT_THICKNESS))
            footprint.Add(dot)
        pad_box = box_mm(pad.GetBoundingBox())
        body = box_mm(footprint.GetBoundingBox(False, False))
        pad_centre = ((pad_box[0] + pad_box[2]) / 2, (pad_box[1] + pad_box[3]) / 2)
        outward = (pad_centre[0] - (body[0] + body[2]) / 2, pad_centre[1] - (body[1] + body[3]) / 2)
        directions = [(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if (dx, dy) != (0, 0)]
        directions.sort(key=lambda direction: -(direction[0] * outward[0] + direction[1] * outward[1]))
        placed = False
        for gap in (0.35, 0.5, 0.7, 0.9):
            for dx, dy in directions:
                x = pad_centre[0] + dx * ((pad_box[2] - pad_box[0]) / 2 + gap)
                y = pad_centre[1] + dy * ((pad_box[3] - pad_box[1]) / 2 + gap)
                reach = PIN_ONE_RADIUS + TEXT_THICKNESS / 2
                box = (x - reach, y - reach, x + reach, y + reach)
                if silk.free(layer, box, owner=reference):
                    dot.SetLayer(layer)
                    dot.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
                    dot.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(x + PIN_ONE_RADIUS), pcbnew.FromMM(y)))
                    silk.claim(layer, box)
                    placed = True
                    break
            if placed:
                break
        # Where no place is free next to pin 1, the dot may stand over vias the solder mask covers and a
        # little farther out, as long as pin 1 of its part is the pad nearest to it.
        for gap in (() if placed else PIN_ONE_FAR_GAPS):
            for dx, dy in directions:
                x = pad_centre[0] + dx * ((pad_box[2] - pad_box[0]) / 2 + gap)
                y = pad_centre[1] + dy * ((pad_box[3] - pad_box[1]) / 2 + gap)
                reach = PIN_ONE_RADIUS + TEXT_THICKNESS / 2
                box = (x - reach, y - reach, x + reach, y + reach)
                nearest = nearest_pad(board, (x, y), layer)
                if (silk.free_over_vias(layer, dot_test_box(box), owner=reference) and nearest is not None
                        and nearest.m_Uuid.AsString() == pad.m_Uuid.AsString()):
                    dot.SetLayer(layer)
                    dot.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
                    dot.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(x + PIN_ONE_RADIUS), pcbnew.FromMM(y)))
                    silk.claim(layer, box)
                    placed = True
                    break
            if placed:
                break
        if not placed:
            dot.SetLayer(pcbnew.B_Fab if footprint.IsFlipped() else pcbnew.F_Fab)
            dot.SetStart(pad.GetPosition())
            dot.SetEnd(pad.GetPosition() + pcbnew.VECTOR2I(pcbnew.FromMM(PIN_ONE_RADIUS), 0))
            unmarked.append(reference)
    return unmarked


def dot_test_box(box):
    """The box of a pin-1 dot shrunk so that the mask zones, grown by SILK_TO_MASK, test it at DOT_TO_MASK."""
    return grow(box, DOT_TO_MASK - SILK_TO_MASK)


def nearest_pad(board, point, layer):
    """The pad on the copper side of a silkscreen layer whose edge is nearest to a point (mm)."""
    copper = pcbnew.B_Cu if layer == pcbnew.B_SilkS else pcbnew.F_Cu
    position = pcbnew.VECTOR2I(pcbnew.FromMM(point[0]), pcbnew.FromMM(point[1]))
    best, best_distance = None, None
    for footprint in board.GetFootprints():
        for pad in footprint.Pads():
            if not pad.IsOnLayer(copper):
                continue
            box = box_mm(pad.GetBoundingBox())
            if box[2] < point[0] - 3 or box[0] > point[0] + 3 or box[3] < point[1] - 3 or box[1] > point[1] + 3:
                continue
            shape = pad.GetEffectiveShape(copper)
            low, high = 0, pcbnew.FromMM(3)
            if not shape.Collide(position, high):
                continue
            while high - low > pcbnew.FromMM(0.005):
                middle = (low + high) // 2
                if shape.Collide(position, middle):
                    high = middle
                else:
                    low = middle
            if best_distance is None or high < best_distance:
                best, best_distance = pad, high
    return best


LEADER_GROUP = "designator leaders"


def delete_leaders(board_file):
    """Deletes the leader lines of an earlier run, the members of the group LEADER_GROUP, and the group."""
    members = set()

    def is_leader_group(block):
        if len(block) > 1 and block[1] == LEADER_GROUP:
            members.update(str(member) for member in (sexp.find(block, "members") or [])[1:])
            return True
        return False

    delete_blocks(board_file, "group", is_leader_group)
    return delete_blocks(board_file, "gr_line", lambda block: sexp.find(block, "uuid")[1] in members)


def segment_free(space, start, end):
    """True if a silkscreen line from start to end (mm) covers only free cells of the raster."""
    length = math.hypot(end[0] - start[0], end[1] - start[1])
    count = max(2, int(length / RASTER) + 1)
    xs = np.linspace(start[0], end[0], count)
    ys = np.linspace(start[1], end[1], count)
    half = TEXT_THICKNESS / 2
    return bool(np.all(space.free(xs - half, ys - half, xs + half, ys + half)))


def perimeter(box, step=0.1):
    """Points on the outline of a box, about step apart."""
    x0, y0, x1, y1 = box
    points = []
    for start, end in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
        count = max(1, int(math.hypot(end[0] - start[0], end[1] - start[1]) / step))
        points += [(start[0] + (end[0] - start[0]) * k / count, start[1] + (end[1] - start[1]) * k / count) for k in range(count)]
    return points


def leaders(silk, board, footprints, hidden):
    """A line from each designator that stands farther than REFERENCE_REACH from its part to the part: the
    shortest path of at most LEADER_SEGMENTS straight pieces between the two, LEADER_GAP short of both, that
    crosses no pad, open via, part body, board edge zone or other silkscreen. The lines form the group
    LEADER_GROUP. A designator that is not required and gets no leader is hidden and added to hidden.
    Returns the required references that need a leader and get none."""
    group = pcbnew.PCB_GROUP(board)
    group.SetName(LEADER_GROUP)
    board.Add(group)
    missing = []
    for footprint in footprints:
        text = footprint.Reference()
        if footprint.GetReference().startswith("TP") or not text.IsVisible():
            continue
        layer = text.GetLayer()
        box, body = text_box(text), body_box(footprint)
        if gap(np.array(box[0]), np.array(box[1]), np.array(box[2]), np.array(box[3]), body) <= REFERENCE_REACH + 0.01:
            continue
        space = silk.space(layer, True)
        path = leader_path(space, box, body)
        if path is None:
            if footprint.GetReference() in design.SILKSCREEN_REQUIRED:
                missing.append(footprint.GetReference())
            else:
                # A designator far from its part without a leader names the wrong part as easily as its own.
                text.SetVisible(False)
                hidden.append(footprint.GetReference())
            continue
        for line in zip(path, path[1:]):
            add_leader_stroke(silk, board, group, layer, line)
    return missing


def add_leader_stroke(silk, board, group, layer, line):
    """One straight piece of a leader, a member of the group, claimed on the silkscreen."""
    stroke = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_SEGMENT)
    stroke.SetLayer(layer)
    stroke.SetWidth(pcbnew.FromMM(TEXT_THICKNESS))
    stroke.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(float(line[0][0])), pcbnew.FromMM(float(line[0][1]))))
    stroke.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(float(line[1][0])), pcbnew.FromMM(float(line[1][1]))))
    board.Add(stroke)
    group.AddItem(stroke)
    half = TEXT_THICKNESS / 2
    count = max(2, int(math.hypot(line[1][0] - line[0][0], line[1][1] - line[0][1]) / RASTER) + 1)
    for x, y in zip(np.linspace(line[0][0], line[1][0], count), np.linspace(line[0][1], line[1][1], count)):
        silk.claim(layer, (float(x) - half, float(y) - half, float(x) + half, float(y) + half))


LEADER_SEARCH = 1.5  # the path of a leader stays within this distance of its designator and its part
LEADER_LENGTH = 5.0  # longest leader
LEADER_SEGMENTS = 3  # most straight pieces of a leader


def leader_path(space, box, body):
    """The shortest path on the raster from just outside the designator's box to just outside the part's
    body through free cells, straightened into at most LEADER_SEGMENTS pieces; None if there is none."""
    x0 = min(box[0], body[0]) - LEADER_SEARCH
    y0 = min(box[1], body[1]) - LEADER_SEARCH
    x1 = max(box[2], body[2]) + LEADER_SEARCH
    y1 = max(box[3], body[3]) + LEADER_SEARCH
    xs = np.arange(x0, x1, RASTER)
    ys = np.arange(y0, y1, RASTER)
    grid_x, grid_y = np.meshgrid(xs, ys)
    half = TEXT_THICKNESS / 2
    free = space.free(grid_x - half, grid_y - half, grid_x + half, grid_y + half)

    def ring(target, low, high):
        distance = gap(grid_x, grid_y, grid_x, grid_y, target)
        return (distance >= low) & (distance <= high) & free

    starts = ring(box, LEADER_GAP + SILK_TO_SILK, LEADER_GAP + SILK_TO_SILK + 2 * RASTER)
    goals = ring(body, LEADER_GAP, LEADER_GAP + 2 * RASTER)
    if not starts.any() or not goals.any():
        return None
    rows, columns = free.shape
    previous = {}
    frontier = [tuple(int(value) for value in index) for index in np.argwhere(starts)]
    for node in frontier:
        previous[node] = None
    found = None
    while frontier and found is None:
        following = []
        for row, column in frontier:
            for step_row, step_column in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                node = (row + step_row, column + step_column)
                if 0 <= node[0] < rows and 0 <= node[1] < columns and free[node] and node not in previous:
                    previous[node] = (row, column)
                    if goals[node]:
                        found = node
                        break
                    following.append(node)
            if found is not None:
                break
        frontier = following
    if found is None:
        return None
    cells = []
    while found is not None:
        cells.append((float(xs[found[1]]), float(ys[found[0]])))
        found = previous[found]
    cells.reverse()
    # Straighten: from each corner go to the farthest cell that a straight free line reaches.
    path = [cells[0]]
    index = 0
    while index < len(cells) - 1:
        reach = index + 1
        for candidate in range(len(cells) - 1, index, -1):
            if segment_free(space, cells[index], cells[candidate]):
                reach = candidate
                break
        path.append(cells[reach])
        index = reach
    length = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(path, path[1:]))
    if len(path) - 1 > LEADER_SEGMENTS or length > LEADER_LENGTH:
        return None
    return path


def main():
    delete_leaders(board_builder.BOARD_FILE)
    deleted = delete_stale_texts(board_builder.BOARD_FILE)
    board = pcbnew.LoadBoard(str(board_builder.BOARD_FILE))
    silk = Silkscreen(board)
    moved = sum(footprint_graphics(silk, footprint) for footprint in board.GetFootprints())
    silk.update_bodies()
    unplaced = board_texts(silk, board)
    unmarked = pin_one_marks(silk, board)
    if unmarked:
        print("no free place for a pin-1 mark at " + " ".join(sorted(unmarked)))
    def priority(footprint):
        body = box_mm(footprint.GetBoundingBox(False, False))
        width = max(body[2] - body[0], body[3] - body[1])
        reference = footprint.GetReference()
        rank = (0 if reference.startswith("TP") else 1 if reference in design.SILKSCREEN_PREFERRED else 2 if required(reference)
                else 3 if width >= 3.0 else 4)
        return rank, -width

    footprints = []
    for footprint in board.GetFootprints():
        reference = footprint.GetReference()
        if reference.startswith(("H", "FID")) and reference[-1].isdigit() and footprint.GetAttributes() & pcbnew.FP_BOARD_ONLY:
            footprint.Reference().SetVisible(False)
        else:
            footprints.append(footprint)
    texts = {footprint.GetReference(): designator(board, footprint) for footprint in footprints}
    # The required designators go first, in the order of free_places(); parts soldered by hand before all,
    # because their designator must stand unmistakably at the part. A required designator that finds no
    # place, or only one farther than DISTANT_GAP from its part, moves to the front in a new attempt; the
    # attempt with the fewest such designators stays.
    hand = {item.reference for item in design.PARTS if item.assembly == design.HAND}
    required_footprints = [footprint for footprint in footprints if footprint.GetReference() in design.SILKSCREEN_REQUIRED]
    snapshot = {layer: list(boxes) for layer, boxes in silk.placed.items()}
    promoted = []
    best = None
    for _attempt in range(len(required_footprints)):
        silk.placed = {layer: list(boxes) for layer, boxes in snapshot.items()}
        silk.spaces = {}
        hidden = []
        distant = []
        pending = list(required_footprints)
        while pending:
            footprint = min(pending, key=lambda item: (item.GetReference() not in hand, item.GetReference() not in promoted,
                                                       free_places(silk, item, *texts[item.GetReference()])))
            pending.remove(footprint)
            text, layer = texts[footprint.GetReference()]
            text.SetLayer(layer)
            if not place_designator(silk, footprint, text, layer):
                hidden.append(footprint.GetReference())
            elif body_gap(footprint, text) > DISTANT_GAP:
                distant.append(footprint.GetReference())
        result = (len(hidden) + len(distant), len(hidden))
        if best is None or result < best[0]:
            best = (result, {layer: list(boxes) for layer, boxes in silk.placed.items()}, list(hidden),
                    {footprint.GetReference(): text_state(texts[footprint.GetReference()][0]) for footprint in required_footprints})
        if not hidden and not distant:
            break
        promoted += [reference for reference in hidden + distant if reference not in promoted]
    _result, silk.placed, hidden, states = best
    silk.spaces = {}
    for reference, state in states.items():
        restore_text(texts[reference][0], state)
    # The other designators by rank (priority()); within a rank, the one with the fewest free near places
    # first, so that more of them find a place.
    others = [footprint for footprint in footprints if footprint.GetReference() not in design.SILKSCREEN_REQUIRED]
    for rank in sorted({priority(footprint)[0] for footprint in others}):
        pending = [footprint for footprint in others if priority(footprint)[0] == rank]
        while pending:
            footprint = min(pending, key=lambda item: free_places(silk, item, *texts[item.GetReference()]))
            pending.remove(footprint)
            if not place_designator(silk, footprint, *texts[footprint.GetReference()]):
                hidden.append(footprint.GetReference())
    missing = leaders(silk, board, footprints, hidden)
    if missing:
        print("no free line for the leader of " + " ".join(sorted(missing)))
    pcbnew.SaveBoard(str(board_builder.BOARD_FILE), board)
    print(f"{deleted} stale board texts deleted")
    print(f"{moved} footprint silkscreen items moved to the fabrication layer; "
          f"{len(hidden)} references hidden on the silkscreen: {' '.join(sorted(hidden))}")
    if unplaced:
        raise SystemExit("no free place for the board texts " + ", ".join(repr(text) for text in unplaced))


if __name__ == "__main__":
    main()
