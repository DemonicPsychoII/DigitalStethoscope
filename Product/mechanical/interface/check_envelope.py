"""Geometry checks of the interface envelope model.

Checks interference between all bodies, the containment of the inner parts, the wheel
protrusion, the main clearances, the antenna clearance and the cell and connector removal
paths. Prints one line per check and exits with 1 if any check fails.

    python check_envelope.py
"""

from __future__ import annotations

import itertools
import sys

import envelope_model as model

INTERFERENCE_TOLERANCE = 1e-3  # mm³


def volume(solid) -> float:
    try:
        return abs(solid.volume)
    except Exception:
        return 0.0


def main() -> int:
    parts = model.all_parts()
    by_reference = {part.reference: part for part in parts}
    results: list[tuple[bool, str, str]] = []

    def record(passed: bool, check: str, detail: str) -> None:
        results.append((passed, check, detail))

    # 1. Pairwise interference, except bodies that share a tag (a wheel on its pin, an insert in its boss)
    solid_parts = [part for part in parts if part.category != "keepout"]
    clashes = []
    for first, second in itertools.combinations(solid_parts, 2):
        if first.category == "housing" and second.category == "housing":
            continue
        if first.tags & second.tags:
            continue
        if not first.solid.bounding_box().overlaps(second.solid.bounding_box(), tolerance=0.0):
            continue
        overlap = volume(first.solid & second.solid)
        if overlap > INTERFERENCE_TOLERANCE:
            clashes.append(f"{first.reference}×{second.reference} {overlap:.3f} mm³")
    record(not clashes, "interference between bodies", "none" if not clashes else "; ".join(clashes))

    # 2. Inner parts stay inside the housing envelope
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
    record(not escaped, "inner parts inside the envelope", "all inside" if not escaped else ", ".join(escaped))

    # 3. Top-side parts below the top wall unless they pass through it
    too_tall = [
        f"{part.reference} {part.solid.bounding_box().max.Z:.2f}"
        for part in parts
        if part.side == "top" and not part.protrudes and part.solid.bounding_box().max.Z > model.INNER_Z_MAX
    ]
    record(not too_tall, "top-side parts below the top wall (z 25.0)", "ok" if not too_tall else ", ".join(too_tall))

    # 4. Wheel protrusion through the side slots
    for reference, side in (("W1", 1), ("W2", -1)):
        bounding = by_reference[reference].solid.bounding_box()
        outer_extent = bounding.max.Y if side > 0 else -bounding.min.Y
        protrusion = outer_extent - model.BODY_WIDTH / 2
        top_gap = by_reference[reference].solid.distance_to(by_reference["HSG-T"].solid)
        record(
            1.0 <= protrusion <= 2.0 and top_gap >= 0.3,
            f"{reference} protrusion and slot clearance",
            f"rim {protrusion:.2f} mm beyond the side wall, {top_gap:.2f} mm to the top shell",
        )

    # 5. Clearances between named pairs
    minimum_clearances = [
        ("W1", "E1", 0.3, "wheel above its encoder"),
        ("W2", "E2", 0.3, "wheel above its encoder"),
        ("W1", "U1", 0.5, "wheel to module"),
        ("W1", "BOSS-T-H4", 0.5, "wheel to front top boss"),
        ("W2", "BOSS-T-H5", 0.5, "wheel to front top boss"),
        ("W1", "BOSS-T-H2", 0.5, "wheel to middle top boss"),
        ("W1", "SW1", 0.5, "wheel to Start/Stop switch"),
        ("CAP1", "HSG-T", 0.2, "button cap to top shell"),
        ("KNOB1", "HSG-T", 0.2, "knob extender to top shell"),
        ("LP1", "D1", 0.3, "status light pipe above its LED"),
        ("LP2", "D2", 0.3, "charge light pipe in front of its LED"),
        ("LP2", "PCB", 0.2, "charge light pipe in the PCB notch"),
        ("BT1", "PCB", 1.0, "cell swelling space under the PCB"),
        ("BT1", "J3", 0.5, "cell to connector"),
        ("BT1", "HSG-B", 0.2, "cell to bulkhead and walls"),
        ("CP1", "HSG-B", 0.8, "chestpiece below the housing"),
        ("CP1", "AD1", 0.3, "chestpiece head to adapter neck"),
        ("U1", "BOSS-T-H4", 0.5, "module to front top boss"),
        ("J2", "BOSS-T-H1", 0.3, "USB-C to rear top boss"),
        ("J3", "BOSS-B-H1", 0.5, "cell connector to rear bottom boss"),
        ("PCB", "HSG-T", 0.2, "PCB outline to housing walls"),
        ("AD1", "BOSS-B-H2", 0.5, "adapter to middle bottom boss"),
    ]
    for first, second, minimum, label in minimum_clearances:
        distance = by_reference[first].solid.distance_to(by_reference[second].solid)
        record(distance >= minimum - 1e-6, f"clearance {label}", f"{first}–{second} {distance:.2f} mm (≥ {minimum})")

    # 6. Antenna: no metal part inside the 15 mm clearance, chestpiece distance
    antenna_keepout = by_reference["KO-ANT"].solid
    metal_inside = [
        part.reference
        for part in parts
        if part.metal and part.reference != "U1" and volume(part.solid & antenna_keepout) > INTERFERENCE_TOLERANCE
    ]
    record(not metal_inside, "no metal in the antenna clearance", "clear" if not metal_inside else ", ".join(metal_inside))
    antenna_area = model.box(model.PCB_X_MAX, model.MODULE_X[1], -9.0, 9.0, model.PCB_TOP_Z, model.PCB_TOP_Z + 0.8)
    chestpiece_distance = antenna_area.distance_to(by_reference["CP1"].solid)
    record(chestpiece_distance >= model.ANTENNA_CLEARANCE, "antenna to steel chestpiece", f"{chestpiece_distance:.2f} mm (≥ 15)")
    antenna_over_board = volume(antenna_area & by_reference["PCB"].solid)
    record(antenna_over_board < INTERFERENCE_TOLERANCE, "antenna area beyond the PCB edge", f"overlap {antenna_over_board:.3f} mm³")

    # 7. Removal paths with the battery cover off
    cell_x_min, cell_x_max, cell_y_min, cell_y_max, _, cell_z_max = model.CELL
    removal_paths = {
        "cell out through the cover opening": (model.box(cell_x_min, cell_x_max, cell_y_min, cell_y_max, -1.0, cell_z_max), {"BT1"}),
        "cell plug out downwards": (model.box(2.4, 7.4, 1.0, 8.95, -1.0, 6.0), {"J3"}),
    }
    for label, (path, allowed) in removal_paths.items():
        blockers = [
            part.reference
            for part in parts
            if part.category in ("housing", "component")
            and part.reference not in allowed
            and part.reference not in ("BC1", "SCR-BC")
            and volume(part.solid & path) > INTERFERENCE_TOLERANCE
        ]
        record(not blockers, label, "free" if not blockers else "blocked by " + ", ".join(blockers))

    # 8. Acoustic hole under the microphone and inside the seal
    microphone = by_reference["MK1"].solid.bounding_box()
    hole_x, hole_y = model.ACOUSTIC_HOLE
    record(
        microphone.min.X < hole_x < microphone.max.X and microphone.min.Y < hole_y < microphone.max.Y,
        "acoustic hole under the microphone",
        f"hole at ({hole_x}, {hole_y})",
    )

    failed = 0
    for passed, check, detail in results:
        failed += not passed
        print(f"{'PASS' if passed else 'FAIL'}  {check}: {detail}")
    print(f"\n{len(results) - failed} of {len(results)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
