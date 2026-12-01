"""Assembly of the revision A parts with the purchased parts, the PCB and the chestpiece.

The purchased parts and the PCB come from the interface envelope model. Two of them get more
detail here because a printed part fits onto them: the TL1240RQ has a rectangular plunger above
a 4.8 high body, and the JS203011SCQN actuator is a 1.5 × 1.5 post in one of three positions.
The chestpiece follows chestpiece-adapter/chestpiece-parameters.json, like the adapter.
A board STEP of the PCB design can replace the envelope PCB and its parts.
"""

from __future__ import annotations

from pathlib import Path

from build123d import Compound, Cone, Pos, Solid, import_step

import parts
from parts import Part, box, contract, cylinder_x, cylinder_z

REPLACED_ENVELOPE_PARTS = {"AD1", "GASKET1", "CAP1", "KNOB1", "W1", "W2", "SW1", "SW2-ACT"}
PCB_MOUNTED_PARTS = set(contract.PCB_MOUNTED_PARTS)
METAL_PARTS = {"U1", "SW1", "SW1-LEADS", "SW2", "J1", "J1-NOSE", "J2", "J2-STAKES", "S3", "S4", "E1", "E2", "BT1", "CP1", "CP1-STEM"}

START_STOP_BODY_HEIGHT = 4.8
START_STOP_PLUNGER = (4.5, 5.5)
FILTER_BODY_HEIGHT = contract.FILTER_SWITCH_BODY[2]
FILTER_ACTUATOR = contract.FILTER_SWITCH_ACTUATOR
FILTER_POSITIONS = (-contract.FILTER_SWITCH_TRAVEL, 0.0, contract.FILTER_SWITCH_TRAVEL)


def start_stop_switch() -> Part:
    center_x = contract.START_STOP_X
    top = contract.PCB_TOP_Z
    plunger_x, plunger_y = START_STOP_PLUNGER
    body = box(center_x - 3.0, center_x + 3.0, -3.0, 3.0, top, top + START_STOP_BODY_HEIGHT)
    plunger = box(center_x - plunger_x / 2, center_x + plunger_x / 2, -plunger_y / 2, plunger_y / 2, top + START_STOP_BODY_HEIGHT - 0.1, top + 7.2)
    return Part("SW1", "Start/Stop TL1240RQ (body and plunger)", body + plunger, printed=False, tags={"SW1"})


def filter_actuator(offset_x: float = 0.0) -> Part:
    width_x, width_y, height = FILTER_ACTUATOR
    center_x = contract.FILTER_SWITCH_X + offset_x
    base = contract.PCB_TOP_Z + FILTER_BODY_HEIGHT
    actuator = box(center_x - width_x / 2, center_x + width_x / 2, -width_y / 2, width_y / 2, base - 0.1, base + height)
    return Part("SW2-ACT", f"Filter slide actuator at x {center_x:.1f}", actuator, printed=False, tags={"SW2"})


def chestpiece_model(parameters: dict[str, float] | None = None) -> list[Part]:
    parameters = parameters or parts.load_chestpiece_parameters()
    geometry = parts.adapter_geometry(parameters)
    axis_x, axis_y = contract.CHESTPIECE_AXIS
    diaphragm_z = contract.HEAD_TOP_Z - parameters["head_height"]
    head_body_diameter = parameters["head_body_diameter"]
    rim_height = 8.0
    bell_height = 5.0
    body_top = contract.HEAD_TOP_Z - bell_height
    rim = cylinder_z(axis_x, axis_y, parameters["rim_diameter"], diaphragm_z, diaphragm_z + rim_height)
    head_body = cylinder_z(axis_x, axis_y, head_body_diameter, diaphragm_z + rim_height - 0.01, body_top)
    bell = Pos(axis_x, axis_y, body_top + bell_height / 2) * Cone(head_body_diameter / 2, parameters["bell_rim_diameter"] / 2, bell_height)
    bell -= cylinder_z(axis_x, axis_y, parameters["bell_opening_diameter"], contract.HEAD_TOP_Z - 3.0, contract.HEAD_TOP_Z + 1)
    stem = cylinder_x(axis_y, geometry.stem_axis_z, geometry.stem_outer_diameter, geometry.stem_tip_x, axis_x - head_body_diameter / 2 + 0.5)
    return [
        Part("CP1", "Chestpiece Riester 13231 (catalogue and provisional dimensions)", rim + head_body + bell, printed=False, tags={"chestpiece"}),
        Part("CP1-STEM", "Chestpiece stem (provisional dimensions)", stem, printed=False, tags={"adapter", "chestpiece"}),
    ]


def envelope_purchased_parts() -> list[Part]:
    purchased = []
    for envelope_part in contract.component_parts() + contract.pcb_parts():
        if envelope_part.reference in REPLACED_ENVELOPE_PARTS:
            continue
        purchased.append(Part(envelope_part.reference, envelope_part.name, envelope_part.solid, printed=False, tags=set(envelope_part.tags)))
    for envelope_part in contract.housing_parts():
        if envelope_part.reference.startswith(("SCR-", "INS-")):
            purchased.append(Part(envelope_part.reference, envelope_part.name, envelope_part.solid, printed=False, tags=set(envelope_part.tags)))
    return purchased


def pcb_from_step(path: Path, offset: tuple[float, float, float]) -> Part:
    """Board STEP in PCB coordinates (u, v, board bottom at z 0) moved into housing coordinates."""
    imported = import_step(str(path))
    solids = imported.solids()
    board = Compound(children=[Pos(*offset) * solid for solid in solids])
    return Part("PCB-STEP", f"PCB assembly from {path.name}", board, printed=False)


def purchased_parts(pcb_step: Path | None = None, filter_offset: float = 0.0) -> list[Part]:
    purchased = envelope_purchased_parts()
    purchased += [start_stop_switch(), filter_actuator(filter_offset)]
    if pcb_step is not None:
        purchased = [part for part in purchased if part.reference not in PCB_MOUNTED_PARTS and part.reference != "PCB"]
        purchased.append(pcb_from_step(pcb_step, (contract.PCB_X_MIN, -contract.PCB_Y_HALF, contract.PCB_BOTTOM_Z)))
    return purchased


def assembly(pcb_step: Path | None = None, parameters: dict[str, float] | None = None) -> tuple[list[Part], list[Part]]:
    """Returns the designed parts and the purchased parts (with the chestpiece) in assembly position."""
    parameters = parameters or parts.load_chestpiece_parameters()
    designed = parts.housing_parts() + parts.adapter_parts(parameters)
    return designed, purchased_parts(pcb_step) + chestpiece_model(parameters)


def solid_of(part: Part) -> Solid:
    return part.solid
