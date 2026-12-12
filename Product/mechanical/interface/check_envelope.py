"""Geometry checks of the interface envelope model.

Checks interference between all bodies, the containment of the inner parts, the wheel
protrusion, the main clearances, the cell bay under the PCB, the antenna clearance, the screw
engagement, the assembly order of electromechanical-interface.md section 12 and the cover and plug
removal paths. Prints one line per check and exits with 1 if any check fails.

    python check_envelope.py
"""

from __future__ import annotations

import itertools
import math
import sys
from collections.abc import Iterable

from build123d import Pos

import envelope_model as model

INTERFERENCE_TOLERANCE = 1e-3  # mm³
SWEEP_STEP = 0.5  # mm, smaller than the thinnest wall a part could pass through between two steps

# Housing bodies that are printed as one piece with a shell. They touch or overlap that shell and
# each other by design; every other pair of housing bodies is checked like any other pair.
ONE_PIECE_BODIES = {
    "HSG-T": ("PIN-W1", "PIN-W2") + tuple(f"BOSS-T-{hole}" for hole in model.MOUNTING_HOLES),
    "HSG-B": ("BOSS-BC", "BOSS-AD1", "BOSS-AD2") + tuple(f"BOSS-B-{hole}" for hole in model.MOUNTING_HOLES),
}

# Screw, insert and the thread length the screw must engage
SCREW_ENGAGEMENTS = (
    [(f"SCR-{hole}", f"INS-{hole}", 4.5) for hole in model.MOUNTING_HOLES]
    + [("SCR-BC", "INS-BC", 4.5)]
    + [(f"SCR-AD{index}", f"INS-AD{index}", model.ADAPTER_INSERT_LENGTH) for index in (1, 2)]
)

Result = tuple[bool, str, str]


def volume(solid) -> float:
    try:
        return abs(solid.volume)
    except Exception:
        return 0.0


def boxes_overlap(first, second) -> bool:
    """Axis-aligned bounding boxes share volume or touch; also true when one box contains the other."""
    a, b = first.bounding_box(), second.bounding_box()
    return (
        a.min.X <= b.max.X and b.min.X <= a.max.X
        and a.min.Y <= b.max.Y and b.min.Y <= a.max.Y
        and a.min.Z <= b.max.Z and b.min.Z <= a.max.Z
    )


def one_piece(first: str, second: str) -> bool:
    for shell, bodies in ONE_PIECE_BODIES.items():
        members = (shell,) + bodies
        if first in members and second in members:
            return True
    return False


def overlap_allowed(first: model.Part, second: model.Part) -> bool:
    """Pairs that overlap by design: one printed piece, a part in or on its mating part (shared tag), or an
    adapter insert, modelled at its knurl diameter, melted into the bottom shell around its hole."""
    if first.category == "housing" and second.category == "housing":
        return one_piece(first.reference, second.reference)
    references = {first.reference, second.reference}
    if references in ({"HSG-B", "INS-AD1"}, {"HSG-B", "INS-AD2"}):
        return True
    return bool(first.tags & second.tags)


def sweep(moving: list[model.Part], placed: list[model.Part], direction: tuple[float, float, float], distance: float) -> list[str]:
    """Moves the parts from their assembled position along ``direction`` and lists every contact."""
    length = math.sqrt(sum(component * component for component in direction))
    unit = [component / length for component in direction]
    hits: dict[str, float] = {}
    for step in range(1, int(math.ceil(distance / SWEEP_STEP)) + 1):
        offset = [component * step * SWEEP_STEP for component in unit]
        for mover in moving:
            moved = Pos(*offset) * mover.solid
            for blocker in placed:
                if overlap_allowed(mover, blocker) or not boxes_overlap(moved, blocker.solid):
                    continue
                overlap = volume(moved & blocker.solid)
                if overlap > INTERFERENCE_TOLERANCE:
                    key = f"{mover.reference}×{blocker.reference}"
                    hits[key] = max(hits.get(key, 0.0), overlap)
    return [f"{key} {overlap:.2f} mm³" for key, overlap in hits.items()]


def check_interference(parts: list[model.Part], only: Iterable[str] | None = None) -> list[Result]:
    """Every pair of bodies, housing pairs included; ``only`` limits the pairs to these references."""
    selected = set(only) if only is not None else None
    solid_parts = [part for part in parts if part.category != "keepout"]
    clashes = []
    for first, second in itertools.combinations(solid_parts, 2):
        if selected is not None and first.reference not in selected and second.reference not in selected:
            continue
        if overlap_allowed(first, second):
            continue
        if not boxes_overlap(first.solid, second.solid):
            continue
        overlap = volume(first.solid & second.solid)
        if overlap > INTERFERENCE_TOLERANCE:
            clashes.append(f"{first.reference}×{second.reference} {overlap:.3f} mm³")
    return [(not clashes, "interference between bodies", "none" if not clashes else "; ".join(clashes))]


def check_containment(parts: list[model.Part]) -> list[Result]:
    escaped = []
    for part in parts:
        if part.category != "component" or part.protrudes:
            continue
        bounding = part.solid.bounding_box()
        if (
            bounding.min.X < 0
            or bounding.max.X > model.BODY_LENGTH
            or abs(bounding.min.Y) > model.BODY_WIDTH / 2
            or abs(bounding.max.Y) > model.BODY_WIDTH / 2
            or bounding.min.Z < 0
            or bounding.max.Z > model.BODY_HEIGHT
        ):
            escaped.append(part.reference)
    results = [(not escaped, "inner parts inside the envelope", "all inside" if not escaped else ", ".join(escaped))]
    too_tall = [
        f"{part.reference} {part.solid.bounding_box().max.Z:.2f}"
        for part in parts
        if part.side == "top" and not part.protrudes and part.solid.bounding_box().max.Z > model.INNER_Z_MAX
    ]
    results.append((not too_tall, "top-side parts below the top wall (z 25.0)", "ok" if not too_tall else ", ".join(too_tall)))
    return results


def check_wheels(by_reference: dict[str, model.Part]) -> list[Result]:
    results = []
    for reference, side in (("W1", 1), ("W2", -1)):
        bounding = by_reference[reference].solid.bounding_box()
        outer_extent = bounding.max.Y if side > 0 else -bounding.min.Y
        protrusion = outer_extent - model.BODY_WIDTH / 2
        top_gap = by_reference[reference].solid.distance_to(by_reference["HSG-T"].solid)
        results.append(
            (
                1.0 <= protrusion <= 3.0 and top_gap >= 0.3,
                f"{reference} protrusion and slot clearance",
                f"rim {protrusion:.2f} mm beyond the side wall, {top_gap:.2f} mm to the top shell",
            )
        )
    return results


MINIMUM_CLEARANCES = [
    ("W1", "E1", 0.3, "wheel above its encoder"),
    ("W2", "E2", 0.3, "wheel above its encoder"),
    ("W1", "U1", 0.5, "wheel to module"),
    ("W1", "BOSS-T-H4", 0.5, "wheel to front top boss"),
    ("W2", "BOSS-T-H5", 0.5, "wheel to front top boss"),
    ("W1", "BOSS-T-H2", 0.5, "wheel to middle top boss"),
    ("W1", "SW1", 0.5, "wheel to Start/Stop switch"),
    ("CAP1", "HSG-T", 0.2, "button cap to top shell"),
    ("KNOB1", "HSG-T", 0.2, "knob extender to top shell"),
    ("KNOB1", "SW2", 0.3, "knob extender above the filter switch body"),
    ("LP1", "D1", 0.3, "status light pipe above its LED"),
    ("LP2", "D2", 0.3, "charge light pipe in front of its LED"),
    ("LP2", "PCB", 0.2, "charge light pipe in the PCB notch"),
    ("LP2", "J3", 0.3, "charge light pipe above the cell connector"),
    ("W1", "HSG-B", 0.3, "wheel above the bottom-shell tongue"),
    ("W2", "HSG-B", 0.3, "wheel above the bottom-shell tongue"),
    ("J1-NOSE", "HSG-T", 0.15, "jack nose in the rear notch"),
    ("J1-NOSE", "HSG-B", 0.15, "jack nose above the bottom-shell tongue"),
    ("J2", "HSG-T", 0.3, "USB-C shell to the rear wall"),
    ("J3", "J2-STAKES", 0.3, "cell connector pads to the USB-C stake pads"),
    ("J3", "BOSS-BC", 0.2, "cell connector to the cover-screw boss"),
    ("J3", "BOSS-B-H1", 0.5, "cell connector to rear bottom boss"),
    ("BT1", "J3", 0.3, "cell to connector"),
    ("BT1", "HSG-B", 0.2, "cell to bulkhead and walls"),
    ("CP1", "HSG-B", 0.8, "chestpiece below the housing"),
    ("CP1", "AD1", 0.3, "chestpiece head to adapter neck"),
    ("SW1-LEADS", "BOSS-AD1", 0.5, "Start/Stop leads to the adapter insert boss"),
    ("U1", "BOSS-T-H4", 0.5, "module to front top boss"),
    ("J2", "BOSS-T-H1", 0.3, "USB-C to rear top boss"),
    ("PCB", "HSG-T", 0.2, "PCB outline to housing walls"),
    ("AD1", "BOSS-B-H2", 0.5, "adapter to middle bottom boss"),
]


def check_clearances(by_reference: dict[str, model.Part], pairs=MINIMUM_CLEARANCES) -> list[Result]:
    results = []
    for first, second, minimum, label in pairs:
        distance = by_reference[first].solid.distance_to(by_reference[second].solid)
        results.append((distance >= minimum - 1e-6, f"clearance {label}", f"{first}–{second} {distance:.2f} mm (≥ {minimum})"))
    return results


def check_cell_bay(parts: list[model.Part]) -> list[Result]:
    """Nothing reaches below the PCB bottom over the cell bay, except the overheat switch U14 in its zone.

    U14 ends at most CELL_BAY_PART_PROTRUSION_MAXIMUM below the PCB bottom. The PCB bottom rests on the
    bottom-shell boss tops and the cell on the battery cover, so the gap to the cell after cycling
    depends on two printed heights and not on the PCB thickness.
    """
    pocket_x_min, pocket_x_max, pocket_y_min, pocket_y_max = model.CELL_POCKET
    under_pcb = model.box(pocket_x_min, pocket_x_max, pocket_y_min, pocket_y_max, model.CELL[5], model.PCB_BOTTOM_Z)
    tail_floor = model.PCB_BOTTOM_Z - model.CELL_BAY_PART_PROTRUSION_MAXIMUM
    candidates = [part for part in parts if part.category in ("component", "pcb") and part.reference != "BT1"]
    allowed_zones = {"U14": model.CELL_SENSOR_ZONE}
    intruding = []
    for part in candidates:
        inside = volume(part.solid & under_pcb)
        if inside <= INTERFERENCE_TOLERANCE:
            continue
        if part.reference in allowed_zones:
            allowed = volume(part.solid & under_pcb & model.box(*allowed_zones[part.reference], tail_floor, model.PCB_BOTTOM_Z))
        elif part.reference.startswith("DSPS"):
            head_floor = model.PCB_BOTTOM_Z - model.DISPLAY_SCREW[3]
            allowed = volume(part.solid & under_pcb & model.box(0, 130, -30, 30, head_floor, model.PCB_BOTTOM_Z))
        else:
            allowed = 0.0
        if inside - allowed > INTERFERENCE_TOLERANCE:
            intruding.append(f"{part.reference} {inside - allowed:.2f} mm³")
    results = [
        (
            not intruding,
            f"nothing below the PCB over the cell bay except U14 in its zone, down to z {tail_floor:.1f}, and the display screw heads, at most {model.DISPLAY_SCREW[3]}",
            "clear" if not intruding else "intruding: " + ", ".join(intruding),
        )
    ]
    # The cell after cycling may lie anywhere in its pocket; only the parts above the pocket count here,
    # the walls and parts beside it are covered by the clearance checks.
    swollen_cell = model.box(pocket_x_min, pocket_x_max, pocket_y_min, pocket_y_max, model.CELL[4], model.CELL_SWOLLEN_TOP_Z)
    above_pocket = model.box(pocket_x_min, pocket_x_max, pocket_y_min, pocket_y_max, model.CELL_SWOLLEN_TOP_Z, model.PCB_TOP_Z)
    gaps = []
    for part in candidates:
        portion = part.solid & above_pocket
        if volume(portion) > INTERFERENCE_TOLERANCE:
            gaps.append((swollen_cell.distance_to(portion), part.reference))
    nominal_gap, nearest_reference = min(gaps)
    worst_gap = nominal_gap - 2 * model.PRINTED_HEIGHT_TOLERANCE
    results.append(
        (
            worst_gap >= model.CELL_TO_BAY_PARTS_WORST_MINIMUM - 1e-3,
            "cell after cycling to the parts above its pocket",
            f"top z {model.CELL_SWOLLEN_TOP_Z:.1f}, nearest {nearest_reference} {nominal_gap:.2f} mm nominal, "
            f"{worst_gap:.2f} mm with ±{model.PRINTED_HEIGHT_TOLERANCE} on the boss height and on the cover (≥ {model.CELL_TO_BAY_PARTS_WORST_MINIMUM})",
        )
    )
    return results


def check_antenna(parts: list[model.Part], by_reference: dict[str, model.Part]) -> list[Result]:
    antenna_keepout = by_reference["KO-ANT"].solid
    metal_inside = [
        part.reference
        for part in parts
        if part.metal and part.reference != "U1" and volume(part.solid & antenna_keepout) > INTERFERENCE_TOLERANCE
    ]
    results = [(not metal_inside, "no metal in the antenna clearance", "clear" if not metal_inside else ", ".join(metal_inside))]
    antenna_area = model.box(model.PCB_X_MAX, model.MODULE_X[1], -9.0, 9.0, model.PCB_TOP_Z, model.PCB_TOP_Z + 0.8)
    chestpiece_distance = antenna_area.distance_to(by_reference["CP1"].solid)
    results.append((chestpiece_distance >= model.ANTENNA_CLEARANCE, "antenna to steel chestpiece", f"{chestpiece_distance:.2f} mm (≥ 15)"))
    antenna_over_board = volume(antenna_area & by_reference["PCB"].solid)
    results.append((antenna_over_board < INTERFERENCE_TOLERANCE, "antenna area beyond the PCB edge", f"overlap {antenna_over_board:.3f} mm³"))
    return results


def screw_engagement(screw: model.Part, insert: model.Part) -> float:
    """Length along z over which the screw shank lies inside the insert."""
    screw_box, insert_box = screw.solid.bounding_box(), insert.solid.bounding_box()
    return max(0.0, min(screw_box.max.Z, insert_box.max.Z) - max(screw_box.min.Z, insert_box.min.Z))


def check_fasteners(by_reference: dict[str, model.Part]) -> list[Result]:
    results = []
    for screw, insert, minimum in SCREW_ENGAGEMENTS:
        if screw not in by_reference or insert not in by_reference:
            results.append((False, f"thread engagement {screw}", f"{screw} or {insert} missing from the model"))
            continue
        engaged = screw_engagement(by_reference[screw], by_reference[insert])
        results.append((engaged >= minimum - 1e-6, f"thread engagement {screw}", f"{engaged:.2f} mm in {insert} (≥ {minimum})"))
    return results


def missing_references(by_reference: dict[str, model.Part]) -> list[str]:
    names = list(model.ASSEMBLY_BASE) + [reference for step in model.ASSEMBLY_SEQUENCE for reference in step.references]
    return [reference for reference in names if reference not in by_reference]


def check_assembly(by_reference: dict[str, model.Part]) -> list[Result]:
    missing = missing_references(by_reference)
    results = [(not missing, "assembly order names only modelled parts", "all modelled" if not missing else "missing: " + ", ".join(missing))]
    if missing:
        return results
    placed = [by_reference[reference] for reference in model.ASSEMBLY_BASE]
    for number, step in enumerate(model.ASSEMBLY_SEQUENCE, start=1):
        moving = [by_reference[reference] for reference in step.references]
        hits = sweep(moving, placed, step.removal_direction, step.distance)
        results.append((not hits, f"assembly step {number}: {step.action}", "free path" if not hits else "blocked: " + "; ".join(hits)))
        placed += moving
    return results


def check_removal_paths(parts: list[model.Part]) -> list[Result]:
    """With the battery cover off: the cell plug comes out downwards through the cover opening."""
    x_min, x_max, y_min, y_max = model.CELL_CONNECTOR_BODY
    plug_bottom = model.PCB_BOTTOM_Z - model.CELL_CONNECTOR_MATED_HEIGHT
    path = model.box(x_min, x_max, y_min, y_max, -1.0, plug_bottom)
    blockers = [
        part.reference
        for part in parts
        if part.category in ("housing", "component")
        and part.reference not in ("J3", "BC1", "CUP1", "SCR-BC")  # the cup is bonded into the cover and leaves with it
        and volume(part.solid & path) > INTERFERENCE_TOLERANCE
    ]
    results = [(not blockers, "cell plug out downwards", "free" if not blockers else "blocked by " + ", ".join(blockers))]
    # The display harness turns down from the module back to J4 through a zone free of PCB parts.
    _, board_bottom, _ = model.display_heights()
    rise = model.box(*model.DISPLAY_HARNESS_DROP, model.PCB_TOP_Z + 0.01, board_bottom)
    blockers = [
        part.reference
        for part in parts
        if part.reference in model.PCB_MOUNTED_PARTS and part.reference != "J4" and volume(part.solid & rise) > INTERFERENCE_TOLERANCE
    ]
    results.append((not blockers, "display harness drop free of PCB parts", "free" if not blockers else "blocked by " + ", ".join(blockers)))
    return results


def check_acoustic_hole(by_reference: dict[str, model.Part]) -> list[Result]:
    microphone = by_reference["MK1"].solid.bounding_box()
    hole_x, hole_y = model.ACOUSTIC_HOLE
    return [
        (
            microphone.min.X < hole_x < microphone.max.X and microphone.min.Y < hole_y < microphone.max.Y,
            "acoustic hole under the microphone",
            f"hole at ({hole_x}, {hole_y})",
        )
    ]


def run_checks(parts: list[model.Part]) -> list[Result]:
    by_reference = {part.reference: part for part in parts}
    results: list[Result] = []
    results += check_interference(parts)
    results += check_containment(parts)
    results += check_wheels(by_reference)
    results += check_clearances(by_reference)
    results += check_cell_bay(parts)
    results += check_antenna(parts, by_reference)
    results += check_fasteners(by_reference)
    results += check_assembly(by_reference)
    results += check_removal_paths(parts)
    results += check_acoustic_hole(by_reference)
    return results


def report(results: list[Result]) -> int:
    failed = 0
    for passed, check, detail in results:
        failed += not passed
        print(f"{'PASS' if passed else 'FAIL'}  {check}: {detail}")
    print(f"\n{len(results) - failed} of {len(results)} checks passed")
    return 1 if failed else 0


def main() -> int:
    return report(run_checks(model.all_parts()))


if __name__ == "__main__":
    sys.exit(main())
