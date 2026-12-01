"""Writes the JLCPCB release files of the board into Product/hardware/releases/rev-A.

Run with KiCad's Python:  "<KiCad 9>/bin/python.exe" release.py
Uses kicad-cli for Gerber, drill, ODB++, STEP and PDF, and pcbnew for the BOM and the placement file.
"""

from __future__ import annotations

import csv
import pathlib
import shutil
import subprocess
import sys
import zipfile

import pcbnew

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import design  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
PROJECT = HERE.parent
HARDWARE = PROJECT.parent
RELEASE = HARDWARE / "releases" / f"rev-{design.REVISION}"
BOARD = PROJECT / "DigitalStethoscope.kicad_pcb"
SCHEMATIC = PROJECT / "DigitalStethoscope.kicad_sch"
KICAD_CLI = pathlib.Path(sys.executable).parent / "kicad-cli.exe"
NAME = f"DigitalStethoscope-rev{design.REVISION}"
GERBER_LAYERS = "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts"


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
        if item.assembly in (design.HAND, design.CONSIGNED):
            hand.append((reference, item))
            continue
        groups.setdefault((item.value, footprint_name, item.lcsc), []).append(reference)
        position = footprint.GetPosition()
        x = pcbnew.ToMM(position.x - origin.x)
        y = pcbnew.ToMM(origin.y - position.y)
        placement_rows.append([reference, f"{x:.3f}mm", f"{y:.3f}mm", "Bottom" if footprint.IsFlipped() else "Top",
                               f"{jlc_rotation(footprint):.0f}"])

    def natural(reference):
        prefix = reference.rstrip("0123456789")
        return prefix, int(reference[len(prefix):] or 0)

    with open(folder / f"{NAME}-BOM-JLCPCB.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
        for (value, footprint_name, lcsc), references in sorted(groups.items(), key=lambda entry: natural(sorted(entry[1], key=natural)[0])):
            writer.writerow([value, ",".join(sorted(references, key=natural)), footprint_name, lcsc])
        for reference, item in hand:
            label = "HAND SOLDER" if item.assembly == design.HAND else "CONSIGNED"
            writer.writerow([f"{label} - not placed by JLCPCB: {item.manufacturer_part}", reference, item.footprint, ""])
    with open(folder / f"{NAME}-CPL-JLCPCB.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        for row in sorted(placement_rows, key=lambda row: natural(row[0])):
            writer.writerow(row)
    return groups, hand


def main():
    if RELEASE.exists():
        for path in RELEASE.iterdir():
            if path.name in ("README.md", "altium-outputs"):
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
    cli("pcb", "export", "step", "--subst-models", "--drill-origin", "--no-dnp", "--force",
        "-o", str(RELEASE / f"{NAME}-board.step"), str(BOARD))
    cli("sch", "export", "pdf", "-o", str(RELEASE / f"{NAME}-schematic.pdf"), str(SCHEMATIC))
    cli("pcb", "export", "pdf", "--layers", "F.Fab,F.SilkS,Edge.Cuts", "--include-border-title", "--mode-single",
        "-o", str(RELEASE / f"{NAME}-assembly-top.pdf"), str(BOARD))
    cli("pcb", "export", "pdf", "--layers", "B.Fab,B.SilkS,Edge.Cuts", "--include-border-title", "--mirror", "--mode-single",
        "-o", str(RELEASE / f"{NAME}-assembly-bottom.pdf"), str(BOARD))
    groups, hand = bom_and_placement(RELEASE)
    print(f"{len(groups)} BOM lines, {len(hand)} hand-soldered or consigned parts")


if __name__ == "__main__":
    main()
