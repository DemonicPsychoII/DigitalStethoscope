"""Negative tests of check_envelope.py.

Each case puts one known defect into the envelope model and runs the checks that must find it.
A case passes when at least one of those checks fails. Exit code 1 if a check misses its defect.

    python negative_checks.py
"""

from __future__ import annotations

import shutil
import sys
import tempfile
import zipfile
from collections.abc import Callable
from contextlib import contextmanager
from pathlib import Path

import check_envelope as checks
import envelope_model as model

Parts = list[model.Part]


@contextmanager
def patched(**values):
    saved = {name: getattr(model, name) for name in values}
    for name, value in values.items():
        setattr(model, name, value)
    try:
        yield
    finally:
        for name, value in saved.items():
            setattr(model, name, value)


def by_reference(parts: Parts) -> dict[str, model.Part]:
    return {part.reference: part for part in parts}


def replace_solid(parts: Parts, reference: str, solid) -> Parts:
    for part in parts:
        if part.reference == reference:
            part.solid = solid
    return parts


def j3_under_usb_stakes() -> list[checks.Result]:
    with patched(CELL_CONNECTOR_BODY=(2.4, 7.4, 1.0, 8.95), CELL_CONNECTOR_PINS=((4.1, 3.0), (4.1, 5.0))):
        parts = model.all_parts()
    pairs = [row for row in checks.MINIMUM_CLEARANCES if row[:2] == ("J3", "J2-STAKES")]
    return checks.check_interference(parts, only=["J3"]) + checks.check_clearances(by_reference(parts), pairs)


def u14_outside_its_zone() -> list[checks.Result]:
    with patched(CELL_SENSOR_ZONE=(20.0, 60.0, -15.0, 15.0)):
        parts = model.all_parts()
    return checks.check_cell_bay(parts)


def through_hole_leads_over_the_bay() -> list[checks.Result]:
    parts = model.all_parts()
    leads = model.box(45.15, 58.85, -0.75, 0.75, model.PCB_BOTTOM_Z - 0.5, model.PCB_BOTTOM_Z)
    parts.append(model.Part("SW2-LEADS", "OS103011MS8QP1 leads cut to 0.5", "component", leads, side="bottom", metal=True))
    return checks.check_cell_bay(parts)


def cover_boss_into_the_cover() -> list[checks.Result]:
    with patched(COVER_BOSS_BOTTOM_Z=model.CELL_SEAT_Z - 0.4):
        parts = model.all_parts()
    found = by_reference(parts)
    sweep_hits = checks.sweep([found["BC1"]], [found["BOSS-BC"]], (0.0, 0.0, -1.0), 6.0)
    return checks.check_interference(parts, only=["BC1"]) + [(not sweep_hits, "battery cover sweep", "; ".join(sweep_hits) or "free path")]


def adapter_holes_missing_in_the_bottom_shell() -> list[checks.Result]:
    parts = model.all_parts()
    bottom_shell = by_reference(parts)["HSG-B"].solid
    for insert_x, insert_y in model.ADAPTER_INSERTS:
        bottom_shell += model.cylinder_z(insert_x, insert_y, model.ADAPTER_INSERT_HOLE[0] + 0.02, 0.0, model.WALL_BOTTOM)
    replace_solid(parts, "HSG-B", bottom_shell)
    return checks.check_interference(parts, only=["INS-AD1", "INS-AD2", "SCR-AD1", "SCR-AD2"])


def adapter_fasteners_not_modelled() -> list[checks.Result]:
    parts = [part for part in model.all_parts() if part.reference not in ("INS-AD1", "SCR-AD1")]
    return checks.check_assembly(by_reference(parts))


def adapter_insert_above_the_bottom_wall() -> list[checks.Result]:
    parts = model.all_parts()
    insert_x, insert_y = model.ADAPTER_INSERTS[0]
    replace_solid(parts, "INS-AD1", model.cylinder_z(insert_x, insert_y, model.ADAPTER_INSERT_HOLE[0], model.WALL_BOTTOM, model.WALL_BOTTOM + model.ADAPTER_INSERT_LENGTH))
    return checks.check_fasteners(by_reference(parts))


def usb_shell_against_the_rear_wall() -> list[checks.Result]:
    with patched(USB_FRONT_X=1.60):
        parts = model.all_parts()
    pairs = [row for row in checks.MINIMUM_CLEARANCES if row[:2] == ("J2", "HSG-T")]
    return checks.check_clearances(by_reference(parts), pairs)


MECHANICAL = Path(__file__).resolve().parents[1]


def fit_check_module():
    sys.path.insert(0, str(MECHANICAL / "cad"))
    import fit_check

    return fit_check


def nested_solids_in_the_clearance() -> list[checks.Result]:
    fit_check = fit_check_module()
    from build123d import Box, Compound

    outer = Compound([Box(8, 8, 8)])
    inner = Compound([Box(1, 1, 1)])
    value = fit_check.clearance(outer, inner)
    return [(value > 0, "clearance between a 1 mm cube inside an 8 mm cube", f"{value:.2f} mm")]


def board_release_without_inner_copper() -> list[checks.Result]:
    fit_check = fit_check_module()
    release = MECHANICAL.parent / "hardware" / "releases" / "rev-B" / "gerber"
    folder = Path(tempfile.mkdtemp(prefix="gerber-outer-only-"))
    try:
        for layer in ("F_Cu", "B_Cu"):
            for source in release.glob(f"*-{layer}.*"):
                shutil.copy(source, folder / source.name)
        try:
            radii = fit_check.released_copper_radii(folder)
        except (FileNotFoundError, ValueError) as error:
            return [(False, "copper of a release with only the outer layers", str(error))]
        return [(True, "copper of a release with only the outer layers", f"accepted: {radii}")]
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def board_archive_with_a_climbing_member() -> list[checks.Result]:
    fit_check = fit_check_module()
    folder = Path(tempfile.mkdtemp(prefix="board-archive-"))
    try:
        archive_path = folder / "board.step.zip"
        with zipfile.ZipFile(archive_path, "w") as archive:
            archive.writestr("../outside-board.step", "ISO-10303-21;\nEND-ISO-10303-21;\n")
        try:
            extracted = fit_check.board_step(archive_path)
        except ValueError as error:
            return [(False, "board archive whose STEP member climbs out of the folder", str(error))]
        return [(True, "board archive whose STEP member climbs out of the folder", f"opened {extracted}")]
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def fit_results(run) -> list[checks.Result]:
    fit_check = fit_check_module()
    report = fit_check.Report()
    run(fit_check, report)
    return [(result.passed, result.check, result.detail) for result in report.results]


def spacer_frame_without_foot_reliefs() -> list[checks.Result]:
    fit_check = fit_check_module()
    with patched(DISPLAY_SPACER_FOOT_OPEN={side: () for side in model.DISPLAY_SPACER_FOOT_OPEN}):
        frame = model.display_frame()
    r10 = model.Part("R10", "0402 resistor beside the rear +y column", "component", model.box(44.53, 45.03, 11.55, 12.55, model.PCB_TOP_Z, model.PCB_TOP_Z + 0.31))
    worst, needed = fit_check.spacer_shift_clearances(frame, [r10])
    return [(value >= needed.get(name, 0.2), f"spacer frame shifted against {name}", f"{value:.2f} mm") for value, name in worst]


def start_stop_cap_flange_close_to_the_wall() -> list[checks.Result]:
    def run(fit_check, report):
        parts = fit_check.parts
        saved = parts.CAP_FLANGE_TOP_Z
        parts.CAP_FLANGE_TOP_Z = model.INNER_Z_MAX - 0.44
        try:
            cap = parts.button_cap()
        finally:
            parts.CAP_FLANGE_TOP_Z = saved
        wall = model.box(70, 90, -10, 10, model.INNER_Z_MAX, model.BODY_HEIGHT) - model.cylinder_z(model.START_STOP_X, 0, parts.CAP_OPENING_DIAMETER, 0, 40)
        switch = model.box(model.START_STOP_X - 3, model.START_STOP_X + 3, -3, 3, model.PCB_TOP_Z, model.PCB_TOP_Z + model.START_STOP_PLUNGER_HEIGHT)
        found = {"CAP1": cap,
                 "HSG-T": model.Part("HSG-T", "top wall around the cap", "housing", wall),
                 "SW1": model.Part("SW1", "switch", "component", switch)}
        fit_check.check_cap_corners(report, found)
    return fit_results(run)


def u14_gel_dose_below_the_widest_gap() -> list[checks.Result]:
    parts = model.all_parts()
    with patched(U14_GEL_DOSE=(8.0, 3.6)):
        return fit_results(lambda fit_check, report: fit_check.check_gap_filler(report, by_reference(parts)))


def display_harness_drop_of_the_previous_route() -> list[checks.Result]:
    with patched(DISPLAY_HARNESS_DROP=(32.1, 36.2, -7.0, 6.0)):
        return fit_results(lambda fit_check, report: fit_check.check_harness_route(report))


def display_screw_rule_without_measurement_margin() -> list[checks.Result]:
    def run(fit_check, report):
        cases = fit_check.display_screw_cases()
        accepted = [case for case in cases if case["action"] in ("as is", "shorten")]
        tip = min(case["bore"] - case["insertion"] for case in accepted)
        report.record(tip >= model.DISPLAY_SCREW_TIP_CLEARANCE - 1e-9, "display", "display screw tip to the bore bottom", f"{tip:.2f} mm")
    with patched(DISPLAY_SCREW_MEASUREMENT_ERROR=0.0):
        return fit_results(run)


def empty_jack_nose_region() -> list[checks.Result]:
    def run(fit_check, report):
        saved = fit_check.derived_solids
        fit_check.derived_solids = lambda found, from_step: {"J1-NOSE": None}
        try:
            stand_in = model.Part("HSG-T", "top shell", "housing", model.box(0, 1, 0, 1, 0, 1))
            saved_rows = fit_check.CLEARANCES
            fit_check.CLEARANCES = [row for row in saved_rows if row[0] == "J1-NOSE" and row[1] == "HSG-T"]
            try:
                fit_check.check_clearances(report, {"HSG-T": stand_in}, True)
            finally:
                fit_check.CLEARANCES = saved_rows
        finally:
            fit_check.derived_solids = saved
    return fit_results(run)


def cutoff_pocket_without_the_cell_play() -> list[checks.Result]:
    with patched(CELL_SHIFT=0.0):
        parts = model.all_parts()
    return fit_results(lambda fit_check, report: fit_check.check_cell_cutoff(report, by_reference(parts)))


def cutoff_pocket_ceiling_without_sag() -> list[checks.Result]:
    with patched(CUTOFF_POCKET_SAG=0.0):
        parts = model.all_parts()
    return fit_results(lambda fit_check, report: fit_check.check_cell_cutoff(report, by_reference(parts)))


def cutoff_leads_left_at_five() -> list[checks.Result]:
    with patched(CELL_CUTOFF_LEAD=(5.08, 0.76, 0.33, 2.79, 5.0), CELL_CUTOFF_JOINT=(2.4, 7.0)):
        parts = model.all_parts()
        return fit_results(lambda fit_check, report: fit_check.check_cutoff_insulation(report, by_reference(parts)))


def cutoff_pocket_without_swing_relief() -> list[checks.Result]:
    with patched(CUTOFF_POCKET_SWING_RELIEF=0.0):
        parts = model.all_parts()
    found = by_reference(parts)

    def run(fit_check, report):
        fit_check.check_cover_swing(report, fit_check.Body(found["BC1"]), fit_check.Body(found["HSG-B"]), found)

    return fit_results(run)


def cutoff_pocket_for_the_largest_cell_only() -> list[checks.Result]:
    with patched(CELL_LENGTH_ACCEPTED=(52.0, 52.0), CELL_WIDTH_ACCEPTED=(34.5, 34.5)):
        parts = model.all_parts()
    return fit_results(lambda fit_check, report: fit_check.check_cell_cutoff(report, by_reference(parts)))


def cutoff_pocket_ceiling_without_corner_allowance() -> list[checks.Result]:
    flat = model.PRINTED_HEIGHT_TOLERANCE + model.CUTOFF_POCKET_SAG + model.CUTOFF_POCKET_FREE
    with patched(cutoff_pocket_depth=lambda chamfer: flat):
        parts = model.all_parts()
    return fit_results(lambda fit_check, report: fit_check.check_cell_cutoff(report, by_reference(parts)))


def rear_edge_notch_leaving_a_thin_plate() -> list[checks.Result]:
    def run(fit_check, report):
        cover = fit_check.parts.battery_cover()
        cover.solid = cover.solid - model.box(-1.0, 1.8, 1.0, 9.0, -1.0, 0.8)
        fit_check.check_printability(report, [cover], False)

    return fit_results(run)


def cover_hooks_reaching(reach: float) -> list[checks.Result]:
    screw = by_reference(model.all_parts())["SCR-BC"]

    def run(fit_check, report):
        parts = fit_check.parts
        saved = parts.COVER_TAB_REACH
        parts.COVER_TAB_REACH = reach
        try:
            cover, shell = parts.battery_cover(), parts.bottom_shell()
        finally:
            parts.COVER_TAB_REACH = saved
        fit_check.check_cover_retention(report, fit_check.Body(cover), fit_check.Body(shell), {"SCR-BC": screw})

    return fit_results(run)


def cover_hooks_with_short_reach() -> list[checks.Result]:
    return cover_hooks_reaching(0.8)


def cover_hooks_held_only_at_nominal_stops() -> list[checks.Result]:
    """Reach 1.1 keeps 0.2 with the hook and lip tips short, and loses the lip with the stops at their limits."""
    return [result for result in cover_hooks_reaching(1.1) if "worst case" in result[1]]


CASES: list[tuple[str, Callable[[], list[checks.Result]]]] = [
    ("J3 at y +1.0…+8.95 under the USB-C stake pads", j3_under_usb_stakes),
    ("U14 reaching out of its zone over the cell bay", u14_outside_its_zone),
    ("through-hole SW2 leads cut to 0.5 over the cell bay", through_hole_leads_over_the_bay),
    ("the bottom-shell boss of the cover screw 0.4 into the battery cover", cover_boss_into_the_cover),
    ("no M2 holes in the bottom shell at the adapter inserts", adapter_holes_missing_in_the_bottom_shell),
    ("INS-AD1 and SCR-AD1 named in the assembly order but not modelled", adapter_fasteners_not_modelled),
    ("adapter insert at z 2…6 above the bottom wall, M2 × 6", adapter_insert_above_the_bottom_wall),
    ("USB-C shell front at x 1.60", usb_shell_against_the_rear_wall),
    ("a solid nested inside another, measured by the display clearance", nested_solids_in_the_clearance),
    ("a board release with only the outer copper layers", board_release_without_inner_copper),
    ("a board archive whose STEP member is named ../outside-board.step", board_archive_with_a_climbing_member),
    ("a spacer frame without foot reliefs, shifted against R10", spacer_frame_without_foot_reliefs),
    ("a Start/Stop cap flange 0.44 below the top wall, lifted and pushed sideways", start_stop_cap_flange_close_to_the_wall),
    ("a U14 gel dose 3.6 high against the thinnest accepted cell", u14_gel_dose_below_the_widest_gap),
    ("the display harness drop of the previous route, x 32.1…36.2", display_harness_drop_of_the_previous_route),
    ("a display screw rule without margin for the caliper readings", display_screw_rule_without_measurement_margin),
    ("an empty jack-nose region in the clearance check", empty_jack_nose_region),
    ("a cutoff pocket without room for the cell's play in its bay", cutoff_pocket_without_the_cell_play),
    ("a cutoff pocket ceiling without the allowance for the sag of its bridge", cutoff_pocket_ceiling_without_sag),
    ("cutoff leads left at 5 mm, their tips nearer the seam under the rear wall", cutoff_leads_left_at_five),
    ("a cutoff pocket without the relief for the cover's swing", cutoff_pocket_without_swing_relief),
    ("a cutoff pocket sized for the largest cell only", cutoff_pocket_for_the_largest_cell_only),
    ("a pocket ceiling as deep as the flat allowance alone, its chamfers nearer the cutoff's edges", cutoff_pocket_ceiling_without_corner_allowance),
    ("a notch 0.8 deep in the cover's rear edge, which leaves 0.8 of cover above it", rear_edge_notch_leaving_a_thin_plate),
    ("cover hooks reaching 0.8 in front of the cover edge", cover_hooks_with_short_reach),
    ("cover hooks reaching 1.1, held only while the rear stops are nominal", cover_hooks_held_only_at_nominal_stops),
]


def main() -> int:
    missed = 0
    for label, case in CASES:
        failures = [f"{check}: {detail}" for passed, check, detail in case() if not passed]
        detected = bool(failures)
        missed += not detected
        print(f"{'DETECTED' if detected else 'MISSED  '}  {label}" + (f" -> {failures[0]}" if failures else ""))
    print(f"\n{len(CASES) - missed} of {len(CASES)} defects detected")
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
