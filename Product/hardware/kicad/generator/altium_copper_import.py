"""Brings copper routed in Altium Designer back onto the KiCad board and checks the board.

    "<KiCad 9>/bin/python.exe" altium_copper_import.py [PcbDoc] [--copper <file>]

1. Export: Altium Designer 26 opens the PcbDoc (default altium/DigitalStethoscope.PcbDoc) with
   altium/scripts/export_copper.pas and writes its tracks, arcs and vias. Altium must not be running; the
   script ends only the Altium process it started. --copper reads an earlier export instead.
2. Import: every track, arc and via of the export that the KiCad board does not have is added with its net,
   layer and width; the copper already on the board stays as it is. The layers map back through the names of
   altium_export.py (MID1 is In2.Cu). Copper on a plane layer (the split line of the power plane) and copper
   without a net are left out and counted. KiCad copper that the PcbDoc lacks is listed, not removed. The
   zones are refilled and the board is saved.
3. Checks: kicad-cli pcb drc with schematic parity and board_checks.py run on the board before and after the
   import; the findings that the import adds are printed. The exit code is 1 if it adds any.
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
            if find(("PCB_TRACK", net, layer), lambda track: same_track(track, start, end, width)):
                continue
            item = pcbnew.PCB_TRACK(board)
            item.SetStart(anchors.snap(start))
            item.SetEnd(anchors.snap(end))
            item.SetWidth(width)
            item.SetLayer(layer)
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
    missing = [item for items in existing.values() for item in items if id(item) not in matched]
    return added, counts, missing


def save_board(board, added_nets: list[tuple[str, str]], work: pathlib.Path) -> None:
    """Saves the board into the work folder, confirms there the net of every added item and only then copies
    it over the board file. Saving runs KiCad's connectivity, which gives a track that touches copper of
    another net that net; such a short would otherwise vanish without a DRC finding."""
    saved = work / BOARD_FILE.name
    pcbnew.SaveBoard(str(saved), board)
    nets = {item.m_Uuid.AsString(): item.GetNetname() for item in pcbnew.LoadBoard(str(saved)).GetTracks()}
    changed = [(uuid, net, nets.get(uuid)) for uuid, net in added_nets if nets.get(uuid) != net]
    if changed:
        raise SystemExit("added copper touches copper of another net; KiCad changed its net (uuid, net in the "
                         f"PcbDoc, net after saving): {changed}. The board file is unchanged.")
    shutil.copyfile(saved, BOARD_FILE)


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
    document = pathlib.Path(arguments[0]).resolve() if arguments else PCB_DOCUMENT
    work = pathlib.Path(tempfile.mkdtemp(prefix="altium-copper-"))
    if copper is None:
        copper = export_copper(document, work)

    before_drc, before_open = design_rule_check(BOARD_FILE, work, "drc-before")
    before_checks = collections.Counter(board_checks.board_violations(pcbnew.LoadBoard(str(BOARD_FILE))))

    board = pcbnew.LoadBoard(str(BOARD_FILE))
    added, skipped, missing = import_copper(board, copper)
    for item in added:
        print("added", describe(item))
    print(f"{len(added)} tracks, arcs and vias added from {copper}")
    for reason, count in sorted(skipped.items()):
        print(f"{count} objects of the export left out: {reason}")
    for item in missing:
        print("not in the PcbDoc, kept on the board:", describe(item))
    if added:
        pcbnew.ZONE_FILLER(board).Fill(board.Zones())
        save_board(board, [(item.m_Uuid.AsString(), item.GetNetname()) for item in added], work)
        print("saved", BOARD_FILE)

    after_drc, after_open = design_rule_check(BOARD_FILE, work, "drc-after")
    after_checks = collections.Counter(board_checks.board_violations(pcbnew.LoadBoard(str(BOARD_FILE))))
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
    return 1 if new_drc or new_checks else 0


if __name__ == "__main__":
    sys.exit(main())
