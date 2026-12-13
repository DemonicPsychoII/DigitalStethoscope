"""Writes the KiCad design as a line-based exchange file for the Altium build script (altium/scripts/build_altium.pas).

Run with KiCad's Python:  "<KiCad 9>/bin/python.exe" altium_export.py <output.txt>

Units: lengths are integer nanometres in board coordinates (origin at the outline's lower left corner,
y up), schematic positions are integer mils (y up from the sheet's lower edge), angles are integer
millidegrees counter-clockwise.
"""

from __future__ import annotations

import fnmatch
import math
import pathlib
import re
import sys

import pcbnew

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import board as board_builder  # noqa: E402
import design  # noqa: E402
import library  # noqa: E402
import schematic  # noqa: E402
import sexp  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
PROJECT = HERE.parent
BOARD_FILE = PROJECT / "DigitalStethoscope.kicad_pcb"
RULES_FILE = PROJECT / "DigitalStethoscope.kicad_dru"
ORIGIN = pcbnew.VECTOR2I(pcbnew.FromMM(100.0), pcbnew.FromMM(100.0))
PLANE_LAYERS = [*board_builder.GROUND_LAYERS, board_builder.POWER_LAYER]


def copper_layer_names() -> dict[int, str]:
    """Altium names of the copper layers: the ground and power layers become internal planes PLANE1..n, the
    other inner layers signal layers MID1..n, each numbered from the top."""
    names = {pcbnew.F_Cu: "TOP", pcbnew.B_Cu: "BOTTOM"}
    planes = signals = 0
    for layer in board_builder.ALL_COPPER[1:-1]:
        if layer in PLANE_LAYERS:
            planes += 1
            names[layer] = f"PLANE{planes}"
        else:
            signals += 1
            names[layer] = f"MID{signals}"
    return names


COPPER_LAYERS = copper_layer_names()
LAYERS = {
    **COPPER_LAYERS,
    pcbnew.F_SilkS: "TOPOVERLAY", pcbnew.B_SilkS: "BOTTOMOVERLAY",
    pcbnew.F_Paste: "TOPPASTE", pcbnew.B_Paste: "BOTTOMPASTE",
    pcbnew.F_Mask: "TOPSOLDER", pcbnew.B_Mask: "BOTTOMSOLDER",
    pcbnew.F_Fab: "MECH13", pcbnew.B_Fab: "MECH14", pcbnew.F_CrtYd: "MECH15", pcbnew.B_CrtYd: "MECH16",
}


def nm(value: int) -> int:
    return int(value)


def board_x(value: int) -> int:
    return int(value - ORIGIN.x)


def board_y(value: int) -> int:
    return int(ORIGIN.y - value)


def angle(value_degrees: float) -> int:
    return int(round(value_degrees * 1000)) % 360000


def clean(text: str) -> str:
    return str(text).replace("|", "/").replace("\n", " ")


NON_PLATED_LAND_INSET = pcbnew.FromMM(0.05)


class Writer:
    def __init__(self):
        self.lines: list[str] = []

    def add(self, *fields):
        self.lines.append("|".join(clean(field) if isinstance(field, str) else str(field) for field in fields))


def pad_record(pad, transform):
    """Returns the pad fields; transform maps a KiCad point to output (x, y)."""
    shape = pad.GetShape()
    size = pad.GetSize()
    kind = {pcbnew.PAD_SHAPE_RECT: "RECT", pcbnew.PAD_SHAPE_CIRCLE: "ROUND", pcbnew.PAD_SHAPE_OVAL: "OVAL",
            pcbnew.PAD_SHAPE_ROUNDRECT: "RRECT", pcbnew.PAD_SHAPE_CUSTOM: "CUSTOM"}.get(shape, "RECT")
    corner = int(round(pad.GetRoundRectRadiusRatio() * 200)) if kind == "RRECT" else 0
    attribute = pad.GetAttribute()
    layers = pad.GetLayerSet()
    if attribute in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
        layer = "MULTI"
    elif layers.Contains(pcbnew.B_Cu):
        layer = "BOTTOM"
    else:
        layer = "TOP"
    drill = pad.GetDrillSize()
    if attribute in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
        hole_shape = "SLOT" if drill.x != drill.y else "ROUND"
        hole_width, hole_length = min(drill.x, drill.y), max(drill.x, drill.y)
    else:
        hole_shape, hole_width, hole_length = "NONE", 0, 0
    plated = 0 if attribute == pcbnew.PAD_ATTRIB_NPTH else 1
    paste = 1 if (layers.Contains(pcbnew.F_Paste) or layers.Contains(pcbnew.B_Paste)) else 0
    mask = 1 if (layers.Contains(pcbnew.F_Mask) or layers.Contains(pcbnew.B_Mask)) else 0
    x, y = transform(pad.GetPosition())
    rotation = pad.GetOrientationDegrees()
    if hole_shape == "SLOT" and drill.y > drill.x:
        slot_rotation = 90
    else:
        slot_rotation = 0
    size_x, size_y = size.x, size.y
    if kind == "CUSTOM":
        kind, size_x, size_y = "ROUND", pad.GetSizeX(), pad.GetSizeY()
    side = pcbnew.B_Cu if layer == "BOTTOM" else pcbnew.F_Cu
    paste_margin = pad.GetSolderPasteMargin(pcbnew.B_Paste if side == pcbnew.B_Cu else pcbnew.F_Paste)
    paste_expansion = min(paste_margin.x, paste_margin.y)
    mask_opening = pad.GetSolderMaskExpansion(pcbnew.B_Mask if side == pcbnew.B_Cu else pcbnew.F_Mask)
    if attribute == pcbnew.PAD_ATTRIB_NPTH:
        # Altium plots the copper of a non-plated pad as a flash; a land just inside the hole wall leaves no
        # copper after drilling, and the mask expansion keeps the mask opening at the hole edge.
        opening = max(size.x, drill.x) + 2 * mask_opening
        size_x = size_y = drill.x - NON_PLATED_LAND_INSET
        mask_opening = (opening - size_x) // 2
    return [pad.GetNumber(), x, y, angle(rotation), kind, nm(size_x), nm(size_y), corner, layer, hole_shape,
            nm(hole_width), nm(hole_length), angle(slot_rotation), plated, paste, mask, nm(paste_expansion),
            nm(mask_opening)]


def graphic_records(item, transform, prefix, owner, writer):
    layer = "OUTLINE" if item.GetLayer() == pcbnew.Edge_Cuts else LAYERS.get(item.GetLayer())
    if layer is None:
        return
    shape = item.GetShape()
    width = nm(item.GetWidth())
    if shape == pcbnew.SHAPE_T_SEGMENT:
        x1, y1 = transform(item.GetStart())
        x2, y2 = transform(item.GetEnd())
        writer.add(prefix + "TRACK", owner, layer, x1, y1, x2, y2, width)
    elif shape == pcbnew.SHAPE_T_RECT:
        corners = item.GetRectCorners()
        points = [transform(corner) for corner in corners]
        if item.IsFilled():
            writer.add(prefix + "REGION", owner, layer, len(points), *[value for point in points for value in point])
        for index in range(4):
            x1, y1 = points[index]
            x2, y2 = points[(index + 1) % 4]
            writer.add(prefix + "TRACK", owner, layer, x1, y1, x2, y2, max(width, 50000))
    elif shape in (pcbnew.SHAPE_T_CIRCLE, pcbnew.SHAPE_T_ARC):
        centre = item.GetCenter()
        cx, cy = transform(centre)
        radius = nm(item.GetRadius())
        if shape == pcbnew.SHAPE_T_CIRCLE:
            start_angle, end_angle = 0, 360000
        else:
            sx, sy = transform(item.GetStart())
            ex, ey = transform(item.GetEnd())
            mx, my = transform(item.GetArcMid())
            a_start = math.degrees(math.atan2(sy - cy, sx - cx))
            a_end = math.degrees(math.atan2(ey - cy, ex - cx))
            a_mid = math.degrees(math.atan2(my - cy, mx - cx))
            # Altium arcs run counter-clockwise from start to end; pick the order that passes the midpoint.
            def ccw_between(a, b, m):
                span = (b - a) % 360
                return (m - a) % 360 <= span
            if not ccw_between(a_start, a_end, a_mid):
                a_start, a_end = a_end, a_start
            start_angle, end_angle = angle(a_start), angle(a_end)
        if shape == pcbnew.SHAPE_T_CIRCLE and item.IsFilled():
            writer.add(prefix + "FILLCIRCLE", owner, layer, cx, cy, radius)
        else:
            writer.add(prefix + "ARC", owner, layer, cx, cy, radius, start_angle, end_angle, max(width, 50000))
    elif shape == pcbnew.SHAPE_T_POLY:
        polygon = item.GetPolyShape()
        for outline_index in range(polygon.OutlineCount()):
            chain = polygon.Outline(outline_index)
            points = [transform(chain.CPoint(index)) for index in range(chain.PointCount())]
            if item.IsFilled() or layer in ("TOPPASTE", "BOTTOMPASTE"):
                writer.add(prefix + "REGION", owner, layer, len(points), *[value for point in points for value in point])
            else:
                for index in range(len(points)):
                    x1, y1 = points[index]
                    x2, y2 = points[(index + 1) % len(points)]
                    writer.add(prefix + "TRACK", owner, layer, x1, y1, x2, y2, max(width, 50000))


MICROPHONE_FOOTPRINT = "T5848"  # the footprint that library.mic_footprint() writes


def custom_pad_extras(pad, transform, prefix, owner, writer, net):
    """The microphone GND ring (library.mic_footprint): copper and mask ring drawn as arcs around the sound hole."""
    ring_offset = ring_radius = library.MICROPHONE_RING_RADIUS
    ring_width = library.MICROPHONE_RING_WIDTH
    orientation = math.radians(pad.GetOrientationDegrees())
    centre = pad.GetPosition() + pcbnew.VECTOR2I(int(pcbnew.FromMM(-ring_offset * math.cos(orientation))),
                                                 int(pcbnew.FromMM(ring_offset * math.sin(orientation))))
    cx, cy = transform(centre)
    writer.add(prefix + "ARC", owner, "TOP", cx, cy, pcbnew.FromMM(ring_radius), 0, 360000, pcbnew.FromMM(ring_width), net)
    writer.add(prefix + "ARC", owner, "TOPSOLDER", cx, cy, pcbnew.FromMM(ring_radius), 0, 360000, pcbnew.FromMM(ring_width + 0.1), "")


def custom_pad_region(pad, transform, owner, writer):
    """The copper of a custom pad (the solder jumpers' half-round pads) as a region on the pad's net; the PAD
    record carries only the anchor shape."""
    for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
        if not pad.IsOnLayer(layer):
            continue
        polygon = pad.GetEffectivePolygon(layer, pcbnew.ERROR_INSIDE)
        for index in range(polygon.OutlineCount()):
            chain = polygon.Outline(index)
            points = [transform(chain.CPoint(point)) for point in range(chain.PointCount())]
            writer.add("CREGION", owner, LAYERS[layer], len(points), *[value for point in points for value in point],
                       pad.GetNetname())


ALTIUM_MODEL_LIMIT = 1_000_000  # bytes; Altium embeds each model in the PcbDoc, which stays under 5 MiB
ALTIUM_LARGE_MODELS_KEPT = {"WIRELM-SMD_ESP32-S3-WROOM-1.step"}
# KiCad's models of chip resistors, capacitors and inductors; Altium embeds one copy per part.
CHIP_MODEL = re.compile(r"[RCL]_\d{4}_\d{4}Metric\.step")


def model_records(footprint, prefix, owner, writer, flipped=False):
    """3D bodies for the Altium PCB. The LCSC package models of 1 to 3 MB stay out, except the module's, and so
    do the chip resistors, capacitors and inductors, because Altium embeds every model in the PcbDoc once per
    part; the release STEP from KiCad has all of them."""
    for model in footprint.Models():
        path = pathlib.Path(model.m_Filename.replace("${KIPRJMOD}", str(PROJECT)))
        filename = path.name
        if CHIP_MODEL.fullmatch(filename):
            continue
        if path.exists() and path.stat().st_size > ALTIUM_MODEL_LIMIT and filename not in ALTIUM_LARGE_MODELS_KEPT:
            continue
        offset = model.m_Offset
        rotation = model.m_Rotation
        writer.add(prefix + "BODY", owner, filename, angle(rotation.x), angle(rotation.y), angle(rotation.z),
                   int(round(offset.x * 1e6)), int(round(offset.y * 1e6)), int(round(offset.z * 1e6)), 1 if flipped else 0)


def write_outline_loop(board, absolute, writer):
    """Board outline as one counter-clockwise loop: L (line) or A (arc) segments, each from its start vertex."""
    segments = []
    for drawing in board.GetDrawings():
        if not (isinstance(drawing, pcbnew.PCB_SHAPE) and drawing.GetLayer() == pcbnew.Edge_Cuts):
            continue
        start, end = absolute(drawing.GetStart()), absolute(drawing.GetEnd())
        if drawing.GetShape() == pcbnew.SHAPE_T_ARC:
            centre = absolute(drawing.GetCenter())
            segments.append({"kind": "A", "start": start, "end": end, "centre": centre, "radius": int(drawing.GetRadius()),
                             "mid": absolute(drawing.GetArcMid())})
        else:
            segments.append({"kind": "L", "start": start, "end": end})
    loop = [segments.pop(0)]
    while segments:
        tail = loop[-1]["end"]
        for index, segment in enumerate(segments):
            if math.dist(segment["start"], tail) < 1000:
                loop.append(segments.pop(index))
                break
            if math.dist(segment["end"], tail) < 1000:
                segment = segments.pop(index)
                segment["start"], segment["end"] = segment["end"], segment["start"]
                loop.append(segment)
                break
        else:
            raise SystemExit("board outline is not closed")
    area = sum(s["start"][0] * s["end"][1] - s["end"][0] * s["start"][1] for s in loop)
    if area < 0:
        loop = [dict(s, start=s["end"], end=s["start"]) for s in reversed(loop)]
    fields = []
    for segment in loop:
        if segment["kind"] == "A":
            cx, cy = segment["centre"]
            a1 = math.degrees(math.atan2(segment["start"][1] - cy, segment["start"][0] - cx))
            a2 = math.degrees(math.atan2(segment["end"][1] - cy, segment["end"][0] - cx))
            fields += ["A", segment["start"][0], segment["start"][1], cx, cy, segment["radius"], angle(a1), angle(a2)]
        else:
            fields += ["L", segment["start"][0], segment["start"][1], 0, 0, 0, 0, 0]
    writer.add("BOUTLINE", len(loop), *fields)


def export_library(writer):
    pretty = str(PROJECT / "DigitalStethoscope.pretty")
    for path in sorted((PROJECT / "DigitalStethoscope.pretty").glob("*.kicad_mod")):
        footprint = pcbnew.FootprintLoad(pretty, path.stem)

        def local(point):
            return int(point.x), int(-point.y)

        description = footprint.GetLibDescription()
        writer.add("LIBFP", path.stem, description)
        for pad in footprint.Pads():
            writer.add("LPAD", path.stem, *pad_record(pad, local))
            if path.stem == MICROPHONE_FOOTPRINT and pad.GetShape() == pcbnew.PAD_SHAPE_CUSTOM:
                custom_pad_extras(pad, local, "L", path.stem, writer, "")
        for item in footprint.GraphicalItems():
            if isinstance(item, pcbnew.PCB_SHAPE):
                graphic_records(item, local, "L", path.stem, writer)
        model_records(footprint, "L", path.stem, writer)


def text_anchor(text, absolute):
    """Altium places a text by the lower-left corner of its first glyph cell, KiCad by its centre. In
    Altium's stroke font each character advances by the text height and the strokes reach 0.19 of the
    height beyond the cells, so the glyph box spans -0.19 h ... (n - 0.15) h along the line and
    -0.19 h ... 1.19 h across it. The anchor puts the centre of that box, turned with the text, on the
    centre of the KiCad text."""
    box = text.GetBoundingBox()
    turn = int(round(text.GetTextAngleDegrees())) % 360
    height = text.GetTextSize().y
    centre_x, centre_y = absolute(box.GetCenter())
    radians = math.radians(turn)
    offset_x, offset_y = -(len(text.GetText()) - 0.34) * height / 2, -height / 2
    if text.IsMirrored():
        offset_x = -offset_x
    return (int(round(centre_x + offset_x * math.cos(radians) - offset_y * math.sin(radians))),
            int(round(centre_y + offset_x * math.sin(radians) + offset_y * math.cos(radians))))


def designator_record(footprint, absolute):
    """Visibility, anchor, angle and height of the reference designator on the silkscreen."""
    text = footprint.Reference()
    visible = text.IsVisible() and text.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS)
    x, y = text_anchor(text, absolute)
    return 1 if visible else 0, x, y, angle(text.GetTextAngleDegrees()), nm(text.GetTextSize().y)


def export_stackup(writer):
    """STACKCOPPER per copper layer, STACKDIELECTRIC under the copper layer above it, STACKMASK per side;
    thicknesses in nm, relative permittivity times 1000."""
    copper_above = None
    for layer, kind, thickness, material, permittivity in board_builder.STACKUP:
        if kind == "copper":
            copper_above = LAYERS[getattr(pcbnew, layer.replace(".", "_"))]
            writer.add("STACKCOPPER", copper_above, round(thickness * 1e6))
        elif kind in ("prepreg", "core"):
            writer.add("STACKDIELECTRIC", copper_above, kind.upper(), material, round(thickness * 1e6), round(permittivity * 1000))
        elif kind.endswith("Solder Mask"):
            writer.add("STACKMASK", "TOP" if layer.startswith("F.") else "BOTTOM", round(thickness * 1e6), round(permittivity * 1000))


def net_class_of(net_name: str) -> str:
    for name, patterns in board_builder.NET_CLASS_PATTERNS.items():
        if any(fnmatch.fnmatchcase(net_name, pattern) for pattern in patterns):
            return name
    return "Default"


def plane_nets(board) -> dict[int, str]:
    """The net of each plane layer: the net of its largest zone. Smaller zones on the layer are split planes."""
    largest = {}
    for zone in board.Zones():
        if zone.GetIsRuleArea() or zone.GetLayer() not in PLANE_LAYERS:
            continue
        area = zone.Outline().Area()
        if area > largest.get(zone.GetLayer(), (0, ""))[0]:
            largest[zone.GetLayer()] = (area, zone.GetNetname())
    return {layer: net for layer, (_, net) in largest.items()}


def export_layers(board, writer):
    """LAYER records for the copper layers from the top: Altium name, display name, plane net ('' for a signal
    layer), pull-back of a plane from the board edge in nm (the copper-to-edge clearance, as in KiCad's fill)."""
    nets = plane_nets(board)
    pullback = board.GetDesignSettings().m_CopperEdgeClearance
    for position, layer in enumerate(board_builder.ALL_COPPER, start=1):
        net = nets.get(layer, "")
        purpose = ("power " if layer == board_builder.POWER_LAYER else "") + net if net else "signals"
        writer.add("LAYER", COPPER_LAYERS[layer], f"L{position} {board.GetLayerName(layer)} {purpose}", net, pullback if net else 0)


def export_net_classes(board, writer):
    """NETCLASS records: class name and its nets, in the order of board.NET_CLASSES."""
    members = {name: [] for name in board_builder.NET_CLASSES}
    for net_name in sorted(str(name) for name in board.GetNetsByName().keys()):
        if net_name:
            members[net_class_of(net_name)].append(net_name)
    for name, nets in members.items():
        writer.add("NETCLASS", name, ",".join(nets))


def custom_rules() -> list[tuple[str, str, str, float]]:
    """The rules of the .kicad_dru file in priority order (KiCad gives a later rule precedence): name, Altium
    scope 1, Altium scope 2, constraint and value in mm. Footprint conditions become component scopes; an
    unknown condition or constraint stops the export, so that no project rule is left out of the Altium board."""
    text = RULES_FILE.read_text(encoding="utf-8")
    rules = []
    for name, condition, constraint, value in re.findall(
            r'\(rule "([^"]+)"\s*\(condition "([^"]+)"\)\s*\(constraint (\w+) \(min ([\d.]+)mm\)\)\)', text):
        # "A.Type != 'Zone' && B.Type != 'Zone' && (...)" keeps the pours out of the rule; in Altium the
        # component scope holds no polygon, and the second scope leaves out the primitives of the polygons.
        # A clearance rule matches these with InPolygon; IsPolygon is not valid in it.
        no_zones = "A.Type != 'Zone' && B.Type != 'Zone' && " in condition
        condition = condition.replace("A.Type != 'Zone' && B.Type != 'Zone' && ", "").strip()
        if no_zones and condition.startswith("(") and condition.endswith(")"):
            condition = condition[1:-1]
        references = re.findall(r"[AB]\.(?:Parent == |intersectsCourtyard\()'([^']+)'", condition)
        terms = re.split(r"\s*(?:\|\||&&)\s*", condition)
        if len(references) != len(terms) or constraint not in ("clearance", "hole_clearance"):
            raise SystemExit(f"rule '{name}' has no Altium translation: {condition} / {constraint}")
        components = " Or ".join(f"InComponent('{reference}')" for reference in dict.fromkeys(references))
        if "&&" in condition:
            scope1, scope2 = components, components
        else:
            scope1, scope2 = components, "Not InPolygon" if no_zones else "All"
        rules.append((name, scope1, scope2, constraint, float(value)))
    if text.count("(rule ") != len(rules):
        raise SystemExit("a rule of the .kicad_dru file has no Altium translation")
    return list(reversed(rules))


def export_rules(board, writer):
    """RULE records: kind, name, scope 1, scope 2, values in nm as key=value;... . Within a kind the records come in
    priority order, highest first. Every rule is checked by Altium's online and batch DRC."""
    settings = board.GetDesignSettings()
    millimetre = 1_000_000
    hole_clearance = settings.m_HoleClearance
    default = board_builder.NET_CLASSES["Default"]

    def rule(kind, name, scope1="All", scope2="All", **values):
        writer.add("RULE", kind, name, scope1, scope2, ";".join(f"{key}={int(round(value))}" for key, value in values.items()))

    # A keep-out region holds no copper; with a gap above zero Altium tests copper that lies inside it.
    # The pours are solid regions of KiCad's fill, which reaches up to a keep-out's edge and stays out of it.
    rule("CLEARANCE", "KeepOutEdges", "IsKeepOut", "Not IsRegion", gap=1000, hole=1000)
    rule("CLEARANCE", "KeepOutPours", "IsKeepOut", "IsRegion", gap=0, hole=0)
    hole_rules = [item for item in custom_rules() if item[3] == "hole_clearance"]
    copper_rules = [item for item in custom_rules() if item[3] == "clearance"]
    non_plated = "IsPad And OnMultiLayer And IsPadHoleValid And Not PadIsPlated"
    # A non-plated hole is a pad whose copper is the hole itself, so the hole clearance is its copper gap too.
    # KiCad does not test a footprint's pads against the footprint's own holes (USB4105 locating holes lie
    # 0.14 mm from its shell pads), and neither do these rules.
    for name, scope1, scope2, _, value in hole_rules:
        # The land pattern exception concerns the component's own hole; other holes keep the board's hole clearance.
        rule("CLEARANCE", name.title().replace(" ", ""), f"({scope1}) And {non_plated}", scope2,
             gap=value * millimetre, hole=value * millimetre, footprint_pads_exempt=1)
    rule("CLEARANCE", "NonPlatedHoles", non_plated, "All", gap=hole_clearance, hole=hole_clearance, footprint_pads_exempt=1)
    # A KiCad pour keeps its own clearance to the copper of other nets; the polygons of its nets keep the same.
    pour_clearances = {}
    for zone in board.Zones():
        if not zone.GetIsRuleArea() and not zone.IsTeardropArea() and zone.GetLayer() not in PLANE_LAYERS:
            pour_clearances.setdefault(zone.GetLocalClearance() or 0, set()).add(zone.GetNetname())
    for index, (clearance, nets) in enumerate(sorted(pour_clearances.items(), key=lambda entry: -entry[0])):
        members = " Or ".join(f"InNet('{net}')" for net in sorted(nets))
        rule("CLEARANCE", f"PourClearance{index + 1}", f"InPolygon And ({members})", "All", gap=clearance, hole=hole_clearance)
    for name, scope1, scope2, _, value in copper_rules:
        rule("CLEARANCE", name.title().replace(" ", "").replace("-", ""), scope1, scope2, gap=value * millimetre,
             hole=hole_clearance)
    for name, values in board_builder.NET_CLASSES.items():
        if values["clearance"] > default["clearance"]:
            rule("CLEARANCE", f"Clearance_{name}", f"InNetClass('{name}')", "All", gap=values["clearance"] * millimetre,
                 hole=hole_clearance)
    rule("CLEARANCE", "Clearance", gap=settings.m_MinClearance, hole=hole_clearance)

    # The microphone's ring land is drawn as a copper arc of the footprint (custom_pad_extras).
    rule("WIDTH", "MicrophoneRingWidth", "InComponent('U10')", minimum=0.1 * millimetre,
         preferred=library.MICROPHONE_RING_WIDTH * millimetre, maximum=2 * millimetre)
    # Copper laid by construction (converter loop, neck-downs, USB pair) has its own widths.
    rule("WIDTH", "ConstructedCopperWidth", "(IsTrack Or IsArc) And Locked", minimum=settings.m_TrackMinWidth,
         preferred=default["track_width"] * millimetre, maximum=2 * millimetre)
    # A neck-down is a piece shorter than plane_checks.NECK_LIMIT (1 mm); Altium's TraceLength counts in mil.
    neck_mils = 1.0 / 0.0254
    for name, values in board_builder.NET_CLASSES.items():
        rule("WIDTH", f"NeckDown_{name}", f"InNetClass('{name}') And (IsTrack Or IsArc) And (TraceLength < {neck_mils:.2f})",
             minimum=settings.m_TrackMinWidth, preferred=values["track_width"] * millimetre, maximum=2 * millimetre)
    for name, values in board_builder.NET_CLASSES.items():
        if name != "Default":
            rule("WIDTH", f"Width_{name}", f"InNetClass('{name}')", minimum=values["track_width"] * millimetre,
                 preferred=values["track_width"] * millimetre, maximum=2 * millimetre)
    rule("WIDTH", "Width", minimum=default["track_width"] * millimetre, preferred=default["track_width"] * millimetre,
         maximum=2 * millimetre)

    vias = [track for track in board.GetTracks() if isinstance(track, pcbnew.PCB_VIA)]
    via_size, via_hole = default["via_diameter"] * millimetre, default["via_drill"] * millimetre
    rule("VIA", "RoutingVias", minimum=settings.m_ViasMinSize, preferred=via_size,
         maximum=max([via_size] + [via.GetWidth(pcbnew.F_Cu) for via in vias]),
         hole_minimum=settings.m_MinThroughDrill, hole_preferred=via_hole,
         hole_maximum=max([via_hole] + [via.GetDrillValue() for via in vias]))
    holes = [max(pad.GetDrillSize().x, pad.GetDrillSize().y) for footprint in board.GetFootprints() for pad in footprint.Pads()]
    rule("HOLESIZE", "HoleSize", minimum=settings.m_MinThroughDrill, maximum=max(holes + [via_hole]))
    # A KiCad plane keeps its clearance from the 0.6 mm land of a via that passes it; Altium measures the
    # clearance of an internal plane from the hole, so its rule adds the width of the via's ring.
    plane_clearance = max((zone.GetLocalClearance() or 0) for zone in board.Zones()
                          if zone.GetLayer() in PLANE_LAYERS and not zone.GetIsRuleArea())
    rule("PLANECLEARANCE", "PlaneClearance", f"Not ({non_plated})", gap=plane_clearance + (via_size - via_hole) / 2)
    # A non-plated hole has no land; KiCad's planes keep the hole clearance from it.
    rule("PLANECLEARANCE", "PlaneClearanceNonPlatedHoles", non_plated, gap=hole_clearance)
    rule("ANNULARRING", "MinimumAnnularRing", minimum=settings.m_ViasMinAnnularWidth)
    rule("HOLETOHOLE", "HoleToHoleClearance", gap=settings.m_HoleToHoleMin)
    # Copper on the signal layers; the plane layers keep their own pull-back from the edge.
    rule("OUTLINE", "BoardOutlineClearance", "OnSignal", gap=settings.m_CopperEdgeClearance)
    rule("SHORTCIRCUIT", "ShortCircuit")
    rule("UNROUTEDNET", "UnRoutedNet")
    # Pads that join their pour through thermal-relief spokes; every other pad joins it solidly, as the
    # default polygon connect rule of the build does.
    reliefs = {}
    for footprint in board.GetFootprints():
        for pad in footprint.Pads():
            if pad.GetLocalZoneConnection() == pcbnew.ZONE_CONNECTION_THERMAL:
                key = (pad.GetLocalThermalSpokeWidthOverride(), pad.GetThermalGap(), pad.GetNetname())
                reliefs.setdefault(key, []).append(footprint.GetReference())
    for index, ((spoke, gap, net), references) in enumerate(sorted(reliefs.items())):
        references.sort(key=lambda reference: (reference.rstrip("0123456789"), int(reference.lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ"))))
        components = " Or ".join(f"InComponent('{reference}')" for reference in references)
        rule("POLYGONCONNECT", f"ThermalRelief{index + 1}", f"IsPad And InNet('{net}') And ({components})", "All",
             width=spoke, gap=gap, entries=4)


def export_board(writer):
    board = pcbnew.LoadBoard(str(BOARD_FILE))
    export_layers(board, writer)
    export_stackup(writer)

    def absolute(point):
        return board_x(point.x), board_y(point.y)

    for net_code, net in board.GetNetsByNetcode().items():
        if net_code > 0:
            writer.add("NET", net.GetNetname())
    export_net_classes(board, writer)
    export_rules(board, writer)
    for drawing in board.GetDrawings():
        if isinstance(drawing, pcbnew.PCB_SHAPE) and drawing.GetLayer() == pcbnew.Edge_Cuts:
            graphic_records(drawing, absolute, "OUTLINE_", "board", writer)
        elif isinstance(drawing, pcbnew.PCB_SHAPE):
            graphic_records(drawing, absolute, "G", "board", writer)
        elif isinstance(drawing, pcbnew.PCB_TEXT):
            layer = LAYERS.get(drawing.GetLayer())
            if layer:
                x, y = text_anchor(drawing, absolute)
                writer.add("TEXT", layer, x, y, nm(drawing.GetTextSize().y), angle(drawing.GetTextAngleDegrees()),
                           1 if drawing.IsMirrored() else 0, drawing.GetText())
    write_outline_loop(board, absolute, writer)
    parts = {item.reference: item for item in design.PARTS}
    for footprint in board.GetFootprints():
        reference = footprint.GetReference()
        x, y = absolute(footprint.GetPosition())
        side = "B" if footprint.IsFlipped() else "T"
        item = parts.get(reference)
        writer.add("COMP", reference, footprint.GetFPID().GetLibItemName().wx_str(), x, y, angle(footprint.GetOrientationDegrees()), side,
                   footprint.GetValue(), item.lcsc if item else "", item.manufacturer_part if item else "",
                   item.manufacturer if item else "", item.assembly if item else "none",
                   1 if footprint.GetAttributes() & pcbnew.FP_BOARD_ONLY else 0,
                   *designator_record(footprint, absolute), 1 if footprint.IsNetTie() else 0)
        for pad in footprint.Pads():
            writer.add("PAD", reference, *pad_record(pad, absolute), pad.GetNetname())
            if footprint.GetFPID().GetLibItemName().wx_str() == MICROPHONE_FOOTPRINT and pad.GetShape() == pcbnew.PAD_SHAPE_CUSTOM:
                custom_pad_extras(pad, absolute, "C", reference, writer, pad.GetNetname())
            elif pad.GetShape() == pcbnew.PAD_SHAPE_CUSTOM:
                custom_pad_region(pad, absolute, reference, writer)
        for graphic in footprint.GraphicalItems():
            if isinstance(graphic, pcbnew.PCB_SHAPE):
                graphic_records(graphic, absolute, "C", reference, writer)
        model_records(footprint, "C", reference, writer, footprint.IsFlipped())
    for track in board.GetTracks():
        net = track.GetNetname()
        locked = 1 if track.IsLocked() else 0
        if isinstance(track, pcbnew.PCB_VIA):
            x, y = absolute(track.GetPosition())
            writer.add("VIA", x, y, nm(track.GetWidth(pcbnew.F_Cu)), nm(track.GetDrillValue()), net, locked)
        elif isinstance(track, pcbnew.PCB_ARC):
            cx, cy = absolute(track.GetCenter())
            sx, sy = absolute(track.GetStart())
            ex, ey = absolute(track.GetEnd())
            a1 = math.degrees(math.atan2(sy - cy, sx - cx))
            a2 = math.degrees(math.atan2(ey - cy, ex - cx))
            mx, my = absolute(track.GetMid())
            am = math.degrees(math.atan2(my - cy, mx - cx))
            if not ((am - a1) % 360 <= (a2 - a1) % 360):
                a1, a2 = a2, a1
            writer.add("ARC", LAYERS[track.GetLayer()], cx, cy, nm(int(track.GetRadius())), angle(a1), angle(a2), nm(track.GetWidth()), net,
                       locked)
        else:
            x1, y1 = absolute(track.GetStart())
            x2, y2 = absolute(track.GetEnd())
            writer.add("TRACK", LAYERS[track.GetLayer()], x1, y1, x2, y2, nm(track.GetWidth()), net, locked)
    nets_of_planes = plane_nets(board)
    # A footprint's own rule areas, such as the keep-out around the microphone's sound hole, are keep-outs too.
    footprint_zones = [(f"{footprint.GetReference()} {zone.GetZoneName() or 'keep-out'}", zone)
                       for footprint in board.GetFootprints() for zone in footprint.Zones() if zone.GetIsRuleArea()]
    for name, zone in [(zone.GetZoneName(), zone) for zone in board.Zones()] + footprint_zones:
        outline = zone.Outline().Outline(0)
        points = [absolute(outline.CPoint(index)) for index in range(outline.PointCount())]
        flat = [value for point in points for value in point]
        if zone.GetIsRuleArea():
            # ALL stands for every copper layer, the planes included.
            layers = [layer for layer in zone.GetLayerSet().Seq() if layer in COPPER_LAYERS]
            names = ["ALL"] if set(layers) == set(COPPER_LAYERS) else [COPPER_LAYERS[layer] for layer in layers]
            for layer in names:
                writer.add("KEEPOUT", name, layer, int(zone.GetDoNotAllowTracks()), int(zone.GetDoNotAllowVias()),
                           int(zone.GetDoNotAllowCopperPour()), int(zone.GetDoNotAllowFootprints()), len(points), *flat)
        elif zone.IsTeardropArea():
            # A teardrop's outline is its copper (teardrops.py), so it goes over as a solid region of its net.
            writer.add("NREGION", LAYERS[zone.GetLayer()], zone.GetNetname(), len(points), *flat)
        elif zone.GetLayer() in PLANE_LAYERS:
            if zone.GetNetname() != nets_of_planes[zone.GetLayer()]:
                # The split line runs on the zone's outline and is as wide as the gap KiCad keeps between the
                # two zones. Altium connects a via to a split plane only with room to the line's centre, which a
                # line that follows the fill's notches around nearby vias does not leave.
                clearance = zone.GetLocalClearance() or 0
                writer.add("SPLIT", LAYERS[zone.GetLayer()], zone.GetNetname(), nm(clearance), len(points), *flat)
        else:
            # The pour goes over as KiCad's fill, solid regions of its net, so that both tools put out the same
            # copper.
            for layer in zone.GetLayerSet().Seq():
                if not zone.HasFilledPolysForLayer(layer):
                    continue
                filled = pcbnew.SHAPE_POLY_SET(zone.GetFilledPolysList(layer))
                filled.Fracture()
                for index in range(filled.OutlineCount()):
                    chain = filled.Outline(index)
                    fill_points = [absolute(chain.CPoint(point)) for point in range(chain.PointCount())]
                    writer.add("FILL", LAYERS[layer], zone.GetNetname(), len(fill_points), *[value for point in fill_points for value in point])


def export_schematic(writer):
    """Converts the generated KiCad sheets: symbols with their graphics and pins, wires, labels as ports."""
    library = schematic.load_library()
    for sheet, title in design.SHEETS.items():
        tree = sexp.parse((PROJECT / f"{sheet}.kicad_sch").read_text(encoding="utf-8"))
        paper = sexp.find(tree, "paper")[1]
        width_mm, height_mm = schematic.PAPER.get(paper, (420.0, 297.0))

        def mils(x_mm, y_mm):
            return int(round(x_mm / 0.0254)), int(round((height_mm - y_mm) / 0.0254))

        writer.add("SHEET", sheet, int(round(width_mm / 0.0254)), int(round(height_mm / 0.0254)), title, design.REVISION)
        parts = {item.reference: item for item in design.PARTS}
        for node in sexp.find_all(tree, "symbol"):
            lib_id = sexp.find(node, "lib_id")[1].split(":", 1)[1]
            at = sexp.find(node, "at")
            sx, sy = float(at[1]), float(at[2])
            properties = {child[1]: child[2] for child in sexp.find_all(node, "property")}
            reference = properties["Reference"]
            item = parts[reference]
            x, y = mils(sx, sy)
            writer.add("SCOMP", sheet, reference, lib_id, x, y, item.value, item.footprint, item.lcsc, item.manufacturer_part,
                       item.manufacturer, item.assembly, item.description)
            definition = library[lib_id]
            for sub in sexp.find_all(definition, "symbol"):
                for graphic in sub:
                    if not isinstance(graphic, list):
                        continue
                    kind = graphic[0]
                    if kind == "rectangle":
                        start, end = sexp.find(graphic, "start"), sexp.find(graphic, "end")
                        x1, y1 = mils(sx + float(start[1]), sy - float(start[2]))
                        x2, y2 = mils(sx + float(end[1]), sy - float(end[2]))
                        writer.add("SRECT", reference, x1, y1, x2, y2)
                    elif kind == "polyline":
                        points = [mils(sx + float(point[1]), sy - float(point[2])) for point in sexp.find(graphic, "pts")[1:]]
                        writer.add("SLINE", reference, len(points), *[value for point in points for value in point])
                    elif kind == "circle":
                        centre, radius = sexp.find(graphic, "center"), sexp.find(graphic, "radius")
                        cx, cy = mils(sx + float(centre[1]), sy - float(centre[2]))
                        writer.add("SCIRCLE", reference, cx, cy, int(round(float(radius[1]) / 0.0254)))
                    elif kind == "arc":
                        start, middle, end = sexp.find(graphic, "start"), sexp.find(graphic, "mid"), sexp.find(graphic, "end")
                        (x1, y1), (x2, y2), (x3, y3) = [mils(sx + float(p[1]), sy - float(p[2])) for p in (start, middle, end)]
                        determinant = 2 * (x1 * (y2 - y3) + x2 * (y3 - y1) + x3 * (y1 - y2))
                        if determinant == 0:
                            continue
                        ux = ((x1 * x1 + y1 * y1) * (y2 - y3) + (x2 * x2 + y2 * y2) * (y3 - y1) + (x3 * x3 + y3 * y3) * (y1 - y2)) / determinant
                        uy = ((x1 * x1 + y1 * y1) * (x3 - x2) + (x2 * x2 + y2 * y2) * (x1 - x3) + (x3 * x3 + y3 * y3) * (x2 - x1)) / determinant
                        radius = math.hypot(x1 - ux, y1 - uy)
                        a1 = math.degrees(math.atan2(y1 - uy, x1 - ux))
                        a2 = math.degrees(math.atan2(y3 - uy, x3 - ux))
                        am = math.degrees(math.atan2(y2 - uy, x2 - ux))
                        if not ((am - a1) % 360 <= (a2 - a1) % 360):
                            a1, a2 = a2, a1
                        writer.add("SARC", reference, int(round(ux)), int(round(uy)), int(round(radius)), angle(a1), angle(a2))
            for pin in schematic.symbol_pins(definition):
                hot_x, hot_y = sx + pin["x"], sy - pin["y"]
                radians = math.radians(pin["angle"])
                body_x = hot_x + pin["length"] * math.cos(radians)
                body_y = hot_y - pin["length"] * math.sin(radians)
                hx, hy = mils(hot_x, hot_y)
                bx, by = mils(body_x, body_y)
                writer.add("SPIN", reference, pin["number"], pin["name"], hx, hy, bx, by, (int(pin["angle"]) + 180) % 360,
                           int(round(pin["length"] / 0.0254)), 1 if pin["hidden"] else 0)
        for node in sexp.find_all(tree, "wire"):
            points = sexp.find(node, "pts")
            (x1, y1), (x2, y2) = [mils(float(point[1]), float(point[2])) for point in points[1:3]]
            writer.add("SWIRE", sheet, x1, y1, x2, y2)
        for node in sexp.find_all(tree, "global_label"):
            at = sexp.find(node, "at")
            x, y = mils(float(at[1]), float(at[2]))
            writer.add("SPORT", sheet, node[1], x, y, int(float(at[3])) % 360)
        for node in sexp.find_all(tree, "no_connect"):
            at = sexp.find(node, "at")
            x, y = mils(float(at[1]), float(at[2]))
            writer.add("SNC", sheet, x, y)
        for node in sexp.find_all(tree, "text"):
            at = sexp.find(node, "at")
            x, y = mils(float(at[1]), float(at[2]))
            writer.add("STEXT", sheet, x, y, node[1])


def main():
    writer = Writer()
    export_library(writer)
    export_board(writer)
    export_schematic(writer)
    pathlib.Path(sys.argv[1]).write_text("\n".join(writer.lines) + "\n", encoding="utf-8")
    print(len(writer.lines), "records")


if __name__ == "__main__":
    main()
