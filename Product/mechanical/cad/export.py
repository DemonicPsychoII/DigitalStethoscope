"""Writes the revision B exports: STEP per part and of the assembly, STL and 3MF per printed part
in print orientation, and one 3MF per print plate.

    python export.py                 # writes into ../exports/rev-B
    python export.py --output DIR
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

from build123d import Color, Compound, Mesher, Pos, export_step, export_stl

import assembly
import parts
from parts import Part

DEFAULT_OUTPUT = parts.MECHANICAL_DIRECTORY / "exports" / f"rev-{parts.REVISION}"
STL_TOLERANCE = 0.01
STL_ANGULAR_TOLERANCE = 0.1

FILE_NAMES = {
    "HSG-T": "top-shell",
    "HSG-B": "bottom-shell",
    "BC1": "battery-cover",
    "W1": "volume-wheel",
    "CAP1": "start-stop-cap",
    "KNOB1": "filter-knob-extender",
    "PAD1": "chestpiece-support-pad",
    "AD1": "chestpiece-adapter",
    "GASKET1": "acoustic-gasket",
    "FIX1": "assembly-nest",
    "FIX2": "u14-gel-gauge",
    "DSPF": "display-spacer-frame",
    "TST1": "plug-fit-test-section",
    "TST2": "thumb-dish-test-section",
    "TST3": "cutoff-pocket-test-section",
    "FIX3": "validation-cover",
}

COLORS = {
    "HSG-T": (0.85, 0.87, 0.90),
    "HSG-B": (0.85, 0.87, 0.90),
    "BC1": (0.70, 0.73, 0.78),
    "W1": (0.25, 0.28, 0.32),
    "W2": (0.25, 0.28, 0.32),
    "CAP1": (0.90, 0.20, 0.20),
    "KNOB1": (0.25, 0.28, 0.32),
    "PAD1": (0.15, 0.15, 0.15),
    "AD1": (0.95, 0.95, 0.95),
    "GASKET1": (0.95, 0.50, 0.10),
    "FIX1": (0.20, 0.45, 0.75),
    "FIX2": (0.20, 0.45, 0.75),
    "DSPF": (0.25, 0.28, 0.32),
    "TST1": (0.85, 0.87, 0.90),
    "TST2": (0.85, 0.87, 0.90),
    "TST3": (0.70, 0.73, 0.78),
    "FIX3": (0.20, 0.45, 0.75),
}


@dataclass
class Plate:
    name: str
    material: str
    filament_profile: str
    process_profile: str
    entries: list[tuple[str, int]]  # part reference and number of copies


PLATES = [
    Plate("plate-1-shells", "PETG", "Bambu PETG Basic @BBL X1C", "0.20mm Strength @BBL X1C", [("HSG-T", 1), ("HSG-B", 1), ("BC1", 1)]),
    Plate("plate-2-small-parts", "PETG", "Bambu PETG Basic @BBL X1C", "0.12mm Fine @BBL X1C", [("W1", 2), ("KNOB1", 1), ("AD1", 1), ("DSPF", 1)]),
    Plate("plate-3-start-stop-cap", "PETG translucent", "Bambu PETG Translucent @BBL X1C", "0.12mm Fine @BBL X1C", [("CAP1", 1)]),
    Plate("plate-4-support-pad", "TPU 95A", "Bambu TPU 95A HF @BBL P1S", "0.20mm Standard @BBL X1C", [("PAD1", 1)]),
    Plate("plate-5-assembly-nest", "PETG", "Bambu PETG Basic @BBL X1C", "0.20mm Standard @BBL X1C", [("FIX1", 1), ("FIX2", 1)]),
    # Printed before the shells, with the shells' settings: plug fit at the rear openings, the thumb-dish bridge
    # and the cutoff pocket; the validation cover prints with the battery cover's settings as well.
    Plate("plate-6-test-sections", "PETG", "Bambu PETG Basic @BBL X1C", "0.20mm Strength @BBL X1C", [("TST1", 1), ("TST2", 1), ("TST3", 1), ("FIX3", 1)]),
]
PLATE_SPACING = 6.0


def file_stem(part: Part) -> str:
    return f"{part.reference}_{FILE_NAMES.get(part.reference, part.reference.lower())}"


def labelled(part: Part):
    solid = part.solid
    solid.label = f"{part.reference} {part.name}"
    color = COLORS.get(part.reference)
    if color:
        solid.color = Color(*color)
    return solid


def write_mesh_3mf(path: Path, solids: list[tuple[str, object]]) -> None:
    mesher = Mesher()
    for name, solid in solids:
        mesher.add_shape(solid, linear_deflection=STL_TOLERANCE, angular_deflection=STL_ANGULAR_TOLERANCE, part_number=name)
    mesher.write(str(path))


def arrange_plate(placed: list[tuple[str, object]]) -> list[tuple[str, object]]:
    """Places the parts in rows around the plate origin; the slicer centres the plate."""
    rows, row, row_width, row_depth, total_depth = [], [], 0.0, 0.0, 0.0
    for name, solid in placed:
        bounding = solid.bounding_box()
        width, depth = bounding.size.X, bounding.size.Y
        if row and row_width + width > 230:
            rows.append((row, row_depth))
            row, row_width, row_depth = [], 0.0, 0.0
        row.append((name, solid, row_width))
        row_width += width + PLATE_SPACING
        row_depth = max(row_depth, depth)
    if row:
        rows.append((row, row_depth))
    arranged, offset_y = [], 0.0
    for row, depth in rows:
        for name, solid, offset_x in row:
            bounding = solid.bounding_box()
            arranged.append((name, Pos(offset_x - bounding.min.X, offset_y - bounding.min.Y, 0) * solid))
        offset_y += depth + PLATE_SPACING
    return arranged


def export(output: Path) -> dict:
    designed, purchased = assembly.assembly()
    fixtures = parts.fixture_parts()
    designed_by_reference = {part.reference: part for part in designed}
    fixtures += parts.test_section_parts(designed_by_reference["HSG-T"].solid, designed_by_reference["HSG-B"].solid, designed_by_reference["BC1"].solid)
    by_reference = {part.reference: part for part in designed + fixtures}
    for folder in ("step", "stl", "3mf", "plates"):
        (output / folder).mkdir(parents=True, exist_ok=True)

    manifest = {"revision": parts.REVISION, "chestpiece_parameters": parts.load_chestpiece_parameters(), "parts": [], "plates": []}
    unique = [part for part in designed if part.reference != "W2"] + fixtures
    for part in unique:
        stem = file_stem(part)
        export_step(labelled(part), str(output / "step" / f"{stem}.step"))
        entry = {"reference": part.reference, "name": part.name, "material": part.material, "printed": part.printed,
                 "step": f"step/{stem}.step", "copies": 2 if part.reference == "W1" else 1}
        if part.printed:
            oriented = parts.placed_for_print(part)
            export_stl(oriented, str(output / "stl" / f"{stem}.stl"), tolerance=STL_TOLERANCE, angular_tolerance=STL_ANGULAR_TOLERANCE)
            write_mesh_3mf(output / "3mf" / f"{stem}.3mf", [(part.reference, oriented)])
            bounding = oriented.bounding_box()
            entry.update({
                "stl": f"stl/{stem}.stl",
                "3mf": f"3mf/{stem}.3mf",
                "print_rotation_degrees": list(part.print_rotation),
                "print_note": part.print_note,
                "designed_supports": len(part.print_helpers),
                "print_size": [round(bounding.size.X, 2), round(bounding.size.Y, 2), round(bounding.size.Z, 2)],
            })
        manifest["parts"].append(entry)
        print(f"exported {stem}", flush=True)

    parts.MARKINGS = False  # glyph outlines would double the assembly file; the part STEP files carry them
    plain_designed = parts.housing_parts() + parts.adapter_parts()
    parts.MARKINGS = True
    assembly_children = [labelled(part) for part in plain_designed]
    for part in purchased:
        solid = part.solid
        solid.label = f"{part.reference} {part.name}"
        assembly_children.append(solid)
    whole = Compound(children=assembly_children)
    whole.label = f"DigitalStethoscope housing rev {parts.REVISION}"
    # Without the 2D parameter curves, which STEP readers rebuild, the assembly file stays small.
    export_step(whole, str(output / "step" / f"assembly_rev-{parts.REVISION}.step"), write_pcurves=False)
    print("exported assembly", flush=True)

    for plate in PLATES:
        placed = []
        for reference, copies in plate.entries:
            oriented = parts.placed_for_print(by_reference[reference])
            for copy in range(copies):
                placed.append((f"{reference}-{copy + 1}" if copies > 1 else reference, oriented))
        write_mesh_3mf(output / "plates" / f"{plate.name}.3mf", arrange_plate(placed))
        manifest["plates"].append({
            "name": plate.name, "material": plate.material, "filament_profile": plate.filament_profile,
            "process_profile": plate.process_profile, "parts": [f"{reference} × {copies}" for reference, copies in plate.entries],
            "model": f"plates/{plate.name}.3mf",
        })
        print(f"exported {plate.name}", flush=True)

    (output / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    arguments = parser.parse_args()
    export(arguments.output)


if __name__ == "__main__":
    main()
