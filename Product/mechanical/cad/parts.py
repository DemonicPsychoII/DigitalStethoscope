"""Parametric geometry of the housing, the controls and the chestpiece adapter, revision B.

Every part is built in the coordinate system of electromechanical-interface.md: x from the rear
outer face towards the front, y to the left, z up from the housing underside, millimetres.
Positions come from the interface envelope model; this module adds the detail of each part.

The chestpiece values that the adapter depends on are read from
chestpiece-adapter/chestpiece-parameters.json, so a measured sample changes that file only.
"""

from __future__ import annotations

import json
import math
import sys
from dataclasses import dataclass, field
from pathlib import Path

from build123d import (
    Align,
    Axis,
    Box,
    Circle,
    Cone,
    Face,
    FontStyle,
    GeomType,
    Plane,
    Polygon,
    Pos,
    Rectangle,
    RectangleRounded,
    Rot,
    Solid,
    Text,
    Vector,
    Wire,
    chamfer,
    extrude,
    fillet,
)

MECHANICAL_DIRECTORY = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MECHANICAL_DIRECTORY / "interface"))

import envelope_model as contract  # noqa: E402

from envelope_model import box, cylinder_x, cylinder_z, rounded_box, stadium_x  # noqa: E402

CHESTPIECE_PARAMETER_FILE = MECHANICAL_DIRECTORY / "chestpiece-adapter" / "chestpiece-parameters.json"
REVISION = "B"


def load_chestpiece_parameters(path: Path = CHESTPIECE_PARAMETER_FILE) -> dict[str, float]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return {name: float(entry["value"]) for name, entry in data["parameters"].items()}


# Print process (Bambu Lab P1S, 0.4 mm nozzle). FDM prints small vertical holes undersize and
# small pins oversize; precision fits add these allowances to the functional size.
HOLE_ALLOWANCE = 0.10  # on the diameter of a small precision hole
PIN_ALLOWANCE = -0.05  # on the size of a small precision pin
SUPPORT_GAP = 0.25  # air gap between a designed support and the face it carries
SPLIT_CLEARANCE = 0.15  # gap between parts that meet at a joint
EDGE_CHAMFER = 0.4  # outer edges of openings that a finger or a cloth meets
LEAD_IN_CHAMFER = 0.4  # mouths of the heat-set insert holes
MARK_DEPTH_OUTSIDE = 0.4
LEGEND_DEPTH = 0.6  # filter and volume legends: deeper, so their floors stay in shadow and read against the face
MARK_DEPTH_INSIDE = 0.3
MARK_FONT = "Arial"
MARKINGS = True  # debossed text and symbols; the assembly STEP leaves them out to stay small

# Housing details
LIP_HEIGHT = 1.5
LIP_THICKNESS = 1.2
LIP_CLEARANCE = 0.2
LIP_START_X = 10.0  # the rear zone stays free for the cell connector and the wire slack
LIP_JOINT_BOTTOM_Z = 11.0
BOTTOM_SHELL_TOP_Z = contract.SHELL_SPLIT_Z - contract.SPLIT_GAP
WHEEL_SLOT_X = contract.WHEEL_SLOT_X
WHEEL_SLOT_Z = contract.WHEEL_SLOT_Z
JACK_AXIS = contract.JACK_AXIS  # y, z
JACK_OPENING_DIAMETER = contract.JACK_OPENING_DIAMETER
USB_AXIS = (5.5, contract.PCB_TOP_Z + 1.73)  # y, z
THUMB_DISH_DIAMETER = 20.0
THUMB_DISH_DEPTH = 0.8
LIGHT_PIPE_HOLE = 2.92
# Inner and outer diameter and lower end of the status light shroud; the lower end stays 0.4 above the
# USB-C receptacle J2 beside it.
LIGHT_SHROUD = (3.6, 6.0, contract.PCB_TOP_Z + contract.USB_SHELL[2] + 0.4)
INSERT_HOLE_M2_5 = 4.0
INSERT_HOLE_DEPTH_M2_5 = 6.7
INSERT_HOLE_M2 = 3.2
INSERT_HOLE_DEPTH_M2 = 5.0
SCREW_CLEARANCE_M2_5 = 2.8
SCREW_CLEARANCE_M2 = 2.4
SCREW_HEAD_RECESS_M2_5 = 5.6
SCREW_HEAD_RECESS_M2 = 4.4
COUNTERBORE_TOP_Z = 4.4  # H2 to H5 screw heads seat here
BOSS_BASE_DIAMETER = 8.4  # around the H2 to H5 counterbores, for a 1.4 wall
BOSS_BASE_TOP_Z = 5.0
H1_BOSS_BOTTOM_Z = 5.4  # H1 screw head seats on the boss underside, above the battery bay
TOP_BOSS_RIB = (1.6, 22.0)  # width and lower end of the ribs from the top bosses to the side walls
RIB_WIDTH = 2.0
CELL_RIB_POSITIONS_X = (20.0, 36.0, 52.0)
CELL_RIB_WIDTH = 1.6
CELL_PLAY = 0.5
CELL_REAR_STOP = (8.3, 9.5, 12.0)  # x range and inner |y| of the ribs behind the cell
LEDGE_INNER_Y = contract.COVER[3] + SPLIT_CLEARANCE  # inner edge of the bottom-wall strip beside the cover

# Battery cover
COVER_BOSS_BOTTOM_Z = contract.COVER_BOSS_BOTTOM_Z
COVER_BOSS_RIB_BOTTOM_Z = contract.COVER_BOSS_RIB_BOTTOM_Z
COVER_CAPTIVE_RING = (2.2, 0.6)  # hole and thickness of the ring the screw threads through once, at the inner face
# The cover's inner face is the print plane at 1.6, so the tabs end there. Beside the adapter flange and
# wider towards the cover's sides, their lip stands 1.3 high at its root and 0.8 at its tip, and its width
# times the square of its root height exceeds that of the 2.0 cover's tabs.
COVER_TAB_Y = (10.5, 18.0)  # |y| range of the two front hook tabs, beside the adapter flange
COVER_TAB_FOOT = 0.3  # vertical front face of a tab above the underside
COVER_TAB_REACH = 0.8  # tab tip in front of the cover edge
COVER_TAB_HEADROOM = 0.35  # space above the tabs so the cover can swing out about their lower edge
COVER_COLUMN_NOTCH_RADIUS = (contract.ADAPTER_COLUMN_DIAMETER + 0.4) / 2 + 1.2 + SPLIT_CLEARANCE
COVER_LABEL = (30.3, 20.8, 0.2, 47.45)  # recess for a 30 × 20 label: length, width, depth, centre x; in front of the cutoff pocket
COVER_NAIL_NOTCH = (1.8, 8.0, 0.4, 5.0)  # depth in x from the rear face, width, height, centre y; 1.2 of cover stays above it
# The cover forms the rear R3 edge up to the bottom-wall top, so the rear wall of the bottom shell
# over the cover ends 1.2 or more thick instead of in a feather edge. Where these y ranges cross the
# rear edge, the bottom shell comes down to the underside through notches in the cover, so that the
# rear wall stands on the print plate and spans at most 9 mm between two feet. The gaps between the
# feet keep the cell plug, the cover-screw pad and the support tubes of the rear bosses free.
COVER_REAR_FEET_Y = ((-19.5, -16.3), (-7.7, 0.5), (9.45, 11.1), (17.9, 19.5))
# Front end of each foot; the foot under the cell connector stays under the rear wall, so the plug
# comes out downwards past it, and the foot beside the cutoff's lead room stays as short.
COVER_REAR_FEET_FRONT_X = (4.5, 2.0, 2.0, 4.5)
# Between the two left feet the rounded rear corner of the cavity leaves the wall thicker than the
# 1.5 rear wall above the cover; below 45° from the rear-wall face that extra wall is removed, so it
# does not hang over the cover opening when printed.
COVER_REAR_CORNER_RELIEF_Y = (11.1, 17.9)

# Volume wheel
WHEEL_HEX_ACROSS_FLATS = 1.70
WHEEL_HEX_LENGTH = 2.6  # ends 0.5 above the PCB; the Alps drawing gives the 1.72 hex only over the lower 1.0 of the rotor
WHEEL_BORE_DIAMETER = contract.WHEEL_BORE_DIAMETER
WHEEL_BORE_DEPTH = contract.WHEEL_BORE_DEPTH
WHEEL_KNURL_COUNT = 36
WHEEL_KNURL_RADIUS = 0.45
WHEEL_EDGE_CHAMFER = 0.3
WHEEL_PIN_DIAMETER = contract.WHEEL_PIN_DIAMETER
WHEEL_COLLAR_DIAMETER = contract.WHEEL_COLLAR_DIAMETER
WHEEL_AXIAL_PLAY = contract.WHEEL_AXIAL_PLAY
WHEEL_RELIEF_DIAMETER = contract.WHEEL_RELIEF_DIAMETER
WHEEL_RELIEF_DEPTH = contract.WHEEL_RELIEF_DEPTH
WHEEL_GUARD_TIP_HEIGHT = 1.2  # vertical face at the tip of the lower guard rib

# Start/Stop cap on the TL1240RQ plunger
CAP_DIAMETER = 10.0
CAP_OPENING_DIAMETER = 10.6 + HOLE_ALLOWANCE
CAP_FLANGE_DIAMETER = 13.0
# The cap stands 1.0 proud, so that at the lowest plunger, the highest top boss and the shortest cap
# its touch face still reaches the top face at the end of the full travel.
CAP_PROUD = contract.START_STOP_CAP_PROUD
CAP_TOP_Z = contract.BODY_HEIGHT + CAP_PROUD
# The flange has a flat top under the top wall, so that a sideways offset of the cap does not close
# the gap above it; the gap takes the tallest plunger, the lowest top boss and the cap height
# tolerance with 0.1 to spare. Below the flange a 45° cone joins the socket walls, so that the cap
# prints standing on its socket without support.
CAP_FLANGE_TOP_GAP = contract.START_STOP_CAP_FLANGE_GAP
CAP_FLANGE_TOP_Z = contract.INNER_Z_MAX - CAP_FLANGE_TOP_GAP
CAP_SEAT_Z = contract.PCB_TOP_Z + contract.START_STOP_PLUNGER_HEIGHT  # plunger top
# x × y of the TL1240RQ plunger: 4.50 across its two prongs; in y the snap hooks at the prong tops
# reach the 6.0 body width in the side view of the E-Switch drawing, where they carry no dimension.
CAP_PLUNGER = (4.5, 6.0)
CAP_SOCKET_DEPTH = 1.1  # the socket walls stay above the switch body at the lowest plunger and the full travel
CAP_SOCKET_WALL = 1.2
CAP_SOCKET_PLAY = 0.2  # per side around the plunger, so that the cap centres in its opening
CAP_TOP_CHAMFER = 0.5
CAP_DISH = (7.0, 0.3)  # diameter and depth of the tactile dish on the cap

# Filter knob extender on the JS203011SCQN actuator
KNOB_STEM = contract.KNOB_STEM  # through the slot in the top wall
KNOB_LOWER_STEM = (5.0, 4.2)  # below the top wall, around the actuator socket
KNOB_SKIRT = contract.KNOB_SKIRT  # retains the knob and covers the slot in every position
KNOB_SKIRT_TOP_Z = contract.KNOB_SKIRT_TOP_Z
KNOB_SKIRT_EDGE = 0.7  # thickness of the skirt at its ends; its underside rises at 45° from the lower stem
KNOB_TOP_Z = contract.BODY_HEIGHT + contract.KNOB_PROUD
KNOB_ACTUATOR = contract.FILTER_SWITCH_ACTUATOR[:2]  # x along the travel, y across it
KNOB_ACTUATOR_TOP_Z = contract.filter_switch_actuator_top_z()
KNOB_BOTTOM_Z = KNOB_ACTUATOR_TOP_Z - contract.KNOB_SOCKET_DEPTH
KNOB_TOP_CHAMFER = 0.4
KNOB_PLATE_CHAMFER = 0.3
# Raw, Murmur, BPM at the knob positions: offset along the slot and the side of the slot. R and B
# stand on one side and M on the other, so each letter has 4 mm along the slot instead of 2 mm.
FILTER_LABELS = (("R", -2.0, -1), ("M", 0.0, 1), ("B", 2.0, -1))
FILTER_LABEL_HEIGHT = 3.2
FILTER_LABEL_OFFSET_Y = 5.0
FILTER_TICK = (1.2, 0.6, 3.2)  # across the slot, along it, centre distance from the slot axis
VOLUME_MARK_HEIGHT = 4.0

# Support pad under the chestpiece bell rim
PAD_DIAMETER = 39.0
PAD_THICKNESS = 1.0
PAD_SCREW_ACCESS_DIAMETER = 6.6
# Half ring under the pad around the rear half of the bell: it follows the bell flank 0.2 away and
# takes side and rearward loads on the head into the housing instead of the stem and the adapter
# neck. The front half stays open, so the head slides onto the pad along its stem.
PAD_RING_HEIGHT = 0.8
PAD_RING_OUTER_DIAMETER = 42.0  # 0.5 from the adapter flange
PAD_RING_CLEARANCE = 0.2
CHESTPIECE_BELL_HEIGHT = 5.0  # bell face to the head body in the chestpiece model, estimated

# Assembly nest: the top shell lies in it face down, so that the bench does not press the cap and
# the knob onto their switches while the shell screws are driven.
NEST_BASE_THICKNESS = 4.5
NEST_POCKET_DEPTH = 3.0
NEST_POCKET_MARGIN = 1.5  # around the cap, the status light pipe flange and the knob stem over its travel
NEST_RIM_HEIGHT = 4.0  # ends at z 23.0, above the wheel slots (z 22.2)
NEST_RIM_CLEARANCE = 0.5
NEST_RIM_WALL = 2.4
NEST_FINGER_GAP_X = (40.0, 60.0)  # rim left open on both sides to lift the housing out
NEST_WHEEL_GAP_MARGIN = 1.0  # rim left open beside the wheel guard ribs

# Chestpiece adapter
ADAPTER_FLANGE = (64.5, 81.5, -10.0, 10.0)
ADAPTER_FLANGE_EARS = (75.5, 81.5, 13.0)  # x range and |y| of the ears around the M2 screws
# The ears widen at 45° from the flange towards the rear, so that they print without support with
# the adapter standing on its rear face.
ADAPTER_FLANGE_THICKNESS = 2.0
ADAPTER_NECK_REAR_X = 64.5
ADAPTER_NECK_HALF_WIDTH = 6.0
ADAPTER_NECK_FRONT_GAP = 0.5  # neck front face to the head body
ADAPTER_WALL_BELOW_BORE = 1.6
ADAPTER_CHANNEL_DIAMETER = 2.0
ADAPTER_COLUMN_TOP_Z = contract.PCB_BOTTOM_Z - contract.GASKET_COMPRESSED
ADAPTER_SEAL_RIM_INNER_DIAMETER = 7.4
ADAPTER_SEAL_RIM_HEIGHT = 0.4
ADAPTER_FLANGE_CORNER_RADIUS = 1.0


@dataclass
class Part:
    reference: str
    name: str
    solid: Solid
    material: str = "-"
    printed: bool = True
    print_rotation: tuple[float, float, float] = (0.0, 0.0, 0.0)  # degrees about x, y, z
    print_note: str = ""
    copies: int = 1
    print_helpers: list[Solid] = field(default_factory=list)  # designed supports, print only
    tags: set[str] = field(default_factory=set)


# Geometry helpers


def prism_from_xz(points: list[tuple[float, float]], y_min: float, y_max: float) -> Solid:
    """Prism of a polygon drawn in the x-z plane, extruded from y_min to y_max."""
    face = Face(Wire.make_polygon([Vector(x, y_min, z) for x, z in points]))
    return Solid.extrude(face, Vector(0, y_max - y_min, 0))


def prism_from_yz(points: list[tuple[float, float]], x_min: float, x_max: float) -> Solid:
    """Prism of a polygon drawn in the y-z plane, extruded from x_min to x_max."""
    face = Face(Wire.make_polygon([Vector(x_min, y, z) for y, z in points]))
    return Solid.extrude(face, Vector(x_max - x_min, 0, 0))


def hexagon_prism_z(center_x: float, center_y: float, across_flats: float, z_min: float, z_max: float) -> Solid:
    circumradius = across_flats / math.sqrt(3.0)
    points = [
        Vector(center_x + circumradius * math.cos(math.radians(60 * index)), center_y + circumradius * math.sin(math.radians(60 * index)), z_min)
        for index in range(6)
    ]
    return Solid.extrude(Face(Wire.make_polygon(points)), Vector(0, 0, z_max - z_min))


def cone_z(center_x: float, center_y: float, bottom_diameter: float, top_diameter: float, z_min: float, z_max: float) -> Solid:
    return Pos(center_x, center_y, z_min) * Cone(
        bottom_diameter / 2, top_diameter / 2, z_max - z_min, align=(Align.CENTER, Align.CENTER, Align.MIN)
    )


def cone_x(center_y: float, center_z: float, start_diameter: float, end_diameter: float, x_min: float, x_max: float) -> Solid:
    cone = Cone(start_diameter / 2, end_diameter / 2, x_max - x_min, align=(Align.CENTER, Align.CENTER, Align.MIN))
    return Pos(x_min, center_y, center_z) * (Rot(0, 90, 0) * cone)


def union(solids: list[Solid]) -> Solid:
    result = solids[0]
    for solid in solids[1:]:
        result = result + solid
    return result


def outer_body() -> Solid:
    return rounded_box(
        0, contract.BODY_LENGTH, -contract.BODY_WIDTH / 2, contract.BODY_WIDTH / 2, 0, contract.BODY_HEIGHT,
        contract.RADIUS_PLAN_CORNER, contract.RADIUS_EDGE,
    )


def inner_cavity() -> Solid:
    return rounded_box(
        contract.INNER_X_MIN, contract.INNER_X_MAX, -contract.INNER_Y_HALF, contract.INNER_Y_HALF,
        contract.INNER_Z_MIN, contract.INNER_Z_MAX, contract.RADIUS_PLAN_CORNER - contract.WALL_SIDE,
    )


def side_wall_region(side: int, x_min: float, x_max: float, z_min: float, z_max: float) -> Solid:
    inner, outer = side * (contract.INNER_Y_HALF - 0.1), side * (contract.BODY_WIDTH / 2 + 1.0)
    return box(x_min, x_max, min(inner, outer), max(inner, outer), z_min, z_max)


# Markings


def surface_plane(origin: tuple[float, float, float], reading_direction: tuple[float, float, float], outward_normal: tuple[float, float, float]) -> Plane:
    return Plane(origin=origin, x_dir=reading_direction, z_dir=outward_normal)


def deboss(sketch, plane: Plane, depth: float) -> Solid:
    """Cutting tool that sinks a sketch ``depth`` into the surface the plane lies on."""
    lifted = plane.offset(0.02)
    placed = lifted * sketch
    return extrude(placed, amount=depth + 0.02, dir=-plane.z_dir)


def text_sketch(text: str, height: float):
    return Text(text, font_size=height, font=MARK_FONT, font_style=FontStyle.BOLD, align=(Align.CENTER, Align.CENTER))


def headphone_sketch(size: float = 4.0):
    radius = size / 2
    band = Circle(radius) - Circle(radius - 0.55)
    band = band & (Pos(0, radius / 2) * Rectangle(size + 1, radius))
    cups = Pos(-radius + 0.35, -0.5) * Rectangle(0.9, 1.8) + Pos(radius - 0.35, -0.5) * Rectangle(0.9, 1.8)
    return band + cups


def arrow_sketch(length: float, width: float):
    head = width * 1.6
    return Polygon((0, 0), (head, head / 2 + 0.0), (head, width / 2), (length, width / 2), (length, -width / 2), (head, -width / 2), (head, -head / 2), align=None)


# Housing


def top_shell_openings() -> list[Solid]:
    rear_outer, rear_inner = -1.0, contract.WALL_REAR + 0.01
    top_outer, top_inner = contract.BODY_HEIGHT + 1.0, contract.INNER_Z_MAX - 0.01
    jack_y, jack_z = JACK_AXIS
    usb_y, usb_z = USB_AXIS
    charge_pipe_axis_z = contract.PCB_TOP_Z + 0.3
    slot_x, slot_y = contract.FILTER_SLOT
    openings = [
        cylinder_x(jack_y, jack_z, JACK_OPENING_DIAMETER, rear_outer, rear_inner),
        stadium_x(usb_y, usb_z, 8.8, 3.0, rear_outer, rear_inner),
        contract.usb_recess(),
        contract.jack_counterbore(),
        cylinder_x(-3.0, charge_pipe_axis_z, LIGHT_PIPE_HOLE + HOLE_ALLOWANCE, rear_outer, rear_inner),
        cylinder_z(contract.START_STOP_X, 0.0, CAP_OPENING_DIAMETER, top_inner, top_outer),
        cylinder_z(*contract.DISPLAY_CENTRE, contract.DISPLAY_WINDOW_DIAMETER, top_inner, top_outer),
        cylinder_z(*contract.DISPLAY_CENTRE, contract.LENS_POCKET[0], contract.BODY_HEIGHT - contract.LENS_POCKET[1], top_outer),
        cylinder_z(contract.STATUS_LIGHT_X, 0.0, LIGHT_PIPE_HOLE + HOLE_ALLOWANCE, LIGHT_SHROUD[2] - 1, top_outer),
        cylinder_z(contract.STATUS_LIGHT_X, 0.0, 3.6, contract.BODY_HEIGHT - 0.8, top_outer),
        box(contract.FILTER_SWITCH_X - slot_x / 2, contract.FILTER_SWITCH_X + slot_x / 2, -slot_y / 2, slot_y / 2, top_inner, top_outer),
        cone_z(
            *contract.CHESTPIECE_AXIS,
            THUMB_DISH_DIAMETER - 2 * THUMB_DISH_DEPTH,
            THUMB_DISH_DIAMETER,
            contract.BODY_HEIGHT - THUMB_DISH_DEPTH,
            contract.BODY_HEIGHT,
        )
        + cylinder_z(*contract.CHESTPIECE_AXIS, THUMB_DISH_DIAMETER, contract.BODY_HEIGHT - 0.001, top_outer),
    ]
    # The jack nose reaches into the rear wall, so the top shell can only come down over it with the
    # opening open to the split; the bottom shell closes it below the nose.
    openings.append(box(rear_outer, rear_inner, jack_y - JACK_OPENING_DIAMETER / 2, jack_y + JACK_OPENING_DIAMETER / 2, contract.SHELL_SPLIT_Z - 1.0, jack_z))
    for side in (1, -1):
        # The wheel rim stands out of the side wall, so the slot is open down to the split as well.
        openings.append(side_wall_region(side, *WHEEL_SLOT_X, contract.SHELL_SPLIT_Z - 1.0, WHEEL_SLOT_Z[1]))
    return openings


def opening_chamfers() -> list[Solid]:
    """Chamfers on the outer edges of the openings; applied to both shells."""
    c = EDGE_CHAMFER
    top = contract.BODY_HEIGHT
    jack_y, jack_z = JACK_AXIS
    counterbore_diameter, _ = contract.JACK_COUNTERBORE
    slot_x, slot_y = contract.FILTER_SLOT
    tools = [
        cone_z(contract.START_STOP_X, 0, CAP_OPENING_DIAMETER + 2 * c + 0.04, CAP_OPENING_DIAMETER - 0.04, top - c - 0.02, top + 0.02),
        extrude(
            Plane.XY.offset(top + 0.02) * Pos(contract.FILTER_SWITCH_X, 0) * Rectangle(slot_x + 2 * c + 0.04, slot_y + 2 * c + 0.04),
            amount=c + 0.04, dir=(0, 0, -1), taper=45,
        ),
        cone_x(jack_y, jack_z, counterbore_diameter + 2 * c + 0.04, counterbore_diameter - 0.04, -0.02, c + 0.02),
    ]
    window_height = WHEEL_SLOT_Z[1] - WHEEL_SLOT_Z[0]
    window_center_z = (WHEEL_SLOT_Z[0] + WHEEL_SLOT_Z[1]) / 2
    for side in (1, -1):
        plane = Plane(origin=(contract.WHEEL_AXIS_X, side * (contract.BODY_WIDTH / 2 + 0.02), window_center_z), x_dir=(1, 0, 0), z_dir=(0, side, 0))
        tools.append(extrude(plane * Rectangle(WHEEL_SLOT_X[1] - WHEEL_SLOT_X[0] + 2 * c, window_height + 2 * c), amount=c + 0.04, dir=(0, -side, 0), taper=45))
    for reference in ("H2", "H3", "H4", "H5"):
        hole_x, hole_y = contract.MOUNTING_HOLES[reference]
        tools.append(cone_z(hole_x, hole_y, SCREW_HEAD_RECESS_M2_5 + 2 * c + 0.04, SCREW_HEAD_RECESS_M2_5 - 0.04, -0.02, c + 0.02))
    return tools


def wheel_guard_rib(side: int, upper: bool) -> Solid:
    """Rib along the upper or lower edge of a wheel window, standing beyond the wheel rim.

    A flat object or the palm lying against the side meets the ribs before the rim; the thumb
    reaches the rim between them. The upper rib belongs to the top shell; its outer face rises at
    45° and meets the R3 edge tangentially, so that it prints face down without support. The lower
    rib belongs to the bottom-shell tongue; its underside falls back to the wall at 45°.
    """
    wall = contract.BODY_WIDTH / 2
    tip = contract.WHEEL_AXIS_Y + contract.WHEEL_DIAMETER / 2 + contract.WHEEL_GUARD_BEYOND_RIM
    root = wall - 1.5
    if upper:
        face = WHEEL_SLOT_Z[1]
        edge_centre_y, edge_centre_z = wall - contract.RADIUS_EDGE, contract.BODY_HEIGHT - contract.RADIUS_EDGE
        tangent = (edge_centre_y + contract.RADIUS_EDGE / math.sqrt(2), edge_centre_z + contract.RADIUS_EDGE / math.sqrt(2))
        tip_top = tangent[0] + tangent[1] - tip
        if tip_top >= face + WHEEL_GUARD_TIP_HEIGHT:
            points = [(root, face), (tip, face), (tip, tip_top), tangent, (root, tangent[1])]
        else:
            # A rib this far out cannot meet the R3 edge tangentially: its 45° face runs up to the top
            # face instead and replaces the R3 edge over the window length.
            tip_top = face + WHEEL_GUARD_TIP_HEIGHT
            top_face_y = tip + tip_top - contract.BODY_HEIGHT
            points = [(root, face), (tip, face), (tip, tip_top), (top_face_y, contract.BODY_HEIGHT), (root, contract.BODY_HEIGHT)]
        x_min, x_max = WHEEL_SLOT_X
    else:
        face = WHEEL_SLOT_Z[0]
        tip_bottom = face - WHEEL_GUARD_TIP_HEIGHT
        wall_meeting = tip_bottom - (tip - wall)
        points = [(root, face), (tip, face), (tip, tip_bottom), (wall, wall_meeting), (root, wall_meeting)]
        x_min, x_max = WHEEL_SLOT_X[0] + contract.TONGUE_CLEARANCE, WHEEL_SLOT_X[1] - contract.TONGUE_CLEARANCE
    return prism_from_yz([(side * y, z) for y, z in points], x_min, x_max)


def housing_marks_top_shell() -> list[Solid]:
    if not MARKINGS:
        return []
    top = contract.BODY_HEIGHT
    reading = (0, -1, 0)  # read from behind with the front ahead
    tools = []
    tick_across, tick_along, tick_y = FILTER_TICK
    for label, offset, side in FILTER_LABELS:
        x = contract.FILTER_SWITCH_X + offset
        tools.append(deboss(text_sketch(label, FILTER_LABEL_HEIGHT), surface_plane((x, side * FILTER_LABEL_OFFSET_Y, top), reading, (0, 0, 1)), LEGEND_DEPTH))
        tools.append(deboss(Rectangle(tick_across, tick_along), surface_plane((x, side * tick_y, top), reading, (0, 0, 1)), LEGEND_DEPTH))
    for side in (1, -1):
        wall_y = side * contract.BODY_WIDTH / 2
        reading_side = (-side, 0, 0)
        center_z = (WHEEL_SLOT_Z[0] + WHEEL_SLOT_Z[1]) / 2
        mark_distance = 1.0 + VOLUME_MARK_HEIGHT / 2  # from the window end to the mark centre
        tools.append(deboss(text_sketch("+", VOLUME_MARK_HEIGHT), surface_plane((WHEEL_SLOT_X[1] + mark_distance, wall_y, center_z), reading_side, (0, side, 0)), LEGEND_DEPTH))
        tools.append(deboss(text_sketch("–", VOLUME_MARK_HEIGHT), surface_plane((WHEEL_SLOT_X[0] - mark_distance, wall_y, center_z), reading_side, (0, side, 0)), LEGEND_DEPTH))
    inner_top = surface_plane((21.0, -10.0, contract.INNER_Z_MAX), (1, 0, 0), (0, 0, -1))
    tools.append(deboss(text_sketch(f"DS HSG-T REV {REVISION}", 2.5), inner_top, MARK_DEPTH_INSIDE))
    return tools


def housing_marks_bottom_shell() -> list[Solid]:
    if not MARKINGS:
        return []
    rear = (0, -1, 0)
    jack_y, _ = JACK_AXIS
    usb_y, _ = USB_AXIS
    tools = [
        deboss(text_sketch("USB", 2.6), surface_plane((0.0, usb_y, 9.0), rear, (-1, 0, 0)), MARK_DEPTH_OUTSIDE),
        deboss(headphone_sketch(4.0), surface_plane((0.0, jack_y, 9.0), rear, (-1, 0, 0)), MARK_DEPTH_OUTSIDE),
        deboss(text_sketch(f"DS HSG-B REV {REVISION}", 3.0), surface_plane((104.0, 0.0, contract.WALL_BOTTOM), (1, 0, 0), (0, 0, 1)), MARK_DEPTH_INSIDE),
    ]
    return tools


def top_shell() -> Part:
    body = outer_body() - inner_cavity()
    shell = body & box(-1, contract.BODY_LENGTH + 1, -contract.BODY_WIDTH, contract.BODY_WIDTH, contract.SHELL_SPLIT_Z, contract.BODY_HEIGHT + 1)
    rib_width, rib_bottom = TOP_BOSS_RIB
    for hole_x, hole_y in contract.MOUNTING_HOLES.values():
        shell += cylinder_z(hole_x, hole_y, contract.BOSS_DIAMETER, contract.PCB_TOP_Z, contract.INNER_Z_MAX + 0.5)
        wall_y = math.copysign(contract.INNER_Y_HALF + 0.5, hole_y)
        shell += box(hole_x - rib_width / 2, hole_x + rib_width / 2, min(hole_y, wall_y), max(hole_y, wall_y), rib_bottom, contract.INNER_Z_MAX + 0.5)
    for side in (1, -1):
        axis_y = side * contract.WHEEL_AXIS_Y
        wheel_top = contract.WHEEL_BOTTOM_Z + contract.WHEEL_THICKNESS
        collar_bottom = wheel_top + WHEEL_AXIAL_PLAY
        pin_bottom = wheel_top - WHEEL_BORE_DEPTH + WHEEL_AXIAL_PLAY
        shell += cylinder_z(contract.WHEEL_AXIS_X, axis_y, WHEEL_COLLAR_DIAMETER, collar_bottom, contract.INNER_Z_MAX + 0.5)
        shell += cylinder_z(contract.WHEEL_AXIS_X, axis_y, WHEEL_PIN_DIAMETER, pin_bottom, collar_bottom + 0.1)
    shroud_inner, shroud_outer, shroud_bottom = LIGHT_SHROUD
    shell += cylinder_z(contract.STATUS_LIGHT_X, 0.0, shroud_outer, shroud_bottom, contract.INNER_Z_MAX + 0.5)
    shell -= cylinder_z(contract.STATUS_LIGHT_X, 0.0, shroud_inner, shroud_bottom - 1, contract.INNER_Z_MAX - 1.2)
    for opening in top_shell_openings() + opening_chamfers() + housing_marks_top_shell():
        shell -= opening
    shell -= contract.pcb_edge_relief()
    for side in (1, -1):
        shell += wheel_guard_rib(side, upper=True)
    for hole_x, hole_y in contract.MOUNTING_HOLES.values():
        shell -= cylinder_z(hole_x, hole_y, INSERT_HOLE_M2_5, contract.PCB_TOP_Z - 1.0, contract.PCB_TOP_Z + INSERT_HOLE_DEPTH_M2_5)
        shell -= cone_z(hole_x, hole_y, INSERT_HOLE_M2_5 + 2 * LEAD_IN_CHAMFER, INSERT_HOLE_M2_5, contract.PCB_TOP_Z - 0.01, contract.PCB_TOP_Z + LEAD_IN_CHAMFER)
    return Part(
        "HSG-T",
        "Top shell",
        shell,
        material="PETG",
        print_rotation=(180.0, 0.0, 0.0),
        print_note="outer top face on the plate; the dish, the cap hole and the slots print as first layers; a designed ring in the lens pocket carries its floor and breaks out after printing",
        print_helpers=[lens_pocket_support()],
    )


def lens_pocket_support() -> Solid:
    """Ring in the lens pocket, printed with the top shell, that carries the pocket floor around the window."""
    centre_x, centre_y = contract.DISPLAY_CENTRE
    pocket_diameter, pocket_depth = contract.LENS_POCKET
    ring = cylinder_z(centre_x, centre_y, pocket_diameter - 0.4, contract.BODY_HEIGHT - pocket_depth + SUPPORT_GAP, contract.BODY_HEIGHT)
    return ring - cylinder_z(centre_x, centre_y, contract.DISPLAY_WINDOW_DIAMETER + 0.4, contract.BODY_HEIGHT - pocket_depth, contract.BODY_HEIGHT + 1)


def battery_cover_shape(clearance: float = 0.0, tab_headroom: float = 0.0) -> Solid:
    """Battery cover plate with its two front hook tabs, grown by ``clearance`` for the bottom-shell cut.

    The tabs lean forward at 45°: the bottom wall in front of the cover overlaps them from inside,
    so the cover front cannot drop once the rear screw holds the cover against the tabs. The plate
    has a notch at the front middle so that 1.2 of bottom wall stays around the adapter opening.
    """
    rear_x, front_x, _, half_width = contract.COVER
    z_min, z_max = -1.0, contract.WALL_BOTTOM + clearance
    plate = rounded_box(rear_x - clearance, front_x + clearance, -half_width - clearance, half_width + clearance, z_min, z_max, 3.0 + clearance)
    plate -= cylinder_z(*contract.ACOUSTIC_HOLE, 2 * (COVER_COLUMN_NOTCH_RADIUS - clearance), z_min - 1, z_max + 1)
    for (foot_y_min, foot_y_max), foot_front_x in zip(COVER_REAR_FEET_Y, COVER_REAR_FEET_FRONT_X):
        plate -= box(rear_x - 2.0, foot_front_x - clearance, foot_y_min + clearance, foot_y_max - clearance, z_min - 1, z_max + 1)
    shift = 0.414 * clearance  # the 45° face moves by clearance × (√2 − 1) along z where it meets a vertical face
    foot, reach = COVER_TAB_FOOT, COVER_TAB_REACH
    top = contract.WALL_BOTTOM + max(clearance, tab_headroom)
    profile = [
        (front_x - 1.0, z_min),
        (front_x + foot + clearance, z_min),
        (front_x + foot + clearance, foot - shift),
        (front_x + reach + clearance, reach - shift),
        (front_x + reach + clearance, top),
        (front_x - 1.0, top),
    ]
    for side in (1, -1):
        tab_inner, tab_outer = COVER_TAB_Y[0] - clearance, COVER_TAB_Y[1] + clearance
        plate += prism_from_xz(profile, min(side * tab_inner, side * tab_outer), max(side * tab_inner, side * tab_outer))
    return plate


def cover_cut_for_bottom_shell() -> Solid:
    return battery_cover_shape(SPLIT_CLEARANCE, COVER_TAB_HEADROOM)


def cover_tab_backing() -> Solid:
    """Thickens the bottom wall above the hook tabs so that the 45° overlap does not end in a thin edge."""
    front_x = contract.COVER[1]
    blocks = []
    for side in (1, -1):
        inner, outer = side * (COVER_TAB_Y[0] - 1.0), side * contract.INNER_Y_HALF
        blocks.append(box(front_x, front_x + COVER_TAB_REACH + 2.0, min(inner, outer), max(inner, outer), contract.WALL_BOTTOM - 0.1, contract.WALL_BOTTOM + 1.6))
    return union(blocks)


def cell_rib(side: int, center_x: float, rib_inner: float | None = None, width: float = CELL_RIB_WIDTH) -> Solid:
    """Rib from the side wall that locates the cell; its underside rises at 45° from the bottom-wall strip."""
    rib_inner = abs(contract.CELL[3]) + CELL_PLAY if rib_inner is None else rib_inner
    wall = contract.INNER_Y_HALF + 0.3
    bottom = contract.WALL_BOTTOM + SPLIT_CLEARANCE
    points = [
        (wall, 11.5),
        (rib_inner, 11.5),
        (rib_inner, bottom + (LEDGE_INNER_Y - rib_inner)),
        (LEDGE_INNER_Y, bottom),
        (LEDGE_INNER_Y, contract.WALL_BOTTOM - 0.1),
        (wall, contract.WALL_BOTTOM - 0.1),
    ]
    return prism_from_yz([(side * y, z) for y, z in points], center_x - width / 2, center_x + width / 2)


def below_split_or_inside_cavity() -> Solid:
    """Bottom-shell material may reach into the walls below the split; above it, the walls belong to the top shell."""
    gap = SPLIT_CLEARANCE
    below = box(-1, contract.BODY_LENGTH + 1, -contract.BODY_WIDTH, contract.BODY_WIDTH, -1, BOTTOM_SHELL_TOP_Z)
    inside = rounded_box(
        contract.INNER_X_MIN + gap, contract.INNER_X_MAX - gap, -contract.INNER_Y_HALF + gap, contract.INNER_Y_HALF - gap,
        contract.SHELL_SPLIT_Z - 0.1, contract.BODY_HEIGHT, contract.RADIUS_PLAN_CORNER - contract.WALL_SIDE - gap,
    )
    return below + inside


def rear_boss_ribs(center_x: float, center_y: float, underside_z: float, flat_until: float) -> Solid:
    """Ribs from a rear boss to the rear wall and the nearer side wall.

    The side rib keeps the boss underside flat out to ``flat_until`` from the boss axis, then
    descends at 45° to the bottom-wall strip beside the cover, so that it prints without support.
    """
    side = 1 if center_y > 0 else -1
    wall = contract.INNER_Y_HALF + 0.3
    rib_top = contract.PCB_BOTTOM_Z - 0.5
    flat_end = abs(center_y) + flat_until
    slope_end_z = max(contract.WALL_BOTTOM + SPLIT_CLEARANCE, underside_z - (LEDGE_INNER_Y - flat_end))
    points = [
        (abs(center_y), rib_top),
        (wall, rib_top),
        (wall, contract.WALL_BOTTOM - 0.1),
        (LEDGE_INNER_Y, contract.WALL_BOTTOM - 0.1),
        (LEDGE_INNER_Y, slope_end_z),
        (flat_end + (underside_z - slope_end_z), slope_end_z),
        (flat_end, underside_z),
        (abs(center_y), underside_z),
    ]
    to_side = prism_from_yz([(side * y, z) for y, z in points], center_x - RIB_WIDTH / 2, center_x + RIB_WIDTH / 2)
    to_rear = box(contract.INNER_X_MIN - 0.3, center_x, center_y - RIB_WIDTH / 2, center_y + RIB_WIDTH / 2, underside_z, rib_top)
    return (to_side + to_rear) & below_split_or_inside_cavity()


def bulkhead() -> Solid:
    """Front wall of the cell bay; its lower part leans forward at 45° onto the bottom wall in front of the cover."""
    front_of_cell_bay = contract.BULKHEAD_X[0]
    points = [
        (front_of_cell_bay, BOTTOM_SHELL_TOP_Z),
        (front_of_cell_bay, 5.9),
        (66.4, contract.WALL_BOTTOM),
        (66.4, 1.2),
        (67.8, 1.2),
        (67.8, contract.WALL_BOTTOM),
        (contract.BULKHEAD_X[1], 7.7),
        (contract.BULKHEAD_X[1], BOTTOM_SHELL_TOP_Z),
    ]
    wall = prism_from_xz(points, -contract.INNER_Y_HALF - 0.3, contract.INNER_Y_HALF + 0.3)
    return wall - cylinder_z(*contract.ACOUSTIC_HOLE, contract.ADAPTER_COLUMN_DIAMETER + 1.4, 0, contract.SHELL_SPLIT_Z + 1)


def alignment_lip() -> Solid:
    """Lip of the bottom shell inside the top-shell wall: aligns the shells and forms a labyrinth at the split."""
    outer_offset = LIP_CLEARANCE
    inner_offset = LIP_CLEARANCE + LIP_THICKNESS
    corner = contract.RADIUS_PLAN_CORNER - contract.WALL_SIDE
    z_max = contract.SHELL_SPLIT_Z + LIP_HEIGHT

    def ring(offset_outside: float, offset_inside: float, bottom: float, top: float) -> Solid:
        outer = rounded_box(
            contract.INNER_X_MIN + offset_outside, contract.INNER_X_MAX - offset_outside,
            -contract.INNER_Y_HALF + offset_outside, contract.INNER_Y_HALF - offset_outside, bottom, top, corner - offset_outside,
        )
        inner = rounded_box(
            contract.INNER_X_MIN + offset_inside, contract.INNER_X_MAX - offset_inside,
            -contract.INNER_Y_HALF + offset_inside, contract.INNER_Y_HALF - offset_inside, bottom - 1, top + 1, corner - offset_inside,
        )
        return outer - inner

    # Below the split the lip grows out of the wall on a 45° ledge, so that the ledge prints without
    # support; above the split it stands 0.2 inside the top shell.
    ledge_depth = inner_offset + 0.3
    ledge_bottom = LIP_JOINT_BOTTOM_Z - ledge_depth
    lip = ring(outer_offset, inner_offset, LIP_JOINT_BOTTOM_Z, z_max) + ring(-0.3, inner_offset, LIP_JOINT_BOTTOM_Z, BOTTOM_SHELL_TOP_Z)
    inner_length = contract.INNER_X_MAX - contract.INNER_X_MIN - 2 * inner_offset
    inner_width = 2 * (contract.INNER_Y_HALF - inner_offset)
    centre = ((contract.INNER_X_MIN + contract.INNER_X_MAX) / 2, 0.0)
    sloped_face = Plane.XY.offset(LIP_JOINT_BOTTOM_Z + 0.01) * Pos(*centre) * RectangleRounded(inner_length, inner_width, corner - inner_offset)
    sloped_inside = extrude(sloped_face, amount=ledge_depth + 0.02, dir=(0, 0, -1), taper=-45)
    into_wall = rounded_box(
        contract.INNER_X_MIN - 0.3, contract.INNER_X_MAX + 0.3, -contract.INNER_Y_HALF - 0.3, contract.INNER_Y_HALF + 0.3,
        ledge_bottom, LIP_JOINT_BOTTOM_Z + 0.01, corner + 0.3,
    )
    ledge = into_wall - sloped_inside
    lip += ledge
    return lip & box(LIP_START_X, contract.BODY_LENGTH, -contract.BODY_WIDTH, contract.BODY_WIDTH, ledge_bottom, z_max)


def bottom_shell() -> Part:
    body = outer_body() - inner_cavity()
    shell = body & box(-1, contract.BODY_LENGTH + 1, -contract.BODY_WIDTH, contract.BODY_WIDTH, -1, BOTTOM_SHELL_TOP_Z)
    shell += contract.bottom_shell_tongues(outer_body() - inner_cavity())
    shell += cover_tab_backing()
    shell += alignment_lip()
    shell += bulkhead()
    for side in (1, -1):
        for rib_x in CELL_RIB_POSITIONS_X:
            shell += cell_rib(side, rib_x)
        stop_x_min, stop_x_max, stop_inner = CELL_REAR_STOP
        shell += cell_rib(side, (stop_x_min + stop_x_max) / 2, rib_inner=stop_inner, width=stop_x_max - stop_x_min)

    h1_x, h1_y = contract.MOUNTING_HOLES["H1"]
    shell += cylinder_z(h1_x, h1_y, contract.BOSS_DIAMETER, H1_BOSS_BOTTOM_Z, contract.PCB_BOTTOM_Z)
    shell += rear_boss_ribs(h1_x, h1_y, H1_BOSS_BOTTOM_Z, flat_until=2.8)
    cover_x, cover_y = contract.COVER_SCREW
    shell += cylinder_z(cover_x, cover_y, contract.BOSS_DIAMETER, COVER_BOSS_RIB_BOTTOM_Z, contract.PCB_BOTTOM_Z)
    shell += rear_boss_ribs(cover_x, cover_y, COVER_BOSS_RIB_BOTTOM_Z, flat_until=contract.COVER_SCREW_BOSS_DIAMETER / 2 + 0.4)
    for reference in ("H2", "H3", "H4", "H5"):
        hole_x, hole_y = contract.MOUNTING_HOLES[reference]
        shell += cylinder_z(hole_x, hole_y, contract.BOSS_DIAMETER, contract.WALL_BOTTOM - 0.5, contract.PCB_BOTTOM_Z)
        shell += cylinder_z(hole_x, hole_y, BOSS_BASE_DIAMETER, contract.WALL_BOTTOM - 0.5, BOSS_BASE_TOP_Z)
        base_step = (BOSS_BASE_DIAMETER - contract.BOSS_DIAMETER) / 2
        shell += cone_z(hole_x, hole_y, BOSS_BASE_DIAMETER, contract.BOSS_DIAMETER, BOSS_BASE_TOP_Z - 0.01, BOSS_BASE_TOP_Z + base_step)
    for insert_x, insert_y in contract.ADAPTER_INSERTS:
        shell += cylinder_z(insert_x, insert_y, 5.8, contract.WALL_BOTTOM - 0.5, contract.WALL_BOTTOM + 5.0)

    shell -= cover_cut_for_bottom_shell()
    # Below the bottom-wall top: the boss down to the cover's flat inner face, and the rear wall over the cover's rear edge.
    shell += cylinder_z(cover_x, cover_y, contract.BOSS_DIAMETER, COVER_BOSS_BOTTOM_Z, COVER_BOSS_RIB_BOTTOM_Z + 0.01)
    rear_strip = box(-1, contract.WALL_REAR, contract.COVER[2] - 1, contract.COVER[3] + 1, contract.CELL_SEAT_Z + SPLIT_CLEARANCE, contract.WALL_BOTTOM + SPLIT_CLEARANCE + 0.01)
    shell += (outer_body() - inner_cavity()) & rear_strip
    relief_bottom = contract.WALL_BOTTOM + SPLIT_CLEARANCE
    relief_x_min, relief_x_max = contract.WALL_REAR, contract.WALL_REAR + 3.0
    shell -= prism_from_xz(
        [(relief_x_min, relief_bottom - 0.1), (relief_x_max, relief_bottom - 0.1), (relief_x_max, relief_bottom + 3.0), (relief_x_min, relief_bottom)],
        COVER_REAR_CORNER_RELIEF_Y[0] - SPLIT_CLEARANCE, COVER_REAR_CORNER_RELIEF_Y[1] + SPLIT_CLEARANCE,
    )
    for reference, (hole_x, hole_y) in contract.MOUNTING_HOLES.items():
        shell -= cylinder_z(hole_x, hole_y, SCREW_CLEARANCE_M2_5, -1, contract.PCB_BOTTOM_Z + 1)
        if reference != "H1":
            shell -= cylinder_z(hole_x, hole_y, SCREW_HEAD_RECESS_M2_5, -1, COUNTERBORE_TOP_Z)
    shell -= cylinder_z(cover_x, cover_y, INSERT_HOLE_M2_5, COVER_BOSS_BOTTOM_Z - 1.0, COVER_BOSS_BOTTOM_Z + INSERT_HOLE_DEPTH_M2_5)
    shell -= cone_z(cover_x, cover_y, INSERT_HOLE_M2_5 + 2 * LEAD_IN_CHAMFER, INSERT_HOLE_M2_5, COVER_BOSS_BOTTOM_Z - 0.01, COVER_BOSS_BOTTOM_Z + LEAD_IN_CHAMFER)
    shell -= cylinder_z(*contract.ACOUSTIC_HOLE, contract.ADAPTER_COLUMN_DIAMETER + 0.4, -1, contract.WALL_BOTTOM + 1)
    for insert_x, insert_y in contract.ADAPTER_INSERTS:
        shell -= cylinder_z(insert_x, insert_y, INSERT_HOLE_M2, -1, INSERT_HOLE_DEPTH_M2)
        shell -= cone_z(insert_x, insert_y, INSERT_HOLE_M2 + 2 * LEAD_IN_CHAMFER, INSERT_HOLE_M2, -0.01, LEAD_IN_CHAMFER)
    for tool in opening_chamfers() + housing_marks_bottom_shell():
        shell -= tool
    shell -= contract.pcb_edge_relief()
    for side in (1, -1):
        shell += wheel_guard_rib(side, upper=False)

    supports = [
        cylinder_z(h1_x, h1_y, 5.8, 0, H1_BOSS_BOTTOM_Z - SUPPORT_GAP) - cylinder_z(h1_x, h1_y, 3.6, -1, H1_BOSS_BOTTOM_Z),
        cylinder_z(cover_x, cover_y, 6.6, 0, COVER_BOSS_BOTTOM_Z - SUPPORT_GAP) - cylinder_z(cover_x, cover_y, 4.8, -1, COVER_BOSS_BOTTOM_Z),
    ]
    return Part(
        "HSG-B",
        "Bottom shell",
        shell,
        material="PETG",
        print_note="underside on the plate; two designed support tubes carry the H1 and cover-screw bosses over the battery bay",
        print_helpers=supports,
    )


def battery_cover_solid(markings: bool = MARKINGS) -> Solid:
    """The battery cover: a plate with a flat inner face at the cell seat, and on its outer face the boss
    around the screw head and the pocket of the cell cutoff, printed in one piece."""
    cover = outer_body() & battery_cover_shape()
    cover -= box(-2, contract.COVER[1] + 3, contract.COVER[2] - 2, contract.COVER[3] + 2, contract.CELL_SEAT_Z, contract.WALL_BOTTOM + 2)
    cover_x, cover_y = contract.COVER_SCREW
    boss_face = -contract.COVER_SCREW_BOSS_PROUD
    boss_diameter = contract.COVER_SCREW_BOSS_DIAMETER
    cover += cylinder_z(cover_x, cover_y, boss_diameter, boss_face + EDGE_CHAMFER, 0.01)
    cover += cone_z(cover_x, cover_y, boss_diameter - 2 * EDGE_CHAMFER, boss_diameter, boss_face, boss_face + EDGE_CHAMFER + 0.01)
    cover += contract.cutoff_pocket()
    ring_hole, ring_thickness = COVER_CAPTIVE_RING
    head_seat = contract.COVER_HEAD_SEAT_Z
    cover -= cylinder_z(cover_x, cover_y, SCREW_HEAD_RECESS_M2_5, boss_face - 1, head_seat)
    cover -= cone_z(cover_x, cover_y, SCREW_HEAD_RECESS_M2_5 + 2 * EDGE_CHAMFER + 0.04, SCREW_HEAD_RECESS_M2_5 - 0.04, boss_face - 0.02, boss_face + EDGE_CHAMFER + 0.02)
    cover -= cylinder_z(cover_x, cover_y, SCREW_CLEARANCE_M2_5, boss_face - 1, contract.CELL_SEAT_Z - ring_thickness)
    cover -= cylinder_z(cover_x, cover_y, ring_hole, boss_face - 1, contract.CELL_SEAT_Z + 1)
    notch_depth, notch_width, notch_height, notch_y = COVER_NAIL_NOTCH
    cover -= box(-1, notch_depth, notch_y - notch_width / 2, notch_y + notch_width / 2, -1, notch_height)
    label_length, label_width, label_depth, label_x = COVER_LABEL
    cover -= box(label_x - label_length / 2, label_x + label_length / 2, -label_width / 2, label_width / 2, -1, label_depth)
    cover -= contract.cutoff_pocket_cavity()
    inner = contract.CELL_SEAT_Z
    # The marks lie beside the pocket and the label recess, so 1.3 of cover remains under them.
    if markings:
        cover -= deboss(text_sketch("CELL LEADS", 3.0), surface_plane((50.0, 14.0, inner), (-1, 0, 0), (0, 0, 1)), MARK_DEPTH_INSIDE)
        cover -= deboss(arrow_sketch(9.0, 1.2), surface_plane((26.0, 14.6, inner), (1, 0, 0), (0, 0, 1)), MARK_DEPTH_INSIDE)
        cover -= deboss(text_sketch(f"DS BC1 REV {REVISION}", 2.5), surface_plane((40.0, -14.0, inner), (-1, 0, 0), (0, 0, 1)), MARK_DEPTH_INSIDE)
    return cover


def battery_cover() -> Part:
    return Part(
        "BC1",
        "Battery cover",
        battery_cover_solid(),
        material="PETG",
        print_rotation=(180.0, 0.0, 0.0),
        print_note="inner face on the plate; the screw boss and the cutoff pocket stand up, the pocket's ceilings bridged",
    )


def volume_wheel(side: int) -> Part:
    axis_x, axis_y = contract.WHEEL_AXIS_X, side * contract.WHEEL_AXIS_Y
    bottom, top = contract.WHEEL_BOTTOM_Z, contract.WHEEL_BOTTOM_Z + contract.WHEEL_THICKNESS
    wheel = cylinder_z(axis_x, axis_y, contract.WHEEL_DIAMETER, bottom, top)
    wheel = chamfer(wheel.edges().filter_by(GeomType.CIRCLE), WHEEL_EDGE_CHAMFER)
    grooves = []
    for index in range(WHEEL_KNURL_COUNT):
        angle = 2 * math.pi * index / WHEEL_KNURL_COUNT
        grooves.append(cylinder_z(
            axis_x + contract.WHEEL_DIAMETER / 2 * math.cos(angle),
            axis_y + contract.WHEEL_DIAMETER / 2 * math.sin(angle),
            2 * WHEEL_KNURL_RADIUS,
            bottom - 1,
            top + 1,
        ))
    wheel -= union(grooves)
    wheel -= cylinder_z(axis_x, axis_y, WHEEL_BORE_DIAMETER + 2 * HOLE_ALLOWANCE, top - WHEEL_BORE_DEPTH, top + 1)
    wheel -= cylinder_z(axis_x, axis_y, WHEEL_RELIEF_DIAMETER, bottom - 1, bottom + WHEEL_RELIEF_DEPTH)
    shaft = hexagon_prism_z(axis_x, axis_y, WHEEL_HEX_ACROSS_FLATS + PIN_ALLOWANCE, bottom - WHEEL_HEX_LENGTH, bottom + WHEEL_RELIEF_DEPTH + 0.1)
    shaft = chamfer(shaft.edges().filter_by_position(Axis.Z, bottom - WHEEL_HEX_LENGTH - 0.01, bottom - WHEEL_HEX_LENGTH + 0.01), 0.15)
    wheel += shaft
    number = 1 if side > 0 else 2
    return Part(
        f"W{number}",
        f"Volume wheel, {'left' if side > 0 else 'right'}",
        wheel,
        material="PETG",
        print_rotation=(180.0, 0.0, 0.0),
        print_note="top face on the plate, hex shaft up",
        tags={f"W{number}"},
    )


def button_cap() -> Part:
    axis_x = contract.START_STOP_X
    plunger_x, plunger_y = CAP_PLUNGER
    socket_half_x = plunger_x / 2 + CAP_SOCKET_PLAY + CAP_SOCKET_WALL
    socket_half_y = plunger_y / 2 + CAP_SOCKET_PLAY + CAP_SOCKET_WALL
    socket_bottom = CAP_SEAT_Z - CAP_SOCKET_DEPTH
    cone_bottom_diameter = 2 * socket_half_y
    cone_top = socket_bottom + (CAP_FLANGE_DIAMETER - cone_bottom_diameter) / 2
    cap = cylinder_z(axis_x, 0, CAP_DIAMETER, CAP_FLANGE_TOP_Z - 0.01, CAP_TOP_Z)
    cap = chamfer(cap.edges().filter_by(GeomType.CIRCLE).filter_by_position(Axis.Z, CAP_TOP_Z - 0.01, CAP_TOP_Z + 0.01), CAP_TOP_CHAMFER)
    cap += cylinder_z(axis_x, 0, CAP_FLANGE_DIAMETER, cone_top, CAP_FLANGE_TOP_Z)
    cap += cone_z(axis_x, 0, cone_bottom_diameter, CAP_FLANGE_DIAMETER, socket_bottom, cone_top + 0.01)
    cap += box(axis_x - socket_half_x, axis_x + socket_half_x, -socket_half_y, socket_half_y, socket_bottom, CAP_SEAT_Z + 0.1)
    cap -= box(
        axis_x - plunger_x / 2 - CAP_SOCKET_PLAY, axis_x + plunger_x / 2 + CAP_SOCKET_PLAY,
        -plunger_y / 2 - CAP_SOCKET_PLAY, plunger_y / 2 + CAP_SOCKET_PLAY,
        CAP_SEAT_Z - CAP_SOCKET_DEPTH - 1, CAP_SEAT_Z,
    )
    dish_diameter, dish_depth = CAP_DISH
    cap -= cone_z(axis_x, 0, dish_diameter - 2 * dish_depth, dish_diameter + 0.04, CAP_TOP_Z - dish_depth, CAP_TOP_Z + 0.02)
    return Part(
        "CAP1",
        "Start/Stop button cap",
        cap,
        material="PETG translucent",
        print_rotation=(0.0, 0.0, 0.0),
        print_note="standing on its socket walls, touch face up; the cone under the flange prints at 45°",
        tags={"SW1"},
    )


def knob_extender() -> Part:
    center_x = contract.FILTER_SWITCH_X
    skirt_x, skirt_y = KNOB_SKIRT
    stem_x, stem_y = KNOB_STEM
    lower_x, lower_y = KNOB_LOWER_STEM
    skirt_top = KNOB_SKIRT_TOP_Z
    skirt_edge = skirt_top - KNOB_SKIRT_EDGE
    knob = box(center_x - skirt_x / 2, center_x + skirt_x / 2, -skirt_y / 2, skirt_y / 2, skirt_edge, skirt_top)
    # The underside falls at 45° on all four sides, so the skirt prints socket down without support.
    taper_depth = skirt_y / 2 - 0.05
    knob += extrude(Plane.XY.offset(skirt_edge + 0.01) * Pos(center_x, 0) * Rectangle(skirt_x, skirt_y), amount=taper_depth + 0.01, dir=(0, 0, -1), taper=45)
    lower_stem = box(center_x - lower_x / 2, center_x + lower_x / 2, -lower_y / 2, lower_y / 2, KNOB_BOTTOM_Z, skirt_edge + 0.1)
    lower_stem = chamfer(lower_stem.edges().filter_by_position(Axis.Z, KNOB_BOTTOM_Z - 0.01, KNOB_BOTTOM_Z + 0.01), KNOB_PLATE_CHAMFER)
    knob += lower_stem
    stem = box(center_x - stem_x / 2, center_x + stem_x / 2, -stem_y / 2, stem_y / 2, skirt_top - 0.1, KNOB_TOP_Z)
    stem = chamfer(stem.edges().filter_by_position(Axis.Z, KNOB_TOP_Z - 0.01, KNOB_TOP_Z + 0.01), KNOB_TOP_CHAMFER)
    knob += stem
    actuator_x, actuator_y = KNOB_ACTUATOR
    knob -= box(
        center_x - (actuator_x + HOLE_ALLOWANCE) / 2, center_x + (actuator_x + HOLE_ALLOWANCE) / 2,
        -(actuator_y + 2 * HOLE_ALLOWANCE) / 2, (actuator_y + 2 * HOLE_ALLOWANCE) / 2,
        KNOB_BOTTOM_Z - 1, KNOB_ACTUATOR_TOP_Z,
    )
    return Part(
        "KNOB1",
        "Filter knob extender",
        knob,
        material="PETG",
        print_note="socket opening on the plate",
        tags={"SW2"},
    )


def flat_underside(z_min: float, z_max: float) -> Solid:
    """Prism over the flat part of the housing underside, 0.1 inside the start of the R3 outer edge."""
    inset = contract.RADIUS_EDGE + 0.1
    return rounded_box(inset, contract.BODY_LENGTH - inset, -contract.BODY_WIDTH / 2 + inset, contract.BODY_WIDTH / 2 - inset, z_min, z_max, contract.RADIUS_PLAN_CORNER - inset)


def support_pad() -> Part:
    axis_x, axis_y = contract.CHESTPIECE_AXIS
    rear_half = box(axis_x - PAD_RING_OUTER_DIAMETER, axis_x, -PAD_RING_OUTER_DIAMETER, PAD_RING_OUTER_DIAMETER, -10, 10)
    pad = cylinder_z(axis_x, axis_y, PAD_DIAMETER, -PAD_THICKNESS, 0)
    pad += cylinder_z(axis_x, axis_y, PAD_RING_OUTER_DIAMETER, -PAD_THICKNESS, 0) & rear_half
    parameters = load_chestpiece_parameters()
    bell_rim = parameters["bell_rim_diameter"]
    flank_slope = (parameters["head_body_diameter"] - bell_rim) / 2 / CHESTPIECE_BELL_HEIGHT  # radius growth per mm below the bell face
    ring_bottom = -PAD_THICKNESS - PAD_RING_HEIGHT
    inner_top = bell_rim + 2 * PAD_RING_CLEARANCE
    inner_bottom = inner_top + 2 * flank_slope * PAD_RING_HEIGHT
    ring = cylinder_z(axis_x, axis_y, PAD_RING_OUTER_DIAMETER, ring_bottom, -PAD_THICKNESS + 0.01)
    ring -= cone_z(axis_x, axis_y, inner_bottom + 0.02, inner_top - 0.02 * flank_slope, ring_bottom - 0.01, -PAD_THICKNESS + 0.02)
    pad += ring & rear_half
    for reference in ("H4", "H5"):
        pad -= cylinder_z(*contract.MOUNTING_HOLES[reference], PAD_SCREW_ACCESS_DIAMETER, -2 - PAD_RING_HEIGHT, 1)
    # The pad and its ring stay on the flat underside, inside the R3 outer edge, so all of it is bonded.
    pad &= flat_underside(-5.0, 1.0)
    return Part(
        "PAD1",
        "Chestpiece support pad",
        pad,
        material="TPU 95A",
        print_rotation=(180.0, 0.0, 0.0),
        print_note="bonded face on the plate; the ring around the bell rim prints on top",
    )


# Assembly fixture


def assembly_nest() -> Part:
    top = contract.BODY_HEIGHT

    def outline(offset: float, z_min: float, z_max: float) -> Solid:
        return rounded_box(
            -offset, contract.BODY_LENGTH + offset, -contract.BODY_WIDTH / 2 - offset, contract.BODY_WIDTH / 2 + offset,
            z_min, z_max, contract.RADIUS_PLAN_CORNER + offset,
        )

    outer = NEST_RIM_CLEARANCE + NEST_RIM_WALL
    nest = outline(outer, top - NEST_RIM_HEIGHT, top + NEST_BASE_THICKNESS)
    nest -= outline(NEST_RIM_CLEARANCE, top - NEST_RIM_HEIGHT - 1, top)
    for side in (1, -1):
        inner_y, outer_y = side * (contract.BODY_WIDTH / 2 - 1.0), side * (contract.BODY_WIDTH / 2 + outer + 1.0)
        nest -= box(*NEST_FINGER_GAP_X, min(inner_y, outer_y), max(inner_y, outer_y), top - NEST_RIM_HEIGHT - 1, top)
        wheel_gap_x = (WHEEL_SLOT_X[0] - NEST_WHEEL_GAP_MARGIN, WHEEL_SLOT_X[1] + NEST_WHEEL_GAP_MARGIN)
        nest -= box(*wheel_gap_x, min(inner_y, outer_y), max(inner_y, outer_y), top - NEST_RIM_HEIGHT - 1, top)
    pocket_top = top + NEST_POCKET_DEPTH
    nest -= cylinder_z(contract.START_STOP_X, 0, CAP_DIAMETER + 2 * NEST_POCKET_MARGIN, top - 1, pocket_top)
    nest -= cylinder_z(contract.STATUS_LIGHT_X, 0, 3.3 + 2 * NEST_POCKET_MARGIN, top - 1, pocket_top)
    nest -= cylinder_z(*contract.DISPLAY_CENTRE, contract.LENS[0] + 2 * NEST_POCKET_MARGIN, top - 1, pocket_top)  # the lens stands proud
    stem_x, stem_y = KNOB_STEM
    half_x = contract.FILTER_SWITCH_TRAVEL + stem_x / 2 + NEST_POCKET_MARGIN
    half_y = stem_y / 2 + NEST_POCKET_MARGIN
    nest -= box(contract.FILTER_SWITCH_X - half_x, contract.FILTER_SWITCH_X + half_x, -half_y, half_y, top - 1, pocket_top)
    return Part(
        "FIX1",
        "Assembly nest",
        nest,
        material="PETG",
        print_rotation=(180.0, 0.0, 0.0),
        print_note="outer floor on the plate, rim and pockets up",
    )


GEL_GAUGE_RANGE = (38.0, contract.CELL_POCKET[1] - 0.3, contract.CELL_POCKET[2] + 0.3, -5.6)  # x and y range: around U14 and the two −y display screw heads
GEL_GAUGE_HEAD_HOLE = contract.DISPLAY_SCREW[2] + 0.4


def gel_gauge() -> Part:
    """Gauge for the U14 gel dose: a plate lying on the PCB bottom in the open cell bay, on the two −y
    display screw heads, with a window around U14 and its top face at the dose height."""
    diameter, height = contract.U14_GEL_DOSE
    x_min, x_max, y_min, y_max = GEL_GAUGE_RANGE
    bottom = contract.PCB_BOTTOM_Z
    gauge = box(x_min, x_max, y_min, y_max, bottom - height, bottom)
    gauge -= cylinder_z(*contract.U14_CENTRE, diameter, bottom - height - 1, bottom + 1)
    for post_x, post_y in contract.display_post_centres():
        if post_y < 0:
            gauge -= cylinder_z(post_x, post_y, GEL_GAUGE_HEAD_HOLE, bottom - height - 1, bottom + 1)
            if post_x + GEL_GAUGE_HEAD_HOLE / 2 + 1.2 > x_max:  # the hole would leave a sliver at the edge: open it into a slot
                gauge -= box(post_x, x_max + 1, post_y - GEL_GAUGE_HEAD_HOLE / 2, post_y + GEL_GAUGE_HEAD_HOLE / 2, bottom - height - 1, bottom + 1)
    return Part(
        "FIX2",
        "U14 gel gauge",
        gauge,
        material="PETG",
        print_rotation=(0.0, 0.0, 0.0),
        print_note="flat on the plate",
    )


# Validation cover: the battery cover with an exit for the wires of the charge cut-off validation through
# its plate behind the cell, beside the cell connector, wide enough for the cell's crimped plug and the
# adapter's header, and a groove in its inner face for the thermocouple on the cell's underside, so that
# the cell lies flat on it.
VALIDATION_SLOT = (3.35, 9.3, -7.8, -1.7)  # x and y ranges
VALIDATION_GROOVE = (0.4, 1.4)  # depth, width
VALIDATION_GROOVE_PATH = ((34.0, 0.0), (31.9, -3.4), (5.0, -3.4))
VALIDATION_THERMOCOUPLE_TIPS = {"cell's underside, under the middle of the cover": (34.0, 0.0)}
VALIDATION_THERMOCOUPLE_WIRE = 0.36  # one PFA-insulated type K pair laid flat, as it lies in the groove


def validation_wires() -> list[tuple[str, list[tuple[float, float, float]], float, tuple[str, ...]]]:
    """Paths of the validation's wires from where they start to below the validation cover: label, centre
    line, diameter and the parts they start on. Those from the board come down behind the cell between the
    rear wall and J3; those on the cell's underside lie in the cover's groove."""
    pad_x, pad_y = contract.RT2_WIRE_PADS[0]
    below = -3.0
    board = contract.PCB_BOTTOM_Z
    wires = [
        ("TS wire from RT2's wire pad 1", [(pad_x, pad_y, board - 0.6), (3.0, 2.0, 12.0), (3.0, 0.3, 6.0), (3.0, 0.0, 2.6), (4.0, -2.7, 2.1), (4.0, -2.7, below)], 0.8, ("PCB",)),
        ("thermocouple on the cutoff's bracket tab, under the body and between the sleeves", [(26.0, 5.5, -3.7), (12.5, 5.5, -3.7), (11.8, 5.5, -2.5), (6.0, 5.5, -1.0), (5.5, 5.5, 3.0), (3.4, 1.0, 3.0), (6.4, -2.4, 2.1), (6.4, -2.4, below)], VALIDATION_THERMOCOUPLE_WIRE, ("CUT1",)),
        ("thermocouple on the cell's top face, under the middle of the PCB", [(36.0, 8.0, 11.85), (12.0, 9.0, 11.85), (10.0, 9.0, 11.85), (6.5, 9.5, 11.0), (3.9, 9.5, 6.0), (3.4, 1.0, 3.0), (7.2, -2.4, 2.1), (7.2, -2.4, below)], VALIDATION_THERMOCOUPLE_WIRE, ("BT1",)),
        ("CE wire from TP37", [(87.7, 8.0, board - 0.6), (66.0, 8.0, 12.9), (14.0, 8.0, 12.9), (3.3, 0.7, 12.5), (3.3, 0.7, 2.6), (4.8, -2.7, 2.1), (4.8, -2.7, below)], 0.8, ("PCB",)),
        ("thermocouple on the PCB bottom beside U14", [(53.2, -2.0, board - 0.4), (51.0, -2.0, 13.1), (12.0, -0.4, 13.1), (3.6, -0.4, 13.0), (3.6, -0.4, 2.6), (5.6, -2.7, 2.1), (5.6, -2.7, below)], 0.4, ("PCB", "U14")),
        ("adapter lead at J3, positive wire", [(6.0, -2.93, 5.7), (5.0, -3.6, 3.0), (5.0, -3.6, below)], 0.8, ("J3",)),
        ("adapter lead at J3, negative wire", [(6.0, -4.93, 5.7), (5.0, -5.0, 3.0), (5.0, -5.0, below)], 0.8, ("J3",)),
        ("cell leads to the adapter's header below the cover", [(9.6, -4.0, 4.5), (4.2, -5.6, 2.2), (4.2, -5.6, below)], 1.3, ("BT1",)),
    ]
    groove_depth, _ = VALIDATION_GROOVE
    lying = contract.CELL_SEAT_Z - groove_depth / 2
    for label, (tip_x, tip_y) in VALIDATION_THERMOCOUPLE_TIPS.items():
        path = [(tip_x, tip_y, lying)] + [(x, y, lying) for x, y in VALIDATION_GROOVE_PATH if x < tip_x] + [(VALIDATION_GROOVE_PATH[-1][0] + 1.0, -3.0, below)]
        wires.append((f"thermocouple on the {label}", path, VALIDATION_THERMOCOUPLE_WIRE, ("BT1",)))
    return wires


def validation_cover() -> Part:
    cover = battery_cover_solid(markings=False)
    slot_x_min, slot_x_max, slot_y_min, slot_y_max = VALIDATION_SLOT
    cover -= box(slot_x_min, slot_x_max, slot_y_min, slot_y_max, -3, contract.WALL_BOTTOM + 1)
    depth, width = VALIDATION_GROOVE
    for (start_x, start_y), (end_x, end_y) in zip(VALIDATION_GROOVE_PATH, VALIDATION_GROOVE_PATH[1:]):
        length = math.hypot(end_x - start_x, end_y - start_y)
        angle = math.degrees(math.atan2(end_y - start_y, end_x - start_x))
        groove = Pos((start_x + end_x) / 2, (start_y + end_y) / 2, contract.CELL_SEAT_Z) * Rot(0, 0, angle) * Box(length + width, width, 2 * depth)
        cover -= groove
    return Part(
        "FIX3",
        "Validation cover",
        cover,
        material="PETG",
        print_rotation=(180.0, 0.0, 0.0),
        print_note="as the battery cover, with its settings",
    )


def fixture_parts() -> list[Part]:
    return [assembly_nest(), gel_gauge(), validation_cover()]


# Test sections: small prints of the housing details that a print must confirm before the shells.
PLUG_TEST_REGION = (-1.0, 17.5, -17.0, 13.0, 12.5, 24.0)  # x, y, z ranges of the rear plug test section
PLUG_TEST_BASE_Z = 22.5
USB_PLUG_FRONT_X = contract.USB_FRONT_X + 6.65 - 1.85  # plug front at full mating, USB Type-C R2.5 Figure 3-3 and GCT USB4105


def plug_fit_test_section(top_shell_solid: Solid, bottom_shell_solid: Solid) -> Part:
    """The rear wall with the jack and USB-C openings, and stand-ins for the jack nose and the
    receptacle at their board positions, to try real plugs before the shells are printed."""
    x_min, x_max, y_min, y_max, z_min, z_max = PLUG_TEST_REGION
    wall = (top_shell_solid + bottom_shell_solid) & box(x_min, contract.WALL_REAR + 0.01, y_min, y_max, z_min, z_max)
    usb_y, usb_z = USB_AXIS
    jack_y, jack_z = JACK_AXIS
    # Solid from the counterbore and recess floors to the receptacle face; the plug fit depends only on the outer face.
    backing = box(contract.JACK_COUNTERBORE[1], contract.USB_FRONT_X, y_min, y_max, z_min, PLUG_TEST_BASE_Z)
    backing -= stadium_x(usb_y, usb_z, 8.8, 3.0, x_min, contract.USB_FRONT_X + 0.1)
    backing -= cylinder_x(jack_y, jack_z, JACK_OPENING_DIAMETER, x_min, contract.USB_FRONT_X + 0.1)
    backing -= cylinder_x(-3.0, contract.PCB_TOP_Z + 0.3, LIGHT_PIPE_HOLE + HOLE_ALLOWANCE, x_min, contract.USB_FRONT_X + 0.1)
    section = wall + backing + box(0.0, x_max, y_min, y_max, PLUG_TEST_BASE_Z, z_max)
    usb_width, usb_length = 8.8 + 2 * 1.3, contract.USB_SHELL[0]  # the plug slot with 1.3 of wall each side
    receptacle = box(contract.USB_FRONT_X, contract.USB_FRONT_X + usb_length, usb_y - usb_width / 2, usb_y + usb_width / 2, contract.PCB_TOP_Z - 1.2, PLUG_TEST_BASE_Z + 0.1)
    # A flat-roofed slot instead of the stadium, so its roof prints as a bridge.
    receptacle -= box(contract.USB_FRONT_X - 1, USB_PLUG_FRONT_X, usb_y - 4.4, usb_y + 4.4, usb_z - 1.5, usb_z + 1.5)
    jack_front = 2.7  # front face of the SJ-3524-SMT body
    jack = box(jack_front, 17.2, jack_y - 3.0, jack_y + 3.0, contract.PCB_TOP_Z, PLUG_TEST_BASE_Z + 0.1)
    nose_face = jack_front - 2.5
    jack += cylinder_x(jack_y, jack_z, 5.0, nose_face, jack_front + 0.1)
    # web from the nose to the base plate, behind the counterbore floor
    jack += box(contract.JACK_COUNTERBORE[1] + 0.05, jack_front + 0.1, jack_y - 1.0, jack_y + 1.0, jack_z, PLUG_TEST_BASE_Z + 0.1)
    bore = 3.6 + 2 * HOLE_ALLOWANCE
    jack -= cylinder_x(jack_y, jack_z, bore, nose_face - 1, nose_face + 15.0)
    # Teardrop point towards the housing underside, the top of the bore when the section prints base plate down;
    # the short bore in the nose stays round.
    half = bore / 2 / math.sqrt(2)
    jack -= prism_from_yz([(jack_y - half, jack_z - half), (jack_y + half, jack_z - half), (jack_y, jack_z - bore / math.sqrt(2))], jack_front, nose_face + 15.0)
    section = section + receptacle + jack
    return Part(
        "TST1",
        "Rear plug fit test section",
        section,
        material="PETG",
        print_rotation=(180.0, 0.0, 0.0),
        print_note="base plate on the plate, as the top shell; a plug seats fully when its front reaches the stand-in stop",
        tags={"test"},
    )


def bridge_test_section(solid: Solid, region: tuple[float, ...], reference: str, name: str, rotation: tuple[float, float, float]) -> Part:
    return Part(reference, name, solid & box(*region), material="PETG", print_rotation=rotation, print_note="as the part it is cut from", tags={"test"})


def test_section_parts(top_shell_solid: Solid, bottom_shell_solid: Solid, cover_solid: Solid) -> list[Part]:
    axis_x, _ = contract.CHESTPIECE_AXIS
    dish_region = (axis_x - 13.0, axis_x + 13.0, -13.0, 13.0, contract.INNER_Z_MAX - 0.01, contract.BODY_HEIGHT + 1)
    pocket = contract.cutoff_pocket().bounding_box()
    pocket_region = (pocket.min.X - 0.4, pocket.max.X + 0.8, pocket.min.Y - 0.8, pocket.max.Y + 0.8, pocket.min.Z - 1, contract.WALL_BOTTOM + 1)
    return [
        plug_fit_test_section(top_shell_solid, bottom_shell_solid),
        bridge_test_section(top_shell_solid, dish_region, "TST2", "Thumb dish bridge test section", (180.0, 0.0, 0.0)),
        bridge_test_section(cover_solid, pocket_region, "TST3", "Cutoff pocket test section", (180.0, 0.0, 0.0)),
    ]


# Acoustic path


@dataclass
class AdapterGeometry:
    stem_outer_diameter: float
    stem_axis_z: float
    stem_tip_x: float
    neck_front_x: float
    neck_bottom_z: float
    neck_half_width: float
    bore_diameter: float


def adapter_geometry(parameters: dict[str, float]) -> AdapterGeometry:
    axis_x = contract.CHESTPIECE_AXIS[0]
    head_body_radius = parameters["head_body_diameter"] / 2
    stem_axis_z = contract.HEAD_TOP_Z - parameters["head_height"] + parameters["stem_axis_above_diaphragm"]
    stem_tip_x = axis_x - head_body_radius - parameters["stem_length_beyond_head_body"]
    bore_diameter = parameters["stem_outer_diameter"] + parameters["stem_bore_allowance"]
    geometry = AdapterGeometry(
        stem_outer_diameter=parameters["stem_outer_diameter"],
        stem_axis_z=stem_axis_z,
        stem_tip_x=stem_tip_x,
        neck_front_x=axis_x - head_body_radius - ADAPTER_NECK_FRONT_GAP,
        neck_bottom_z=stem_axis_z - bore_diameter / 2 - ADAPTER_WALL_BELOW_BORE,
        neck_half_width=max(ADAPTER_NECK_HALF_WIDTH, bore_diameter / 2 + 1.6),
        bore_diameter=bore_diameter,
    )
    if geometry.stem_tip_x <= ADAPTER_NECK_REAR_X + 1.2:
        raise ValueError(f"stem tip x {geometry.stem_tip_x:.2f} leaves no rear wall in the adapter neck")
    if geometry.stem_axis_z + bore_diameter / 2 + 1.2 > -ADAPTER_FLANGE_THICKNESS:
        raise ValueError("stem axis too high: less than 1.2 mm of wall between the bore and the flange")
    return geometry


def chestpiece_adapter(parameters: dict[str, float] | None = None) -> Part:
    parameters = parameters or load_chestpiece_parameters()
    geometry = adapter_geometry(parameters)
    acoustic_x, acoustic_y = contract.ACOUSTIC_HOLE
    flange_x_min, flange_x_max, flange_y_min, flange_y_max = ADAPTER_FLANGE
    flange_bottom = -ADAPTER_FLANGE_THICKNESS

    ear_x_min, ear_x_max, ear_half_width = ADAPTER_FLANGE_EARS
    flange = box(flange_x_min, flange_x_max, flange_y_min, flange_y_max, flange_bottom, 0.0)
    lead = ear_half_width - flange_y_max
    ear_outline = [(ear_x_min - lead, flange_y_max), (ear_x_min, ear_half_width), (ear_x_max, ear_half_width), (ear_x_max, flange_y_max)]
    for side in (1, -1):
        ear = Solid.extrude(Face(Wire.make_polygon([Vector(x, side * y, flange_bottom) for x, y in ear_outline])), Vector(0, 0, -flange_bottom))
        flange = flange + ear
    flange = flange.clean()
    flange = fillet(flange.edges().filter_by(Axis.Z), ADAPTER_FLANGE_CORNER_RADIUS)
    neck = box(ADAPTER_NECK_REAR_X, geometry.neck_front_x, -geometry.neck_half_width, geometry.neck_half_width, geometry.neck_bottom_z, flange_bottom + 0.1)
    column = cylinder_z(acoustic_x, acoustic_y, contract.ADAPTER_COLUMN_DIAMETER, -0.1, ADAPTER_COLUMN_TOP_Z)
    seal_rim = cylinder_z(acoustic_x, acoustic_y, contract.ADAPTER_COLUMN_DIAMETER, ADAPTER_COLUMN_TOP_Z - 0.1, ADAPTER_COLUMN_TOP_Z + ADAPTER_SEAL_RIM_HEIGHT)
    seal_rim -= cylinder_z(acoustic_x, acoustic_y, ADAPTER_SEAL_RIM_INNER_DIAMETER, ADAPTER_COLUMN_TOP_Z, ADAPTER_COLUMN_TOP_Z + 1)
    adapter = flange + neck + column + seal_rim

    channel = ADAPTER_CHANNEL_DIAMETER + HOLE_ALLOWANCE
    adapter -= cylinder_x(0.0, geometry.stem_axis_z, geometry.bore_diameter, geometry.stem_tip_x, geometry.neck_front_x + 1)
    adapter -= cone_x(0.0, geometry.stem_axis_z, geometry.bore_diameter, geometry.bore_diameter + 2 * EDGE_CHAMFER, geometry.neck_front_x - EDGE_CHAMFER, geometry.neck_front_x + 0.02)
    adapter -= cylinder_x(0.0, geometry.stem_axis_z, channel, acoustic_x - channel / 2, geometry.stem_tip_x + 0.1)
    adapter -= cylinder_z(acoustic_x, acoustic_y, channel, geometry.stem_axis_z - channel / 2, ADAPTER_COLUMN_TOP_Z + 1)
    for insert_x, insert_y in contract.ADAPTER_INSERTS:
        adapter -= cylinder_z(insert_x, insert_y, SCREW_CLEARANCE_M2, flange_bottom - 1, 1)
        adapter -= cylinder_z(insert_x, insert_y, SCREW_HEAD_RECESS_M2, geometry.neck_bottom_z - 1, flange_bottom)
    bore_mark = f"{REVISION} {geometry.bore_diameter:.2f}"
    side_plane = surface_plane(
        ((ADAPTER_NECK_REAR_X + geometry.neck_front_x) / 2, -geometry.neck_half_width, (geometry.neck_bottom_z + flange_bottom) / 2), (1, 0, 0), (0, -1, 0)
    )
    if MARKINGS:
        adapter -= deboss(text_sketch(bore_mark, 2.5), side_plane, MARK_DEPTH_INSIDE)
    return Part(
        "AD1",
        "Chestpiece adapter",
        adapter,
        material="PETG",
        print_rotation=(0.0, -90.0, 0.0),
        print_note="standing on its rear face; the stem bore and the channel to the column print vertical and round",
        tags={"adapter"},
    )


def gasket(parameters: dict[str, float] | None = None) -> Part:
    parameters = parameters or load_chestpiece_parameters()
    acoustic_x, acoustic_y = contract.ACOUSTIC_HOLE
    compressed = contract.GASKET_COMPRESSED
    ring = cylinder_z(acoustic_x, acoustic_y, parameters["gasket_outer_diameter"], contract.PCB_BOTTOM_Z - compressed, contract.PCB_BOTTOM_Z)
    ring -= cylinder_z(acoustic_x, acoustic_y, parameters["gasket_inner_diameter"], contract.PCB_BOTTOM_Z - 2, contract.PCB_BOTTOM_Z + 1)
    return Part(
        "GASKET1",
        "Acoustic seal ring (shown compressed)",
        ring,
        material="silicone sheet 1.0 mm, Shore 40A, cut",
        printed=False,
        tags={"adapter"},
    )


def display_frame() -> Part:
    """The display spacer frame: the four spacer columns joined by bars."""
    return Part(
        "DSPF",
        "Display spacer frame",
        contract.display_frame(),
        material="PETG",
        print_rotation=(180.0, 0.0, 0.0),
        print_note="column tops and bars on the plate, columns up",
        tags={"display"},
    )


def housing_parts() -> list[Part]:
    return [top_shell(), bottom_shell(), battery_cover(), volume_wheel(1), volume_wheel(-1), button_cap(), knob_extender(), support_pad(), display_frame()]


def adapter_parts(parameters: dict[str, float] | None = None) -> list[Part]:
    parameters = parameters or load_chestpiece_parameters()
    return [chestpiece_adapter(parameters), gasket(parameters)]


def all_parts() -> list[Part]:
    return housing_parts() + adapter_parts()


def print_orientation(solid: Solid, rotation: tuple[float, float, float]) -> Solid:
    """Rotates a part into its print orientation and places it on the plate at the origin."""
    rotated = Rot(*rotation) * solid if any(rotation) else solid
    bounding = rotated.bounding_box()
    return Pos(-(bounding.min.X + bounding.max.X) / 2, -(bounding.min.Y + bounding.max.Y) / 2, -bounding.min.Z) * rotated


def placed_for_print(part: Part, with_helpers: bool = True) -> Solid:
    """The part, with its designed supports unless ``with_helpers`` is false, in print orientation."""
    combined = part.solid
    if with_helpers:
        for helper in part.print_helpers:
            combined = combined + helper
    rotated = Rot(*part.print_rotation) * combined if any(part.print_rotation) else combined
    reference = Rot(*part.print_rotation) * (union([part.solid] + part.print_helpers)) if any(part.print_rotation) else union([part.solid] + part.print_helpers)
    bounding = reference.bounding_box()
    return Pos(-(bounding.min.X + bounding.max.X) / 2, -(bounding.min.Y + bounding.max.Y) / 2, -bounding.min.Z) * rotated
