"""Checks the finished board for track angles and silkscreen layout; exits with 1 on any violation.

Run with KiCad's Python:  "<KiCad 9>/bin/python.exe" board_checks.py [board.kicad_pcb]

- Every straight track piece runs at a multiple of 45 degrees.
- Every visible silkscreen text reads from the bottom edge (0 degrees) or from the right edge
  (90 degrees) and overlaps no other text. Texts and pin-1 dots keep clear of solder-mask openings, vias and the board edge;
  texts also keep clear of the body of every part, pin-1 dots of every part but their own.
- No copper on any layer, planes included, lies within design.INSULATION_KEEPOUT_DIAMETER around a
  mounting hole whose screw belongs to the insulation path (design.INSULATED_HOLES), and every mounting
  hole is non-plated.
- No part lies on the display spacer pads or in the harness drop.
- The planes and supply nets meet plane_checks.py, and every supply pin has its capacitor within the
  distance of decoupling_checks.py.
"""

from __future__ import annotations

import pathlib
import sys

import pcbnew

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import board as board_builder  # noqa: E402
import decoupling_checks  # noqa: E402
import plane_checks  # noqa: E402
import silkscreen  # noqa: E402

# KiCad stores coordinates in whole nanometres; rounding from millimetres leaves up to 2 nm of skew.
ANGLE_TOLERANCE = 2


def is_octilinear(start, end):
    dx, dy = abs(end.x - start.x), abs(end.y - start.y)
    return min(dx, dy) <= ANGLE_TOLERANCE or abs(dx - dy) <= ANGLE_TOLERANCE


def uv(point):
    return pcbnew.ToMM(point.x) - board_builder.ORIGIN_X, board_builder.ORIGIN_Y - pcbnew.ToMM(point.y)


def track_angle_violations(board):
    violations = []
    for track in board.GetTracks():
        if track.Type() == pcbnew.PCB_TRACE_T and not is_octilinear(track.GetStart(), track.GetEnd()):
            u, v = uv(track.GetStart())
            violations.append(f"track {track.GetNetname()} on {board.GetLayerName(track.GetLayer())} at u {u:.2f}, "
                              f"v {v:.2f} is not at a multiple of 45 degrees")
    return violations


def silkscreen_texts(board):
    """Every visible text on a silkscreen layer: board texts, footprint fields and footprint texts."""
    texts = [drawing for drawing in board.GetDrawings() if drawing.GetClass() == "PCB_TEXT"]
    for footprint in board.GetFootprints():
        texts += list(footprint.GetFields())
        texts += [item for item in footprint.GraphicalItems() if item.GetClass() == "PCB_TEXT"]
    return [text for text in texts
            if text.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS) and text.IsVisible() and text.GetText()]


def silkscreen_violations(board):
    layout = silkscreen.Silkscreen(board)
    violations = []
    for text in silkscreen_texts(board):
        layer = text.GetLayer()
        name = f"silkscreen text {text.GetShownText(False)!r}"
        angle = silkscreen.reading_angle(text)
        if not any(abs(angle - allowed) < 0.01 for allowed in silkscreen.READING_ANGLES):
            violations.append(f"{name} reads at {angle:.0f} degrees")
        box = silkscreen.text_box(text)
        for reason, hit in (("lies on a solder-mask opening", layout.touches_mask(layer, box)),
                            ("lies on a via", layout.touches_via(box)),
                            ("lies within the board edge clearance", layout.near_edge(box)),
                            ("lies under a part", layout.under_part(layer, box))):
            if hit:
                violations.append(f"{name} {reason}")
    texts = silkscreen_texts(board)
    for index, first in enumerate(texts):
        for second in texts[index + 1:]:
            if first.GetLayer() == second.GetLayer() and silkscreen.overlaps(
                    silkscreen.text_box(first), silkscreen.text_box(second)):
                violations.append(f"silkscreen texts {first.GetShownText(False)!r} and "
                                  f"{second.GetShownText(False)!r} overlap")
    if board.FindFootprintByReference("J3") is not None:
        if len(silkscreen.cell_mark_strokes(board)) != 2:
            violations.append("the cell polarity mark (+ at J3 pin 1) is missing")
        elif layout.blocked(pcbnew.B_SilkS, silkscreen.cell_mark_box()):
            violations.append("the cell polarity mark (+ at J3 pin 1) lies on a pad, a via, a part or the edge")
    for footprint in board.GetFootprints():
        for item in footprint.GraphicalItems():
            if silkscreen.is_pin_one_dot(item) and item.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS):
                box = silkscreen.box_mm(item.GetBoundingBox())
                if layout.blocked(item.GetLayer(), box, owner=footprint.GetReference()):
                    violations.append(f"pin-1 mark of {footprint.GetReference()} lies on a pad, a via, a part or the edge")
    return violations


def copper_distances(board, centre):
    """Smallest distance in mm from the centre of a hole to copper, per copper layer."""
    point = pcbnew.VECTOR2I(pcbnew.FromMM(board_builder.ORIGIN_X + centre[0]), pcbnew.FromMM(board_builder.ORIGIN_Y - centre[1]))
    nearest = {}
    layers = list(board_builder.ALL_COPPER)

    def note(layer, shape):
        if shape is None:
            return
        distance = pcbnew.ToMM(shape.Distance(point)) if hasattr(shape, "Distance") else None
        if distance is not None:
            nearest[layer] = min(nearest.get(layer, 1e9), distance)

    for track in board.GetTracks():
        for layer in layers:
            if track.IsOnLayer(layer):
                note(layer, track.GetEffectiveShape(layer))
    for footprint in board.GetFootprints():
        for pad in footprint.Pads():
            for layer in layers:
                if pad.IsOnLayer(layer) and pad.IsOnCopperLayer() and pad.FlashLayer(layer):
                    note(layer, pad.GetEffectiveShape(layer))
    for zone in board.Zones():
        if zone.GetIsRuleArea():
            continue
        for layer in layers:
            if zone.IsOnLayer(layer) and zone.HasFilledPolysForLayer(layer):
                fill = zone.GetFilledPolysList(layer)
                if fill.OutlineCount():
                    if fill.Contains(point):
                        nearest[layer] = 0.0
                    else:
                        nearest[layer] = min(nearest.get(layer, 1e9), pcbnew.ToMM(fill.SquaredDistance(point) ** 0.5))
    return {board.GetLayerName(layer): distance for layer, distance in nearest.items()}


def hole_insulation_violations(board, report=False):
    violations = []
    radius = board_builder.design.INSULATION_KEEPOUT_DIAMETER / 2
    for reference, centre in board_builder.design.MOUNTING_HOLES.items():
        footprint = board.FindFootprintByReference(reference)
        for pad in footprint.Pads() if footprint else []:
            if pad.GetAttribute() != pcbnew.PAD_ATTRIB_NPTH:
                violations.append(f"mounting hole {reference} is plated")
        hole_radius = max((pcbnew.ToMM(pad.GetDrillSize().x) / 2 for pad in footprint.Pads()), default=0) if footprint else 0
        distances = copper_distances(board, centre)
        if report:
            print(f"{reference}: copper to hole wall " + ", ".join(
                f"{layer} {distance - hole_radius:.2f} mm" for layer, distance in sorted(distances.items())))
        if reference in board_builder.design.INSULATED_HOLES:
            for layer, distance in distances.items():
                if distance < radius - 0.001:
                    violations.append(f"copper on {layer} lies {distance:.2f} mm from the centre of {reference}, "
                                      f"inside the {2 * radius:.1f} mm insulation keep-out")
    return violations


def display_zone_violations(board):
    """No part on the spacer pads around the display screw holes or in the harness drop beside J4."""
    import math
    violations = []
    design = board_builder.design
    screw_holes = {f"H{index}" for index in range(6, 6 + len(design.DISPLAY_FOOT_PADS))}
    for footprint in board.GetFootprints():
        reference = footprint.GetReference()
        if footprint.IsFlipped() or reference in screw_holes:
            continue
        courtyard = footprint.GetCourtyard(pcbnew.F_CrtYd)
        if not courtyard.OutlineCount():
            continue
        box = courtyard.BBox()
        u0, u1 = pcbnew.ToMM(box.GetLeft()) - board_builder.ORIGIN_X, pcbnew.ToMM(box.GetRight()) - board_builder.ORIGIN_X
        v0, v1 = board_builder.ORIGIN_Y - pcbnew.ToMM(box.GetBottom()), board_builder.ORIGIN_Y - pcbnew.ToMM(box.GetTop())
        for centre in design.DISPLAY_FOOT_PADS:
            nearest = (min(max(centre[0], u0), u1), min(max(centre[1], v0), v1))
            if math.hypot(nearest[0] - centre[0], nearest[1] - centre[1]) < design.DISPLAY_FOOT_PAD_DIAMETER / 2 - 1e-3:
                violations.append(f"{reference} lies on the display spacer pad at u {centre[0]}, v {centre[1]}")
        for z0, w0, z1, w1 in design.DISPLAY_PART_FREE:
            if u0 < z1 - 1e-3 and z0 < u1 - 1e-3 and v0 < w1 - 1e-3 and w0 < v1 - 1e-3:
                violations.append(f"{reference} lies in the display harness drop")
    return violations


HOLE_TO_HOLE = 0.25  # JLCPCB's minimum spacing between drilled holes


def hole_spacing_violations(board):
    """Every drilled hole keeps HOLE_TO_HOLE to every other, also within one net: KiCad's DRC leaves out a via
    hole inside a pad hole of its own net."""
    holes = [(f"{footprint.GetReference()} pad {pad.GetNumber()}", pad.GetEffectiveHoleShape(), pad.GetPosition())
             for footprint in board.GetFootprints() for pad in footprint.Pads() if pad.HasHole()]
    holes += [(f"via {item.GetNetname()}", item.GetEffectiveHoleShape(), item.GetPosition())
              for item in board.GetTracks() if isinstance(item, pcbnew.PCB_VIA)]
    reach = pcbnew.FromMM(5)
    violations = []
    for index, (name, shape, position) in enumerate(holes):
        for other_name, other_shape, other_position in holes[index + 1:]:
            if abs(position.x - other_position.x) > reach or abs(position.y - other_position.y) > reach:
                continue
            if shape.Collide(other_shape, pcbnew.FromMM(HOLE_TO_HOLE)):
                violations.append(f"holes of {name} at u {pcbnew.ToMM(position.x) - board_builder.ORIGIN_X:.3f} "
                                  f"v {board_builder.ORIGIN_Y - pcbnew.ToMM(position.y):.3f} and {other_name} closer than "
                                  f"{HOLE_TO_HOLE} mm")
    return violations


def board_violations(board, report=False):
    violations = track_angle_violations(board) + silkscreen_violations(board) + hole_insulation_violations(board, report=report)
    violations += hole_spacing_violations(board)
    violations += plane_checks.plane_violations(board, report=report)
    violations += decoupling_checks.decoupling_violations(board, report=report)
    violations += display_zone_violations(board)
    return violations


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else str(board_builder.BOARD_FILE)
    board = pcbnew.LoadBoard(path)
    violations = board_violations(board, report=True)
    for violation in violations:
        print(violation)
    board.BuildConnectivity()
    open_connections = board.GetConnectivity().GetUnconnectedCount(True)
    if open_connections:
        print(f"not routed yet: {open_connections} open connections; the track angle, supply width and 3V3 stub "
              "checks cover only the copper laid so far")
    print(f"board checks: {len(violations)} violations")
    if violations:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
