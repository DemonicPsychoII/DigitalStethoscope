"""Brings copper routed in Altium Designer back onto the KiCad board and checks the board.

    "<KiCad 9>/bin/python.exe" altium_copper_import.py [PcbDoc] [--copper <file>] [--board <kicad_pcb>]

1. Placement: the component records of the PcbDoc (altium_document.py, read without Altium) are compared with
   the footprints of the KiCad board. A part that differs in position, rotation or side stops the import with
   a list and exit code 2, because placement comes from design.py and the housing fit check.
2. Export: Altium Designer 26 opens the PcbDoc (default altium/DigitalStethoscope.PcbDoc) with
   altium/scripts/export_copper.pas and writes its tracks, arcs, vias, polygon pours, solid regions and
   fills. Altium must not be running; the script ends only the Altium process it started. --copper reads an
   earlier export instead.
3. Import: the PcbDoc's copper replaces the KiCad board's tracks, arcs and vias. An item the board already
   has, exactly or as collinear pieces of the same net, layer and width that cover it, stays; a track that
   Altium only split or merged is therefore not replaced. Copper of the export that the board lacks is added
   with its net, layer and width; board copper that the export lacks is removed. The layers map back through
   the names of altium_export.py (MID1 is In2.Cu). Copper on a plane layer (the split line of the power
   plane) and copper without a net are left out and counted.
   Polygon pours, solid regions and fills on Top, MID1 and Bottom replace the KiCad board's copper zones on
   these layers; a zone with the same net, layer and outline stays as it is, and so does a zone whose fill
   the PcbDoc carries as solid regions, one per fill piece, as altium_export.py writes a pour. A new pour becomes a zone with
   the pour index as its priority, a new region or fill a zone that takes priority over the pours; both
   connect pads and vias of their net solidly, as the PcbDoc's polygon connect rule does. Arcs of a polygon outline come back
   as straight pieces within CHORD_ERROR, and the holes of a region are left out and counted. The plane
   zones on In1, In3 and In4 stay as they are. The zones are refilled. --board works
   on another board file.
4. Checks: the changed board is saved into a staging folder beside copies of the project, schematic and rule
   files; kicad-cli pcb drc with schematic parity and board_checks.py run on the board before the import and on
   the staged board. Only if the import adds no open connection, no DRC finding and no board-check finding
   does the staged board replace the board file; otherwise the board file stays as it is. The findings
   that the import adds are printed, and the exit code is 1 if it adds any.
"""

from __future__ import annotations

import collections
import json
import math
import pathlib
import shutil
import subprocess
import sys
import tempfile

import pcbnew

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "altium" / "scripts"))
import altium_document  # noqa: E402
import altium_export  # noqa: E402
import board_checks  # noqa: E402
import run_altium  # noqa: E402

BOARD_FILE = altium_export.BOARD_FILE
PCB_DOCUMENT = HERE.parent.parent / "altium" / "DigitalStethoscope.PcbDoc"
KICAD_CLI = pathlib.Path(sys.executable).with_name("kicad-cli.exe")
ORIGIN_X, ORIGIN_Y = altium_export.ORIGIN.x, altium_export.ORIGIN.y
# Altium stores lengths in units of 2.54 nm; a round trip through them moves a point by at most 2 nm.
TOLERANCE = 5
# Arc angles come in whole millidegrees, which moves an arc end by less than 20 nm per millimetre of radius.
ARC_TOLERANCE = 100
KICAD_LAYERS = {name: layer for layer, name in altium_export.COPPER_LAYERS.items()}
# A part whose position differs by more than this, or whose rotation differs by more than ROTATION_TOLERANCE,
# has moved; smaller differences are rounding between Altium's mil-based and KiCad's nanometre coordinates.
POSITION_TOLERANCE = 10_000
ROTATION_TOLERANCE = 0.01
SIGNAL_LAYERS = (pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu)
# Largest distance between an arc of a polygon outline and the straight pieces that replace it.
CHORD_ERROR = 2_000
# Zone outlines compare on this grid, coarser than the round trip through Altium's 2.54 nm unit.
OUTLINE_GRID = 1_000
REGION_PRIORITY = 100


def export_copper(document: pathlib.Path, work: pathlib.Path) -> pathlib.Path:
    copper, done, log, settings = (work / name for name in ("copper.txt", "done.txt", "export.log", "export_settings.txt"))
    settings.write_text("\r\n".join([f"Board={document}", f"Copper={copper}", f"Log={log}", f"Done={done}"]) + "\r\n",
                        encoding="utf-8")
    script = work / "export_copper.pas"
    text = (HERE.parent.parent / "altium" / "scripts" / "export_copper.pas").read_text(encoding="utf-8")
    script.write_text(text.replace("%EXPORT_SETTINGS%", str(settings)), encoding="utf-8")
    if not run_altium.run_script(script, done, 600) or not copper.exists():
        raise SystemExit("Altium export failed: " + (log.read_text(errors="replace") if log.exists() else "no log"))
    print(log.read_text(errors="replace").strip())
    return copper


def kicad_point(x: float, y: float) -> pcbnew.VECTOR2I:
    return pcbnew.VECTOR2I(int(round(ORIGIN_X + x)), int(round(ORIGIN_Y - y)))


class Anchors:
    """Pad centres, track ends and vias of the board. A point of the export within TOLERANCE of one of them
    takes its exact position; any other point goes to the nearest 10 nm, which undoes the rounding to
    Altium's 2.54 nm unit for a point on a metric grid."""

    def __init__(self, board):
        self.cells = collections.defaultdict(list)
        for footprint in board.GetFootprints():
            for pad in footprint.Pads():
                self.add(pad.GetPosition())
        for item in board.GetTracks():
            if isinstance(item, pcbnew.PCB_VIA):
                self.add(item.GetPosition())
            else:
                self.add(item.GetStart())
                self.add(item.GetEnd())

    def add(self, point):
        self.cells[(point.x // 1000, point.y // 1000)].append(pcbnew.VECTOR2I(point.x, point.y))

    def snap(self, point: pcbnew.VECTOR2I) -> pcbnew.VECTOR2I:
        for cell_x in (point.x // 1000 - 1, point.x // 1000, point.x // 1000 + 1):
            for cell_y in (point.y // 1000 - 1, point.y // 1000, point.y // 1000 + 1):
                for anchor in self.cells.get((cell_x, cell_y), []):
                    if close(anchor, point, TOLERANCE):
                        return anchor
        return pcbnew.VECTOR2I(int(round(point.x / 10)) * 10, int(round(point.y / 10)) * 10)


def placement_differences(board, document: pathlib.Path) -> list[str]:
    """Parts whose position, rotation or side differs between the PcbDoc and the KiCad board."""
    altium = altium_document.placements(document)
    differences = []
    for footprint in board.GetFootprints():
        reference = footprint.GetReference()
        placement = altium.pop(reference, None)
        if placement is None:
            differences.append(f"{reference}: on the KiCad board, not in the PcbDoc")
            continue
        x, y = footprint.GetPosition().x - ORIGIN_X, ORIGIN_Y - footprint.GetPosition().y
        rotation = footprint.GetOrientationDegrees() % 360
        turn = abs(rotation - placement.rotation) % 360
        if (abs(x - placement.x) > POSITION_TOLERANCE or abs(y - placement.y) > POSITION_TOLERANCE
                or min(turn, 360 - turn) > ROTATION_TOLERANCE or footprint.IsFlipped() != placement.bottom):
            differences.append(
                f"{reference}: KiCad u {pcbnew.ToMM(x):.4f} v {pcbnew.ToMM(y):.4f} {rotation:.2f} deg "
                f"{'bottom' if footprint.IsFlipped() else 'top'}; PcbDoc u {pcbnew.ToMM(placement.x):.4f} "
                f"v {pcbnew.ToMM(placement.y):.4f} {placement.rotation:.2f} deg {'bottom' if placement.bottom else 'top'}")
    differences += [f"{reference}: in the PcbDoc, not on the KiCad board" for reference in altium if reference]
    return differences


def covered(start: pcbnew.VECTOR2I, end: pcbnew.VECTOR2I, pieces: list) -> bool:
    """True where collinear pieces (start, end) together cover the segment from start to end."""
    length = math.hypot(end.x - start.x, end.y - start.y)
    if length == 0:
        return any(close(piece_start, start, TOLERANCE) or close(piece_end, start, TOLERANCE) for piece_start, piece_end in pieces)
    direction_x, direction_y = (end.x - start.x) / length, (end.y - start.y) / length
    intervals = []
    for piece_start, piece_end in pieces:
        offsets = [((point.x - start.x) * direction_x + (point.y - start.y) * direction_y,
                    abs((point.x - start.x) * direction_y - (point.y - start.y) * direction_x)) for point in (piece_start, piece_end)]
        if all(distance <= TOLERANCE for _along, distance in offsets):
            intervals.append(sorted(along for along, _distance in offsets))
    reach = 0.0
    for low, high in sorted(intervals):
        if low > reach + TOLERANCE:
            break
        reach = max(reach, high)
    return reach >= length - TOLERANCE


def arc_points(start, centre_x, centre_y, radius, start_angle, end_angle) -> list[tuple[int, int]]:
    """Points of a counter-clockwise outline arc from its start vertex, without its end, within CHORD_ERROR.
    Altium gives the arc by its angles; the end next to the start vertex sets the direction."""
    if end_angle <= start_angle:
        end_angle += 360
    step = math.degrees(2 * math.acos(max(-1.0, 1 - CHORD_ERROR / radius))) if radius > CHORD_ERROR else 90.0
    count = max(1, math.ceil((end_angle - start_angle) / step))
    points = [(centre_x + radius * math.cos(math.radians(start_angle + (end_angle - start_angle) * index / count)),
               centre_y + radius * math.sin(math.radians(start_angle + (end_angle - start_angle) * index / count)))
              for index in range(count + 1)]
    if math.dist(points[-1], start) < math.dist(points[0], start):
        points.reverse()
    return [start] + [(round(x), round(y)) for x, y in points[1:-1]]


def polygon_outline(fields: list[str]) -> list[tuple[int, int]]:
    outline = []
    for segment in fields:
        values = segment.split(",")
        vertex = (int(values[1]), int(values[2]))
        if values[0] == "A":
            centre_x, centre_y, radius = (int(value) for value in values[3:6])
            outline += arc_points(vertex, centre_x, centre_y, radius, int(values[6]) / 1000, int(values[7]) / 1000)
        else:
            outline.append(vertex)
    return outline


def fill_outline(x1: int, y1: int, x2: int, y2: int, rotation: float) -> list[tuple[int, int]]:
    centre_x, centre_y = (x1 + x2) / 2, (y1 + y2) / 2
    cosine, sine = math.cos(math.radians(rotation)), math.sin(math.radians(rotation))
    corners = [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
    return [(round(centre_x + (x - centre_x) * cosine - (y - centre_y) * sine),
             round(centre_y + (x - centre_x) * sine + (y - centre_y) * cosine)) for x, y in corners]


def outline_key(points) -> frozenset:
    return frozenset((round(point.x / OUTLINE_GRID), round(point.y / OUTLINE_GRID)) for point in points)


def zone_key(zone) -> tuple:
    chain = zone.Outline().Outline(0)
    return (zone.GetLayer(), zone.GetNetname(), outline_key(chain.CPoint(index) for index in range(chain.PointCount())))


def signal_zones(board) -> list:
    return [zone for zone in board.Zones() if not zone.GetIsRuleArea() and zone.GetLayer() in SIGNAL_LAYERS]


def fill_pieces(board) -> dict[tuple, list]:
    """The fill of each signal-layer zone in the pieces altium_export.py writes: (layer, net, point count) to
    (zone, points) of each piece."""
    pieces = collections.defaultdict(list)
    for zone in signal_zones(board):
        if zone.IsTeardropArea() or not zone.HasFilledPolysForLayer(zone.GetLayer()):
            continue
        filled = pcbnew.SHAPE_POLY_SET(zone.GetFilledPolysList(zone.GetLayer()))
        filled.Fracture()
        for index in range(filled.OutlineCount()):
            chain = filled.Outline(index)
            # CPoint refers into the polygon set, which ends with this function; the points are copied.
            points = [pcbnew.VECTOR2I(chain.CPoint(point).x, chain.CPoint(point).y) for point in range(chain.PointCount())]
            pieces[(zone.GetLayer(), zone.GetNetname(), len(points))].append((zone, points))
    return pieces


def same_points(points: list, others: list) -> bool:
    """Whether every point of one outline has a point of the other within TOLERANCE."""
    cells = collections.defaultdict(list)
    for point in others:
        cells[(point.x // OUTLINE_GRID, point.y // OUTLINE_GRID)].append(point)
    for point in points:
        column, row = point.x // OUTLINE_GRID, point.y // OUTLINE_GRID
        if not any(abs(other.x - point.x) <= TOLERANCE and abs(other.y - point.y) <= TOLERANCE
                   for dx in (-1, 0, 1) for dy in (-1, 0, 1) for other in cells.get((column + dx, row + dy), [])):
            return False
    return True


def new_zone(board, layer: int, net_item, points: list, priority: int):
    zone = pcbnew.ZONE(board)
    zone.SetLayer(layer)
    zone.SetNet(net_item)
    outline = zone.Outline()
    outline.NewOutline()
    for point in points:
        outline.Append(point.x, point.y)
    zone.SetAssignedPriority(priority)
    zone.SetLocalClearance(board.GetDesignSettings().m_MinClearance)
    zone.SetMinThickness(board.GetDesignSettings().m_TrackMinWidth)
    zone.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    zone.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
    return zone


def import_zones(board, copper: pathlib.Path, counts: collections.Counter) -> tuple[list, list]:
    """Replaces the copper zones on the signal layers by the polygon pours, regions and fills of the export.
    Returns the added and the removed zones."""
    existing = {}
    for zone in signal_zones(board):
        existing.setdefault(zone_key(zone), []).append(zone)
    fills = fill_pieces(board)
    filled_zones = set()
    added = []
    for line in copper.read_text(encoding="utf-8", errors="replace").splitlines():
        fields = line.split("|")
        if fields[0] not in ("P", "R", "F"):
            continue
        layer = KICAD_LAYERS.get(fields[1])
        if layer not in SIGNAL_LAYERS:
            counts[f"{'polygon' if fields[0] == 'P' else 'region or fill'} not on a signal layer: {fields[1]}"] += 1
            continue
        net_item = board.FindNet(fields[2]) if fields[2] else None
        if net_item is None:
            counts["polygon, region or fill without a net of the KiCad board"] += 1
            continue
        if fields[0] == "P":
            outline, priority = polygon_outline(fields[5:]), int(fields[3])
        elif fields[0] == "R":
            if int(fields[3]):
                counts["holes of a region"] += int(fields[3])
            values = [int(value) for value in fields[5:]]
            outline, priority = list(zip(values[0::2], values[1::2])), REGION_PRIORITY
        else:
            outline = fill_outline(*(int(value) for value in fields[3:7]), int(fields[7]) / 1000)
            priority = REGION_PRIORITY
        points = [kicad_point(x, y) for x, y in outline]
        key = (layer, fields[2], outline_key(points))
        if existing.get(key):
            existing[key].pop()
            continue
        owner = next((zone for zone, piece in fills.get((layer, fields[2], len(points)), []) if same_points(points, piece)), None)
        if fields[0] == "R" and owner is not None:
            filled_zones.add(owner.m_Uuid.AsString())
            counts["solid regions that are pieces of a zone's fill"] += 1
            continue
        zone = new_zone(board, layer, net_item, points, priority)
        board.Add(zone)
        added.append(zone)
    removed = [zone for zones in existing.values() for zone in zones if zone.m_Uuid.AsString() not in filled_zones]
    for zone in removed:
        board.Remove(zone)
    return added, removed


def describe_zone(zone) -> str:
    box = zone.GetBoundingBox()
    return (f"zone {zone.GetNetname()} on {zone.GetBoard().GetLayerName(zone.GetLayer())}, "
            f"u {pcbnew.ToMM(box.GetLeft() - ORIGIN_X):.3f}…{pcbnew.ToMM(box.GetRight() - ORIGIN_X):.3f}, "
            f"v {pcbnew.ToMM(ORIGIN_Y - box.GetBottom()):.3f}…{pcbnew.ToMM(ORIGIN_Y - box.GetTop()):.3f}")


def close(a: pcbnew.VECTOR2I, b: pcbnew.VECTOR2I, tolerance: int) -> bool:
    return abs(a.x - b.x) <= tolerance and abs(a.y - b.y) <= tolerance


def same_track(track, start, end, width, tolerance=TOLERANCE) -> bool:
    if abs(track.GetWidth() - width) > tolerance:
        return False
    return ((close(track.GetStart(), start, tolerance) and close(track.GetEnd(), end, tolerance))
            or (close(track.GetStart(), end, tolerance) and close(track.GetEnd(), start, tolerance)))


def describe(item) -> str:
    def position(point):
        return f"u {pcbnew.ToMM(point.x - ORIGIN_X):.4f} v {pcbnew.ToMM(ORIGIN_Y - point.y):.4f}"
    if isinstance(item, pcbnew.PCB_VIA):
        return (f"via {item.GetNetname()} at {position(item.GetPosition())}, {pcbnew.ToMM(item.GetWidth(pcbnew.F_Cu)):.3f}/"
                f"{pcbnew.ToMM(item.GetDrillValue()):.3f} mm")
    kind = "arc" if isinstance(item, pcbnew.PCB_ARC) else "track"
    return (f"{kind} {item.GetNetname()} on {item.GetBoard().GetLayerName(item.GetLayer())}, {pcbnew.ToMM(item.GetWidth()):.4f} mm, "
            f"from {position(item.GetStart())} to {position(item.GetEnd())}")


def import_copper(board, copper: pathlib.Path) -> tuple[list, collections.Counter, list]:
    """Adds the copper of the export that the board lacks. Returns the added items, the counts of the left-out
    objects by reason and the board copper that the export lacks."""
    export_tracks = collections.defaultdict(list)
    covered_tracks = []
    anchors = Anchors(board)
    existing = collections.defaultdict(list)
    for item in board.GetTracks():
        existing[(type(item).__name__, item.GetNetname(), -1 if isinstance(item, pcbnew.PCB_VIA) else item.GetLayer())].append(item)
    matched = set()
    added = []
    counts = collections.Counter()

    def find(key, test):
        for item in existing[key]:
            if id(item) not in matched and test(item):
                matched.add(id(item))
                return True
        return False

    for line in copper.read_text(encoding="utf-8", errors="replace").splitlines():
        fields = line.split("|")
        kind = fields[0]
        if kind not in ("T", "A", "V"):
            continue
        net = fields[-2]
        if kind in ("T", "A") and fields[1] not in KICAD_LAYERS:
            counts["not on a copper layer: " + fields[1]] += 1
            continue
        if kind in ("T", "A") and fields[1].startswith("PLANE"):
            counts["on a plane layer"] += 1
            continue
        if not net:
            counts["without a net"] += 1
            continue
        net_item = board.FindNet(net)
        if net_item is None:
            counts[f"on net {net}, which the KiCad board does not have"] += 1
            continue
        if kind == "V":
            x, y, size, hole = (int(value) for value in fields[1:5])
            position = kicad_point(x, y)
            if find(("PCB_VIA", net, -1), lambda via: close(via.GetPosition(), position, TOLERANCE)
                    and abs(via.GetWidth(pcbnew.F_Cu) - size) <= TOLERANCE and abs(via.GetDrillValue() - hole) <= TOLERANCE):
                continue
            item = pcbnew.PCB_VIA(board)
            item.SetPosition(anchors.snap(position))
            item.SetWidth(size)
            item.SetDrill(hole)
            item.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
        elif kind == "T":
            layer = KICAD_LAYERS[fields[1]]
            start, end = kicad_point(int(fields[2]), int(fields[3])), kicad_point(int(fields[4]), int(fields[5]))
            width = int(fields[6])
            export_tracks[(net, layer, width)].append((start, end))
            if find(("PCB_TRACK", net, layer), lambda track: same_track(track, start, end, width)):
                continue
            # A piece of a board track that Altium split, or a track that merges several board tracks. Whether
            # it is new depends on which board tracks stay, which is known once the whole export is read.
            if covered(start, end, board_pieces(existing, net, layer, width)):
                covered_tracks.append((net_item, layer, start, end, width))
                continue
            item = new_track(board, anchors, layer, start, end, width)
        else:
            layer = KICAD_LAYERS[fields[1]]
            centre_x, centre_y, radius = int(fields[2]), int(fields[3]), int(fields[4])
            start_angle, end_angle = int(fields[5]) / 1000, int(fields[6]) / 1000
            if end_angle <= start_angle:
                end_angle += 360
            width = int(fields[7])

            def on_arc(angle):
                return kicad_point(centre_x + radius * math.cos(math.radians(angle)), centre_y + radius * math.sin(math.radians(angle)))

            start, middle, end = on_arc(start_angle), on_arc((start_angle + end_angle) / 2), on_arc(end_angle)
            if find(("PCB_ARC", net, layer), lambda arc: same_track(arc, start, end, width, ARC_TOLERANCE)
                    and close(arc.GetMid(), middle, ARC_TOLERANCE)):
                continue
            item = pcbnew.PCB_ARC(board)
            item.SetStart(anchors.snap(start))
            item.SetMid(middle)
            item.SetEnd(anchors.snap(end))
            item.SetWidth(width)
            item.SetLayer(layer)
        item.SetNet(net_item)
        board.Add(item)
        added.append(item)
    missing = []
    for items in existing.values():
        for item in items:
            if id(item) in matched:
                continue
            if isinstance(item, pcbnew.PCB_TRACK) and not isinstance(item, (pcbnew.PCB_VIA, pcbnew.PCB_ARC)):
                pieces = [piece for (net, layer, width), found in export_tracks.items()
                          if net == item.GetNetname() and layer == item.GetLayer() and abs(width - item.GetWidth()) <= TOLERANCE
                          for piece in found]
                if covered(item.GetStart(), item.GetEnd(), pieces):
                    continue
            missing.append(item)
    removed = {id(item) for item in missing}
    for net_item, layer, start, end, width in covered_tracks:
        if not covered(start, end, board_pieces(existing, net_item.GetNetname(), layer, width, removed)):
            item = new_track(board, anchors, layer, start, end, width)
            item.SetNet(net_item)
            board.Add(item)
            added.append(item)
    return added, counts, missing


def board_pieces(existing, net: str, layer: int, width: int, removed=frozenset()) -> list:
    return [(track.GetStart(), track.GetEnd()) for track in existing[("PCB_TRACK", net, layer)]
            if abs(track.GetWidth() - width) <= TOLERANCE and id(track) not in removed]


def new_track(board, anchors: Anchors, layer: int, start, end, width: int):
    item = pcbnew.PCB_TRACK(board)
    item.SetStart(anchors.snap(start))
    item.SetEnd(anchors.snap(end))
    item.SetWidth(width)
    item.SetLayer(layer)
    return item


def stage_board(board, added_nets: list[tuple[str, str]], work: pathlib.Path, board_file: pathlib.Path) -> pathlib.Path:
    """Saves the board into a staging folder that holds the project, schematic and rule files beside it, so that
    the checks run there with schematic parity, and confirms the net of every added item. Saving runs KiCad's
    connectivity, which gives a track that touches copper of another net that net; such a short would
    otherwise vanish without a DRC finding. The board file itself stays as it is."""
    stage = work / "stage"
    stage.mkdir()
    for sibling in board_file.parent.iterdir():
        if sibling.is_file() and sibling.suffix in (".kicad_pro", ".kicad_dru", ".kicad_sch", ".kicad_sym") \
                or sibling.name in ("fp-lib-table", "sym-lib-table"):
            shutil.copyfile(sibling, stage / sibling.name)
        elif sibling.is_dir() and sibling.suffix == ".pretty":
            # The footprint library, so that the DRC compares the footprints with the same library.
            shutil.copytree(sibling, stage / sibling.name)
    staged = stage / board_file.name
    pcbnew.SaveBoard(str(staged), board)
    nets = {item.m_Uuid.AsString(): item.GetNetname() for item in pcbnew.LoadBoard(str(staged)).GetTracks()}
    changed = [(uuid, net, nets.get(uuid)) for uuid, net in added_nets if nets.get(uuid) != net]
    if changed:
        raise SystemExit("added copper touches copper of another net; KiCad changed its net (uuid, net in the "
                         f"PcbDoc, net after saving): {changed}. The board file is unchanged.")
    return staged


def design_rule_check(board_file: pathlib.Path, work: pathlib.Path, name: str) -> tuple[collections.Counter, int]:
    """kicad-cli DRC with schematic parity: findings as (type, description, items) and the open connections."""
    report = work / f"{name}.json"
    subprocess.run([str(KICAD_CLI), "pcb", "drc", "--schematic-parity", "--format", "json", "-o", str(report), str(board_file)],
                   capture_output=True, text=True)
    data = json.loads(report.read_text(encoding="utf-8"))
    findings = collections.Counter()
    for violation in data["violations"] + data.get("schematic_parity", []):
        items = tuple(f"{item['description']} at {item['pos']['x']:.4f},{item['pos']['y']:.4f}" for item in violation["items"])
        findings[(violation["type"], violation["description"], items)] += 1
    return findings, len(data.get("unconnected_items", []))


def main() -> int:
    arguments = sys.argv[1:]
    copper = None
    if "--copper" in arguments:
        index = arguments.index("--copper")
        copper = pathlib.Path(arguments[index + 1])
        del arguments[index:index + 2]
    board_file = BOARD_FILE
    if "--board" in arguments:
        index = arguments.index("--board")
        board_file = pathlib.Path(arguments[index + 1]).resolve()
        del arguments[index:index + 2]
    document = pathlib.Path(arguments[0]).resolve() if arguments else PCB_DOCUMENT
    work = pathlib.Path(tempfile.mkdtemp(prefix="altium-copper-"))

    moved = placement_differences(pcbnew.LoadBoard(str(board_file)), document)
    if moved:
        print(f"{len(moved)} parts differ between the PcbDoc and the KiCad board; nothing is imported:")
        for line in moved:
            print("  " + line)
        return 2
    if copper is None:
        copper = export_copper(document, work)

    before_drc, before_open = design_rule_check(board_file, work, "drc-before")
    before_checks = collections.Counter(board_checks.board_violations(pcbnew.LoadBoard(str(board_file))))

    board = pcbnew.LoadBoard(str(board_file))
    added, skipped, missing = import_copper(board, copper)
    added_zones, removed_zones = import_zones(board, copper, skipped)
    for item in added:
        print("added", describe(item))
    for item in missing:
        print("removed", describe(item))
    for zone in added_zones:
        print("added", describe_zone(zone))
    for zone in removed_zones:
        print("removed", describe_zone(zone))
    for reason, count in sorted(skipped.items()):
        print(f"{count} objects of the export left out: {reason}")
    print(f"{len(added)} tracks, arcs and vias added and {len(missing)} removed, {len(added_zones)} zones added and "
          f"{len(removed_zones)} removed, from {copper}")
    for item in missing:
        board.Remove(item)
    changed = bool(added or missing or added_zones or removed_zones)
    if changed:
        pcbnew.ZONE_FILLER(board).Fill(board.Zones())
        checked_file = stage_board(board, [(item.m_Uuid.AsString(), item.GetNetname()) for item in added], work, board_file)
    else:
        checked_file = board_file

    after_drc, after_open = design_rule_check(checked_file, work, "drc-after")
    after_checks = collections.Counter(board_checks.board_violations(pcbnew.LoadBoard(str(checked_file))))
    new_drc = after_drc - before_drc
    new_checks = after_checks - before_checks
    print(f"open connections: {before_open} before, {after_open} after")
    print(f"KiCad DRC findings: {sum(before_drc.values())} before, {sum(after_drc.values())} after, "
          f"{sum(new_drc.values())} new, {sum((before_drc - after_drc).values())} gone; report {work / 'drc-after.json'}")
    for (kind, description, items), count in sorted(new_drc.items()):
        print(f"  new DRC {kind}: {description} | {' | '.join(items)}" + (f" ({count}x)" if count > 1 else ""))
    print(f"board_checks.py findings: {sum(before_checks.values())} before, {sum(after_checks.values())} after, "
          f"{sum(new_checks.values())} new")
    for violation in sorted(new_checks):
        print("  new board check:", violation)
    failed = bool(new_drc or new_checks or after_open > before_open)
    if changed and failed:
        print(f"the import adds open connections or findings; {board_file} is unchanged, the checked board is {checked_file}")
    elif changed:
        shutil.copyfile(checked_file, board_file)
        print("saved", board_file)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
