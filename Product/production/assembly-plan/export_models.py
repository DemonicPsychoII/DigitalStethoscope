"""Converts the revision A assembly into the models of the assembly plan page.

Every part comes from the parametric CAD source in its assembled position, in housing
coordinates (x to the front, y to the left, z up, millimetres): the printed parts and the gasket
from parts.py, the purchased parts and the chestpiece from assembly.py, and the board from its
STEP file. assembly.py splits the board into one body per interface reference; the remaining
board parts are split here once more, one body per designator of the placement file.

Output:
- models/assembly-rev-A.glb: one node per part, named by its reference, decimated for phones;
- models/parts.json: reference, name, group, board designators and bounds of every part, and the
  assembly sequence of the interface with the parts each step moves.
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import numpy as np
import trimesh

TESSELLATION_TOLERANCE = 0.05
TESSELLATION_ANGULAR_TOLERANCE = 0.35
DEFAULT_TRIANGLE_BUDGET = 3000
TRIANGLE_BUDGETS = {
    "HSG-T": 30000,
    "HSG-B": 30000,
    "BC1": 9000,
    "AD1": 9000,
    "W1": 6000,
    "W2": 6000,
    "PCB": 6000,
    "CP1": 6000,
    "U1": 4000,
}
PASSIVE_TRIANGLE_BUDGET = 400
DESIGNATOR_MATCH_DISTANCE = 4.0

GROUP_COLOURS = {
    "housing": (0.62, 0.68, 0.72, 1.0),
    "pcb": (0.18, 0.55, 0.36, 1.0),
    "purchased": (0.86, 0.66, 0.30, 1.0),
}

PURCHASED_NAMES = {
    "J3-PLUG": "Cell plug JST PHR-2 with two SPH-002T-P0.5S contacts",
    "HSG-B-SUPPORT": "Designed print supports under the H1 and cover-screw bosses (removed after printing)",
}


def git_head(path: Path) -> str:
    try:
        return subprocess.run(["git", "-C", str(path), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def board_step_path(path: Path, scratch: Path) -> Path:
    if path.suffix.lower() != ".zip":
        return path
    with zipfile.ZipFile(path) as archive:
        name = next(member for member in archive.namelist() if member.lower().endswith((".step", ".stp")))
        archive.extract(name, scratch)
    return scratch / name


def read_placements(cpl_path: Path, pcb_x_min: float, pcb_y_half: float) -> list[dict]:
    placements = []
    with cpl_path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            placements.append(
                {
                    "designator": row["Designator"],
                    "x": float(row["Mid X"].removesuffix("mm")) + pcb_x_min,
                    "y": float(row["Mid Y"].removesuffix("mm")) - pcb_y_half,
                    "layer": row["Layer"].strip().lower(),
                }
            )
    return placements


def read_board_values(bom_path: Path) -> dict[str, str]:
    """Designator to "value, footprint" from the JLCPCB bill of materials."""
    values = {}
    with bom_path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            for designator in row["Designator"].split(","):
                values[designator.strip()] = f"{row['Comment']}, {row['Footprint']}"
    return values


def solids_of(shape) -> list:
    return list(shape.solids()) if hasattr(shape, "solids") else [shape]


def mesh_of(shape) -> trimesh.Trimesh:
    pieces = []
    for solid in solids_of(shape):
        vertices, triangles = solid.tessellate(TESSELLATION_TOLERANCE, TESSELLATION_ANGULAR_TOLERANCE)
        if not triangles:
            continue
        pieces.append(trimesh.Trimesh(np.array([tuple(vertex) for vertex in vertices]), np.array(triangles), process=False))
    mesh = trimesh.util.concatenate(pieces)
    mesh.merge_vertices()
    return mesh


def decimated(mesh: trimesh.Trimesh, budget: int) -> trimesh.Trimesh:
    if len(mesh.faces) <= budget:
        return mesh
    reduced = mesh.simplify_quadric_decimation(face_count=budget)
    return reduced if len(reduced.faces) > 0 else mesh


def split_board_parts(board_parts, placements: list[dict], pcb_bottom_z: float, pcb_top_z: float) -> dict[str, list]:
    """Groups the solids of the unassigned board parts by the nearest placement of their board side."""
    grouped: dict[str, list] = {}
    board_middle_z = (pcb_bottom_z + pcb_top_z) / 2
    for solid in solids_of(board_parts):
        bounds = solid.bounding_box()
        centre_x = (bounds.min.X + bounds.max.X) / 2
        centre_y = (bounds.min.Y + bounds.max.Y) / 2
        layer = "top" if (bounds.min.Z + bounds.max.Z) / 2 > board_middle_z else "bottom"
        candidates = [
            (np.hypot(entry["x"] - centre_x, entry["y"] - centre_y), entry["designator"]) for entry in placements if entry["layer"] == layer
        ]
        distance, designator = min(candidates) if candidates else (np.inf, "")
        grouped.setdefault(designator if distance <= DESIGNATOR_MATCH_DISTANCE else "PCB-PARTS", []).append(solid)
    return grouped


def designators_inside(shape, placements: list[dict], board_middle_z: float) -> list[str]:
    bounds = shape.bounding_box()
    layer = "top" if (bounds.min.Z + bounds.max.Z) / 2 > board_middle_z else "bottom"
    return sorted(
        entry["designator"]
        for entry in placements
        if entry["layer"] == layer and bounds.min.X <= entry["x"] <= bounds.max.X and bounds.min.Y <= entry["y"] <= bounds.max.Y
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mechanical", type=Path, required=True, help="Product/mechanical of the housing checkout")
    parser.add_argument("--board-step", type=Path, required=True, help="board STEP or its .zip, in PCB coordinates")
    parser.add_argument("--cpl", type=Path, required=True, help="JLCPCB placement file of the board")
    parser.add_argument("--bom", type=Path, help="JLCPCB bill of materials of the board, for the part values")
    parser.add_argument("--board-checkout", type=Path, help="checkout of the board release, for its head in parts.json")
    parser.add_argument("--out", type=Path, default=Path(__file__).parent / "models")
    arguments = parser.parse_args()

    cad_directory = arguments.mechanical.resolve() / "cad"
    sys.path.insert(0, str(cad_directory))
    sys.path.insert(0, str(arguments.mechanical.resolve() / "interface"))
    import assembly  # noqa: E402
    import envelope_model as contract  # noqa: E402
    import parts  # noqa: E402
    from build123d import Compound  # noqa: E402

    arguments.out.mkdir(parents=True, exist_ok=True)
    placements = read_placements(arguments.cpl, contract.PCB_X_MIN, contract.PCB_Y_HALF)
    with tempfile.TemporaryDirectory() as scratch:
        step_path = board_step_path(arguments.board_step.resolve(), Path(scratch))
        print(f"loading the assembly with {step_path.name}", flush=True)
        designed, purchased = assembly.assembly(step_path)

    shapes: dict[str, tuple[str, object, str]] = {}
    for part in designed:
        group = "housing" if part.printed else "purchased"
        shapes[part.reference] = (part.name, part.solid, group)
        if part.reference == "HSG-B" and part.print_helpers:
            shapes["HSG-B-SUPPORT"] = (PURCHASED_NAMES["HSG-B-SUPPORT"], Compound(children=list(part.print_helpers)), "housing")
    board_references = set(contract.PCB_MOUNTED_PARTS) | {"PCB", assembly.BOARD_PARTS}
    interface_names = {envelope_part.reference: envelope_part.name for envelope_part in contract.component_parts() + contract.pcb_parts()}
    board_values = read_board_values(arguments.bom) if arguments.bom else {}
    for part in purchased:
        if part.reference == assembly.BOARD_PARTS:
            for designator, members in split_board_parts(part.solid, placements, contract.PCB_BOTTOM_Z, contract.PCB_TOP_Z).items():
                name = board_values.get(designator, f"Board part {designator}") if designator != "PCB-PARTS" else "Other board parts"
                shapes[designator] = (name, Compound(children=members), "pcb")
            continue
        group = "pcb" if part.reference in board_references else "purchased"
        shapes[part.reference] = (interface_names.get(part.reference, part.name), part.solid, group)
    plug_region = parts.box(-1, 130, -30, 30, -1, contract.PCB_BOTTOM_Z - contract.J3_TAIL_PROTRUSION_MAXIMUM)
    shapes["J3-PLUG"] = (PURCHASED_NAMES["J3-PLUG"], contract.cell_connector() & plug_region, "purchased")

    scene = trimesh.Scene()
    records = []
    for reference, (name, shape, group) in shapes.items():
        if shape is None or not solids_of(shape):
            continue
        budget = TRIANGLE_BUDGETS.get(
            reference, PASSIVE_TRIANGLE_BUDGET if reference[:1] in "RCL" and reference[1:].isdigit() else DEFAULT_TRIANGLE_BUDGET
        )
        mesh = decimated(mesh_of(shape), budget)
        mesh.visual = trimesh.visual.TextureVisuals(
            material=trimesh.visual.material.PBRMaterial(
                name=group, baseColorFactor=GROUP_COLOURS[group], metallicFactor=0.0, roughnessFactor=0.8
            )
        )
        scene.add_geometry(mesh, node_name=reference, geom_name=reference)
        low, high = mesh.bounds
        records.append(
            {
                "reference": reference,
                "name": name,
                "group": group,
                "designators": designators_inside(shape, placements, (contract.PCB_BOTTOM_Z + contract.PCB_TOP_Z) / 2)
                if group == "pcb" and reference not in ("PCB", "PCB-PARTS") and reference[:1] not in "RCL"
                else [],
                "bounds": [[round(float(value), 2) for value in low], [round(float(value), 2) for value in high]],
                "triangles": int(len(mesh.faces)),
            }
        )
        print(f"{reference:16s} {group:9s} {len(mesh.faces):6d} triangles", flush=True)

    def carriers(reference: str) -> list[str]:
        if reference.startswith(("PIN-", "BOSS-T-")):
            return ["HSG-T"]
        if reference.startswith(("BOSS-B-", "BOSS-BC", "BOSS-AD")):
            return ["HSG-B"]
        if reference == "PCB":
            return ["PCB", "PCB-PARTS"] + [
                record["reference"]
                for record in records
                if record["group"] == "pcb" and record["reference"] not in board_references | {"PCB-PARTS"}
            ]
        if reference in assembly.SUB_FEATURE_CUTS:
            return [reference, assembly.SUB_FEATURE_CUTS[reference][0]]
        return [reference]

    present = {record["reference"] for record in records}

    def resolved(references) -> list[str]:
        return [
            carrier
            for carrier in dict.fromkeys(carrier for reference in references for carrier in carriers(reference))
            if carrier in present
        ]

    sequence = [
        {
            "description": step.action,
            "parts": resolved(step.references),
            "removal_direction": list(step.removal_direction),
            "distance": step.distance,
        }
        for step in contract.ASSEMBLY_SEQUENCE
    ]
    for step in sequence:
        if "BT1" in step["parts"]:
            step["parts"].append("J3-PLUG")

    glb_path = arguments.out / "assembly-rev-A.glb"
    glb_path.write_bytes(trimesh.exchange.gltf.export_glb(scene, include_normals=False))
    manifest = {
        "cad_head": git_head(arguments.mechanical),
        "board_head": git_head(arguments.board_checkout) if arguments.board_checkout else "unknown",
        "board_step": arguments.board_step.name,
        "units": "mm, housing coordinates: x to the front, y to the left, z up",
        "base": resolved(contract.ASSEMBLY_BASE),
        "sequence": sequence,
        "parts": records,
    }
    (arguments.out / "parts.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    print(f"{glb_path} {glb_path.stat().st_size / 1e6:.2f} MB, {sum(record['triangles'] for record in records)} triangles")
    return 0


if __name__ == "__main__":
    sys.exit(main())
