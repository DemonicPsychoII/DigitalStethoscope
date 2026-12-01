"""Fit check of the revision A parts in the housing assembly.

Checks, in the coordinate system of electromechanical-interface.md:

1. interference between every pair of parts in the assembled position;
2. the clearances that the interface and the print process need;
3. the assembly and removal paths: the PCB into the bottom shell, the top shell onto it, the
   adapter from below, the chestpiece stem into the adapter, the cell and its plug out through
   the cover opening, and the battery cover swinging out about its hook tabs;
4. the acoustic channel from the stem tip to the microphone port;
5. the wall thickness and the overhangs of every printed part in its print orientation.

    python fit_check.py                         # against the contract envelope of the PCB
    python fit_check.py --pcb-step board.step   # against a board STEP in PCB coordinates
    python fit_check.py --report fit-check.md   # also writes the results as Markdown

Exit code 1 if a check fails.
"""

from __future__ import annotations

import argparse
import itertools
import math
import sys
from dataclasses import dataclass
from pathlib import Path

import manifold3d
import numpy as np
import trimesh
from build123d import Axis, Pos, Rot, Solid, Vector
from PIL import Image, ImageDraw
from scipy import ndimage

import assembly
import parts
from parts import Part, contract

MESH_TOLERANCE = 0.02
INTERFERENCE_TOLERANCE = 0.01  # mm³
SWEEP_STEP = 0.25
MINIMUM_WALL = 1.2
OVERHANG_LIMIT_DEGREES = 45.0
PRINT_VOLUME = (256.0, 256.0, 256.0)

# Pairs that overlap by design: a heat-set insert melts into its boss, a screw threads into its
# insert, the wheel shaft sits in the encoder's hollow shaft, and the knob socket rides on the
# actuator, whose envelope covers the whole travel.
ALLOWED_OVERLAPS = {
    frozenset({"W1", "E1"}),
    frozenset({"W2", "E2"}),
    frozenset({"AD1", "CP1-STEM"}),  # press fit: the bore equals the stem diameter
    frozenset({"BC1", "SCR-BC"}),  # the screw threads once through the captive ring of the cover
}


@dataclass
class Result:
    passed: bool
    group: str
    check: str
    detail: str


class Report:
    def __init__(self) -> None:
        self.results: list[Result] = []

    def record(self, passed: bool, group: str, check: str, detail: str) -> None:
        self.results.append(Result(passed, group, check, detail))
        print(f"{'PASS' if passed else 'FAIL'}  [{group}] {check}: {detail}", flush=True)

    @property
    def failed(self) -> int:
        return sum(not result.passed for result in self.results)

    def markdown(self, pcb_source: str) -> str:
        lines = [
            "# Fit check, revision A",
            "",
            f"PCB: {pcb_source}. Chestpiece: values of `chestpiece-adapter/chestpiece-parameters.json`.",
            "",
            "| Result | Group | Check | Detail |",
            "|---|---|---|---|",
        ]
        for result in self.results:
            lines.append(f"| {'pass' if result.passed else '**fail**'} | {result.group} | {result.check} | {result.detail} |")
        lines += ["", f"{len(self.results) - self.failed} of {len(self.results)} checks passed.", ""]
        return "\n".join(lines)


# Meshes


def to_mesh(solid: Solid, tolerance: float = MESH_TOLERANCE) -> trimesh.Trimesh:
    vertices, triangles = solid.tessellate(tolerance, 0.2)
    mesh = trimesh.Trimesh(np.array([tuple(vertex) for vertex in vertices]), np.array(triangles), process=True)
    mesh.merge_vertices()
    return mesh


def to_manifold(mesh: trimesh.Trimesh) -> manifold3d.Manifold:
    return manifold3d.Manifold(manifold3d.Mesh(vert_properties=np.asarray(mesh.vertices, dtype=np.float32), tri_verts=np.asarray(mesh.faces, dtype=np.uint32)))


class Body:
    def __init__(self, part: Part):
        self.part = part
        self.reference = part.reference
        self.mesh = to_mesh(part.solid)
        self.manifold = to_manifold(self.mesh)
        self.bounds = self.mesh.bounds

    def moved(self, offset: tuple[float, float, float]) -> manifold3d.Manifold:
        return self.manifold.translate(offset)


def overlap_volume(first: manifold3d.Manifold, second: manifold3d.Manifold) -> float:
    return (first ^ second).volume()


def bounds_overlap(first: np.ndarray, second: np.ndarray, margin: float = 0.0) -> bool:
    return bool(np.all(first[0] - margin <= second[1]) and np.all(second[0] - margin <= first[1]))


def allowed_pair(first: Part, second: Part) -> bool:
    if frozenset({first.reference, second.reference}) in ALLOWED_OVERLAPS:
        return True
    if first.reference.startswith("INS-") or second.reference.startswith("INS-"):
        insert, other = (first, second) if first.reference.startswith("INS-") else (second, first)
        if other.reference in ("HSG-T", "HSG-B"):
            return True
        if other.reference.startswith("SCR-") and insert.tags & other.tags:
            return True
    return False


# 1. Interference


def check_interference(report: Report, bodies: list[Body]) -> None:
    clashes = []
    for first, second in itertools.combinations(bodies, 2):
        if not first.part.printed and not second.part.printed:
            continue  # purchased parts among themselves are the envelope model's check
        if allowed_pair(first.part, second.part):
            continue
        if not bounds_overlap(first.bounds, second.bounds):
            continue
        volume = overlap_volume(first.manifold, second.manifold)
        if volume > INTERFERENCE_TOLERANCE:
            clashes.append(f"{first.reference}×{second.reference} {volume:.3f} mm³")
    report.record(not clashes, "assembly", "interference of every designed part with every other part", "none" if not clashes else "; ".join(clashes))


# 2. Clearances


CLEARANCES = [
    ("W1", "HSG-T~pins", 0.3, "left wheel to the top shell and its slot"),
    ("W2", "HSG-T~pins", 0.3, "right wheel to the top shell and its slot"),
    ("W1", "HSG-T", 0.1, "left wheel on its bearing pin and under its collar"),
    ("W2", "HSG-T", 0.1, "right wheel on its bearing pin and under its collar"),
    ("W1", "HSG-B", 0.3, "left wheel to the bottom-shell tongue"),
    ("W2", "HSG-B", 0.3, "right wheel to the bottom-shell tongue"),
    ("W1", "INS-H4", 0.5, "left wheel to the H4 insert"),
    ("W2", "INS-H5", 0.5, "right wheel to the H5 insert"),
    ("W1", "U1", 0.5, "left wheel to the module"),
    ("CAP1", "HSG-T", 0.2, "button cap to top shell"),
    ("CAP1", "SW1", 0.0, "button cap seated on the plunger"),
    ("KNOB1", "HSG-T", 0.2, "knob extender to top shell"),
    ("KNOB1", "SW2", 0.3, "knob extender to slide-switch body"),
    ("LP1", "HSG-T", 0.0, "status light pipe in its hole"),
    ("J1-NOSE", "HSG-T", 0.15, "jack nose to the rear opening"),
    ("J1-NOSE", "HSG-B", 0.15, "jack nose to the bottom-shell tongue"),
    ("J2", "HSG-T", 0.1, "USB-C receptacle to the rear wall"),
    ("PCB", "HSG-B~bosses", 0.2, "PCB outline to the bottom shell, bosses apart"),
    ("PCB", "HSG-T~bosses", 0.2, "PCB outline to the top shell, bosses apart"),
    ("BT1", "HSG-B", 0.4, "cell to bulkhead, ribs and stops"),
    ("BT1", "BC1", 0.0, "cell resting on the battery cover"),
    ("BT1", "PCB", 1.0, "cell swelling space under the PCB"),
    ("J3", "HSG-B", 0.5, "cell connector to the rear bosses and ribs"),
    ("BC1~plate", "HSG-B", 0.1, "battery cover plate and tabs to the bottom-shell opening"),
    ("AD1~column", "HSG-B", 0.15, "adapter column in the bottom-wall opening"),
    ("AD1", "BC1", 0.3, "adapter to the battery cover"),
    ("AD1", "CP1", 0.3, "adapter to the chestpiece head"),
    ("AD1", "PAD1", 0.5, "adapter flange to the support pad"),
    ("GASKET1", "AD1", 0.0, "gasket inside the seal rim on the column"),
    ("CP1", "HSG-B", 0.8, "chestpiece below the housing"),
    ("CP1", "PAD1", 0.0, "chestpiece bell rim on the support pad"),
]


def derived_solids(by_reference: dict[str, Part]) -> dict[str, Solid]:
    """Parts with their intended contact surfaces removed, for the clearance checks."""
    boss_positions = list(contract.MOUNTING_HOLES.values()) + [contract.COVER_SCREW]
    bosses = None
    for boss_x, boss_y in boss_positions:
        cylinder = parts.cylinder_z(boss_x, boss_y, contract.BOSS_DIAMETER + 0.4, contract.PCB_BOTTOM_Z - 1.0, contract.PCB_TOP_Z + 1.0)
        bosses = cylinder if bosses is None else bosses + cylinder
    pins = None
    for side in (1, -1):
        cylinder = parts.cylinder_z(contract.WHEEL_AXIS_X, side * contract.WHEEL_AXIS_Y, parts.WHEEL_COLLAR_DIAMETER + 0.4, contract.WHEEL_BOTTOM_Z, contract.INNER_Z_MAX + 1)
        pins = cylinder if pins is None else pins + cylinder
    return {
        "HSG-T~pins": by_reference["HSG-T"].solid - pins,
        "HSG-T~bosses": by_reference["HSG-T"].solid - bosses,
        "HSG-B~bosses": by_reference["HSG-B"].solid - bosses,
        "BC1~plate": by_reference["BC1"].solid & parts.box(-1, 130, -30, 30, -1, contract.WALL_BOTTOM),
        "AD1~column": by_reference["AD1"].solid & parts.box(-1, 130, -30, 30, 0.01, 30),
    }


def check_clearances(report: Report, by_reference: dict[str, Part], pcb_from_step: bool) -> None:
    solids = {reference: part.solid for reference, part in by_reference.items()}
    solids.update(derived_solids(by_reference))
    for first, second, minimum, label in CLEARANCES:
        if pcb_from_step and (first in assembly.PCB_MOUNTED_PARTS | {"PCB"} or second in assembly.PCB_MOUNTED_PARTS | {"PCB"}):
            first = "PCB-STEP" if first in assembly.PCB_MOUNTED_PARTS | {"PCB"} else first
            second = "PCB-STEP" if second in assembly.PCB_MOUNTED_PARTS | {"PCB"} else second
        if first not in solids or second not in solids:
            continue
        distance = solids[first].distance_to(solids[second])
        report.record(distance >= minimum - 1e-3, "clearance", label, f"{first}–{second} {distance:.2f} mm (≥ {minimum})")


def check_filter_positions(report: Report, knob: Part, top_shell: Part) -> None:
    for offset in assembly.FILTER_POSITIONS:
        moved = Pos(offset, 0, 0) * knob.solid
        actuator = assembly.filter_actuator(offset).solid
        to_shell = moved.distance_to(top_shell.solid)
        engaged = (moved & actuator).volume if moved.bounding_box().overlaps(actuator.bounding_box()) else 0.0
        report.record(
            to_shell >= 0.2 - 1e-3 and engaged < INTERFERENCE_TOLERANCE,
            "clearance",
            f"filter knob at x {contract.FILTER_SWITCH_X + offset:.0f}",
            f"{to_shell:.2f} mm to the top shell, actuator overlap {engaged:.3f} mm³",
        )


def check_wheels(report: Report, by_reference: dict[str, Part]) -> None:
    for reference, side in (("W1", 1), ("W2", -1)):
        bounding = by_reference[reference].solid.bounding_box()
        protrusion = (bounding.max.Y if side > 0 else -bounding.min.Y) - contract.BODY_WIDTH / 2
        report.record(1.0 <= protrusion <= 2.0, "controls", f"{reference} rim beyond the side wall", f"{protrusion:.2f} mm")
        encoder = by_reference.get(f"E{1 if side > 0 else 2}")
        if encoder is not None:
            shaft = parts.cylinder_z(contract.WHEEL_AXIS_X, side * contract.WHEEL_AXIS_Y, 2.2, -10, 40)
            wheel_body = by_reference[reference].solid - shaft
            gap = wheel_body.distance_to(encoder.solid)
            report.record(gap >= 0.3, "controls", f"{reference} disc above its encoder", f"{gap:.2f} mm")
    cap = by_reference["CAP1"].solid.bounding_box()
    knob = by_reference["KNOB1"].solid.bounding_box()
    report.record(abs(cap.max.Z - contract.BODY_HEIGHT - 0.6) < 0.01, "controls", "button cap proud of the top", f"{cap.max.Z - contract.BODY_HEIGHT:.2f} mm")
    report.record(abs(knob.max.Z - contract.BODY_HEIGHT - 0.8) < 0.01, "controls", "knob extender proud of the top", f"{knob.max.Z - contract.BODY_HEIGHT:.2f} mm")


# 3. Assembly and removal paths


def sweep(moving: list[Body], static: list[Body], direction: tuple[float, float, float], distance: float) -> list[str]:
    """Translates the moving bodies from their assembled position along ``direction`` and lists contacts."""
    direction_vector = np.array(direction, dtype=float)
    direction_vector /= np.linalg.norm(direction_vector)
    hits: dict[str, float] = {}
    steps = int(math.ceil(distance / SWEEP_STEP))
    for step in range(1, steps + 1):
        offset = tuple(direction_vector * step * SWEEP_STEP)
        for mover in moving:
            moved_bounds = mover.bounds + np.array(offset)
            for blocker in static:
                if allowed_pair(mover.part, blocker.part) or not bounds_overlap(moved_bounds, blocker.bounds):
                    continue
                volume = overlap_volume(mover.moved(offset), blocker.manifold)
                if volume > INTERFERENCE_TOLERANCE:
                    key = f"{mover.reference}×{blocker.reference}"
                    hits[key] = max(hits.get(key, 0.0), volume)
    return [f"{key} {volume:.3f} mm³" for key, volume in hits.items()]


def check_paths(report: Report, bodies_by_reference: dict[str, Body], pcb_from_step: bool) -> None:
    def group(references):
        return [bodies_by_reference[reference] for reference in references if reference in bodies_by_reference]

    pcb_group = ["PCB-STEP"] if pcb_from_step else ["PCB"] + sorted(assembly.PCB_MOUNTED_PARTS)
    top_side = [reference for reference in pcb_group if reference != "J3"]
    paths = [
        (
            "PCB with the wheels lowered into the bottom shell",
            pcb_group + ["W1", "W2"],
            ["HSG-B", "BT1", "AD1", "GASKET1"],
            (0, 0, 1),
            25.0,
        ),
        (
            "top shell with cap, knob and status light pipe lowered onto the PCB",
            ["HSG-T", "CAP1", "KNOB1", "LP1"],
            ["HSG-B", "W1", "W2", "BT1"] + top_side,
            (0, 0, 1),
            25.0,
        ),
        ("charge light pipe pressed in from the rear", ["LP2"], ["HSG-T", "HSG-B"] + top_side, (-1, 0, 0), 6.0),
        ("adapter up through the bottom wall", ["AD1"], ["HSG-B", "BC1", "PAD1"], (0, 0, -1), 20.0),
        ("chestpiece stem out of the adapter towards the front", ["CP1", "CP1-STEM"], ["AD1", "HSG-B", "BC1", "PAD1"], (1, 0, 0), 15.0),
        ("cell out through the cover opening", ["BT1"], ["HSG-B", "HSG-T", "AD1", "J3", "PCB"], (0, 0, -1), 16.0),
        ("cell plug pulled down", ["J3"], ["HSG-B", "BT1"], (0, 0, -1), 10.0),
    ]
    for label, moving_references, static_references, direction, distance in paths:
        moving = group(moving_references)
        static = [body for body in group(static_references) if body.reference not in moving_references]
        hits = sweep(moving, static, direction, distance)
        report.record(not hits, "assembly path", label, "free" if not hits else "blocked: " + "; ".join(hits))


COVER_SWING_DEGREES = 6.0
COVER_SLIDE = 3.0


def check_cover_swing(report: Report, cover: Body, bottom_shell: Body) -> None:
    """Removal of the cover: the rear swings down about the lower front edge, then the cover slides back off its hooks."""
    pivot = (contract.COVER[1] + parts.COVER_TAB_FOOT, 0.0, 0.0)

    def swung(angle: float) -> manifold3d.Manifold:
        return cover.manifold.translate((-pivot[0], 0, -pivot[2])).rotate((0.0, -angle, 0.0)).translate(pivot)

    worst = 0.0
    for angle in np.arange(0.25, COVER_SWING_DEGREES + 0.01, 0.25):
        worst = max(worst, overlap_volume(swung(angle), bottom_shell.manifold))
    direction = (-math.cos(math.radians(COVER_SWING_DEGREES)), 0.0, -math.sin(math.radians(COVER_SWING_DEGREES)))
    for step in np.arange(SWEEP_STEP, COVER_SLIDE + 0.01, SWEEP_STEP):
        moved = swung(COVER_SWING_DEGREES).translate(tuple(step * component for component in direction))
        worst = max(worst, overlap_volume(moved, bottom_shell.manifold))
    report.record(
        worst <= INTERFERENCE_TOLERANCE,
        "assembly path",
        f"battery cover out: rear swung down {COVER_SWING_DEGREES:.0f}° about the hook edge, then slid {COVER_SLIDE:.0f} mm back",
        f"largest overlap {worst:.3f} mm³",
    )


# 4. Acoustic channel


def check_acoustic_channel(report: Report, adapter: Part, gasket: Part) -> None:
    parameters = parts.load_chestpiece_parameters()
    geometry = parts.adapter_geometry(parameters)
    acoustic_x, acoustic_y = contract.ACOUSTIC_HOLE
    points = [Vector(x, 0, geometry.stem_axis_z) for x in np.linspace(geometry.stem_tip_x, acoustic_x, 25)]
    points += [Vector(acoustic_x, acoustic_y, z) for z in np.linspace(geometry.stem_axis_z, contract.PCB_BOTTOM_Z - 0.01, 40)]
    blocked = [point for point in points if adapter.solid.is_inside(point) or gasket.solid.is_inside(point)]
    length = (geometry.stem_tip_x - acoustic_x) + (contract.PCB_BOTTOM_Z - geometry.stem_axis_z)
    report.record(not blocked, "acoustic", "open channel from the stem tip to the acoustic hole", f"Ø{parts.ADAPTER_CHANNEL_DIAMETER} nominal, {length:.1f} mm long" if not blocked else f"blocked at {blocked[0]}")


# 5. Printability


def voxelize(mesh: trimesh.Trimesh, voxel: float) -> tuple[np.ndarray, np.ndarray]:
    low, high = mesh.bounds
    low = low - 2 * voxel
    high = high + 2 * voxel
    shape = np.ceil((high - low) / voxel).astype(int)
    grid = np.zeros((shape[2], shape[1], shape[0]), dtype=bool)  # z, y, x
    heights = low[2] + (np.arange(shape[2]) + 0.5) * voxel
    sections = mesh.section_multiplane(plane_origin=[0, 0, 0], plane_normal=[0, 0, 1], heights=list(heights))
    for layer, section in enumerate(sections):
        if section is None:
            continue
        image = Image.new("1", (shape[0], shape[1]), 0)
        for polygon in section.polygons_full:
            layer_image = Image.new("1", (shape[0], shape[1]), 0)
            draw = ImageDraw.Draw(layer_image)

            def pixels(ring):
                coordinates = np.asarray(ring.coords)
                return [((x - low[0]) / voxel - 0.5, (y - low[1]) / voxel - 0.5) for x, y in coordinates]

            draw.polygon(pixels(polygon.exterior), fill=1)
            for interior in polygon.interiors:
                draw.polygon(pixels(interior), fill=0)
            image = Image.fromarray(np.asarray(image) | np.asarray(layer_image))
        grid[layer] = np.asarray(image, dtype=bool)
    return grid, low


def thin_regions(mesh: trimesh.Trimesh, voxel: float, wall: float) -> list[tuple[float, np.ndarray, float]]:
    """Regions thinner than ``wall``: (estimated thickness, centre, volume) per region.

    A region is thin when no ball of half the wall thickness fits inside it nearby. Sharp convex
    edges and corners of thick sections stay within that distance of such a ball and do not count.
    """
    solid, low = voxelize(mesh, voxel)
    radius = (wall - voxel) / 2
    depth = ndimage.distance_transform_edt(solid, sampling=voxel)
    core = depth >= radius
    distance_to_core = ndimage.distance_transform_edt(~core, sampling=voxel)
    thin = solid & (distance_to_core > radius * math.sqrt(3) + 1.5 * voxel)
    labels, count = ndimage.label(thin)
    regions = []
    for index in range(1, count + 1):
        member = labels == index
        volume = member.sum() * voxel**3
        if volume < 0.05:
            continue
        thickness = 2 * depth[member].max()
        z_index, y_index, x_index = np.argwhere(member).mean(axis=0)
        centre = low + (np.array([x_index, y_index, z_index]) + 0.5) * voxel
        regions.append((thickness, centre, volume))
    return sorted(regions, key=lambda region: -region[2])


PLATE_EDGE_HEIGHT = 0.9  # the lowest part of an R3 edge fillet resting on the plate


@dataclass
class Overhang:
    area: float
    centre: np.ndarray
    angle: float  # from vertical; 90 is a flat ceiling
    span: float  # smaller side of the region's plan bounding box
    width: float  # mean width, twice the area over the boundary length
    supported: bool  # a designed support or a lower face lies just below


def overhang_regions(mesh: trimesh.Trimesh, limit_degrees: float) -> list[Overhang]:
    """Downward faces steeper than the limit that do not rest on the plate."""
    threshold = -math.cos(math.radians(90 - limit_degrees)) - 0.02  # facets of an exact 45° face stay below
    normals = mesh.face_normals
    centres = mesh.triangles_center
    flagged = np.where((normals[:, 2] < threshold) & (mesh.triangles[:, :, 2].max(axis=1) > PLATE_EDGE_HEIGHT))[0]
    if len(flagged) == 0:
        return []
    adjacency = mesh.face_adjacency
    flagged_set = set(flagged.tolist())
    edges = [pair for pair in adjacency if pair[0] in flagged_set and pair[1] in flagged_set]
    components = trimesh.graph.connected_components(edges, nodes=flagged, min_len=1)
    regions = []
    for component in components:
        component = np.asarray(component)
        area = mesh.area_faces[component].sum()
        if area <= 0:
            continue
        centre = (centres[component] * mesh.area_faces[component, None]).sum(axis=0) / area
        angle = math.degrees(math.acos(min(1.0, float((-normals[component, 2] * mesh.area_faces[component]).sum() / area))))
        corners = mesh.triangles[component].reshape(-1, 3)
        extent = corners.max(axis=0) - corners.min(axis=0)
        origins = centres[component] - np.array([0, 0, 1e-3])
        directions = np.tile([0.0, 0.0, -1.0], (len(component), 1))
        locations, ray_index, _ = mesh.ray.intersects_location(origins, directions, multiple_hits=False)
        distances = np.full(len(component), np.inf)
        if len(ray_index):
            distances[ray_index] = origins[ray_index, 2] - locations[:, 2]
        supported = bool(np.mean(distances < 0.5) > 0.8)
        edge_faces = mesh.faces_unique_edges[component].reshape(-1)
        edge_index, edge_count = np.unique(edge_faces, return_counts=True)
        boundary = mesh.edges_unique_length[edge_index[edge_count == 1]].sum()
        width = 2 * area / boundary if boundary > 0 else 0.0
        regions.append(Overhang(area, centre, 90 - angle, float(min(extent[0], extent[1])), float(width), supported))
    return sorted(regions, key=lambda region: -region.area)


def check_printability(report: Report, printed: list[Part], quick: bool) -> None:
    for part in printed:
        oriented = parts.placed_for_print(part)
        mesh = to_mesh(oriented, 0.03)
        extent = mesh.bounds[1] - mesh.bounds[0]
        fits = all(extent[index] <= PRINT_VOLUME[index] for index in range(3))
        report.record(fits, "print", f"{part.reference} fits the P1S build volume", f"{extent[0]:.1f} × {extent[1]:.1f} × {extent[2]:.1f} mm")
        if not quick:
            # Wall thickness does not depend on the orientation; positions are reported in assembly coordinates.
            assembled = to_mesh(part.solid, 0.03)
            voxel = 0.15 if max(extent) > 60 else 0.05
            regions = thin_regions(assembled, voxel, MINIMUM_WALL)
            accepted = [thin_region_reason(part.reference, region) for region in regions]
            open_regions = [region for region, reason in zip(regions, accepted) if not reason]
            detail = "none" if not regions else "; ".join(
                f"{thickness:.2f} mm at ({centre[0]:.1f}, {centre[1]:.1f}, {centre[2]:.1f}), {volume:.2f} mm³"
                + (f" ({reason})" if reason else " (open)")
                for (thickness, centre, volume), reason in list(zip(regions, accepted))[:8]
            )
            report.record(not open_regions, "print", f"{part.reference} walls ≥ {MINIMUM_WALL} mm", detail)
        overhangs = [region for region in overhang_regions(mesh, OVERHANG_LIMIT_DEGREES) if region.area >= 1.0]
        verdicts = [overhang_verdict(part.reference, region) for region in overhangs]
        open_overhangs = [region for region, verdict in zip(overhangs, verdicts) if not verdict]
        described = [
            f"{region.area:.1f} mm² at print ({region.centre[0]:.1f}, {region.centre[1]:.1f}, {region.centre[2]:.1f}), "
            f"{region.angle:.0f}°, width {region.width:.1f} mm" + (f" ({verdict})" if verdict else " (open)")
            for region, verdict in zip(overhangs, verdicts)
        ]
        detail = "none" if not overhangs else "; ".join(described[:8]) + (f"; {len(described) - 8} more accepted" if len(described) > 8 and not open_overhangs[8:] else "")
        report.record(not open_overhangs, "print", f"{part.reference} overhangs ≤ {OVERHANG_LIMIT_DEGREES:.0f}° or bridged", detail)


def thin_region_reason(reference: str, region) -> str:
    """Thin regions that the design intends, with the reason; empty when the region is a defect.

    ``region`` is (thickness, centre in assembly coordinates, volume).
    """
    thickness, (x, y, z), volume = region
    if reference in ("W1", "W2"):
        radius = math.hypot(x - contract.WHEEL_AXIS_X, abs(y) - contract.WHEEL_AXIS_Y)
        if radius > contract.WHEEL_DIAMETER / 2 - 1.2:
            return "knurl ridges of the rim"
    if reference == "PAD1":
        return "elastomer pad printed flat, 1.0 = five 0.2 layers"
    if reference == "HSG-B":
        if x < contract.WALL_REAR + 3.5 and z < contract.WALL_BOTTOM + 0.3:
            return "foot of the rear wall along the R3 outer edge, backed by the battery cover"
        if abs(y) > parts.LEDGE_INNER_Y - 0.5 and z < contract.WALL_BOTTOM + 0.3:
            return "edge of the bottom-wall strip along the R3 outer edge beside the battery cover"
        if contract.COVER[1] - 0.5 < x < contract.COVER[1] + parts.COVER_TAB_REACH + 1.0 and z < contract.WALL_BOTTOM + 0.5:
            return "seat of a 45° hook tab"
    if reference == "BC1":
        if x > contract.COVER[1] - 0.5 and z < contract.WALL_BOTTOM + 0.1:
            return "45° hook tab"
        if x < contract.COVER[0] + 3.5 or abs(y) > contract.COVER[3] - 3.5:
            return "edge of the cover along the R3 outer edge"
    return ""


BRIDGE_SPAN_MAXIMUM = 12.0  # mm, PETG bridges this far without sagging into the part
SHORT_CEILING_WIDTH = 2.0  # mm, a ceiling this narrow prints from both of its edges


def overhang_verdict(reference: str, region: Overhang) -> str:
    """Reason an overhang prints without slicer support; empty when it needs one."""
    if region.supported:
        return "designed support below"
    if region.width <= SHORT_CEILING_WIDTH:
        return "narrow ceiling or ledge"
    if region.angle >= 80 and region.span <= BRIDGE_SPAN_MAXIMUM:
        return "bridge"
    low = region.centre[2] < 1.0 + PLATE_EDGE_HEIGHT
    if reference == "HSG-T" and low and 15 < region.span < 21:
        return "thumb dish floor, Ø18.4 bridge 0.8 above the plate"
    if reference == "BC1" and low and 20 < region.span < 23:
        return "label recess floor, 22 mm bridge one layer above the plate"
    return ""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pcb-step", type=Path, help="board STEP in PCB coordinates (u, v, board bottom at z 0)")
    parser.add_argument("--report", type=Path, help="write the results as Markdown")
    parser.add_argument("--quick", action="store_true", help="skip the wall-thickness voxel analysis")
    arguments = parser.parse_args()

    designed, purchased = assembly.assembly(arguments.pcb_step)
    every_part = designed + purchased
    by_reference = {part.reference: part for part in every_part}
    print(f"meshing {len(every_part)} parts", flush=True)
    bodies = [Body(part) for part in every_part]
    bodies_by_reference = {body.reference: body for body in bodies}
    report = Report()

    check_interference(report, bodies)
    check_clearances(report, by_reference, arguments.pcb_step is not None)
    check_filter_positions(report, by_reference["KNOB1"], by_reference["HSG-T"])
    check_wheels(report, by_reference)
    check_paths(report, bodies_by_reference, arguments.pcb_step is not None)
    check_cover_swing(report, bodies_by_reference["BC1"], bodies_by_reference["HSG-B"])
    check_acoustic_channel(report, by_reference["AD1"], by_reference["GASKET1"])
    check_printability(report, [part for part in designed if part.printed], arguments.quick)

    print(f"\n{len(report.results) - report.failed} of {len(report.results)} checks passed")
    if arguments.report:
        source = f"board STEP `{arguments.pcb_step.name}`" if arguments.pcb_step else "contract envelope (no board STEP available)"
        arguments.report.write_text(report.markdown(source), encoding="utf-8")
    return 1 if report.failed else 0


if __name__ == "__main__":
    sys.exit(main())
