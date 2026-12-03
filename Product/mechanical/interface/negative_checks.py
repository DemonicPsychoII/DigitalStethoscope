"""Negative tests of check_envelope.py.

Each case puts one known defect into the envelope model and runs the checks that must find it.
A case passes when at least one of those checks fails. Exit code 1 if a check misses its defect.

    python negative_checks.py
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from contextlib import contextmanager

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
    with patched(
        CELL_CONNECTOR_WAFER=(2.4, 7.4, 1.0, 8.95),
        CELL_CONNECTOR_TAB_PADS=((3.40, 6.40, 0.775, 2.375), (3.40, 6.40, 7.575, 9.175)),
        CELL_CONNECTOR_TAIL_PADS=(4.4, 7.4, 3.5, 6.5),
    ):
        parts = model.all_parts()
    pairs = [row for row in checks.MINIMUM_CLEARANCES if row[:2] == ("J3", "J2-STAKES")]
    return checks.check_interference(parts, only=["J3"]) + checks.check_clearances(by_reference(parts), pairs)


def j3_tails_into_the_bay() -> list[checks.Result]:
    with patched(CELL_CONNECTOR_TAIL_PADS=(4.70, 11.6, -5.42, -2.42)):
        return checks.check_cell_bay(model.all_parts())


def through_hole_leads_over_the_bay() -> list[checks.Result]:
    parts = model.all_parts()
    leads = model.box(45.15, 58.85, -0.75, 0.75, model.PCB_BOTTOM_Z - 0.5, model.PCB_BOTTOM_Z)
    parts.append(model.Part("SW2-LEADS", "OS103011MS8QP1 leads cut to 0.5", "component", leads, side="bottom", metal=True))
    return checks.check_cell_bay(parts)


def cover_pad_into_the_rear_wall() -> list[checks.Result]:
    with patched(COVER_PAD_DIAMETER=9.0):
        parts = model.all_parts()
    found = by_reference(parts)
    sweep_hits = checks.sweep([found["BC1"]], [found["HSG-B"]], (0.0, 0.0, -1.0), 6.0)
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


CASES: list[tuple[str, Callable[[], list[checks.Result]]]] = [
    ("J3 at y +1.0…+8.95 under the USB-C stake pads", j3_under_usb_stakes),
    ("J3 contact tails to x 11.6 over the cell bay", j3_tails_into_the_bay),
    ("through-hole SW2 leads cut to 0.5 over the cell bay", through_hole_leads_over_the_bay),
    ("battery cover pad Ø9.0 in the rear wall", cover_pad_into_the_rear_wall),
    ("no M2 holes in the bottom shell at the adapter inserts", adapter_holes_missing_in_the_bottom_shell),
    ("INS-AD1 and SCR-AD1 named in the assembly order but not modelled", adapter_fasteners_not_modelled),
    ("adapter insert at z 2…6 above the bottom wall, M2 × 6", adapter_insert_above_the_bottom_wall),
    ("USB-C shell front at x 1.60", usb_shell_against_the_rear_wall),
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
