"""Lays out the silkscreen of the routed board for JLCPCB.

Run with KiCad's Python after finish.py:  "<KiCad 9>/bin/python.exe" silkscreen.py

- Footprint silkscreen that touches a solder-mask opening or lies within 0.3 mm of the board edge
  moves to the fabrication layer, where it still shows in the assembly drawings.
- Each reference designator takes the first free place around its part (above, below, left, right,
  then turned), 1.0 mm high; where no place is free it is hidden on the silkscreen. The assembly
  drawings of release.py print every designator. Test points come first, then the large parts, then
  the small passives. Function labels and test-point names may take the place of ground stitching
  vias, which are then deleted.
- A filled dot marks pin 1 of every diode, transistor and IC.
- Board texts: the labels of design.SILKSCREEN_LABELS (name and revision, serial-number field,
  function labels), the pin-1 mark of J5 and the short pad labels of design.PIN_LABELS, each level
  with its pad. Other board texts are deleted. The "+" of the cell connector J3 is drawn as two
  strokes at CELL_MARK; its label goes to the fabrication layer.
- Texts read from the bottom edge (0 degrees) or from the right edge (90 degrees), the two reading
  directions IPC-7351B allows for reference designators, and keep clear of solder-mask openings, vias,
  the board edge and the bodies of the parts. board_checks.py verifies this.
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
TEXT_THICKNESS = 0.15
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
TEST_POINT_REACH = 2.5  # test-point names may also take the place of ground stitching vias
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
        self.vias = [grow(box_mm(item.GetBoundingBox()), SILK_TO_VIA) for item in board.GetTracks()
                     if item.Type() == pcbnew.PCB_VIA_T]
        self.stitching = stitching_vias(board)
        self.removed_vias = []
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

    def under_part(self, layer, box, owner=None):
        """True if the box overlaps the body of a part on this side other than the owner."""
        return any(overlaps(box, body) for reference, body in self.bodies[layer] if reference != owner)

    def blocked(self, layer, box, owner=None):
        return (self.touches_mask(layer, box) or self.near_edge(box) or self.touches_via(box)
                or self.under_part(layer, box, owner))

    def free_over_stitching(self, layer, box, owner=None):
        """free(), but ground stitching vias under the box may give way (remove_stitching)."""
        stitching = {grow(box_mm(via.GetBoundingBox()), SILK_TO_VIA) for via in self.stitching}
        vias = [via for via in self.vias if via not in stitching]
        blocked = (self.touches_mask(layer, box) or self.near_edge(box) or any(overlaps(box, via) for via in vias)
                   or self.under_part(layer, box, owner))
        return not blocked and not any(overlaps(grow(box, SILK_TO_SILK), other) for other in self.placed[layer])

    def free(self, layer, box, owner=None):
        return (not self.blocked(layer, box, owner)
                and not any(overlaps(grow(box, SILK_TO_SILK), other) for other in self.placed[layer]))

    def claim(self, layer, box):
        self.placed[layer].append(box)
        for (space_layer, _with_stitching), space in self.spaces.items():
            if space_layer == layer:
                space.take(grow(box, SILK_TO_SILK))

    def space(self, layer, with_stitching=True):
        if (layer, with_stitching) not in self.spaces:
            self.spaces[layer, with_stitching] = FreeSpace(self, layer, with_stitching)
        return self.spaces[layer, with_stitching]

    def remove_stitching(self, box):
        """Marks the ground stitching vias under a box for deletion, so a function label can take their
        place; delete_blocks() deletes them from the saved file."""
        for via in [via for via in self.stitching if overlaps(box, grow(box_mm(via.GetBoundingBox()), SILK_TO_VIA))]:
            self.stitching.remove(via)
            self.vias.remove(grow(box_mm(via.GetBoundingBox()), SILK_TO_VIA))
            self.removed_vias.append(via.m_Uuid.AsString())
            self.spaces = {}


def stitching_vias(board):
    """GND vias that join only the pours to the In1 plane: no track ends at them, and none is the nearest
    ground via of a long-signal via, which carries that signal's return current between the planes."""
    track_ends = set()
    for track in board.GetTracks():
        if track.Type() == pcbnew.PCB_TRACE_T:
            track_ends.update({(track.GetStart().x, track.GetStart().y), (track.GetEnd().x, track.GetEnd().y)})
    vias = [item for item in board.GetTracks() if item.Type() == pcbnew.PCB_VIA_T]
    ground_vias = [via for via in vias if via.GetNetname() == "GND"]
    return_vias = set()
    for via in vias:
        if via.GetNetname() in design.LONG_SIGNALS and ground_vias:
            position = via.GetPosition()
            nearest = min(ground_vias, key=lambda ground: (ground.GetPosition() - position).EuclideanNorm())
            return_vias.add(nearest.m_Uuid.AsString())
    return [via for via in ground_vias if (via.GetPosition().x, via.GetPosition().y) not in track_ends
            and via.m_Uuid.AsString() not in return_vias]


class FreeSpace:
    """Raster of one silkscreen side in which a cell is taken where no text may reach: solder-mask openings,
    vias, part bodies, the edge zone and the texts placed so far. A summed-area table answers for many
    text positions at once whether a box covers only free cells."""

    def __init__(self, silk, layer, with_stitching=True):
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
        stitching = set() if with_stitching else {box_mm(via.GetBoundingBox()) for via in silk.stitching}
        vias = [box for box in silk.vias if grow(box, -SILK_TO_VIA) not in stitching]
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


def place_text(silk, item, layer, target, reach, angles=READING_ANGLES, over_stitching=False):
    """Moves a text, in one of the reading directions, to the free place nearest to the target box within
    reach, and claims it; True if one was found. Otherwise the text keeps its place and angle. The place
    counts the gap to the target and, less, the offset from the target's centre. With over_stitching the
    text may take the place of ground stitching vias, which are then deleted."""
    space = silk.space(layer, not over_stitching)
    best = None
    original_angle, original_position = item.GetTextAngleDegrees(), item.GetPosition()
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
        free = space.free(x0 - margin, y0 - margin, x1 + margin, y1 + margin)
        distance = gap(x0, y0, x1, y1, target)
        off_centre = np.hypot((x0 + x1) / 2 - centre[0], (y0 + y1) / 2 - centre[1])
        score = np.where(free & (distance <= reach), distance + 0.2 * off_centre, np.inf)
        index = int(np.argmin(score))
        if np.isfinite(score[index]) and (best is None or score[index] < best[0] - 1e-9):
            best = (float(score[index]), angle, float(x0[index] - offset[0]), float(y0[index] - offset[1]))
        item.SetPosition(position)
    if best is None:
        item.SetTextAngleDegrees(original_angle)
        item.SetPosition(original_position)
        return False
    _score, angle, x, y = best
    item.SetTextAngleDegrees(angle)
    item.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
    if over_stitching:
        silk.remove_stitching(text_box(item))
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
    """Box of a text that also holds the same text in Altium's stroke font, whose characters each take
    one text height along the line and whose strokes reach 0.19 of the height beyond the glyph cell."""
    left, top, right, bottom = box_mm(text.GetBoundingBox())
    height = mm(text.GetTextSize().y)
    length = (len(text.GetText()) + 0.04) * height
    across = 1.38 * height
    half_x, half_y = (length / 2, across / 2) if int(round(text.GetTextAngleDegrees())) % 180 == 0 else (across / 2, length / 2)
    centre_x, centre_y = (left + right) / 2, (top + bottom) / 2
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
        if silk.touches_mask(layer, box) or silk.near_edge(box):
            item.SetLayer(pcbnew.F_Fab if layer == pcbnew.F_SilkS else pcbnew.B_Fab)
            moved += 1
        else:
            silk.claim(layer, box)
    return moved


def place_reference(silk, footprint):
    text = footprint.Reference()
    layer = pcbnew.B_SilkS if footprint.IsFlipped() else pcbnew.F_SilkS
    text.SetLayer(layer)
    text.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(TEXT_HEIGHT), pcbnew.FromMM(TEXT_HEIGHT)))
    text.SetTextThickness(pcbnew.FromMM(TEXT_THICKNESS))
    text.SetKeepUpright(True)
    body = body_box(footprint)
    placed = place_text(silk, text, layer, body, REFERENCE_REACH)
    if not placed and footprint.GetReference().startswith("TP"):
        placed = place_text(silk, text, layer, body, TEST_POINT_REACH, over_stitching=True)
    if placed:
        text.SetVisible(True)
        return True
    text.SetVisible(False)
    return False


LAYER_NAMES = {pcbnew.F_SilkS: "F.SilkS", pcbnew.B_SilkS: "B.SilkS"}


def label_layer(side):
    return pcbnew.B_SilkS if side == design.BOTTOM_SIDE else pcbnew.F_SilkS


def label_layers():
    """(text, layer) of every label; a text may stand on both sides."""
    return {(text, label_layer(side)) for text, _u, _v, _size, _bold, _near, side in design.SILKSCREEN_LABELS}


def is_kept_text(text, layer_name):
    """A board text that stays: a label on its side, a Tag-Connect pin legend, the pin-1 mark of J5 or
    the cell connector's "+"."""
    return (any(text == label and layer_name == LAYER_NAMES[layer] for label, layer in label_layers()) or text in PIN_LEGENDS
            or text == "1" and layer_name == "F.SilkS" or text in (CELL_LABEL, "+") and layer_name == "B.SilkS")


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
    return delete_blocks(board_file, "gr_text", lambda block: not is_kept_text(block[1], sexp.find(block, "layer")[1]))


def board_texts(silk, board):
    """Puts the labels of design.SILKSCREEN_LABELS at their anchors, adds the pin-1 mark of J5 and
    moves each text to the nearest free place. delete_stale_texts() has removed every other text."""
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
            drawing.SetLayer(pcbnew.F_Fab)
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
    unplaced = []
    on_silkscreen = [drawing for drawing in board.GetDrawings() if drawing.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS)]
    for drawing in on_silkscreen:
        if drawing.GetClass() != "PCB_TEXT":
            silk.claim(drawing.GetLayer(), box_mm(drawing.GetBoundingBox()))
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
                  or place_text(silk, drawing, layer, target, LABEL_REACH, over_stitching=True)
                  or place_text(silk, drawing, layer, target, LABEL_FALLBACK_REACH if near else BOARD_LABEL_REACH,
                                over_stitching=True)):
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
    within PIN_LABEL_REACH and claims it; ground stitching vias may give way. True if one was found."""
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
    for with_stitching in (True, False):
        space = silk.space(layer, with_stitching)
        margin = PLACEMENT_MARGIN
        free = space.free(lefts - margin, tops - margin, lefts + width + margin, tops + height + margin)
        for index in order:
            if free[index]:
                item.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(float(lefts[index] - offset[0])), pcbnew.FromMM(float(tops[index] - offset[1]))))
                if not with_stitching:
                    silk.remove_stitching(text_box(item))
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
            label.SetPosition(pad.GetPosition())
            if not place_level(silk, label, layer, box_mm(pad.GetBoundingBox())):
                missing.append(f"{text} ({reference} pad {number})")
                label.SetLayer(pcbnew.F_Fab if layer == pcbnew.F_SilkS else pcbnew.B_Fab)
    return missing


PIN_ONE_RADIUS = 0.1  # filled dot, 0.35 mm across with the 0.15 mm line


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
        if not placed:
            dot.SetLayer(pcbnew.B_Fab if footprint.IsFlipped() else pcbnew.F_Fab)
            dot.SetStart(pad.GetPosition())
            dot.SetEnd(pad.GetPosition() + pcbnew.VECTOR2I(pcbnew.FromMM(PIN_ONE_RADIUS), 0))
            unmarked.append(reference)
    return unmarked


def main():
    deleted = delete_stale_texts(board_builder.BOARD_FILE)
    board = pcbnew.LoadBoard(str(board_builder.BOARD_FILE))
    silk = Silkscreen(board)
    moved = sum(footprint_graphics(silk, footprint) for footprint in board.GetFootprints())
    silk.update_bodies()
    unplaced = board_texts(silk, board)
    unplaced += pad_labels(silk, board)
    unmarked = pin_one_marks(silk, board)
    if unmarked:
        print("no free place for a pin-1 mark at " + " ".join(sorted(unmarked)))
    def priority(footprint):
        body = box_mm(footprint.GetBoundingBox(False, False))
        width = max(body[2] - body[0], body[3] - body[1])
        rank = 0 if footprint.GetReference().startswith("TP") else 1 if width >= 3.0 else 2
        return rank, -width

    footprints = sorted(board.GetFootprints(), key=priority)
    hidden = []
    for footprint in footprints:
        reference = footprint.GetReference()
        if reference.startswith(("H", "FID")) and reference[-1].isdigit() and footprint.GetAttributes() & pcbnew.FP_BOARD_ONLY:
            footprint.Reference().SetVisible(False)
            continue
        if not place_reference(silk, footprint):
            hidden.append(reference)
    pcbnew.SaveBoard(str(board_builder.BOARD_FILE), board)
    del board
    removed = set(silk.removed_vias)
    if removed:
        delete_blocks(board_builder.BOARD_FILE, "via", lambda block: sexp.find(block, "uuid")[1] in removed)
        board = pcbnew.LoadBoard(str(board_builder.BOARD_FILE))
        pcbnew.ZONE_FILLER(board).Fill(board.Zones())
        pcbnew.SaveBoard(str(board_builder.BOARD_FILE), board)
    print(f"{deleted} stale board texts deleted; {len(removed)} ground stitching vias gave way to function labels")
    print(f"{moved} footprint silkscreen items moved to the fabrication layer; "
          f"{len(hidden)} references hidden on the silkscreen: {' '.join(sorted(hidden))}")
    if unplaced:
        raise SystemExit("no free place for the board texts " + ", ".join(repr(text) for text in unplaced))


if __name__ == "__main__":
    main()
