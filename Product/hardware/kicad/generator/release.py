"""Writes the JLCPCB release files of the board into Product/hardware/releases/rev-<revision>.

Run with KiCad's Python:  "<KiCad 9>/bin/python.exe" release.py
Uses kicad-cli for Gerber, drill, ODB++, STEP and PDF, and pcbnew for the BOM, the placement file, the
assembly drawings and the test-point map. It writes nothing while board_checks.py reports a violation. The BOM takes the
JLCPCB library type from ../jlcpcb-parts.json (jlcpcb_parts.py). At the end the script reads the Gerber files back and prints the outline size and
whether every copper layer and every drill hit lies inside the outline.
"""

from __future__ import annotations

import csv
import json
import re
import tempfile
import pathlib
import shutil
import subprocess
import sys
import zipfile

import pcbnew

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import board_checks  # noqa: E402
import design  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
PROJECT = HERE.parent
HARDWARE = PROJECT.parent
RELEASE = HARDWARE / "releases" / f"rev-{design.REVISION}"
BOARD = PROJECT / "DigitalStethoscope.kicad_pcb"
SCHEMATIC = PROJECT / "DigitalStethoscope.kicad_sch"
KICAD_CLI = pathlib.Path(sys.executable).parent / "kicad-cli.exe"
NAME = f"DigitalStethoscope-rev{design.REVISION}"
PARTS_CHECK = PROJECT / "jlcpcb-parts.json"
GERBER_LAYERS = "F.Cu,In1.Cu,In2.Cu,In3.Cu,In4.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts"


def cli(*arguments):
    result = subprocess.run([str(KICAD_CLI), *arguments], capture_output=True, text=True)
    if result.returncode != 0:
        raise SystemExit(f"kicad-cli {' '.join(arguments)} failed:\n{result.stdout}\n{result.stderr}")
    return result.stdout


def jlc_rotation(footprint) -> float:
    rotation = footprint.GetOrientationDegrees() % 360
    if footprint.IsFlipped():
        # JLCPCB reads bottom-side rotations as seen from the bottom, mirrored about the y axis.
        rotation = (180 - rotation) % 360
    return rotation


def bom_and_placement(folder: pathlib.Path):
    board = pcbnew.LoadBoard(str(BOARD))
    origin = board.GetDesignSettings().GetAuxOrigin()
    parts = {item.reference: item for item in design.PARTS}
    groups: dict[tuple, list[str]] = {}
    hand: list[tuple] = []
    placement_rows = []
    for footprint in sorted(board.GetFootprints(), key=lambda item: item.GetReference()):
        reference = footprint.GetReference()
        item = parts.get(reference)
        if item is None or item.assembly == design.NONE:
            continue
        footprint_name = footprint.GetFPID().GetLibItemName().wx_str()
        if item.assembly in (design.HAND, design.CONSIGNED, design.DNP):
            hand.append((reference, item))
        if item.assembly in (design.HAND, design.DNP):
            continue
        # Consigned parts are placed by JLCPCB from the parts the customer supplies, so they need placement rows.
        if item.assembly != design.CONSIGNED:
            groups.setdefault((item.value, footprint_name, item.lcsc), []).append(reference)
        position = footprint.GetPosition()
        x = pcbnew.ToMM(position.x - origin.x)
        y = pcbnew.ToMM(origin.y - position.y)
        placement_rows.append([reference, f"{x:.3f}mm", f"{y:.3f}mm", "Bottom" if footprint.IsFlipped() else "Top",
                               f"{jlc_rotation(footprint):.0f}"])

    def natural(reference):
        prefix = reference.rstrip("0123456789")
        return prefix, int(reference[len(prefix):] or 0)

    checked = json.loads(PARTS_CHECK.read_text(encoding="utf-8"))["parts"] if PARTS_CHECK.exists() else {}
    with open(folder / f"{NAME}-BOM-JLCPCB.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Comment", "Designator", "Footprint", "LCSC Part #", "JLCPCB Part Type"])
        for (value, footprint_name, lcsc), references in sorted(groups.items(), key=lambda entry: natural(sorted(entry[1], key=natural)[0])):
            writer.writerow([value, ",".join(sorted(references, key=natural)), footprint_name, lcsc,
                             checked.get(lcsc, {}).get("library_type", "unverified")])
        for reference, item in hand:
            if item.assembly == design.HAND:
                writer.writerow([f"HAND SOLDER - not placed by JLCPCB: {item.manufacturer_part}", reference, item.footprint, "", ""])
            elif item.assembly == design.DNP:
                writer.writerow([f"DO NOT PLACE - footprint only: {item.manufacturer_part}", reference, item.footprint, "", ""])
            else:
                writer.writerow([f"CONSIGNED - supplied by the customer, placed by JLCPCB: {item.manufacturer_part}",
                                 reference, item.footprint, item.lcsc, "Consigned"])
    with open(folder / f"{NAME}-CPL-JLCPCB.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        for row in sorted(placement_rows, key=lambda row: natural(row[0])):
            writer.writerow(row)
    return groups, hand


def drawings(folder: pathlib.Path, kind: str, label, note: str = ""):
    """Top and bottom drawings <name>-<kind>-top.pdf and -bottom.pdf: outline, fabrication layer and, at the
    centre of each part, the text label(reference) gives, including parts the silkscreen leaves unnamed; a
    part whose label is None stays unnamed. A note stands under the outline."""
    work = pathlib.Path(tempfile.mkdtemp(prefix=f"{kind}-"))
    board_file = work / f"{kind}.kicad_pcb"
    shutil.copy(PROJECT / "DigitalStethoscope.kicad_pro", work / f"{kind}.kicad_pro")
    board = pcbnew.LoadBoard(str(BOARD))
    for footprint in board.GetFootprints():
        for item in footprint.GraphicalItems():
            if item.GetClass() == "PCB_TEXT" and item.GetLayer() in (pcbnew.F_Fab, pcbnew.B_Fab):
                item.SetText("")
        text = footprint.Reference()
        shown = label(footprint.GetReference())
        if footprint.GetAttributes() & pcbnew.FP_BOARD_ONLY or shown is None:
            text.SetVisible(False)
            continue
        text.SetText(shown)
        body = footprint.GetBoundingBox(False, False)
        size = max(0.4, min(0.8, pcbnew.ToMM(min(body.GetWidth(), body.GetHeight())) * 0.45))
        text.SetLayer(pcbnew.B_Fab if footprint.IsFlipped() else pcbnew.F_Fab)
        text.SetVisible(True)
        text.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(size), pcbnew.FromMM(size)))
        text.SetTextThickness(pcbnew.FromMM(size * 0.15))
        text.SetTextAngleDegrees(90 if body.GetHeight() > 1.5 * body.GetWidth() else 0)
        text.SetPosition(body.GetCenter())
    # The page is cut to the board, 10 mm around it, so the drawing fills the view.
    outline = board.GetBoardEdgesBoundingBox()
    for layer in (pcbnew.F_Fab, pcbnew.B_Fab) if note else ():
        text = pcbnew.PCB_TEXT(board)
        text.SetText(note)
        text.SetLayer(layer)
        text.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(1.5), pcbnew.FromMM(1.5)))
        text.SetTextThickness(pcbnew.FromMM(0.2))
        text.SetMirrored(layer == pcbnew.B_Fab)
        text.SetPosition(pcbnew.VECTOR2I(outline.GetCenter().x, outline.GetBottom() + pcbnew.FromMM(5)))
        board.Add(text)
    shift = pcbnew.VECTOR2I(pcbnew.FromMM(10) - outline.GetLeft(), pcbnew.FromMM(10) - outline.GetTop())
    for item in list(board.GetFootprints()) + list(board.GetDrawings()) + list(board.GetTracks()) + list(board.Zones()):
        item.Move(shift)
    pcbnew.SaveBoard(str(board_file), board)
    width, height = pcbnew.ToMM(outline.GetWidth()) + 20, pcbnew.ToMM(outline.GetHeight()) + 20
    text = re.sub(r'\(paper "[^"]*"[^)]*\)', f'(paper "User" {width:.1f} {height:.1f})', board_file.read_text(encoding="utf-8"), count=1)
    board_file.write_text(text, encoding="utf-8")
    common = ["--exclude-value", "--sketch-pads-on-fab-layers", "--black-and-white", "--mode-single"]
    cli("pcb", "export", "pdf", "--layers", "F.Fab,Edge.Cuts", *common,
        "-o", str(folder / f"{NAME}-{kind}-top.pdf"), str(board_file))
    cli("pcb", "export", "pdf", "--layers", "B.Fab,Edge.Cuts", "--mirror", *common,
        "-o", str(folder / f"{NAME}-{kind}-bottom.pdf"), str(board_file))
    shutil.rmtree(work, ignore_errors=True)


def gerber_extent(path: pathlib.Path):
    """Bounding box in mm of the coordinates of a Gerber (RS-274X, %FSLAX46Y46%) or Excellon file."""
    text = path.read_text(encoding="utf-8", errors="replace")
    xs, ys = [], []
    if path.suffix.lower() == ".drl":
        for x, y in re.findall(r"^X(-?[\d.]+)Y(-?[\d.]+)", text, re.M):
            xs.append(float(x))
            ys.append(float(y))
    else:
        for x, y in re.findall(r"X(-?\d+)Y(-?\d+)(?:I-?\d+J-?\d+)?D0[123]\*", text):
            xs.append(int(x) / 1e6)
            ys.append(int(y) / 1e6)
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None


def check_gerbers(gerber: pathlib.Path):
    outline_file = next(gerber.glob("*Edge_Cuts.*"))
    outline = gerber_extent(outline_file)
    width, height = outline[2] - outline[0], outline[3] - outline[1]
    print(f"Gerber outline {width:.3f} x {height:.3f} mm, lower left at ({outline[0]:.3f}, {outline[1]:.3f})")
    tolerance = 0.001
    for path in sorted(gerber.iterdir()):
        if not ("_Cu." in path.name or path.suffix == ".drl"):
            continue
        extent = gerber_extent(path)
        if extent is None:
            continue
        inside = (extent[0] >= outline[0] - tolerance and extent[1] >= outline[1] - tolerance
                  and extent[2] <= outline[2] + tolerance and extent[3] <= outline[3] + tolerance)
        print(f"  {path.name}: {extent[0]:.2f}..{extent[2]:.2f} x {extent[1]:.2f}..{extent[3]:.2f} mm, inside the outline: {inside}")


def main():
    checked = pcbnew.LoadBoard(str(BOARD))
    violations = board_checks.track_angle_violations(checked) + board_checks.silkscreen_violations(checked)
    del checked
    if violations:
        raise SystemExit("board checks failed:\n" + "\n".join(violations))
    if RELEASE.exists():
        for path in RELEASE.iterdir():
            # The documents and the Altium output job's folder are not written here.
            if path.suffix == ".md" or path.name == "altium-outputs":
                continue
            shutil.rmtree(path) if path.is_dir() else path.unlink()
    gerber = RELEASE / "gerber"
    gerber.mkdir(parents=True)
    cli("pcb", "export", "gerbers", "--layers", GERBER_LAYERS, "--use-drill-file-origin", "--subtract-soldermask",
        "--no-netlist", "-o", str(gerber), str(BOARD))
    cli("pcb", "export", "drill", "--format", "excellon", "--drill-origin", "plot", "--excellon-units", "mm",
        "--excellon-separate-th", "--generate-map", "--map-format", "gerberx2", "-o", str(gerber) + "\\", str(BOARD))
    with zipfile.ZipFile(RELEASE / f"{NAME}-gerber.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(gerber.iterdir()):
            archive.write(path, path.name)
    cli("pcb", "export", "odb", "--compression", "zip", "--units", "mm", "-o", str(RELEASE / f"{NAME}-ODB++.zip"), str(BOARD))
    step = pathlib.Path(tempfile.mkdtemp(prefix="step-")) / f"{NAME}-board.step"
    cli("pcb", "export", "step", "--subst-models", "--drill-origin", "--no-dnp", "--force", "-o", str(step), str(BOARD))
    # The part models of the LCSC library make the STEP file larger than the repository's 5 MiB file
    # limit; STEP text compresses well, so the release holds it zipped.
    with zipfile.ZipFile(RELEASE / f"{NAME}-board.step.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        archive.write(step, step.name)
    shutil.rmtree(step.parent, ignore_errors=True)
    cli("sch", "export", "pdf", "-o", str(RELEASE / f"{NAME}-schematic.pdf"), str(SCHEMATIC))
    drawings(RELEASE, "assembly", lambda reference: reference)
    # The test-point map names only the test points, by their number as on the silkscreen, which fits
    # between test points 2.25 mm apart, where "TP36" would not.
    drawings(RELEASE, "test-points", lambda reference: reference[2:] if reference.startswith("TP") else None,
             "Test points: n is TPn")
    groups, hand = bom_and_placement(RELEASE)
    print(f"{len(groups)} BOM lines, {len(hand)} hand-soldered, consigned or not placed parts")
    check_gerbers(gerber)


if __name__ == "__main__":
    main()
