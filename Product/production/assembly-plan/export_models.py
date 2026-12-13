"""Converts the revision B assembly into the models of the assembly plan page.

Every part comes from the parametric CAD source in its assembled position, in housing
coordinates (x to the front, y to the left, z up, millimetres): the printed parts and the gasket
from parts.py, the purchased parts and the chestpiece from assembly.py, and the board from its
STEP file. assembly.py splits the board into one body per reference designator; the
sub-features the assembly steps point at, such as the jack nose, are cut from their parent here.

Output:
- models/assembly-rev-B.glb: one node per part, named by its reference, decimated for phones;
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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mechanical", type=Path, required=True, help="Product/mechanical of the housing checkout")
    parser.add_argument("--board-step", type=Path, required=True, help="board STEP or its .zip, in PCB coordinates")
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
    interface_names = {envelope_part.reference: envelope_part.name for envelope_part in contract.component_parts() + contract.pcb_parts()}
    board_values = read_board_values(arguments.bom) if arguments.bom else {}
    for part in purchased:
        if assembly.BOARD_STEP_TAG in part.tags:
            name = interface_names.get(part.reference) or board_values.get(part.reference, part.name)
            shapes[part.reference] = (name, part.solid, "pcb")
        else:
            shapes[part.reference] = (interface_names.get(part.reference, part.name), part.solid, "purchased")
    sub_feature_cuts = {
        "J1-NOSE": ("J1", "x", "below", 2.7),  # the nose ends at the jack body's front face, contract J1 x 2.7
        "J2-STAKES": ("J2", "z", "below", contract.PCB_BOTTOM_Z),
        "SW1-LEADS": ("SW1", "z", "below", contract.PCB_BOTTOM_Z),
        "SW2-ACT": ("SW2", "z", "above", contract.PCB_TOP_Z + contract.FILTER_SWITCH_BODY[2]),
    }
    for feature, (parent, axis, side, coordinate) in sub_feature_cuts.items():
        if parent not in shapes:
            continue
        limits = {"x": [-50.0, 200.0], "y": [-60.0, 60.0], "z": [-50.0, 60.0]}
        limits[axis][1 if side == "below" else 0] = coordinate
        region = parts.box(*limits["x"], *limits["y"], *limits["z"])
        parent_name, parent_shape, group = shapes[parent]
        feature_shape = parent_shape & region
        if feature_shape.volume > 1e-6:
            shapes[feature] = (interface_names.get(feature, f"{parent_name}, {feature}"), feature_shape, group)
            shapes[parent] = (parent_name, parent_shape - region, group)
    # The PHR-2 plug is the part of the contract's mated connector below the header of the board STEP.
    header_bottom = shapes["J3"][1].bounding_box().min.Z if "J3" in shapes else contract.PCB_BOTTOM_Z - contract.CELL_CONNECTOR_MATED_HEIGHT / 2
    plug_region = parts.box(-1, 130, -30, 30, -1, header_bottom)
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
                "designators": [sub_feature_cuts[reference][0]] if reference in sub_feature_cuts else [],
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
            return ["PCB"] + [
                record["reference"]
                for record in records
                if record["group"] == "pcb" and record["reference"] not in contract.PCB_MOUNTED_PARTS
            ]
        if reference in sub_feature_cuts:
            return [reference, sub_feature_cuts[reference][0]]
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

    glb_path = arguments.out / "assembly-rev-B.glb"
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
