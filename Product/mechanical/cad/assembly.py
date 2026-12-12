"""Assembly of the revision B parts with the purchased parts, the PCB and the chestpiece.

The purchased parts and the PCB come from the interface envelope model. Two of them get more
detail here because a printed part fits onto them: the TL1240RQ has a rectangular plunger above
a 4.8 high body, and the JS203011SCQN actuator is a 1.5 × 1.5 post in one of three positions.
The chestpiece follows chestpiece-adapter/chestpiece-parameters.json, like the adapter.
A board STEP of the PCB design can replace the envelope PCB and its parts.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from build123d import Compound, Cone, Pos, Shape, Solid
from OCP.collections import Sequence_TDF_Label
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPCAFControl import STEPCAFControl_Reader
from OCP.TCollection import TCollection_AsciiString, TCollection_ExtendedString
from OCP.TDataStd import TDataStd_Name
from OCP.TDF import TDF_Label
from OCP.TDocStd import TDocStd_Document
from OCP.XCAFDoc import XCAFDoc_DocumentTool

import parts
from parts import Part, box, contract, cylinder_x, cylinder_z

REPLACED_ENVELOPE_PARTS = {"AD1", "GASKET1", "CAP1", "KNOB1", "W1", "W2", "SW1", "SW2-ACT", "DSPG", "DSPF", "DSP1"}
DISPLAY_STEP = parts.MECHANICAL_DIRECTORY / "vendor" / "waveshare-1.28inch-lcd-module" / "0508.stp"
# The vertical PH2.0 connector on the back of the module, in the coordinates of the vendor model; it is
# removed and replaced by the harness.
DISPLAY_STEP_CONNECTOR = (-11.3, -3.7, -10.1, 10.1, 0.45, 6.2)
PCB_MOUNTED_PARTS = set(contract.PCB_MOUNTED_PARTS)
METAL_PARTS = {"U1", "SW1", "SW1-LEADS", "SW2", "J1", "J1-NOSE", "J2", "J2-STAKES", "S3", "S4", "E1", "E2", "BT1", "CP1", "CP1-STEM"}

START_STOP_BODY_HEIGHT = 4.8
START_STOP_PLUNGER = parts.CAP_PLUNGER
FILTER_BODY_HEIGHT = contract.FILTER_SWITCH_BODY[2]
FILTER_ACTUATOR = contract.FILTER_SWITCH_ACTUATOR
FILTER_POSITIONS = (-contract.FILTER_SWITCH_TRAVEL, 0.0, contract.FILTER_SWITCH_TRAVEL)


def start_stop_switch() -> Part:
    center_x = contract.START_STOP_X
    top = contract.PCB_TOP_Z
    plunger_x, plunger_y = START_STOP_PLUNGER
    body = box(center_x - 3.0, center_x + 3.0, -3.0, 3.0, top, top + START_STOP_BODY_HEIGHT)
    plunger = box(center_x - plunger_x / 2, center_x + plunger_x / 2, -plunger_y / 2, plunger_y / 2, top + START_STOP_BODY_HEIGHT - 0.1, top + contract.START_STOP_PLUNGER_HEIGHT)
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
    bell_height = parts.CHESTPIECE_BELL_HEIGHT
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


def display_module() -> Part:
    """The vendor model of the display module without its connector, display face up at DISPLAY_FRONT_Z."""
    from build123d import Rot, import_step

    module = import_step(str(DISPLAY_STEP))
    module = module - box(*DISPLAY_STEP_CONNECTOR)
    flipped = Rot(180, 0, 0) * module  # display face up, board tab still towards +x
    front = flipped.bounding_box().max.Z
    centre_x, centre_y = contract.DISPLAY_CENTRE
    placed = Pos(centre_x, centre_y, contract.DISPLAY_FRONT_Z - front) * flipped
    return Part("DSP1", "Display Waveshare 1.28inch LCD Module (vendor model, connector removed)", placed, printed=False, tags={"display"})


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


BOARD_STEP_TAG = "board-step"


def label_name(label: TDF_Label) -> str:
    name = TDataStd_Name()
    if label.FindAttribute(TDataStd_Name.GetID_s(), name):
        return TCollection_AsciiString(name.Get()).ToCString()
    return ""


def pcb_from_step(path: Path, offset: tuple[float, float, float]) -> list[Part]:
    """Board STEP in PCB coordinates (u, v, board bottom at z 0) moved into housing coordinates.

    KiCad names each footprint instance in the STEP with its reference designator, so every
    component becomes a part of that reference. The one unnamed instance is the board itself,
    which becomes the part PCB.
    """
    document = TDocStd_Document(TCollection_ExtendedString("XCAF"))
    shape_tool = XCAFDoc_DocumentTool.ShapeTool_s(document.Main())
    reader = STEPCAFControl_Reader()
    reader.SetNameMode(True)
    if reader.ReadFile(str(path)) != IFSelect_RetDone or not reader.Transfer(document):
        raise ValueError(f"cannot read {path}")
    free_shapes = Sequence_TDF_Label()
    shape_tool.GetFreeShapes(free_shapes)
    components = Sequence_TDF_Label()
    shape_tool.GetComponents_s(free_shapes.Value(1), components)
    board_parts = []
    for index in range(1, components.Length() + 1):
        component = components.Value(index)
        reference = label_name(component)
        if reference in contract.PCB_PARTS_NOT_FITTED:
            continue
        referred = TDF_Label()
        shape_tool.GetReferredShape_s(component, referred)
        solid = Pos(*offset) * Compound(Shape.cast(shape_tool.GetShape_s(component)).solids())
        if not reference or reference.startswith("=>"):
            board_parts.append(Part("PCB", f"PCB from {path.name}", solid, printed=False, tags={BOARD_STEP_TAG}))
        else:
            board_parts.append(Part(reference, f"{label_name(referred)} from {path.name}", solid, printed=False, tags={BOARD_STEP_TAG}))
    if sum(part.reference == "PCB" for part in board_parts) != 1:
        raise ValueError(f"{path} does not hold exactly one unnamed board instance")
    return board_parts


def purchased_parts(pcb_step: Path | None = None, filter_offset: float = 0.0) -> list[Part]:
    purchased = envelope_purchased_parts()
    purchased += [start_stop_switch(), filter_actuator(filter_offset)]
    if pcb_step is not None:
        purchased = [part for part in purchased if part.reference not in PCB_MOUNTED_PARTS and part.reference != "PCB"]
        purchased += pcb_from_step(pcb_step, (contract.PCB_X_MIN, -contract.PCB_Y_HALF, contract.PCB_BOTTOM_Z))
    return purchased


def assembly(pcb_step: Path | None = None, parameters: dict[str, float] | None = None) -> tuple[list[Part], list[Part]]:
    """Returns the designed parts and the purchased parts (with the chestpiece) in assembly position."""
    parameters = parameters or parts.load_chestpiece_parameters()
    designed = parts.housing_parts() + parts.adapter_parts(parameters)
    purchased = purchased_parts(pcb_step)
    if pcb_step is not None:
        designed = seat_cap_on_plunger(designed, purchased)
    return designed, purchased + [display_module()] + chestpiece_model(parameters)


def seat_cap_on_plunger(designed: list[Part], purchased: list[Part]) -> list[Part]:
    """The cap lies loose on the plunger, so it follows the plunger height of the board STEP."""
    switch = next(part for part in purchased if part.reference == "SW1")
    lift = switch.solid.bounding_box().max.Z - parts.CAP_SEAT_Z
    return [replace(part, solid=Pos(0, 0, lift) * part.solid) if part.reference == "CAP1" else part for part in designed]


def solid_of(part: Part) -> Solid:
    return part.solid
