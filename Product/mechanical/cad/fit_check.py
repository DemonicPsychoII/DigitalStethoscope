"""Fit check of the revision B parts in the housing assembly.

Checks, in the coordinate system of electromechanical-interface.md:

1. interference between every pair of parts in the assembled position;
2. the clearances that the interface and the print process need;
3. the assembly order of electromechanical-interface.md section 12, each part moved along its
   path against every part placed before it, and the removal paths: the cell and its plug out
   through the cover opening and the battery cover swinging out about its hook tabs;
4. the acoustic channel from the stem tip to the microphone port, and the plugs of the jack and
   the USB-C receptacle in the rear openings;
5. the assembly nest under the face-down top shell, against the cap, the knob and the status
   light pipe, seated and loose;
6. the wall thickness and the overhangs of every printed part and of the nest in its print orientation.

    python fit_check.py                         # against the contract envelope of the PCB
    python fit_check.py --pcb-step board.step   # against a board STEP in PCB coordinates, one part per reference designator
    python fit_check.py --pcb-step ../../hardware/releases/rev-B/DigitalStethoscope-revB-board.step.zip   # the board release, zipped
        # The copper for the patient-protection check comes from the gerber/ folder beside the STEP;
        # run it inside a board release checkout, where both lie side by side.
    python fit_check.py --report fit-check.md   # also writes the results as Markdown

Exit code 1 if a check fails.
"""

from __future__ import annotations

import argparse
import itertools
import math
import shutil
import sys
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import manifold3d
import numpy as np
import shapely
import trimesh
from build123d import Axis, Compound, Location, Pos, Rot, Shape, Solid, Vector
from OCP.BRepExtrema import BRepExtrema_DistShapeShape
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
    frozenset({"CUT1", "CUT1-JOINTS"}),  # each sleeve sits over its lead
    frozenset({"CUT1-JOINTS", "CUT1-WIRES"}),  # and over the end of its wire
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
            f"# Fit check, revision {parts.REVISION}",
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
    ("W1", "HSG-T", 0.1, "left wheel on its bearing collar"),
    ("W2", "HSG-T", 0.1, "right wheel on its bearing collar"),
    ("W1", "HSG-B", 0.3, "left wheel to the bottom-shell tongue"),
    ("W2", "HSG-B", 0.3, "right wheel to the bottom-shell tongue"),
    ("W1", "INS-H4", 0.5, "left wheel to the H4 insert"),
    ("W2", "INS-H5", 0.5, "right wheel to the H5 insert"),
    ("W1", "U1", 0.5, "left wheel to the module"),
    ("CAP1", "HSG-T", 0.2, "button cap to top shell"),
    ("CAP1", "W1", 0.3, "button cap to the left wheel"),
    ("CAP1", "W2", 0.3, "button cap to the right wheel"),
    ("CAP1", "SW1", 0.0, "button cap seated on the plunger"),
    ("KNOB1", "HSG-T", 0.2, "knob extender to top shell"),
    ("KNOB1", "SW2", 0.3, "knob extender to slide-switch body"),
    ("LP1", "HSG-T", 0.0, "status light pipe in its hole"),
    ("J1-NOSE", "HSG-T", 0.15, "jack nose to the rear opening"),
    ("J1-NOSE", "HSG-B", 0.15, "jack nose to the bottom-shell tongue"),
    ("J2", "HSG-T", 0.3, "USB-C receptacle to the rear wall"),
    ("PCB", "HSG-B~bosses", 0.2, "PCB outline to the bottom shell, bosses apart"),
    ("PCB", "HSG-T~bosses", 0.2, "PCB outline to the top shell, bosses apart"),
    ("BT1", "HSG-B", 0.4, "cell to bulkhead, ribs and stops"),
    ("BT1", "BC1", 0.0, "cell resting on the battery cover"),
    ("BT1~cycled", "PCB", contract.CELL_TO_PCB_WORST_MINIMUM + 2 * contract.PRINTED_HEIGHT_TOLERANCE, "cell after cycling to the PCB, 1.0 with both printed heights at their worst"),
    ("BT1~cycled", "U14", contract.CELL_TO_BAY_PARTS_WORST_MINIMUM + 2 * contract.PRINTED_HEIGHT_TOLERANCE, "cell after cycling to U14 under the PCB, 0.4 with both printed heights at their worst"),
    ("BT1~cycled", "DSPS1", contract.CELL_TO_BAY_PARTS_WORST_MINIMUM + 2 * contract.PRINTED_HEIGHT_TOLERANCE, "cell after cycling to the display screw heads, 0.4 with both printed heights at their worst"),
    ("BT1~cycled", "DSPS3", contract.CELL_TO_BAY_PARTS_WORST_MINIMUM + 2 * contract.PRINTED_HEIGHT_TOLERANCE, "cell after cycling to the front display screw heads, the same"),
    ("J3~body", "HSG-B", 0.4, "cell connector and plug to the rear bosses and ribs"),
    ("J3", "HSG-B", 0.2, "cell connector pads to the cover-screw boss"),
    ("BC1~plate", "HSG-B", 0.1, "battery cover plate and tabs to the bottom-shell opening"),
    ("AD1~column", "HSG-B", 0.15, "adapter column in the bottom-wall opening"),
    ("AD1", "BC1", 0.3, "adapter to the battery cover"),
    ("AD1", "CP1", 0.3, "adapter to the chestpiece head"),
    ("AD1", "PAD1", 0.5, "adapter flange to the support pad"),
    ("GASKET1", "AD1", 0.0, "gasket inside the seal rim on the column"),
    ("CP1", "HSG-B", 0.8, "chestpiece below the housing"),
    ("CP1", "PAD1", 0.0, "chestpiece bell rim on the support pad"),
]


def solid_or_none(shape) -> Shape | None:
    """The shape when it holds a solid; None for the empty result of an intersection."""
    if shape is None or not shape.solids():
        return None
    return shape


def derived_solids(by_reference: dict[str, Part], pcb_from_step: bool) -> dict[str, Shape | None]:
    """Shells and parts cut to the region a check needs. A region that a board leaves empty, such as
    J3 below the PCB when J3 sits elsewhere, is None: there is nothing in it to clear."""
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
    below_bay_parts = parts.box(-1, 130, -30, 30, -1, contract.PCB_BOTTOM_Z - contract.CELL_BAY_PART_PROTRUSION_MAXIMUM)
    derived = {
        "HSG-T~pins": by_reference["HSG-T"].solid - pins,
        "HSG-T~bosses": by_reference["HSG-T"].solid - bosses,
        "HSG-B~bosses": by_reference["HSG-B"].solid - bosses,
        # The bottom-shell boss of the cover screw stands on the cover's inner face; the rest keeps its gap.
        "BC1~plate": (by_reference["BC1"].solid & parts.box(-1, 130, -30, 30, -10, contract.WALL_BOTTOM))
        - parts.cylinder_z(*contract.COVER_SCREW, contract.BOSS_DIAMETER + 0.4, -10, 10),
        "AD1~column": by_reference["AD1"].solid & parts.box(-1, 130, -30, 30, 0.01, 30),
        "BT1~cycled": parts.box(contract.CELL_POCKET[0], *contract.CELL[1:5], contract.CELL_SWOLLEN_TOP_Z),
    }
    if pcb_from_step:
        # The board STEP has the header of J3 but not the PHR-2 plug, which the contract envelope adds.
        pieces = [solid_or_none(contract.cell_connector() & below_bay_parts)]
        if "J3" in by_reference:
            pieces.append(solid_or_none(by_reference["J3"].solid & below_bay_parts))
        pieces = [piece for piece in pieces if piece is not None]
        derived["J3~body"] = Compound(pieces) if pieces else None
        # The jack nose is the part of J1 in front of the body; the contract envelope models it separately.
        if "J1" in by_reference:
            derived["J1-NOSE"] = solid_or_none(by_reference["J1"].solid & parts.box(-1, contract_part("J1").solid.bounding_box().min.X, -30, 30, -1, 40))
        # The slide switch body without its actuator, which the knob socket rides on.
        if "SW2" in by_reference:
            derived["SW2"] = solid_or_none(by_reference["SW2"].solid & parts.box(-1, 130, -30, 30, -1, contract.PCB_TOP_Z + contract.FILTER_SWITCH_BODY[2]))
    elif "J3" in by_reference:
        derived["J3~body"] = solid_or_none(by_reference["J3"].solid & below_bay_parts)
    return derived


def derived_pins(side: int) -> Solid:
    return parts.cylinder_z(contract.WHEEL_AXIS_X, side * contract.WHEEL_AXIS_Y, parts.WHEEL_COLLAR_DIAMETER + 0.4, contract.WHEEL_BOTTOM_Z - 1.0, contract.INNER_Z_MAX + 1)


def contract_part(reference: str) -> contract.Part:
    return next(part for part in contract.component_parts() if part.reference == reference)


OPTIONAL_PARTS = {"U14"}  # a board may place the overheat switch elsewhere than under the PCB over the cell
OPTIONAL_REGIONS = {"J3~body"}  # a board may place J3 elsewhere than below the PCB; every other derived region must hold a part


def check_clearances(report: Report, by_reference: dict[str, Part], pcb_from_step: bool) -> None:
    solids = {reference: part.solid for reference, part in by_reference.items()}
    solids.update(derived_solids(by_reference, pcb_from_step))
    for first, second, minimum, label in CLEARANCES:
        absent = [reference for reference in (first, second) if reference not in solids]
        if absent and set(absent) <= OPTIONAL_PARTS:
            report.record(True, "clearance", label, f"{', '.join(absent)} not on this board: nothing to clear")
            continue
        if absent:
            report.record(False, "clearance", label, f"{', '.join(absent)} missing from the assembly")
            continue
        empty = [reference for reference in (first, second) if solids[reference] is None]
        if empty:
            optional = set(empty) <= OPTIONAL_REGIONS
            report.record(optional, "clearance", label, f"{', '.join(empty)}: no part in the region of this check"
                          + (", nothing to clear" if optional else ", which must hold one"))
            continue
        distance = solids[first].distance_to(solids[second])
        report.record(distance >= minimum - 1e-3, "clearance", label, f"{first}–{second} {distance:.2f} mm (≥ {minimum})")


SLOT_COVER_OVERLAP = 0.25  # the knob skirt reaches this far beyond each end and side of the filter slot


BOARD_TOLERANCE_CLEARANCE = 0.05


def check_cell_ntc(report: Report, by_reference: dict[str, Part]) -> None:
    """The leaded NTC on the rear face of the cell and its wire channel are free of every other part; the
    cutoff's wires join RT2's leads in the channel."""
    x_min, x_max, y_min, y_max = contract.NTC_WIRE_CHANNEL
    regions = (
        ("leaded NTC on the rear face of the cell", parts.box(*contract.CELL_NTC)),
        (f"its wire channel, x {x_min}…{x_max}, y {y_min}…{y_max}, cover to PCB", parts.box(x_min, x_max, y_min, y_max, contract.WALL_BOTTOM + 0.3, contract.PCB_BOTTOM_Z - 0.05)),
    )
    for label, region in regions:
        sharing = ("BT1",) if region is regions[0][1] else ("BT1", "CUT1-WIRES")
        blockers = []
        for reference, part in by_reference.items():
            if reference in sharing or not part.solid.bounding_box().overlaps(region.bounding_box()):
                continue
            common = region & part.solid
            if common and common.volume > INTERFERENCE_TOLERANCE:
                blockers.append(f"{reference} {common.volume:.2f} mm³")
        report.record(not blockers, "cell temperature", label, "free" if not blockers else "blocked: " + "; ".join(blockers))


GEL_SPREAD_ALLOWED = ("U14", "DSPS1", "DSPS2", "DSPS3", "DSPS4")  # the gel may touch U14 and the display screw heads


def check_gap_filler(report: Report, by_reference: dict[str, Part]) -> None:
    """The gel dose on U14 from the gauge FIX2 at both ends of the gap.

    The dose is a dome inside the gauge window, drawn off flat at the gauge top: the smallest dose is a
    frustum from a Ø6 base to a Ø2 flat top on the shortest printed gauge, the largest fills the window
    to the tallest printed gauge. The smallest dose reaches the thinnest accepted cell at the widest
    printed heights; the largest, squeezed by the swollen cell at the narrowest heights into the gap
    under U14 and the wider gap under the PCB around it, spreads over a disc that holds no other part
    under the PCB than U14 and the display screw heads. The gauge lies on the PCB bottom free of U14 and
    the screw heads."""
    if "U14" not in by_reference:
        report.record(True, "cell temperature", "U14 gel", "U14 not on this board")
        return
    sensor = by_reference["U14"].solid.bounding_box()
    sensor_face = sensor.min.Z
    on_board = assembly.BOARD_STEP_TAG in by_reference["U14"].tags
    # The envelope's U14 is its whole zone; the gel sits on the package.
    sensor_area = (sensor.max.X - sensor.min.X) * (sensor.max.Y - sensor.min.Y) if on_board else contract.U14_PACKAGE[0] * contract.U14_PACKAGE[1]
    sensor_height = contract.PCB_BOTTOM_Z - sensor_face
    window, dose_height = contract.U14_GEL_DOSE
    printed = contract.PRINTED_HEIGHT_TOLERANCE
    heights = 2 * printed  # boss height and battery cover
    lowest_dose = dose_height - printed
    widest = contract.PCB_BOTTOM_Z - (contract.CELL_SEAT_Z + contract.CELL_THICKNESS_ACCEPTED[0]) + heights
    report.record(lowest_dose >= widest + 0.3, "cell temperature", "U14 gel dose reaches the thinnest accepted cell at the widest printed heights",
                  f"dose {lowest_dose:.2f} mm above the PCB bottom (gauge {dose_height} − {printed}), gap to the cell {widest:.2f} mm "
                  f"(cell {contract.CELL_THICKNESS_ACCEPTED[0]}, heights +{heights}); {lowest_dose - widest:.2f} mm to spare (≥ 0.3)")
    base_radius, top_radius = 3.0, 1.0
    smallest = math.pi * lowest_dose * (base_radius**2 + base_radius * top_radius + top_radius**2) / 3 - sensor_area * sensor_height
    largest = math.pi * (window / 2) ** 2 * (dose_height + printed) - sensor_area * sensor_height
    narrow_sensor = sensor_face - contract.CELL_SWOLLEN_TOP_Z - heights
    narrow_board = narrow_sensor + sensor_height
    spread_radius = math.sqrt(((largest - sensor_area * narrow_sensor) / narrow_board + sensor_area) / math.pi)
    centre = ((sensor.min.X + sensor.max.X) / 2, (sensor.min.Y + sensor.max.Y) / 2) if on_board else contract.U14_CENTRE
    below = contract.PCB_BOTTOM_Z - 0.05
    neighbours = []
    for reference, part in by_reference.items():
        under_pcb = assembly.BOARD_STEP_TAG in part.tags or reference in contract.PCB_MOUNTED_PARTS or reference.startswith("DSPS")
        if reference in GEL_SPREAD_ALLOWED or reference == "PCB" or not under_pcb or not part.solid.bounding_box().min.Z < below:
            continue
        box = part.solid.bounding_box()
        dx = max(box.min.X - centre[0], 0.0, centre[0] - box.max.X)
        dy = max(box.min.Y - centre[1], 0.0, centre[1] - box.max.Y)
        neighbours.append((math.hypot(dx, dy), reference))
    nearest = min(neighbours) if neighbours else (math.inf, "none")
    report.record(spread_radius + 1.0 <= nearest[0], "cell temperature",
                  "U14 gel, largest dose squeezed by the swollen cell at the narrowest heights, stays clear of every part under the PCB but U14 and the display screw heads",
                  f"{smallest:.0f} to {largest:.0f} mm³; the largest over {narrow_sensor:.2f} mm under U14 and {narrow_board:.2f} mm under the PCB spreads to "
                  f"Ø{2 * spread_radius:.1f}; nearest other part under the PCB {nearest[1]} at {nearest[0]:.1f} mm (≥ spread + 1.0)")
    gauge = parts.gel_gauge().solid
    # The envelope's U14 is its whole zone; only a board STEP has the package the window must clear.
    blockers = [f"{reference} {gap:.2f}" for reference, part in by_reference.items()
                if (assembly.BOARD_STEP_TAG in part.tags or reference in contract.PCB_MOUNTED_PARTS or reference.startswith("DSPS"))
                and reference != "PCB" and (on_board or reference != "U14")
                and bounding_box_gap(gauge, part.solid) < 1.0 and (gap := clearance(gauge, part.solid)) < 0.1]
    report.record(not blockers, "cell temperature", "U14 gel gauge lies on the PCB bottom clear of U14 and the display screw heads (≥ 0.1)",
                  "clear" if not blockers else "; ".join(blockers))


def cutoff_offsets() -> list[tuple[float, float]]:
    """Positions of the cutoff and its joints around their nominal place: the cell's play, the extra travel
    of the shortest and narrowest accepted cell, and the placement, along x and y."""
    x_minus, x_plus, y_minus, y_plus = contract.cutoff_motion()
    return [(dx, dy) for dx in (-x_minus, 0.0, x_plus) for dy in (-y_minus, 0.0, y_plus)]


def shifted(solid: Solid, offset: tuple[float, float]) -> Solid:
    return solid.moved(Location((offset[0], offset[1], 0.0)))


def check_cell_cutoff(report: Report, by_reference: dict[str, Part]) -> None:
    """The cell cutoff on the cell's underside in the battery cover's pocket. The largest part, its sleeved
    joints and its wires on the cell clear the pocket wherever the cell's play and the placement put them,
    the pocket printed at its worst; the cell rests on the cover's flat inner face, so nothing presses
    the cutoff against the pouch; the bracket lies on the cell inside its outline; the joints stay apart;
    the wire from RT2's pad reaches the cutoff with the cell lifted out for a cell change."""
    missing = [reference for reference in ("CUT1", "CUT1-JOINTS", "CUT1-WIRES", "BC1", "BT1") if reference not in by_reference]
    if missing:
        report.record(False, "cell temperature", "cell cutoff, its joints and wires, the cover and the cell in the assembly", "missing: " + ", ".join(missing))
        return
    cover = by_reference["BC1"].solid
    largest = contract.cell_cutoff(largest=True)
    joints = by_reference["CUT1-JOINTS"].solid
    wires = contract.cutoff_wires(to_slack=False)
    lateral = contract.PRINTED_PLANE_TOLERANCE + contract.CUTOFF_POCKET_FREE
    vertical = contract.PRINTED_HEIGHT_TOLERANCE + contract.CUTOFF_POCKET_SAG + contract.CUTOFF_POCKET_FREE
    motion = contract.cutoff_motion()
    offsets = cutoff_offsets()
    length, width, thickness = contract.CELL_CUTOFF_SIZE
    tolerance_length, tolerance_width, tolerance_thickness = contract.CELL_CUTOFF_TOLERANCE
    size = f"{length + tolerance_length:.2f} × {width + 2 * tolerance_width:.2f} × {thickness + tolerance_thickness:.2f} with {contract.CELL_CUTOFF_TAPE} tape"
    moved_by = (f"moved −{motion[0]:.2f}…+{motion[1]:.2f} along x and −{motion[2]:.2f}…+{motion[3]:.2f} along y (cell play {contract.CELL_SHIFT:.2f}, "
                f"cells down to {contract.CELL_LENGTH_ACCEPTED[0]} × {contract.CELL_WIDTH_ACCEPTED[0]}, placement {contract.CELL_CUTOFF_PLACEMENT})")
    for label, solid in (("cell cutoff at its largest", largest), ("its sleeved joints", joints), ("its wires on the cell", wires)):
        gaps = [(clearance(shifted(solid, offset), cover), offset) for offset in offsets]
        gap, worst = min(gaps)
        report.record(gap >= lateral - 1e-6, "cell temperature", f"{label} clears the cover's pocket wherever it sits, the pocket printed at its worst",
                      f"{gap:.2f} mm at ({worst[0]:+.2f}, {worst[1]:+.2f}), {moved_by} (≥ {lateral:.2f}: printed wall {contract.PRINTED_PLANE_TOLERANCE} and {contract.CUTOFF_POCKET_FREE})"
                      + (f"; part {size}" if solid is largest else ""))
    for label, solid in (("cell cutoff at its largest", largest), ("its sleeved joints", joints)):
        footprint = solid.bounding_box()
        below = cover & parts.box(footprint.min.X + 0.01, footprint.max.X - 0.01, footprint.min.Y + 0.01, footprint.max.Y - 0.01, -20.0, footprint.min.Z)
        ceiling = below.bounding_box().max.Z if below.volume > 0 else -20.0
        gap = footprint.min.Z - ceiling
        report.record(gap >= vertical - 1e-6, "cell temperature", f"pocket ceiling below {label}",
                      f"{gap:.2f} mm (≥ {vertical:.2f}: printed height {contract.PRINTED_HEIGHT_TOLERANCE}, sag of the bridged ceiling {contract.CUTOFF_POCKET_SAG}, {contract.CUTOFF_POCKET_FREE})")
    corner = contract.cutoff_pocket_corner_allowance()
    bands = [parts.box(x_min, x_max, y_min, y_max, ceiling + 0.001, ceiling + chamfer) for x_min, x_max, y_min, y_max, ceiling, chamfer in contract.cutoff_pocket_boxes()]
    chamfers = cover & (bands[0] + bands[1])
    for label, solid in (("cell cutoff at its largest", largest), ("its sleeved joints", joints)):
        gap, worst = min((clearance(shifted(solid, offset), chamfers), offset) for offset in offsets)
        report.record(gap >= corner - 1e-6, "cell temperature", f"{label} clears the 45° chamfers along the pocket's ceilings wherever it sits",
                      f"{gap:.3f} mm at ({worst[0]:+.2f}, {worst[1]:+.2f}) (≥ {corner:.3f}: a printed wall and a printed height together, (0.15 + 0.15) / √2, and {contract.CUTOFF_POCKET_FREE})")
    cover_top = cover.bounding_box().max.Z
    report.record(cover_top <= contract.CELL_SEAT_Z + 1e-6, "cell temperature", "the cell rests on the cover's flat inner face around the pocket; nothing of the cover reaches above it",
                  f"cover top z {cover_top:.2f}, seat z {contract.CELL_SEAT_Z:.2f}")
    cell = by_reference["BT1"].solid.bounding_box()
    body = by_reference["CUT1"].solid.bounding_box()
    bracket_x = (contract.CELL_CUTOFF_ORIGIN[0], contract.CELL_CUTOFF_ORIGIN[0] + length)
    bracket_y = (contract.CELL_CUTOFF_ORIGIN[1] - width / 2, contract.CELL_CUTOFF_ORIGIN[1] + width / 2)
    margin = min(bracket_x[0] - cell.min.X, cell.max.X - bracket_x[1], bracket_y[0] - cell.min.Y, cell.max.Y - bracket_y[1]) - contract.CELL_CUTOFF_PLACEMENT
    report.record(abs(body.max.Z - cell.min.Z) < 1e-6 and margin >= 1.0, "cell temperature", "cutoff bracket flat on the cell's underside, inside its outline by 1.0 or more at the worst placement",
                  f"bracket x {bracket_x[0]:.2f}…{bracket_x[1]:.2f}, y {bracket_y[0]:.2f}…{bracket_y[1]:.2f}; {margin:.2f} mm inside the cell's outline")
    axes = contract.cutoff_lead_axes()
    joint_diameter, _ = contract.CELL_CUTOFF_JOINT
    apart = abs(axes[1][0] - axes[0][0]) - joint_diameter
    report.record(apart >= 1.0, "cell temperature", "the two joints apart, each in its own sleeve, so that no movement presses them together",
                  f"{apart:.2f} mm between the sleeves")
    pad_x, pad_y = contract.RT2_WIRE_PADS[0]
    path = contract.cutoff_wire_paths()[0][:-1]
    on_cell = sum(math.dist(start, end) for start, end in zip(path, path[1:]))
    lift = contract.CELL_SEAT_Z + 30.0
    top = path[-1]
    closed = on_cell + math.dist((pad_x, pad_y, contract.PCB_BOTTOM_Z), top)
    lifted = on_cell + math.dist((pad_x, pad_y, contract.PCB_BOTTOM_Z), (top[0], top[1], top[2] - lift))
    spare = contract.CELL_CUTOFF_PAD_WIRE - lifted
    report.record(spare >= 0.0, "cell temperature", f"the {contract.CELL_CUTOFF_PAD_WIRE:.0f} mm wire from RT2's pad 1 reaches the cutoff with the cell 30 mm out of the bay",
                  f"{on_cell:.1f} on the cell + {lifted - on_cell:.1f} to the pad = {lifted:.1f} mm, {spare:.1f} to spare; closed, {contract.CELL_CUTOFF_PAD_WIRE - closed:.1f} mm lies folded in the rear zone")
    zone = parts.box(*contract.CELL_CUTOFF_SLACK_ZONE)
    blockers = [f"{reference} {(zone & part.solid).volume:.2f} mm³" for reference, part in by_reference.items()
                if reference not in ("CUT1-WIRES",) and bounding_box_gap(zone, part.solid) < 0.01 and (zone & part.solid).volume > INTERFERENCE_TOLERANCE]
    report.record(not blockers, "cell temperature", "the folded spare length of the cutoff's and RT2's wires has its room between the rear wall and RT2, below the PCB",
                  "free: x {:.1f}…{:.1f}, y {:.1f}…{:.1f}, z {:.1f}…{:.1f}".format(*contract.CELL_CUTOFF_SLACK_ZONE) if not blockers else "; ".join(blockers))


def check_cutoff_insulation(report: Report, by_reference: dict[str, Part]) -> None:
    """The cell cutoff is a conductor in the cell bay, its bracket floating metal. Towards the outside it has
    the pocket's solid wall, without a seam, and along any surface the distances of patient protection to
    every opening of the battery cover and to the cover screw, wherever the cutoff sits."""
    if "BC1" not in by_reference or "CUT1" not in by_reference:
        report.record(False, "patient protection", "cell cutoff and battery cover in the assembly", "missing")
        return
    cover = by_reference["BC1"].solid
    metal = contract.cell_cutoff(largest=True) + by_reference["CUT1"].solid
    offsets = cutoff_offsets()
    outside = parts.box(-5.0, contract.COVER[1] + 5.0, contract.COVER[2] - 5.0, contract.COVER[3] + 5.0, -20.0, 0.0) - cover - contract.cutoff_pocket_cavity()
    wall = clearance(contract.cutoff_pocket_cavity(), outside, exact_within=5.0)
    report.record(wall >= contract.CUTOFF_POCKET_WALL - 1e-3, "patient protection", f"cutoff pocket: one piece with the cover, its wall {contract.CUTOFF_POCKET_WALL} or thicker everywhere towards the outside",
                  f"thinnest wall {wall:.2f} mm, no seam")
    through = min(clearance(shifted(metal, offset), outside, exact_within=5.0) for offset in offsets)
    report.record(through >= contract.CUTOFF_POCKET_WALL, "patient protection", "cutoff metal to the outside through the pocket wall, wherever the cutoff sits",
                  f"{through:.2f} mm of air and wall")
    seat = contract.CELL_SEAT_Z
    gap_ring = (parts.battery_cover_shape(parts.SPLIT_CLEARANCE) - parts.battery_cover_shape()) & parts.outer_body()
    mouth = gap_ring & parts.box(-5, 130, -30, 30, seat - 0.05, seat)
    rear_outer_x = contract.RADIUS_EDGE - math.sqrt(contract.RADIUS_EDGE**2 - (contract.RADIUS_EDGE - seat) ** 2)
    rear_mouth = parts.box(contract.WALL_REAR - 0.01, contract.WALL_REAR, contract.COVER[2], contract.COVER[3], seat, seat + parts.SPLIT_CLEARANCE)
    openings = [
        ("the cover's edge gap and the gaps round the rear feet", mouth, seat),
        ("the seam under the rear wall", rear_mouth, contract.WALL_REAR - rear_outer_x),
    ]
    if "SCR-BC" in by_reference:
        openings.append(("the cover screw, metal reachable from outside", by_reference["SCR-BC"].solid, 0.0))
    for label, opening, depth in openings:
        distance, worst = min((nearest(shifted(metal, offset), opening, math.inf), offset) for offset in offsets)
        report.record(distance + depth >= CREEPAGE_TWO_MOPP - 1e-3, "patient protection",
                      f"cell cutoff to {label}, target 2 × MOPP ≥ {CREEPAGE_TWO_MOPP} wherever it sits",
                      f"{distance:.2f} mm in a straight line to the opening + {depth:.2f} mm through it = {distance + depth:.2f} mm, at ({worst[0]:+.2f}, {worst[1]:+.2f})")


def check_validation_wiring(report: Report, bodies_by_reference: dict[str, Body], validation_cover: Part) -> None:
    """The wires of the charge cut-off validation leave the closed housing through the validation cover's
    exit, each along its path clear of every part."""
    cover = Body(validation_cover)
    zone = parts.box(*contract.CELL_CUTOFF_SLACK_ZONE)
    for label, points, diameter, anchors in parts.validation_wires():
        wire = Body(Part("~wire", label, contract.tube(points, diameter), printed=False))
        hits = []
        for reference, body in list(bodies_by_reference.items()) + [("FIX3", cover)]:
            if reference in anchors or reference in ("BC1", "CUT1-WIRES") or not bounds_overlap(wire.bounds, body.bounds):
                continue
            volume = overlap_volume(wire.manifold, body.manifold)
            if volume > INTERFERENCE_TOLERANCE:
                hits.append(f"{reference} {volume:.3f} mm³")
        outside = points[-1][2] < 0.0
        report.record(not hits and outside, "validation wiring", f"{label}, Ø{diameter}, leaves the closed housing through the validation cover",
                      ("free" if not hits else "blocked: " + "; ".join(hits)) + ("" if outside else ", ends inside"))
    slot_x_min, slot_x_max, slot_y_min, slot_y_max = parts.VALIDATION_SLOT
    area = (slot_x_max - slot_x_min) * (slot_y_max - slot_y_min)
    wires = sum(math.pi * (diameter / 2) ** 2 for _, _, diameter, _ in parts.validation_wires())
    report.record(wires <= area / 2, "validation wiring", "the validation cover's exit takes every wire at less than half its area",
                  f"{wires:.1f} mm² of wire in {area:.1f} mm²")


def check_sound_hole(report: Report, by_reference: dict[str, Part]) -> None:
    """The microphone sound hole in the PCB: its diameter, measured on the PCB, inside the gasket bore."""
    pcb = by_reference["PCB"].solid
    hole_x, hole_y = contract.ACOUSTIC_HOLE
    middle = (contract.PCB_BOTTOM_Z + contract.PCB_TOP_Z) / 2
    radius = 0.0
    for step in range(1, 100):
        candidate = step * 0.01
        if any(pcb.is_inside(Vector(hole_x + candidate * math.cos(angle), hole_y + candidate * math.sin(angle), middle))
               for angle in np.linspace(0, 2 * math.pi, 12, endpoint=False)):
            break
        radius = candidate
    diameter = 2 * radius
    bore = parts.load_chestpiece_parameters()["gasket_inner_diameter"]
    report.record(abs(diameter - contract.ACOUSTIC_HOLE_DIAMETER) <= 0.03 and 0.5 <= diameter <= 1.0 and diameter < bore, "acoustic",
                  "sound hole in the PCB at the acoustic hole, within the 0.5 to 1 TDK recommends",
                  f"Ø{diameter:.2f} measured (Ø{contract.ACOUSTIC_HOLE_DIAMETER} in the interface), inside the Ø{bore} gasket bore")


DISPLAY_CLEARANCE = 0.3


def bounding_box_gap(first: Shape, second: Shape) -> float:
    a, b = first.bounding_box(), second.bounding_box()
    return max(a.min.X - b.max.X, b.min.X - a.max.X, a.min.Y - b.max.Y, b.min.Y - a.max.Y, a.min.Z - b.max.Z, b.min.Z - a.max.Z, 0.0)


def clearance(first: Shape, second: Shape, exact_within: float = 2.0) -> float:
    """Distance between two shapes, 0 when they touch, overlap or one lies inside the other.

    Beyond ``exact_within`` the gap between the bounding boxes, a lower bound, answers. Closer pairs go
    to OCCT's distance, whose result counts only when it is done; OCCT reports 0 for some board-part
    models whose boxes lie apart, so a zero between separate boxes falls back to the box gap. OCCT
    measures between surfaces, so a solid nested inside another reports the distance between their
    skins; where the boxes overlap, a common volume decides first.
    """
    gap = bounding_box_gap(first, second)
    if gap >= exact_within:
        return gap
    if gap == 0.0:
        common = first & second
        if common is not None and common.solids() and common.volume > 1e-6:
            return 0.0
    extrema = BRepExtrema_DistShapeShape(first.wrapped, second.wrapped)
    if not extrema.IsDone():
        return gap
    distance = extrema.Value()
    if distance < 1e-6 and gap > 1e-6:
        return gap
    return distance


def check_display(report: Report, by_reference: dict[str, Part], pcb_from_step: bool) -> None:
    """The display module, screwed to the PCB on its spacers, keeps its glass off the top wall at every
    tolerance and clears the housing and every part on the PCB; its screws hold in the standoffs."""
    display = by_reference["DSP1"].solid
    top_shell = by_reference["HSG-T"].solid
    # The top shell rests on the PCB top, so the glass gap changes with the top boss, the spacer length
    # and the module stack, which Waveshare does not tolerance.
    front = display.bounding_box().max.Z
    gap = contract.INNER_Z_MAX - front
    tolerance = 2 * contract.PRINTED_HEIGHT_TOLERANCE + contract.DISPLAY_STACK_TOLERANCE
    report.record(gap - tolerance >= 0.05, "display", "display glass below the top wall at every tolerance, no contact",
                  f"{gap:.2f} mm nominal, {gap - tolerance:.2f} mm with the top boss and the spacers ±{contract.PRINTED_HEIGHT_TOLERANCE} "
                  f"and the module stack ±{contract.DISPLAY_STACK_TOLERANCE}")
    distance = clearance(display, top_shell)
    report.record(distance >= DISPLAY_CLEARANCE - 1e-3, "display", "display module to the top shell", f"{distance:.2f} mm (≥ {DISPLAY_CLEARANCE})")
    # The module sits on the PCB; the PCB sits in the shell with its hole play, the screws in their holes
    # with theirs, and the window is printed.
    lateral = contract.PCB_HOLE_PLAY + (contract.DISPLAY_SCREW_HOLE - contract.DISPLAY_SCREW[0]) / 2 + contract.PRINTED_HEIGHT_TOLERANCE
    margin = (contract.DISPLAY_WINDOW_DIAMETER - 32.4) / 2
    report.record(margin >= lateral, "display", "window over the active area at the lateral tolerance",
                  f"{margin:.2f} mm per side around the Ø32.4 active area, offset up to {lateral:.2f} mm")
    for reference in ("CAP1", "W1", "W2", "LP1", "KNOB1"):
        if reference in by_reference:
            gap = clearance(display, by_reference[reference].solid)
            report.record(gap >= DISPLAY_CLEARANCE - 1e-3, "display", f"display module to {reference}", f"{gap:.2f} mm (≥ {DISPLAY_CLEARANCE})")
    if pcb_from_step:
        board_parts = [part for part in by_reference.values() if assembly.BOARD_STEP_TAG in part.tags and part.reference != "PCB"]
    else:
        board_parts = [by_reference[reference] for reference in contract.PCB_MOUNTED_PARTS if reference in by_reference]
    offenders = [f"{part.reference} {gap:.2f}" for part in board_parts if (gap := clearance(display, part.solid)) < DISPLAY_CLEARANCE]
    report.record(not offenders, "display", f"display module to every part on the PCB (≥ {DISPLAY_CLEARANCE})", "clear" if not offenders else "; ".join(offenders))
    screws = [by_reference[f"DSPS{index}"] for index in range(1, 5) if f"DSPS{index}" in by_reference]
    for reference in ("DSPF", "HRN1") + tuple(screw.reference for screw in screws):
        part = by_reference.get(reference)
        if part is None:
            report.record(False, "display", f"{reference} in the assembly", "missing")
            continue
        others = [other for other in board_parts if other.reference != "J4"]
        offenders = [f"{other.reference} {gap:.2f}" for other in others if (gap := clearance(part.solid, other.solid)) < 0.2]
        report.record(not offenders, "display", f"{reference} to the parts on the PCB (≥ 0.2)", "clear" if not offenders else "; ".join(offenders))
    # The frame may shift by DISPLAY_SPACER_SHIFT in any direction across the board and print short.
    if "DSPF" in by_reference:
        worst, needed = spacer_shift_clearances(by_reference["DSPF"].solid, [other for other in board_parts if other.reference != "J4"])
        failing = [f"{name} {value:.2f}" for value, name in worst if value < needed.get(name, 0.2)]
        report.record(bool(worst) and not failing, "display",
                      f"DSPF shifted {contract.DISPLAY_SPACER_SHIFT:.2f} in 16 directions and {contract.PRINTED_HEIGHT_TOLERANCE} low, against every PCB part within reach (≥ 0.2, ≥ 0.5 to S4)",
                      f"{len(worst)} parts within reach; closest " + ", ".join(f"{name} {value:.2f}" for value, name in worst[:6]) if not failing else "; ".join(failing))
    # Spacers between the PCB and the standoff ends, and the screws in the standoffs.
    pcb = by_reference["PCB"].solid
    spacers = [by_reference[reference].solid for reference in ("DSPF",) if reference in by_reference]
    # A board STEP brings its own board thickness; the spacers then stand within that tolerance of it.
    seated = [max(clearance(spacer, display), clearance(spacer, pcb)) for spacer in spacers]
    allowed = contract.PCB_THICKNESS_TOLERANCE if pcb_from_step else 0.01
    report.record(len(spacers) == 1 and max(seated) <= allowed, "display", "spacer frame stands on the PCB and carries the standoffs",
                  ", ".join(f"{value:.2f} mm" for value in seated) + f" (≤ {allowed})")
    _, board_bottom, post_bottom = contract.display_heights()
    cases = display_screw_cases()
    accepted = [case for case in cases if case["action"] in ("as is", "shorten")]
    tip = min(case["bore"] - case["insertion"] for case in accepted)
    engaged = min(case["insertion"] for case in accepted)
    unusable = max((case["bore"] for case in cases if case["action"] == "module unusable"), default=None)
    report.record(bool(accepted) and tip >= contract.DISPLAY_SCREW_TIP_CLEARANCE - 1e-9 and engaged >= contract.DISPLAY_SCREW_ENGAGEMENT - 1e-9, "display",
                  "display screws chosen from the measured standoff bores never bottom and always engage, every caliper reading and filed length at its worst",
                  f"{len(accepted)} of {len(cases)} cases accepted ({sum(case['action'] == 'shorten' for case in accepted)} with a filed screw); "
                  f"tip at least {tip:.2f} mm short of the bore bottom (≥ {contract.DISPLAY_SCREW_TIP_CLEARANCE}), insertion at least {engaged:.2f} mm "
                  f"(≥ {contract.DISPLAY_SCREW_ENGAGEMENT}); modules refused up to a bore of {unusable:.2f} mm, accepted from "
                  f"{contract.display_standoff_bore_minimum():.2f} mm" if unusable is not None else "")
    head_height = contract.DISPLAY_SCREW[3]
    report.record(head_height <= contract.CELL_BAY_PART_PROTRUSION_MAXIMUM + 1e-6, "display", "display screw heads under the PCB no deeper than the cell-bay allowance",
                  f"{head_height} mm at most (≤ {contract.CELL_BAY_PART_PROTRUSION_MAXIMUM})")
    overlaps = [(screw.solid & display).volume for screw in screws]
    report.record(len(screws) == 4 and max(overlaps) <= INTERFERENCE_TOLERANCE, "display", "display screws enter the standoff bores of the vendor model",
                  f"{max(overlaps):.3f} mm³ overlap at most")
    in_board = [f"{screw.reference} {volume:.2f} mm³" for screw in screws if (volume := (screw.solid & pcb).volume) > INTERFERENCE_TOLERANCE]
    report.record(not in_board, "display", "PCB has the display screw holes", "clear" if not in_board else "screws in solid board: " + "; ".join(in_board))
    harness = by_reference.get("HRN1")
    if harness is not None:
        overlaps = [f"{reference} {volume:.3f} mm³" for reference in ("DSP1", "DSPF") if reference in by_reference
                    and (volume := (harness.solid & by_reference[reference].solid).volume) > 1e-3]
        report.record(not overlaps, "display", "harness along the module back and down to J4, clear of the module and the spacers",
                      "clear" if not overlaps else "; ".join(overlaps))
        check_harness_route(report)
    drop = parts.box(*contract.DISPLAY_HARNESS_DROP, contract.PCB_TOP_Z + 0.01, board_bottom)
    blockers = [part.reference for part in board_parts if part.reference not in ("PCB", "J4") and (drop & part.solid).volume > 1e-3]
    report.record(not blockers, "display", "display harness drop free of PCB parts", "free" if not blockers else "blocked by " + ", ".join(blockers))


SPACER_SHIFT_REACH = 1.0  # beyond the shift, how far a PCB part may lie from the frame and still be checked
SPACER_NEEDED = {"S4": 0.5}


def spacer_shift_clearances(frame: Shape, others: list[Part]) -> tuple[list[tuple[float, str]], dict[str, float]]:
    """Worst clearance of every PCB part within reach of the frame, the frame shifted by the spacer
    shift in 16 directions, at its printed height and 0.15 low."""
    shift = contract.DISPLAY_SPACER_SHIFT
    moved = [Pos(shift * math.cos(angle), shift * math.sin(angle), dz) * frame
             for angle in np.linspace(0, 2 * math.pi, 16, endpoint=False) for dz in (0.0, -contract.PRINTED_HEIGHT_TOLERANCE)]
    # A shift of the frame changes its clearance to a part by at most the length of the shift.
    reach = math.hypot(shift, contract.PRINTED_HEIGHT_TOLERANCE) + SPACER_SHIFT_REACH
    worst = []
    for other in others:
        if bounding_box_gap(frame, other.solid) > reach and other.reference not in SPACER_NEEDED:
            continue
        if clearance(frame, other.solid) > reach and other.reference not in SPACER_NEEDED:
            continue
        worst.append((min(clearance(candidate, other.solid) for candidate in moved), other.reference))
    return sorted(worst), SPACER_NEEDED


def display_screw_cases() -> list[dict]:
    """Every display screw over the true bore depth, PCB thickness, spacer height and screw length, each
    caliper reading off by DISPLAY_CALIPER_ERROR in either direction and a filed screw anywhere in its
    filing tolerance: the action display_screw_choice() takes on the readings and the true insertion."""
    _, _, post_bottom = contract.display_heights()
    spacer = post_bottom - contract.PCB_TOP_Z
    error = contract.DISPLAY_CALIPER_ERROR
    shortest_screw, longest_screw = contract.DISPLAY_SCREW_LENGTH_RANGE
    bores = np.arange(1.2, contract.DISPLAY_STANDOFF_BORE_MAXIMUM + 1e-9, 0.05)
    boards = (contract.PCB_THICKNESS - contract.PCB_THICKNESS_TOLERANCE, contract.PCB_THICKNESS, contract.PCB_THICKNESS + contract.PCB_THICKNESS_TOLERANCE)
    spacers = (spacer - contract.PRINTED_HEIGHT_TOLERANCE, spacer, spacer + contract.PRINTED_HEIGHT_TOLERANCE)
    screws = (shortest_screw, (shortest_screw + longest_screw) / 2, longest_screw)
    cases = []
    for bore, board, spacer_height, screw in itertools.product(bores, boards, spacers, screws):
        for errors in itertools.product((-error, error), repeat=5):
            readings = (bore + errors[0], board + errors[1], spacer_height + errors[2], screw + errors[3])
            action, length = contract.display_screw_choice(*readings)
            if action == "longer screw":
                screw_used = longest_screw
                action, length = contract.display_screw_choice(readings[0], readings[1], readings[2], longest_screw + errors[3])
            else:
                screw_used = screw
            if action == "as is":
                true_length = screw_used
            elif action == "shorten":
                for filed in (length - contract.DISPLAY_SCREW_FILING_TOLERANCE, length):
                    cases.append({"action": action, "bore": bore, "insertion": filed - errors[4] - board - spacer_height})
                continue
            else:
                cases.append({"action": action, "bore": bore, "insertion": None})
                continue
            cases.append({"action": action, "bore": bore, "insertion": true_length - board - spacer_height})
    return cases


def arc_sagitta(chord: float, length: float) -> tuple[float, float]:
    """Sagitta and radius of a circular arc of the given length over the given chord."""
    if length <= chord:
        return 0.0, math.inf
    low, high = 1e-6, math.pi
    for _ in range(80):
        half = (low + high) / 2
        if math.sin(half) / half > chord / length:
            low = half
        else:
            high = half
    half = (low + high) / 2
    radius = length / (2 * half)
    return radius * (1 - math.cos(half)), radius


def check_harness_route(report: Report) -> None:
    """The display wires over their route for every pad row position the harness space covers.

    The bundle turns down through the drop in two arcs that keep the wire bend radius for its inner
    wire, between the module back with the spacers and standoffs at their lowest and the PCB top; the
    wires leave it in front of the J4 joints. Each wire, cut to its length from the table row nearest
    the measured pad row, reaches its pad with the least slack and stores the most slack as a sideways
    bow inside the drop. With the screws out, the module tilts up about the rear edge of its board as far
    as the shortest wires reach in a straight line, pin to pad.
    """
    outer_diameter, bend = contract.DISPLAY_WIRE
    _, board_bottom, _ = contract.display_heights()
    bundle, radius, top_x, bottom_x, centre_y = contract.display_wire_bundle()
    top_z = board_bottom - contract.PRINTED_HEIGHT_TOLERANCE - 0.1 - bundle / 2
    bottom_z = contract.PCB_TOP_Z + bundle / 2
    curve = contract.s_curve(top_x - bottom_x, top_z - bottom_z, radius)
    report.record(curve is not None and bottom_x > contract.DISPLAY_CONNECTOR[1], "display",
                  "display harness bundle turns down through the drop at the wire bend radius, spacers and standoffs at their lowest",
                  f"Ø{bundle:.2f} bundle from x {top_x:.1f} at z {top_z:.2f} to x {bottom_x:.1f} at z {bottom_z:.2f}, arcs of {radius:.2f} mm "
                  + (f"with {curve[1]:.2f} mm straight between them" if curve else "do not fit")
                  + f"; the wires turn onto the pads after x {contract.DISPLAY_CONNECTOR[1]}, beyond the {contract.DISPLAY_CONNECTOR[4]} mm J4 joints")
    if curve is None:
        report.record(False, "display", "display wires reach their J4 pads", "no route for the bundle through the drop")
        return
    joint_room = board_bottom - contract.PRINTED_HEIGHT_TOLERANCE - 0.1 - contract.display_heights()[2]
    report.record(contract.DISPLAY_MODULE_JOINT_HEIGHT + outer_diameter <= joint_room, "display",
                  "display wires along the module back pass under the module joints, above the standoff ends",
                  f"{contract.DISPLAY_MODULE_JOINT_HEIGHT} joints and a {outer_diameter} wire in {joint_room:.2f} mm")
    lengths = contract.display_wire_lengths()
    rows = sorted(lengths)
    low, high = contract.DISPLAY_MODULE_PINS_X
    error = contract.DISPLAY_MODULE_PINS_MEASUREMENT_ERROR
    cut = contract.DISPLAY_WIRE_CUT_TOLERANCE
    least, most = contract.DISPLAY_WIRE_SLACK
    slack_low, slack_high = math.inf, -math.inf
    for true_x in np.arange(low, high + 1e-9, 0.1):
        for measured in (true_x - error, true_x, true_x + error):
            row = min(rows, key=lambda candidate: abs(candidate - measured))
            for pad in range(1, contract.DISPLAY_PAD_COUNT + 1):
                route = contract.display_wire_route(true_x, pad)
                slack_low = min(slack_low, lengths[row][pad - 1] - cut - route)
                slack_high = max(slack_high, lengths[row][pad - 1] + cut - route)
    drop_x_min, drop_x_max, drop_y_min, drop_y_max = contract.DISPLAY_HARNESS_DROP
    chord = math.dist((top_x, top_z), (bottom_x, bottom_z))
    sagitta, bow_radius = arc_sagitta(chord, chord + slack_high)
    room = min(centre_y - drop_y_min, drop_y_max - centre_y) - bundle / 2
    report.record(slack_low >= least - 1e-9 and slack_high <= most + 1e-9 and sagitta <= room and bow_radius >= bend, "display",
                  "display wires cut from the length table reach their J4 pads and store their slack in the drop, pad row measured anywhere in its range",
                  f"pad row x {low}…{high} measured to ±{error}, cut ±{cut}: slack {slack_low:.2f} to {slack_high:.2f} mm (≥ {least}, ≤ {most}); "
                  f"the largest slack bows {sagitta:.2f} mm sideways at radius {bow_radius:.1f} mm, room {room:.2f} mm to the drop's side")
    rear_edge = contract.DISPLAY_CENTRE[0] - contract.DISPLAY_BOARD[0] / 2
    tilt = 90
    for true_x in (low, high):
        for pad in range(1, contract.DISPLAY_PAD_COUNT + 1):
            row = min(rows, key=lambda candidate: abs(candidate - true_x))
            shortest = lengths[row][pad - 1] - cut
            pin = contract.DISPLAY_PAD_COUNT + 1 - pad
            pin_first, pin_last = contract.DISPLAY_MODULE_PIN_Y
            pin_y = pin_first + (pin_last - pin_first) * (pin - 1) / (contract.DISPLAY_PAD_COUNT - 1)
            pad_first, pad_last = contract.DISPLAY_PAD_Y
            pad_y = pad_first + (pad_last - pad_first) * (pad - 1) / (contract.DISPLAY_PAD_COUNT - 1)
            arm = true_x - rear_edge
            reached = 0
            for degrees in range(0, 91):
                angle = math.radians(degrees)
                pin_point = (rear_edge + arm * math.cos(angle), pin_y, board_bottom + arm * math.sin(angle))
                if math.dist(pin_point, (contract.DISPLAY_PAD_X, pad_y, contract.PCB_TOP_Z + outer_diameter / 2)) > shortest:
                    break
                reached = degrees
            tilt = min(tilt, reached)
    report.record(tilt >= 30, "display", "display module tilts up about its rear edge with the harness soldered",
                  f"{tilt}° with every wire at its shortest cut, straight from pin to pad (≥ 30°)")


# E-Switch TL1240RQ drawing P010361: plunger 7.20 ± 0.25 above the board, travel 0.25 +0.2/−0.1,
# body 4.80 high.
SWITCH_HEIGHT = (7.20 - 0.25, 7.20 + 0.25)
SWITCH_TRAVEL = (0.15, 0.45)
SWITCH_BODY_HEIGHT = 4.80
CAP_HEIGHT_TOLERANCE = contract.PRINTED_HEIGHT_TOLERANCE  # printed cap, socket ceiling to flange top and to touch face
CAP_SHELL_CLEARANCE = 0.05
CAP_STROKE_CLEARANCE = 0.2


def check_cap_corners(report: Report, by_reference: dict[str, Part]) -> None:
    """The Start/Stop cap at the switch's height and travel tolerances, the top boss and the cap's own
    height tolerance, and its sideways play.

    High corner: the tallest plunger, the top shell 0.15 low and the cap 0.15 tall lift the cap towards
    the shell; with the cap pushed sideways to the wall of its opening in any direction it must not
    touch the shell, so that the shell never presses the plunger. Low corner: the shortest plunger, the
    shell 0.15 high and the cap 0.15 short; pressed through the full travel, the touch face still
    reaches the top face and the cap stays clear of the switch body and of every other part on the
    PCB. Sideways: the cap centres in its opening while the plunger lies off the opening axis by the
    PCB hole play, the switch placement and the print tolerance.
    """
    cap = by_reference["CAP1"].solid
    shell = by_reference["HSG-T"].solid
    switch = by_reference["SW1"].solid
    datum = contract.PCB_TOP_Z + contract.START_STOP_PLUNGER_HEIGHT
    boss = contract.PRINTED_HEIGHT_TOLERANCE
    opening_play = (parts.CAP_OPENING_DIAMETER - parts.CAP_DIAMETER) / 2
    rise = contract.PCB_TOP_Z + SWITCH_HEIGHT[1] - datum + boss + CAP_HEIGHT_TOLERANCE
    worst = math.inf
    # Pushed sideways, the cap's body meets the wall of its opening, which guides it; the flange and
    # everything below it must stay clear of the shell up to that wall.
    below_wall = cap - parts.cylinder_z(contract.START_STOP_X, 0.0, parts.CAP_DIAMETER + 0.02, datum, contract.BODY_HEIGHT + 5)
    for sideways in (0.0, opening_play / 2, opening_play):
        for angle in np.linspace(0, 2 * math.pi, 8, endpoint=False):
            moved = Pos(sideways * math.cos(angle), sideways * math.sin(angle), rise) * below_wall
            worst = min(worst, clearance(moved, shell))
    report.record(worst >= CAP_SHELL_CLEARANCE, "controls", "Start/Stop cap at the high corner, pushed sideways to its opening wall: clear of the top shell, SW1 never pressed by the shell",
                  f"cap {rise:.2f} up (plunger {SWITCH_HEIGHT[1]}, shell {boss} low, cap {CAP_HEIGHT_TOLERANCE} tall) and up to {opening_play:.2f} sideways, against its opening wall: flange "
                  f"{worst:.2f} mm to the shell (≥ {CAP_SHELL_CLEARANCE})")
    drop = datum - (contract.PCB_TOP_Z + SWITCH_HEIGHT[0])
    proud = contract.START_STOP_CAP_PROUD - drop - boss - CAP_HEIGHT_TOLERANCE
    pressed = proud - SWITCH_TRAVEL[1]
    body_top = contract.PCB_TOP_Z + SWITCH_BODY_HEIGHT
    lowest = Pos(0, 0, -(drop + SWITCH_TRAVEL[1] + CAP_HEIGHT_TOLERANCE)) * cap
    body = switch & parts.box(contract.START_STOP_X - 10, contract.START_STOP_X + 10, -10, 10, contract.PCB_TOP_Z - 1, body_top)
    neighbours = [("SW1 body", body)] + [(part.reference, part.solid) for part in by_reference.values()
                                         if (assembly.BOARD_STEP_TAG in part.tags or part.reference in contract.PCB_MOUNTED_PARTS)
                                         and part.reference not in ("PCB", "SW1", "CAP1") and bounding_box_gap(part.solid, lowest) < 2.0]
    gaps = sorted((clearance(lowest, solid), name) for name, solid in neighbours)
    stroke_room = gaps[0][0] if gaps else math.inf
    report.record(pressed >= 0.0 and stroke_room >= CAP_STROKE_CLEARANCE, "controls",
                  "Start/Stop cap at the low corner, pressed through the full travel: touch face at or above the top face, clear of the switch body and the PCB parts",
                  f"{proud:.2f} mm proud at rest, {pressed:+.2f} mm at the full {SWITCH_TRAVEL[1]} travel (≥ 0); then "
                  + ", ".join(f"{name} {gap:.2f}" for gap, name in gaps[:3]) + f" mm (≥ {CAP_STROKE_CLEARANCE})")
    hole_play = contract.PCB_HOLE_PLAY
    placement = 0.1  # hand-soldered through-hole switch in its holes
    offset = hole_play + placement + boss
    socket_play = parts.CAP_SOCKET_PLAY
    report.record(offset <= opening_play + socket_play, "controls", "Start/Stop cap centres in its opening with the plunger off axis",
                  f"plunger up to {offset:.2f} off the opening axis; {opening_play:.2f} radial play in the opening and {socket_play:.2f} in the socket")


def check_board_stack(report: Report, bodies_by_reference: dict[str, "Body"], derived: dict[str, Solid], pcb_from_step: bool) -> None:
    """Every part on the PCB, and the cap and knob that ride on its switches, against both shells with the
    board 1.6 ± 0.16 and the printed boss heights ± 0.15, board high and board low.

    The bottom shell carries the PCB bottom on its bosses, the top shell rests on the PCB top. A part on
    the PCB top therefore moves by the board and the bottom boss against the bottom shell and by the top
    boss against the top shell; a part on the PCB bottom the other way round.
    """
    board_and_boss = contract.PCB_THICKNESS_TOLERANCE + contract.PRINTED_HEIGHT_TOLERANCE
    boss = contract.PRINTED_HEIGHT_TOLERANCE
    shells = {"HSG-B": Body(Part("HSG-B~bosses", "bottom shell without the PCB bosses", derived["HSG-B~bosses"])),
              "HSG-T": Body(Part("HSG-T~bosses", "top shell without the PCB bosses", derived["HSG-T~bosses"]))}
    if pcb_from_step:
        movers = [body for body in bodies_by_reference.values() if assembly.BOARD_STEP_TAG in body.part.tags]
    else:
        movers = [bodies_by_reference[reference] for reference in contract.PCB_MOUNTED_PARTS if reference in bodies_by_reference]
    movers += [bodies_by_reference[reference] for reference in ("PCB", "CAP1", "KNOB1") if reference in bodies_by_reference and bodies_by_reference[reference] not in movers]
    worst = []
    for body in movers:
        on_bottom = body.bounds[1][2] <= contract.PCB_BOTTOM_Z + 0.05
        if body.reference == "PCB":
            limits = {"HSG-B": boss, "HSG-T": boss}
        elif on_bottom:
            limits = {"HSG-B": boss, "HSG-T": board_and_boss}
        else:
            limits = {"HSG-B": board_and_boss, "HSG-T": boss}
        for shell_name, limit in limits.items():
            shell = shells[shell_name]
            for shift in (-limit, limit):
                moved_bounds = body.bounds + np.array([0, 0, shift])
                if not bounds_overlap(moved_bounds, shell.bounds):
                    continue
                volume = overlap_volume(body.moved((0, 0, shift)), shell.manifold)
                if volume > INTERFERENCE_TOLERANCE:
                    worst.append(f"{body.reference} {shift:+.2f} against {shell_name} {volume:.3f} mm³")
    report.record(
        not worst,
        "clearance",
        f"{len(movers)} parts on the PCB against both shells, board ±{contract.PCB_THICKNESS_TOLERANCE} and bosses ±{boss}, high and low",
        "no overlap" if not worst else "; ".join(worst[:12]),
    )


def check_support_pad(report: Report, pad: Part) -> None:
    outside = pad.solid - parts.flat_underside(-10, 10)
    volume = outside.volume if outside else 0.0
    report.record(volume <= INTERFERENCE_TOLERANCE, "clearance", "support pad and its half ring on the flat underside, inside the R3 edge", f"{volume:.3f} mm³ outside")


def check_split_gap(report: Report, by_reference: dict[str, Part]) -> None:
    """The bosses clamp the PCB; the split stays open with the board and both boss heights at either end of their tolerances."""
    top, bottom = by_reference["HSG-T"].solid, by_reference["HSG-B"].solid
    tolerance = contract.PCB_THICKNESS_TOLERANCE + 2 * contract.PRINTED_HEIGHT_TOLERANCE
    for label, shift in (("thinnest board and both bosses 0.15 short", -tolerance), ("thickest board and both bosses 0.15 long", tolerance)):
        moved = Pos(0, 0, shift) * top
        overlap = moved & bottom
        volume = overlap.volume if overlap else 0.0
        gap = contract.SPLIT_GAP + shift
        report.record(
            volume <= INTERFERENCE_TOLERANCE and gap >= 0.02 - 1e-3,
            "clearance",
            f"shell split with the {label}",
            f"split open {gap:.2f} mm, shell overlap {volume:.3f} mm³",
        )


# Patient protection, as a design target. The metal chestpiece is the applied part; with USB-C
# connected to a supply whose output can reach mains potential in a single fault, the target is two
# means of patient protection for a 250 V rms working voltage between the chestpiece and every
# conductor of the electronics: creepage 8.0 and air clearance 5.0, the values that published
# summaries quote from IEC 60601-1, Table 12 (the standard's text is not the source here). A straight
# line is never longer than an air or surface path, so 8.0 between two conductors meets both.
#
# Metal parts on no net (screws and inserts in the non-plated mounting holes) bridge a path: the
# gaps on either side add, and a chain of such parts adds all its gaps. A gap narrower than
# NARROW_GAP counts as zero. The standard does not count segments narrower than a width set by the
# pollution degree; that rule and its widths are not confirmed from the standard's text here, and
# 1.5 is used because it is not smaller than any width quoted for pollution degrees 1 to 3.
CREEPAGE_TWO_MOPP = 8.0
NARROW_GAP = 1.5
APPLIED_PART = ("CP1", "CP1-STEM", "SCR-AD1", "SCR-AD2", "INS-AD1", "INS-AD2")
INSULATING_SCREWS = ("SCR-H2", "SCR-H3", "SCR-H4", "SCR-H5")  # PA66; H1 stays steel, far from every path
# Every gap shrinks by this much at the worst case: the board shifts by the screw play in its holes,
# a printed boss or hole lies off by the print tolerance, and an insert sits off-centre in its hole.
INSERT_SEATING_TOLERANCE = 0.1
GAP_TOLERANCE = contract.PCB_HOLE_PLAY + contract.PRINTED_HEIGHT_TOLERANCE + INSERT_SEATING_TOLERANCE
NON_CONDUCTORS = ("LP1", "LP2", "GASKET1", "LENS1")


def nearest(first: Solid, second: Solid, limit: float = CREEPAGE_TWO_MOPP + 2.0) -> float:
    """Distance between two solids; beyond ``limit`` the gap between their bounding boxes, a lower bound, suffices."""
    a, b = first.bounding_box(), second.bounding_box()
    gap = max(a.min.X - b.max.X, b.min.X - a.max.X, a.min.Y - b.max.Y, b.min.Y - a.max.Y, a.min.Z - b.max.Z, b.min.Z - a.max.Z, 0.0)
    if gap >= limit:
        return gap
    return first.distance_to(second)


def counted(gap: float, worst: bool = True) -> float:
    gap = max(0.0, gap - GAP_TOLERANCE) if worst else gap
    return 0.0 if gap < NARROW_GAP else gap


def requirement_copper_radii() -> dict[str, float]:
    """Copper-free radius around each mounting hole that the interface requires; elsewhere copper may reach the hole wall."""
    radii = {}
    for reference in contract.MOUNTING_HOLES:
        if reference in contract.PCB_COPPER_KEEPOUT_HOLES:
            radii[reference] = contract.PCB_COPPER_KEEPOUT_DIAMETER / 2
        else:
            radii[reference] = contract.MOUNTING_HOLE_DIAMETER / 2
    return radii


def released_copper_radii(gerber_folder: Path) -> dict[str, float]:
    """Copper-free radius around each mounting hole of a board release: the nearest copper on any layer."""
    import board_copper

    points = {reference: (x - contract.PCB_X_MIN, y + contract.PCB_Y_HALF) for reference, (x, y) in contract.MOUNTING_HOLES.items()}
    distances = board_copper.copper_distances(gerber_folder, points, contract.PCB_COPPER_LAYERS)
    return {reference: min(layers.values()) for reference, layers in distances.items()}


def check_patient_insulation(report: Report, by_reference: dict[str, Part], copper_radii: dict[str, float] | None, copper_source: str) -> None:
    if copper_radii is None:
        report.record(False, "patient protection", "copper around the mounting holes", copper_source)
        return
    keepout = {reference: radius for reference, radius in copper_radii.items()}
    report.record(
        all(keepout[reference] >= contract.PCB_COPPER_KEEPOUT_DIAMETER / 2 - 1e-3 for reference in contract.PCB_COPPER_KEEPOUT_HOLES),
        "patient protection",
        f"no copper within Ø{contract.PCB_COPPER_KEEPOUT_DIAMETER} at {', '.join(contract.PCB_COPPER_KEEPOUT_HOLES)} ({copper_source})",
        ", ".join(f"{reference} Ø{2 * radius:.2f}" for reference, radius in keepout.items()),
    )
    applied = {reference: by_reference[reference].solid for reference in APPLIED_PART if reference in by_reference}
    floating, circuit = {}, {}
    for reference, part in by_reference.items():
        if part.printed or reference in applied or reference in INSULATING_SCREWS or reference in NON_CONDUCTORS or reference.startswith("PIN-"):
            continue
        if reference.startswith(("SCR-", "INS-")):
            floating[reference] = part.solid
        else:
            circuit[reference] = part.solid
    # The PCB counts as copper through its whole thickness, except inside the copper-free radius of each hole.
    copper = circuit["PCB"]
    for reference, (hole_x, hole_y) in contract.MOUNTING_HOLES.items():
        copper = copper - parts.cylinder_z(hole_x, hole_y, 2 * keepout[reference], contract.PCB_BOTTOM_Z - 1, contract.PCB_TOP_Z + 1)
    circuit["PCB"] = copper

    between_floating = {}
    for first, second in itertools.combinations(floating, 2):
        gap = nearest(floating[first], floating[second])
        between_floating[first, second] = between_floating[second, first] = gap

    def shortest(sources: list[str], targets: list[str]) -> tuple[float, str]:
        """Shortest counted path from a source to a target, through any chain of floating parts."""
        to_target = {reference: min(nearest(solid, circuit[target]) for target in targets) for reference, solid in floating.items()}
        best = {reference: (math.inf, "") for reference in floating}
        for source in sources:
            for reference, solid in floating.items():
                gap = nearest(applied[source], solid)
                if counted(gap) < best[reference][0]:
                    best[reference] = (counted(gap), f"{source} {gap:.1f} {reference}")
        for _ in range(len(floating)):
            for (first, second), gap in between_floating.items():
                length = best[first][0] + counted(gap)
                if length < best[second][0]:
                    best[second] = (length, f"{best[first][1]} {gap:.1f} {second}")
        paths = []
        for source in sources:
            for target in targets:
                gap = nearest(applied[source], circuit[target])
                paths.append((counted(gap), f"{source} {gap:.1f} {target}"))
        for reference, (length, route) in best.items():
            if math.isfinite(length):
                paths.append((length + counted(to_target[reference]), f"{route} {to_target[reference]:.1f} electronics"))
        return min(paths)

    chestpiece = [reference for reference in ("CP1", "CP1-STEM") if reference in applied]
    fixings = [reference for reference in APPLIED_PART if reference.startswith(("SCR-", "INS-")) and reference in applied]
    microphone = [reference for reference in ("U10", "MK1") if reference in circuit][:1]
    groups = [
        ("chestpiece metal to the PCB copper", chestpiece, ["PCB"]),
        ("chestpiece metal to the microphone", chestpiece, microphone),
        ("adapter screws and inserts to the electronics", fixings, list(circuit)),
        ("any part of the chestpiece side to any conductor of the electronics", list(applied), list(circuit)),
    ]
    display_conductors = [reference for reference in ("DSP1", "HRN1", "J4", "SW2", "DSPS1", "DSPS2", "DSPS3", "DSPS4") if reference in circuit]
    groups.append((f"any part of the chestpiece side to {', '.join(display_conductors)}", list(applied), display_conductors))
    for label, sources, targets in groups:
        distance, route = shortest(sources, targets)
        report.record(distance >= CREEPAGE_TWO_MOPP - 1e-3, "patient protection", f"{label}, target 2 × MOPP ≥ {CREEPAGE_TWO_MOPP} at the worst case",
                      f"{distance:.2f} mm counted with every gap {GAP_TOLERANCE:.2f} shorter; path {route} (nominal gaps; under {NARROW_GAP} after the tolerance count as zero)")

    # Through the acoustic bore, dry: from the stem tip along the channel and up the column to the PCB.
    geometry = parts.adapter_geometry(parts.load_chestpiece_parameters())
    bore = (geometry.stem_tip_x - contract.ACOUSTIC_HOLE[0]) + (contract.PCB_BOTTOM_Z - geometry.stem_axis_z)
    inner_corner = bore - (parts.ADAPTER_CHANNEL_DIAMETER + parts.HOLE_ALLOWANCE)  # along the channel wall around the inside of the elbow
    report.record(inner_corner >= CREEPAGE_TWO_MOPP - 1e-3, "patient protection", f"acoustic bore from the stem tip to the PCB, dry, target ≥ {CREEPAGE_TWO_MOPP}",
                  f"{bore:.1f} mm along the channel centre line, {inner_corner:.1f} mm along its wall round the inner corner, nominal")

    # Through the shell seam, dry: outside to the split, then inside to the electronics.
    seam = parts.outer_body() & parts.box(-1, contract.BODY_LENGTH + 1, -contract.BODY_WIDTH, contract.BODY_WIDTH, parts.BOTTOM_SHELL_TOP_Z, contract.SHELL_SPLIT_Z)
    seam -= parts.inner_cavity()
    to_seam = min(nearest(solid, seam, math.inf) for solid in applied.values())
    seam_to_circuit = min(nearest(seam, solid) for solid in circuit.values())
    report.record(
        to_seam + seam_to_circuit >= CREEPAGE_TWO_MOPP - 1e-3,
        "patient protection",
        f"shell seam, outside to the split and inside to the electronics, dry, target ≥ {CREEPAGE_TWO_MOPP}",
        f"{to_seam:.1f} mm from the chestpiece side to the seam + {seam_to_circuit:.1f} mm from the seam to the electronics, nominal",
    )


# Through-hole leads, length below the seating plane from the manufacturer drawings: JST PH catalogue
# (B2B-PH-K-S pins 3.4), E-Switch P010361 (TL1240RQ switch terminals 3.5, LED leads 4.0 and 5.0),
# GCT USB4105 (shell stakes 0.95 ± 0.15). A lead must reach through the board so that its end shows in
# the solder (IPC-A-610E, Table 7-3); a stake that ends inside the board does not reach the bottom side.
THROUGH_HOLE_LEADS = (
    ("J3 pins", 3.4, 3.4),
    ("SW1 switch terminals", 3.5, 3.5),
    ("SW1 LED leads", 4.0, 5.0),
)
USB_SHELL_STAKES = (1.20 - 0.15, 1.20 + 0.15)  # USB4105-GF-A-120 (LCSC C5184243): 1.20 stakes, tolerance as drawn for the 0.95


def check_through_hole(report: Report) -> None:
    """Lead protrusion of every through-hole part over the board thickness range."""
    thinnest = contract.PCB_THICKNESS - contract.PCB_THICKNESS_TOLERANCE
    thickest = contract.PCB_THICKNESS + contract.PCB_THICKNESS_TOLERANCE
    for label, shortest, longest in THROUGH_HOLE_LEADS:
        report.record(shortest - thickest > 0, "through hole", f"{label} reach through a {thinnest:.2f} to {thickest:.2f} board",
                      f"{shortest - thickest:.2f} to {longest - thinnest:.2f} mm beyond the board")
    report.record(USB_SHELL_STAKES[1] < thinnest, "through hole", f"J2 shell stakes end inside a {thinnest:.2f} to {thickest:.2f} board",
                  f"{USB_SHELL_STAKES[0]:.2f} to {USB_SHELL_STAKES[1]:.2f} mm long")


def check_board_tolerance(report: Report, by_reference: dict[str, Part], pcb_from_step: bool) -> None:
    """A board at the maximum outline tolerance, shifted by the hole play towards each wall, clears the shells."""
    solids = derived_solids(by_reference, pcb_from_step)
    growth, play = contract.PCB_OUTLINE_TOLERANCE, contract.PCB_HOLE_PLAY
    grown = contract.pcb_plan(growth, contract.PCB_BOTTOM_Z, contract.PCB_TOP_Z)
    for label, shift in (("rear", (-play, 0, 0)), ("front", (play, 0, 0)), ("left", (0, play, 0)), ("right", (0, -play, 0))):
        moved = Pos(*shift) * grown
        distance = min(moved.distance_to(solids["HSG-T~bosses"]), moved.distance_to(solids["HSG-B~bosses"]))
        report.record(
            distance >= BOARD_TOLERANCE_CLEARANCE - 1e-3,
            "clearance",
            f"PCB outline +{growth} and shifted {play:.1f} to the {label}, to the shells",
            f"{distance:.2f} mm (≥ {BOARD_TOLERANCE_CLEARANCE})",
        )


def check_filter_positions(report: Report, knob: Part, top_shell: Part, display: Part | None = None) -> None:
    slot_x, slot_y = contract.FILTER_SLOT
    slot = (contract.FILTER_SWITCH_X - slot_x / 2, contract.FILTER_SWITCH_X + slot_x / 2, -slot_y / 2, slot_y / 2)
    under_the_wall = parts.box(-1, 130, -30, 30, contract.INNER_Z_MAX - 0.6, contract.INNER_Z_MAX)
    for offset in assembly.FILTER_POSITIONS:
        moved = Pos(offset, 0, 0) * knob.solid
        actuator = assembly.filter_actuator(offset).solid
        to_shell = moved.distance_to(top_shell.solid)
        if display is not None:
            to_shell = min(to_shell, moved.distance_to(display.solid))
        common = moved & actuator if moved.bounding_box().overlaps(actuator.bounding_box()) else None
        engaged = common.volume if common else 0.0
        report.record(
            to_shell >= 0.2 - 1e-3 and engaged < INTERFERENCE_TOLERANCE,
            "clearance",
            f"filter knob at x {contract.FILTER_SWITCH_X + offset:.0f}",
            f"{to_shell:.2f} mm to the top shell, actuator overlap {engaged:.3f} mm³",
        )
        skirt = (moved & under_the_wall).bounding_box()
        overlaps = (slot[0] - skirt.min.X, skirt.max.X - slot[1], slot[2] - skirt.min.Y, skirt.max.Y - slot[3])
        report.record(
            min(overlaps) >= SLOT_COVER_OVERLAP - 1e-3,
            "controls",
            f"knob skirt covers the filter slot at x {contract.FILTER_SWITCH_X + offset:.0f}",
            f"overlap {min(overlaps):.2f} mm (≥ {SLOT_COVER_OVERLAP}) under the {slot_x:.1f} × {slot_y:.1f} slot",
        )


NEST_CLEARANCE = 0.5
LOOSE_DROP_STEP = 0.05


def loose_drop(body: Body, top_shell: Body, limit: float = 3.0) -> float:
    """How far a loose control drops along +z, towards the bench, until it rests on the top shell."""
    offset = 0.0
    while offset + LOOSE_DROP_STEP <= limit and overlap_volume(body.moved((0, 0, offset + LOOSE_DROP_STEP)), top_shell.manifold) <= INTERFERENCE_TOLERANCE:
        offset += LOOSE_DROP_STEP
    return offset


def check_assembly_nest(report: Report, nest: Part, bodies_by_reference: dict[str, Body]) -> None:
    """The top shell lies face down in the nest; the cap, the knob and the status light pipe stay free of it."""
    nest_body = Body(nest)
    top_shell = bodies_by_reference["HSG-T"]
    contact = max(0.0, overlap_volume(nest_body.manifold, top_shell.manifold))
    gap = nest.solid.distance_to(top_shell.part.solid)
    report.record(contact <= INTERFERENCE_TOLERANCE and gap <= 0.01, "assembly nest", "top shell rests on the nest floor", f"gap {gap:.2f} mm, overlap {contact:.3f} mm³")
    clashes = [
        f"{reference} {volume:.3f} mm³"
        for reference, body in bodies_by_reference.items()
        if reference != "HSG-T" and bounds_overlap(body.bounds, nest_body.bounds)
        and (volume := overlap_volume(body.manifold, nest_body.manifold)) > INTERFERENCE_TOLERANCE
    ]
    report.record(not clashes, "assembly nest", "no other part enters the nest", "none" if not clashes else "; ".join(clashes))
    cap, knob = bodies_by_reference["CAP1"], bodies_by_reference["KNOB1"]
    for label, body, offsets in (("Start/Stop cap", cap, (0.0,)), ("filter knob", knob, assembly.FILTER_POSITIONS)):
        distances = [(Pos(offset, 0, 0) * body.part.solid).distance_to(nest.solid) for offset in offsets]
        report.record(min(distances) >= NEST_CLEARANCE - 1e-3, "assembly nest", f"{label} seated, free of the nest",
                      f"{min(distances):.2f} mm (≥ {NEST_CLEARANCE})" + (" over the three filter positions" if len(offsets) > 1 else ""))
        drop = loose_drop(body, top_shell)
        hanging = (Pos(0, 0, drop) * body.part.solid).distance_to(nest.solid)
        report.record(hanging >= NEST_CLEARANCE - 1e-3, "assembly nest", f"{label} loose before the PCB, free of the nest",
                      f"drops {drop:.2f} mm onto the top shell, then {hanging:.2f} mm to the nest (≥ {NEST_CLEARANCE})")
    if "LP1" in bodies_by_reference:
        light_pipe = bodies_by_reference["LP1"].part.solid.distance_to(nest.solid)
        report.record(light_pipe >= NEST_CLEARANCE - 1e-3, "assembly nest", "status light pipe free of the nest", f"{light_pipe:.2f} mm (≥ {NEST_CLEARANCE})")


ENCODER_BORE_ACROSS_FLATS_MINIMUM = 1.70  # Alps EC05E drawing No. 3: bore hex 1.72 +0.03/-0.02
# Half the play of the wheel hex across the flats of the smallest bore.
ENCODER_BORE_OFFSET_MAXIMUM = (ENCODER_BORE_ACROSS_FLATS_MINIMUM - parts.WHEEL_HEX_ACROSS_FLATS - parts.PIN_ALLOWANCE) / 2


def encoder_bore(encoder: Part, axis_x: float, axis_y: float) -> tuple[float, float] | None:
    """Diameter of the encoder model's shaft bore half-way up the body and the distance of its centre from the wheel axis."""
    section = to_mesh(encoder.solid).section(plane_origin=[0, 0, contract.PCB_TOP_Z + contract.ENCODER_HEIGHT / 2], plane_normal=[0, 0, 1])
    if section is None:
        return None
    planar, _ = section.to_2D(to_2D=np.eye(4))
    bores = []
    for polygon in planar.polygons_full:
        for ring in polygon.interiors:
            bore = shapely.geometry.Polygon(ring)
            centre = bore.centroid
            offset = math.hypot(centre.x - axis_x, centre.y - axis_y)
            if offset < 2.0:
                bores.append((offset, 2 * bore.exterior.distance(centre)))
    if not bores:
        return None
    offset, diameter = min(bores)
    return diameter, offset


def outer_extent(solid: Solid, side: int) -> float:
    bounding = solid.bounding_box()
    return (bounding.max.Y if side > 0 else -bounding.min.Y) - contract.BODY_WIDTH / 2


def check_wheels(report: Report, by_reference: dict[str, Part], pcb_from_step: bool) -> None:
    for reference, side in (("W1", 1), ("W2", -1)):
        protrusion = outer_extent(by_reference[reference].solid, side)
        report.record(1.0 <= protrusion <= 3.0, "controls", f"{reference} rim beyond the side wall", f"{protrusion:.2f} mm")
        guards = [outer_extent(by_reference[shell].solid, side) for shell in ("HSG-T", "HSG-B")]
        report.record(
            min(guards) - protrusion >= contract.WHEEL_GUARD_BEYOND_RIM - 1e-3,
            "controls",
            f"{reference} rim inside its guard ribs",
            f"ribs {guards[0]:.2f} (top shell) and {guards[1]:.2f} (bottom shell) beyond the side wall, rim {protrusion:.2f}",
        )
        encoder = by_reference.get(f"E{1 if side > 0 else 2}")
        if encoder is not None:
            shaft = parts.cylinder_z(contract.WHEEL_AXIS_X, side * contract.WHEEL_AXIS_Y, 2.2, -10, 40)
            wheel_body = by_reference[reference].solid - shaft
            gap = wheel_body.distance_to(encoder.solid)
            report.record(gap >= 0.3, "controls", f"{reference} disc above its encoder", f"{gap:.2f} mm")
            # Against the bottom shell the wheel also drops with the thinnest board on the lowest printed boss;
            # it moves with the top shell, which rests on the board.
            board_drop = contract.PCB_THICKNESS_TOLERANCE + contract.PRINTED_HEIGHT_TOLERANCE
            sagged = Pos(0, 0, -contract.WHEEL_SAG) * by_reference[reference].solid
            to_bottom = (Pos(0, 0, -board_drop) * sagged).distance_to(by_reference["HSG-B"].solid)
            to_shells = min(to_bottom, sagged.distance_to(by_reference["HSG-T"].solid - derived_pins(side)))
            to_encoder = (Pos(0, 0, -contract.WHEEL_SAG) * wheel_body).distance_to(encoder.solid)
            report.record(
                to_shells >= 0.2 - 1e-3 and to_encoder >= 0.05 - 1e-3,
                "controls",
                f"{reference} sagged {contract.WHEEL_SAG} on its hex until the shaft end meets the PCB, thinnest board on the lowest boss",
                f"{to_shells:.2f} mm to the window and the guard ribs (≥ 0.2), {to_encoder:.2f} mm to the encoder (≥ 0.05)",
            )
            if pcb_from_step:
                # The envelope encoder is a solid block; only a board STEP models the bore the wheel hex enters.
                bore = encoder_bore(encoder, contract.WHEEL_AXIS_X, side * contract.WHEEL_AXIS_Y)
                report.record(
                    bore is not None and bore[1] <= ENCODER_BORE_OFFSET_MAXIMUM,
                    "controls",
                    f"{encoder.reference} shaft bore on the {reference} axis",
                    "no bore in the model" if bore is None else f"Ø{bore[0]:.2f} bore, centre {bore[1]:.2f} mm from the axis (≤ {ENCODER_BORE_OFFSET_MAXIMUM:.3f})",
                )
    cap = by_reference["CAP1"].solid.bounding_box()
    knob = by_reference["KNOB1"].solid.bounding_box()
    report.record(abs(cap.max.Z - contract.BODY_HEIGHT - contract.START_STOP_CAP_PROUD) < 0.01, "controls", "button cap proud of the top", f"{cap.max.Z - contract.BODY_HEIGHT:.2f} mm")
    check_cap_corners(report, by_reference)
    report.record(abs(knob.max.Z - contract.BODY_HEIGHT - contract.KNOB_PROUD) < 0.01, "controls", "knob extender proud of the top", f"{knob.max.Z - contract.BODY_HEIGHT:.2f} mm")
    actuator_top = (by_reference["SW2"] if pcb_from_step else assembly.filter_actuator()).solid.bounding_box().max.Z
    engagement = actuator_top - knob.min.Z
    report.record(engagement >= 1.0, "controls", "knob socket over the slide-switch actuator", f"{engagement:.2f} mm (≥ 1.0)")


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


# References of the contract envelope that the board STEP carries under another reference or inside another part.
BOARD_STEP_REFERENCES = {"MK1": "U10", "J1-NOSE": "J1", "J2-STAKES": "J2", "SW1-LEADS": "SW1", "SW2-ACT": "SW2"}


def housing_reference(envelope_reference: str, pcb_from_step: bool) -> str:
    """The designed or purchased part that carries an envelope body of the contract."""
    if envelope_reference.startswith(("PIN-", "BOSS-T-")):
        return "HSG-T"
    if envelope_reference.startswith(("BOSS-B-", "BOSS-BC", "BOSS-AD")):
        return "HSG-B"
    if pcb_from_step:
        return BOARD_STEP_REFERENCES.get(envelope_reference, envelope_reference)
    return envelope_reference


def board_step_bodies(bodies_by_reference: dict[str, Body]) -> list[Body]:
    return [body for body in bodies_by_reference.values() if assembly.BOARD_STEP_TAG in body.part.tags]


def check_assembly_order(report: Report, bodies_by_reference: dict[str, Body], pcb_from_step: bool) -> None:
    """Takes the assembly steps of the contract in order and moves each step's parts along their path."""

    def bodies(references) -> list[Body]:
        resolved = dict.fromkeys(housing_reference(reference, pcb_from_step) for reference in references)
        return [bodies_by_reference[reference] for reference in resolved if reference in bodies_by_reference]

    every_reference = list(contract.ASSEMBLY_BASE) + [reference for step in contract.ASSEMBLY_SEQUENCE for reference in step.references]
    missing = sorted({reference for reference in every_reference if housing_reference(reference, pcb_from_step) not in bodies_by_reference})
    report.record(not missing, "assembly order", "every part of the assembly order is in the assembly", "all present" if not missing else "missing: " + ", ".join(missing))

    placed = bodies(contract.ASSEMBLY_BASE)
    for number, step in enumerate(contract.ASSEMBLY_SEQUENCE, start=1):
        moving = [body for body in bodies(step.references) if body not in placed]
        if pcb_from_step and "PCB" in step.references:
            # Every component of the board STEP moves with the PCB, the passives included.
            moving += [body for body in board_step_bodies(bodies_by_reference) if body not in moving]
        if "BC1" in step.references:
            # The cover hooks in at the front and swings up; check_cover_swing follows that path.
            report.record(True, "assembly order", f"step {number}: {step.action}", "hooked in and swung up, see the battery cover path")
            placed += moving
            continue
        hits = sweep(moving, placed, step.removal_direction, step.distance)
        report.record(not hits, "assembly order", f"step {number}: {step.action}", "free path" if not hits else "blocked: " + "; ".join(hits))
        placed += moving


def check_paths(report: Report, bodies_by_reference: dict[str, Body], pcb_from_step: bool) -> None:
    def group(references):
        return [bodies_by_reference[reference] for reference in references if reference in bodies_by_reference]


    # Only the plug moves; the header and its pads stay on the PCB. The plug comes from the contract
    # envelope, so the path is checked with a board STEP as well.
    plug_region = parts.box(-1, 130, -30, 30, -1, contract.PCB_BOTTOM_Z - contract.CELL_BAY_PART_PROTRUSION_MAXIMUM)
    plug = Part("J3~plug", "Cell plug PHR-2 in the header envelope", contract.cell_connector() & plug_region, printed=False)
    bodies_by_reference = dict(bodies_by_reference, **{"J3~plug": Body(plug)})
    paths = [
        ("cell out through the cover opening, the cutoff and its sleeved joints with it", ["BT1", "CUT1", "CUT1-JOINTS"], ["HSG-B", "HSG-T", "AD1", "J3", "PCB"], (0, 0, -1), 16.0),
        ("cell plug pulled down", ["J3~plug"], ["HSG-B", "BT1"], (0, 0, -1), 10.0),
    ]
    for label, moving_references, static_references, direction, distance in paths:
        absent = [reference for reference in moving_references if reference not in bodies_by_reference]
        if absent:
            report.record(False, "assembly path", label, "missing from the assembly: " + ", ".join(absent))
            continue
        moving = group(moving_references)
        static = [body for body in group(static_references) if body.reference not in moving_references]
        if pcb_from_step and "PCB" in static_references:
            static += [body for body in board_step_bodies(bodies_by_reference) if body not in static]
        hits = sweep(moving, static, direction, distance)
        report.record(not hits, "assembly path", label, "free" if not hits else "blocked: " + "; ".join(hits))


COVER_SWING_DEGREES = 10.0
COVER_SLIDE = 3.0


def check_cover_swing(report: Report, cover: Body, bottom_shell: Body, by_reference: dict[str, Part]) -> None:
    """Removal of the cover: the rear swings down about the lower front edge, then the cover slides back off
    its hooks. It stays free of the bottom shell, and its pocket keeps the printed-wall allowance and 0.1 to
    the cutoff, its joints and the wires on the cell over the whole path, wherever they sit."""
    pivot = (contract.COVER[1] + parts.COVER_TAB_FOOT, 0.0, 0.0)

    direction = (-math.cos(math.radians(COVER_SWING_DEGREES)), 0.0, -math.sin(math.radians(COVER_SWING_DEGREES)))

    def path():
        for angle in np.arange(0.25, COVER_SWING_DEGREES + 0.01, 0.25):
            yield f"{angle:.2f}°", float(angle), 0.0
        for step in np.arange(SWEEP_STEP, COVER_SLIDE + 0.01, SWEEP_STEP):
            yield f"{COVER_SWING_DEGREES:.0f}° and {step:.2f} back", COVER_SWING_DEGREES, float(step)

    def swung(angle: float, step: float) -> manifold3d.Manifold:
        moved = cover.manifold.translate((-pivot[0], 0, -pivot[2])).rotate((0.0, -angle, 0.0)).translate(pivot)
        return moved.translate(tuple(step * component for component in direction))

    def swung_solid(angle: float, step: float) -> Solid:
        moved = cover.part.solid.translate((-pivot[0], 0, -pivot[2])).rotate(Axis.Y, -angle).translate(pivot)
        return moved.translate(tuple(step * component for component in direction))

    on_cell = contract.cell_cutoff(largest=True) + by_reference["CUT1-JOINTS"].solid + contract.cutoff_wires(to_slack=False)
    cell = by_reference["BT1"].solid
    offsets = cutoff_offsets()
    obstacles = [to_manifold(to_mesh(shifted(on_cell, offset))) for offset in offsets]
    cells = [to_manifold(to_mesh(shifted(cell, offset))) for offset in offsets]
    required = contract.PRINTED_PLANE_TOLERANCE + contract.CUTOFF_POCKET_FREE
    shell_overlap = 0.0
    screened = []
    for where, angle, step in path():
        moved = swung(angle, step)
        shell_overlap = max(shell_overlap, overlap_volume(moved, bottom_shell.manifold))
        for cell_body in cells:
            shell_overlap = max(shell_overlap, overlap_volume(moved, cell_body))
        for offset, obstacle in zip(offsets, obstacles):
            screened.append((moved.min_gap(obstacle, 2.0), where, angle, step, offset))
    # The meshes find the closest positions; OCCT measures those exactly.
    smallest = (math.inf, "", "")
    for _, where, angle, step, offset in sorted(screened)[:5]:
        gap = clearance(swung_solid(angle, step), shifted(on_cell, offset), exact_within=5.0)
        if gap < smallest[0]:
            smallest = (gap, where, f"({offset[0]:+.2f}, {offset[1]:+.2f})")
    report.record(
        shell_overlap <= INTERFERENCE_TOLERANCE,
        "assembly path",
        f"battery cover out: rear swung down {COVER_SWING_DEGREES:.0f}° about the hook edge, then slid {COVER_SLIDE:.0f} mm back, free of the bottom shell and the cell",
        f"largest overlap {shell_overlap:.3f} mm³",
    )
    report.record(
        smallest[0] >= required - 1e-6,
        "assembly path",
        "battery cover out and in: its pocket keeps the printed-wall allowance and 0.1 to the cutoff, its joints and wires over the whole path, wherever they sit",
        f"smallest gap {smallest[0]:.3f} mm at {smallest[1]}, cutoff at {smallest[2]} (≥ {required:.2f})",
    )


COVER_HOOK_OVERLAP_MINIMUM = 0.2  # mm, half the 0.4 nozzle's line at the hook's tip still bears on the lip
CONTACT_VOLUME = 1e-3  # mm³, overlap of two meshes that counts as contact


def rear_travel(cover: manifold3d.Manifold, obstacles: list[manifold3d.Manifold], limit: float = 1.0) -> float:
    """How far the cover moves towards the rear before it meets one of the obstacles."""
    low, high = 0.0, limit
    for _ in range(14):
        middle = (low + high) / 2
        moved = cover.translate((-middle, 0.0, 0.0))
        if any(overlap_volume(moved, obstacle) > CONTACT_VOLUME for obstacle in obstacles):
            high = middle
        else:
            low = middle
    return low


def check_cover_retention(report: Report, cover: Body, bottom_shell: Body, by_reference: dict[str, Part]) -> None:
    """The hooks hold the cover front: with the cover at its rear stop and the hook tip and the lip tip each
    printed one plane tolerance short, the hook still lies over the bottom wall's lip."""
    front_x = contract.COVER[1]
    ring_thickness = parts.COVER_CAPTIVE_RING[1]
    # The screw's shank in the cover's clearance hole; at the captive ring the thread cuts its own way.
    shank = by_reference["SCR-BC"].solid & parts.box(-10, 20, -30, 0, contract.COVER_HEAD_SEAT_Z + 0.05, contract.CELL_SEAT_Z - ring_thickness - 0.05)
    feet_stop = rear_travel(cover.manifold, [bottom_shell.manifold])
    screw_stop = rear_travel(cover.manifold, [to_manifold(to_mesh(shank))])
    travel = min(feet_stop, screw_stop)
    overlaps = []
    for side in (1, -1):
        y_min, y_max = sorted((side * parts.COVER_TAB_Y[0], side * parts.COVER_TAB_Y[1]))
        tip_x = (cover.part.solid & parts.box(front_x, front_x + 5.0, y_min, y_max, -1.0, contract.WALL_BOTTOM + 1.0)).bounding_box().max.X
        underside_z = (cover.part.solid & parts.box(tip_x - 0.05, tip_x + 1.0, y_min, y_max, -1.0, contract.WALL_BOTTOM + 1.0)).bounding_box().min.Z
        lip_x = (bottom_shell.part.solid & parts.box(front_x, tip_x + 1.0, y_min, y_max, -1.0, underside_z)).bounding_box().min.X
        overlaps.append(tip_x - lip_x)
    release = min(overlaps)
    held = release - travel - 2 * contract.PRINTED_PLANE_TOLERANCE
    report.record(
        held >= COVER_HOOK_OVERLAP_MINIMUM - 1e-6,
        "assembly path",
        f"battery cover hooks over the bottom wall's lip, the cover at its rear stop, hook and lip tips each {contract.PRINTED_PLANE_TOLERANCE:.2f} short",
        f"{held:.2f} mm over the lip; released after {release:.2f} of rearward travel, rear stop at {travel:.2f} (≥ {COVER_HOOK_OVERLAP_MINIMUM:.2f})",
    )
    # Worst case: each rear stop also at its limits. The feet's front faces and the notch ends are printed
    # faces; the screw stop adds the printed clearance hole, the printed insert hole and the insert in its hole.
    plane = contract.PRINTED_PLANE_TOLERANCE
    worst_feet = feet_stop + 2 * plane
    worst_screw = screw_stop + 2 * plane + INSERT_SEATING_TOLERANCE
    worst = release - min(worst_feet, worst_screw) - 2 * plane
    report.record(
        worst > 0.0,
        "assembly path",
        "battery cover hooks over the lip at the worst case: hook and lip tips, both faces of the feet stop, the clearance hole, the insert hole and the insert's seat at their limits",
        f"{worst:.2f} mm over the lip; rear stop at {min(worst_feet, worst_screw):.2f}: feet {feet_stop:.2f} + 2 × {plane:.2f}, screw {screw_stop:.2f} + 2 × {plane:.2f} + {INSERT_SEATING_TOLERANCE:.2f} (> 0)",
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


# Plugs in the rear openings

# USB Type-C Cable and Connector Specification R2.5, Figure 3-3: overmould 12.85 × 7.0 maximum.
# GCT USB4105 drawing: the overmould front stays 1.85 or more in front of the receptacle face.
# Figure 3-82 of the specification recommends 0.05 between the overmould and the product surface.
USB_OVERMOULD = (12.85, 7.0)
USB_OVERMOULD_TO_RECEPTACLE = 1.85
PLUG_CLEARANCE = 0.05
JACK_PLUG_BODY_DIAMETERS = (6.0, 8.0, 9.5)  # straight plug bodies whose shoulder seats on the jack nose


def check_plugs(report: Report, by_reference: dict[str, Part]) -> None:
    housing = Compound([by_reference["HSG-T"].solid, by_reference["HSG-B"].solid])
    usb_face = by_reference["J2"].solid.bounding_box().min.X
    width, height = USB_OVERMOULD
    usb_axis_z = contract.PCB_TOP_Z + 1.73
    overmould_front = usb_face - USB_OVERMOULD_TO_RECEPTACLE
    overmould = parts.box(overmould_front - 30, overmould_front, contract.USB_AXIS_Y - width / 2, contract.USB_AXIS_Y + width / 2, usb_axis_z - height / 2, usb_axis_z + height / 2)
    distance = overmould.distance_to(housing)
    report.record(
        distance >= PLUG_CLEARANCE - 1e-3,
        "plugs",
        f"USB-C plug fully mated: {width} × {height} overmould {USB_OVERMOULD_TO_RECEPTACLE} in front of the receptacle face",
        f"receptacle face at x {usb_face:.2f}, overmould front at x {overmould_front:.2f}, {distance:.2f} mm to the housing (≥ {PLUG_CLEARANCE})",
    )
    nose = by_reference.get("J1-NOSE", by_reference["J1"]).solid.bounding_box().min.X
    jack_y, jack_z = contract.JACK_AXIS
    for diameter in JACK_PLUG_BODY_DIAMETERS:
        plug_body = parts.cylinder_x(jack_y, jack_z, diameter, nose - 30, nose)
        distance = plug_body.distance_to(housing)
        to_usb = plug_body.distance_to(overmould)
        report.record(
            distance >= PLUG_CLEARANCE - 1e-3 and to_usb > 0.0,
            "plugs",
            f"3.5 mm plug fully inserted: Ø{diameter} body on the jack nose, USB-C plug mated beside it",
            f"nose face at x {nose:.2f}, {distance:.2f} mm to the housing (≥ {PLUG_CLEARANCE}), {to_usb:.2f} mm to the USB-C overmould",
        )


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


PLATE_CONTACT_HEIGHT = 0.01  # a face whose lowest edge is this close to the plate stands on it
ROUND_ON_PLATE_RADIUS = 4.5  # largest round that rests on the plate: the Ø9.0 adapter column printed lying
PLATE_EDGE_HEIGHT = ROUND_ON_PLATE_RADIUS * (1 - math.cos(math.radians(45)))  # where such a round gets steeper than 45°
PLATE_EDGE_REACH = ROUND_ON_PLATE_RADIUS + 0.5  # horizontal distance from such a face to the plate contact of its round
CARRIER_PROBE_DEPTH = 0.1  # below a ceiling, where the walls that carry it are probed


@dataclass
class Overhang:
    area: float
    centre: np.ndarray
    angle: float  # from vertical; 90 is a flat ceiling
    span: float  # smaller side of the region's plan bounding box
    length: float  # larger side of the region's plan bounding box
    width: float  # mean width, twice the area over the boundary length
    supported: bool  # a designed support or a lower face lies just below
    floating: bool  # low sloped faces whose edge does not reach the plate: the part starts in the air
    carried: bool  # material lies on both sides of the region, at most a bridge span apart


def plate_edge_faces(mesh: trimesh.Trimesh, candidates: np.ndarray) -> np.ndarray:
    """Marks the candidates that belong to a round or an outer edge fillet resting on the plate.

    Such a face lies below PLATE_EDGE_HEIGHT, and the part reaches the plate within
    PLATE_EDGE_REACH inward of it, inward meaning against the face's horizontal normal.
    """
    centres = mesh.triangles_center[candidates]
    horizontal = mesh.face_normals[candidates, :2]
    length = np.linalg.norm(horizontal, axis=1)
    sloped = length > 0.2
    inward = np.zeros_like(horizontal)
    inward[sloped] = -horizontal[sloped] / length[sloped, None]
    reaches = np.zeros(len(candidates), dtype=bool)
    for distance in np.arange(0.25, PLATE_EDGE_REACH + 0.01, 0.25):
        pending = sloped & ~reaches
        if not pending.any():
            break
        probe = np.column_stack([centres[pending, :2] + inward[pending] * distance, np.full(int(pending.sum()), 0.05)])
        reaches[pending] = mesh.contains(probe)
    return sloped & reaches


def carried_on_both_sides(mesh: trimesh.Trimesh, component: np.ndarray, span_limit: float) -> bool:
    """True when, just below most faces of the region, the part lies on both sides of it.

    The probe runs along the principal plan directions of the region and along x and y; one has to find
    material in both senses, at most ``span_limit`` apart. A ceiling over a slot or a hole and a
    bridge between two walls pass; a ledge that hangs off one wall into open space does not.
    """
    centres = mesh.triangles_center[component]
    plan = centres[:, :2] - centres[:, :2].mean(axis=0)
    if len(component) >= 2 and np.ptp(plan, axis=0).max() > 1e-6:
        _, _, axes = np.linalg.svd(plan, full_matrices=False)
        long_axis = axes[0]
    else:
        long_axis = np.array([1.0, 0.0])
    # The principal axes of a few large facets can lie askew, so the plan axes are probed as well.
    directions = [np.array([long_axis[0], long_axis[1], 0.0]), np.array([-long_axis[1], long_axis[0], 0.0]), np.array([1.0, 0.0, 0.0]), np.array([0.0, 1.0, 0.0])]
    picks = np.linspace(0, len(component) - 1, min(len(component), 24)).astype(int)
    depth = np.minimum(CARRIER_PROBE_DEPTH, centres[picks, 2] / 2)
    samples = centres[picks] - np.column_stack([np.zeros(len(picks)), np.zeros(len(picks)), depth])
    carried = np.zeros(len(samples), dtype=bool)
    for axis in directions:
        span = np.zeros(len(samples))
        for direction in (axis, -axis):
            locations, ray_index, _ = mesh.ray.intersects_location(samples, np.tile(direction, (len(samples), 1)), multiple_hits=False)
            distances = np.full(len(samples), np.inf)
            if len(ray_index):
                distances[ray_index] = np.linalg.norm(locations - samples[ray_index], axis=1)
            span += distances
        carried |= span <= span_limit
    return bool(np.mean(carried) >= 0.7) or anchored_at_both_ends(mesh, component, long_axis, span_limit)


def anchored_at_both_ends(mesh: trimesh.Trimesh, component: np.ndarray, long_axis: np.ndarray, span_limit: float) -> bool:
    """True when the region is at most ``span_limit`` long and the part continues just beyond both of its ends.

    This finds a short bridge that follows a curved wall, where straight probes leave the part.
    """
    corners = mesh.triangles[component].reshape(-1, 3)
    projection = corners[:, :2] @ long_axis
    if projection.max() - projection.min() > span_limit:
        return False
    across = np.array([-long_axis[1], long_axis[0]])
    for index, sense in ((int(np.argmin(projection)), -1.0), (int(np.argmax(projection)), 1.0)):
        probes = []
        for offset in (0.0, 0.3, -0.3):
            point = corners[index].copy()
            point[:2] += sense * 0.4 * long_axis + offset * across
            point[2] -= min(CARRIER_PROBE_DEPTH, point[2] / 2)
            probes.append(point)
        if not mesh.contains(np.array(probes)).any():
            return False
    return True


def overhang_regions(mesh: trimesh.Trimesh, limit_degrees: float) -> list[Overhang]:
    """Downward faces steeper than the limit, apart from the faces that rest on the plate.

    A face rests on the plate when it lies on it, or when it is the foot of an outer edge fillet
    whose edge reaches the plate. A sloped face that low which does not reach the plate marks
    material that starts in the air, as over an opening that another part closes.
    """
    threshold = -math.cos(math.radians(90 - limit_degrees)) - 0.02  # facets of an exact 45° face stay below
    normals = mesh.face_normals
    centres = mesh.triangles_center
    downward = np.where(normals[:, 2] < threshold)[0]
    highest = mesh.triangles[downward, :, 2].max(axis=1)
    lowest = mesh.triangles[downward, :, 2].min(axis=1)
    on_plate = (lowest <= PLATE_CONTACT_HEIGHT) & (highest <= PLATE_EDGE_HEIGHT)
    low = np.where(~on_plate & (highest <= PLATE_EDGE_HEIGHT))[0]
    edge_foot = np.zeros(len(downward), dtype=bool)
    edge_foot[low] = plate_edge_faces(mesh, downward[low])
    low_sloped = np.zeros(len(downward), dtype=bool)
    low_sloped[low] = np.linalg.norm(normals[downward[low], :2], axis=1) > 0.2
    flagged = downward[~on_plate & ~edge_foot]
    floating_faces = set(downward[low_sloped & ~edge_foot].tolist())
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
        floating = sum(face in floating_faces for face in component.tolist()) > len(component) / 2
        carried = carried_on_both_sides(mesh, component, BRIDGE_SPAN_MAXIMUM)
        regions.append(Overhang(area, centre, 90 - angle, float(min(extent[0], extent[1])), float(max(extent[0], extent[1])), float(width), supported, floating, carried))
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
            f"{region.angle:.0f}°, width {region.width:.1f} mm" + (f" ({verdict})" if verdict else " (open: starts in the air above the plate)" if region.floating else " (open)")
            for region, verdict in zip(overhangs, verdicts)
        ]
        shown = [text for text, verdict in zip(described, verdicts) if not verdict] or described[:8]
        shown += [text for text in described if text not in shown][: max(0, 8 - len(shown))]
        hidden = len(described) - len(shown)
        detail = "none" if not overhangs else "; ".join(shown) + (f"; {hidden} more accepted" if hidden else "")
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
    if reference == "TST1" and 0.15 < x < 2.8 and math.hypot(y - contract.JACK_AXIS[0], z - contract.JACK_AXIS[1]) < 2.6:
        return "jack nose stand-in, Ø5.0 around the Ø3.6 plug opening like the SJ-3524-SMT nose"
    if reference == "PAD1":
        return "elastomer pad printed flat, 1.0 = five 0.2 layers"
    if reference == "HSG-B":
        if abs(y) > parts.LEDGE_INNER_Y - 0.5 and z < contract.WALL_BOTTOM + 0.3:
            return "edge of the bottom-wall strip along the R3 outer edge beside the battery cover"
        if contract.COVER[1] - 0.5 < x < contract.COVER[1] + parts.COVER_TAB_REACH + 1.0 and z < contract.WALL_BOTTOM + 0.5:
            return "lip of the bottom wall under a hook of the battery cover, printed on the plate"
    if reference in ("BC1", "FIX3"):  # the validation cover is the battery cover with its wire exit and groove
        at_outer_edge = x < contract.COVER[0] + 0.6 or abs(y) > contract.COVER[3] - 0.6
        if at_outer_edge and z > contract.CELL_SEAT_Z - 0.4 and volume < 0.5:
            return "taper where the flat inner face meets the R3 round of the outer edge"
        in_hook = x > contract.COVER[1] + parts.COVER_TAB_FOOT and parts.COVER_TAB_Y[0] - 0.3 < abs(y) < parts.COVER_TAB_Y[1] + 0.3
        if in_hook and z > parts.COVER_TAB_UNDERSIDE_Z - 0.2 and thickness >= 0.45:
            return "hook of a front tab, 0.8 thick: the first four layers on the plate"
    return ""


BRIDGE_SPAN_MAXIMUM = 12.0  # mm, PETG bridges this far without sagging into the part
SHORT_CEILING_WIDTH = 2.0  # mm, a ceiling this narrow prints from both of its edges
ONE_SIDED_LEDGE_WIDTH = 0.5  # mm, about one extrusion width, which the perimeter below still carries


def overhang_verdict(reference: str, region: Overhang) -> str:
    """Reason an overhang prints without slicer support; empty when it needs one."""
    if region.floating:
        # The region ends where its faces reach the plate, so its length is the span between two plate contacts.
        return f"starts above the plate between plate contacts {region.length:.1f} mm apart" if region.length <= BRIDGE_SPAN_MAXIMUM else ""
    if region.supported:
        return "designed support below"
    if region.carried and region.width <= SHORT_CEILING_WIDTH:
        return "narrow ceiling carried on both sides"
    if region.width <= ONE_SIDED_LEDGE_WIDTH:
        return "ledge of one extrusion width"
    if region.carried and region.angle >= 80 and region.span <= BRIDGE_SPAN_MAXIMUM:
        return "bridge"
    low = region.centre[2] < 1.0 + PLATE_EDGE_HEIGHT
    if reference in ("HSG-T", "TST2") and low and 15 < region.span < 21:
        return "thumb dish floor, Ø18.4 bridge 0.8 above the plate"
    return ""


def board_step(path: Path | None) -> Path | None:
    """The board STEP, copied out of the release archive to a file of its own name in a private
    temporary folder. A member name that is absolute, names a drive or climbs out of the archive
    is refused."""
    if path is None or path.suffix.lower() != ".zip":
        return path
    with zipfile.ZipFile(path) as archive:
        members = [member for member in archive.infolist() if member.filename.lower().endswith((".step", ".stp"))]
        if len(members) != 1:
            raise ValueError(f"{path} holds {len(members)} STEP files, expected one")
        member = members[0]
        name = PurePosixPath(member.filename.replace("\\", "/"))
        if name.is_absolute() or ".." in name.parts or ":" in member.filename:
            raise ValueError(f"{path}: unsafe member name {member.filename!r}")
        target = Path(tempfile.mkdtemp(prefix="board-step-")) / "board.step"
        with archive.open(member) as source, target.open("wb") as destination:
            shutil.copyfileobj(source, destination)
    return target


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pcb-step", type=Path, help="board STEP in PCB coordinates (u, v, board bottom at z 0)")
    parser.add_argument("--report", type=Path, help="write the results as Markdown")
    parser.add_argument("--quick", action="store_true", help="skip the wall-thickness voxel analysis")
    arguments = parser.parse_args()

    designed, purchased = assembly.assembly(board_step(arguments.pcb_step))
    every_part = designed + purchased
    by_reference = {part.reference: part for part in every_part}
    print(f"meshing {len(every_part)} parts", flush=True)
    bodies = [Body(part) for part in every_part]
    bodies_by_reference = {body.reference: body for body in bodies}
    report = Report()

    check_interference(report, bodies)
    check_clearances(report, by_reference, arguments.pcb_step is not None)
    check_board_tolerance(report, by_reference, arguments.pcb_step is not None)
    check_through_hole(report)
    check_split_gap(report, by_reference)
    check_board_stack(report, bodies_by_reference, derived_solids(by_reference, arguments.pcb_step is not None), arguments.pcb_step is not None)
    check_support_pad(report, by_reference["PAD1"])
    check_cell_ntc(report, by_reference)
    check_gap_filler(report, by_reference)
    check_cell_cutoff(report, by_reference)
    check_cutoff_insulation(report, by_reference)
    check_sound_hole(report, by_reference)
    check_filter_positions(report, by_reference["KNOB1"], by_reference["HSG-T"], by_reference.get("DSP1"))
    check_display(report, by_reference, arguments.pcb_step is not None)
    check_wheels(report, by_reference, arguments.pcb_step is not None)
    fixtures = parts.fixture_parts()
    check_assembly_nest(report, fixtures[0], bodies_by_reference)
    check_assembly_order(report, bodies_by_reference, arguments.pcb_step is not None)
    check_paths(report, bodies_by_reference, arguments.pcb_step is not None)
    check_cover_swing(report, bodies_by_reference["BC1"], bodies_by_reference["HSG-B"], by_reference)
    check_cover_retention(report, bodies_by_reference["BC1"], bodies_by_reference["HSG-B"], by_reference)
    check_validation_wiring(report, bodies_by_reference, fixtures[2])
    check_acoustic_channel(report, by_reference["AD1"], by_reference["GASKET1"])
    check_plugs(report, by_reference)
    if arguments.pcb_step is None:
        copper_radii, copper_source = requirement_copper_radii(), "interface requirement"
    else:
        gerber_folder = arguments.pcb_step.parent / "gerber"
        if gerber_folder.is_dir():
            try:
                copper_radii, copper_source = released_copper_radii(gerber_folder), f"Gerber files of {gerber_folder.parent.name}"
            except (FileNotFoundError, ValueError) as error:
                copper_radii, copper_source = None, f"copper unknown: {error}"
        else:
            copper_radii, copper_source = None, f"no Gerber folder beside {arguments.pcb_step.name}, copper unknown"
    check_patient_insulation(report, by_reference, copper_radii, copper_source)
    tests = parts.test_section_parts(by_reference["HSG-T"].solid, by_reference["HSG-B"].solid, by_reference["BC1"].solid)
    check_printability(report, [part for part in designed + fixtures + tests if part.printed], arguments.quick)

    print(f"\n{len(report.results) - report.failed} of {len(report.results)} checks passed")
    if arguments.report:
        source = f"board STEP `{arguments.pcb_step.name}`" if arguments.pcb_step else "contract envelope"
        arguments.report.write_text(report.markdown(source), encoding="utf-8", newline="\n")
    return 1 if report.failed else 0


if __name__ == "__main__":
    sys.exit(main())
