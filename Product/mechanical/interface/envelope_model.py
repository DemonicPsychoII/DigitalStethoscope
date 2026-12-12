"""Envelope model of the electromechanical interface.

Builds the housing envelope, the PCB outline and simple bodies for every housing-relevant part
at the positions of electromechanical-interface.md, and writes them to one STEP file.

Coordinates in millimetres: x from the rear outer face towards the front, y to the left
(seen from above with the front ahead), z up from the housing underside.

    python envelope_model.py            # writes interface-envelope.step next to this file
    python envelope_model.py --table    # prints the part table of the contract
"""

from __future__ import annotations

import argparse
import math
from dataclasses import dataclass, field
from pathlib import Path

from build123d import (
    Align,
    Axis,
    Box,
    Compound,
    Cone,
    Cylinder,
    Location,
    Pos,
    Rot,
    Solid,
    export_step,
    fillet,
)

# Housing envelope
BODY_LENGTH = 125.0
BODY_WIDTH = 44.0
BODY_HEIGHT = 27.0
WALL_SIDE = 2.0
WALL_TOP = 2.0
WALL_BOTTOM = 2.0
WALL_FRONT = 2.0
WALL_REAR = 1.5
RADIUS_PLAN_CORNER = 8.0
RADIUS_EDGE = 3.0
SHELL_SPLIT_Z = 12.0
# The bottom shell ends this far below the split, so that the screws clamp the PCB between the bosses.
# The split stays open 0.04 with the thinnest board (-0.16) and both boss heights 0.15 short;
# set it from the measured board and the printed boss heights.
SPLIT_GAP = 0.5

INNER_X_MIN = WALL_REAR
INNER_X_MAX = BODY_LENGTH - WALL_FRONT
INNER_Y_HALF = BODY_WIDTH / 2 - WALL_SIDE
INNER_Z_MIN = WALL_BOTTOM
INNER_Z_MAX = BODY_HEIGHT - WALL_TOP

# PCB
PCB_X_MIN = 1.7
PCB_X_MAX = 116.0
PCB_Y_HALF = 18.0
PCB_THICKNESS = 1.6
PCB_COPPER_LAYERS = 6
PCB_THICKNESS_TOLERANCE = 0.16  # JLCPCB, ±10 % for boards 1.0 thick or more
PCB_BOTTOM_Z = 14.0
PCB_TOP_Z = PCB_BOTTOM_Z + PCB_THICKNESS
PCB_RADIUS_REAR = 5.0
PCB_RADIUS_FRONT = 2.0
PCB_NOTCH = (PCB_X_MIN, 3.0, -4.9, -1.1)  # x_min, x_max, y_min, y_max of the charge light pipe notch
MOUNTING_HOLE_DIAMETER = 2.7
# JLCPCB regular outline tolerance, on every edge; the M2.5 screws let the board shift by half the
# difference between the hole and the screw.
PCB_OUTLINE_TOLERANCE = 0.2
PCB_HOLE_PLAY = (MOUNTING_HOLE_DIAMETER - 2.5) / 2
PCB_REAR_WALL_RELIEF = 0.2  # depth of the relief in the rear wall along the PCB edge
# No copper on any layer within this diameter around the mounting holes whose screws and inserts lie
# near the chestpiece side (section 9 of the interface). H1 is far from it.
PCB_COPPER_KEEPOUT_DIAMETER = 8.0
PCB_COPPER_KEEPOUT_HOLES = ("H2", "H3", "H4", "H5")
MOUNTING_HOLES = {
    "H1": (5.5, 14.5),
    "H2": (70.0, 13.5),
    "H3": (70.0, -13.5),
    "H4": (97.5, 13.5),
    "H5": (97.5, -13.5),
}
BOSS_DIAMETER = 7.2
COVER_SCREW = (5.5, -12.0)
COVER_PAD_DIAMETER = 7.6  # local pad of the battery cover around its screw; 0.2 from the rear wall
COVER_PAD_TOP_Z = 3.5  # the cover-screw boss of the bottom shell starts on the pad
COVER_COUNTERBORE_DEPTH = 2.3  # ISO 7045 M2.5 head, 2.1 high, sits flush

# Cell bay and battery cover
CELL_THICKNESS_DELIVERED = 10.0  # maximum as delivered, Jauch MATD 246520
CELL_THICKNESS_AFTER_CYCLING = 11.0  # maximum after cycling, same drawing
# The cell lies in a recess of the battery cover's inside face, so that the cell after cycling keeps
# its clearances to the PCB and the J3 contact tails at the worst case of the printed heights.
CELL_SEAT_RECESS = 0.4
CELL_SEAT_Z = INNER_Z_MIN - CELL_SEAT_RECESS
CELL = (10.0, 62.0, -17.25, 17.25, CELL_SEAT_Z, CELL_SEAT_Z + CELL_THICKNESS_DELIVERED)
CELL_SWOLLEN_TOP_Z = CELL_SEAT_Z + CELL_THICKNESS_AFTER_CYCLING
CELL_POCKET = (9.5, 62.5, -17.75, 17.75)
# Over the cell bay nothing reaches below the PCB bottom except the overheat switch U14, which sits
# inside this zone (x and y ranges), no more than CELL_BAY_PART_PROTRUSION_MAXIMUM below the PCB
# bottom with its solder; the board places it.
CELL_BAY_PART_PROTRUSION_MAXIMUM = 0.7  # TMP390 in SOT-563 with its solder, as on the PCB
CELL_SENSOR_ZONE = (20.0, 55.0, -15.0, 15.0)  # without the display screw heads, see cell_sensor_zone()
PRINTED_HEIGHT_TOLERANCE = 0.15  # on every printed height that sets the PCB bottom or the cell seat
# Cell temperature: a leaded NTC taped to the rear face of the cell, beside its leads, where nothing
# presses on the cell. Its wires run in the rear zone, between the J3 wafer and the USB-C stake pads,
# up to two wire pads on the PCB bottom.
# TDK B57861S0103F040: bead Ø2.41 × 6.5, AWG 30 leads 50 mm. The bead lies upright on the rear face at
# x 10.0, its leads leaving upwards, under polyimide tape (0.1 with its adhesive).
CELL_NTC = (7.4, 10.0, 3.0, 8.0, 3.0, 10.0)  # x, y, z ranges
# U14 on the PCB bottom over the cell, coupled to the cell by a blob of Parker Chomerics THERM-A-GAP
# GEL 35VT, a pre-cured, non-curing silicone gel: dispensed onto U14 taller than the widest gap, it
# flows aside as the gap closes instead of pushing on the pouch.
U14_CENTRE = (53.2, -11.5)
U14_GAP_FILLER = (4.5, 2.6)  # blob diameter and height as dispensed on U14
# The Jauch drawing gives only a maximum thickness for a new cell; the design takes 0.2 less as the
# thinnest new cell.
CELL_THICKNESS_DELIVERED_MINIMUM = CELL_THICKNESS_DELIVERED - 0.2
NTC_WIRE_CHANNEL = (2.5, 10.0, 3.0, 8.0)  # x range, y range; from the cover up to the PCB bottom
CELL_TO_PCB_WORST_MINIMUM = 1.0  # cell after cycling to the PCB bottom, both printed heights at their worst
CELL_TO_BAY_PARTS_WORST_MINIMUM = 0.4  # cell after cycling to U14 under the PCB, the same
COVER = (0.0, 64.0, -19.0, 19.0)  # the cover forms the rear R3 edge below the bottom-wall top
BULKHEAD_X = (62.5, 64.0)

# Acoustic path and chestpiece (provisional head geometry)
ACOUSTIC_HOLE = (69.0, 0.0)
ACOUSTIC_HOLE_DIAMETER = 0.6  # within the 0.5 to 1 TDK recommends for the T5848 sound hole
MICROPHONE_PORT_OFFSET = 0.708  # T5848 sound port from the package centre along its length
ADAPTER_COLUMN_DIAMETER = 9.0
GASKET_COMPRESSED = 0.75
ADAPTER_INSERTS = [(79.0, 10.5), (79.0, -10.5)]  # 10.5 off the centre line, clear of the SW1 leads for patient protection
ADAPTER_BOSS_DIAMETER = 5.8
ADAPTER_BOSS_TOP_Z = 7.0
ADAPTER_INSERT_HOLE = (3.2, 5.0)  # diameter, depth from the housing underside
ADAPTER_INSERT_LENGTH = 4.0  # ruthex RX-M2x4, pressed in flush with the underside
ADAPTER_INSERT_OUTER_DIAMETER = 3.6  # ruthex RX-M2x4, knurl D1
INSERT_OUTER_DIAMETER = 4.6  # ruthex RX-M2.5x5.7, knurl D1
ADAPTER_FLANGE_THICKNESS = 2.0
ADAPTER_SCREW_LENGTH = 6.0  # ISO 7045 M2 x 6: from the head under the flange to the insert's upper end
ADAPTER_SCREW_HEAD = (4.0, 1.6)  # ISO 7045 M2 head diameter and height
CHESTPIECE_AXIS = (103.0, 0.0)
HEAD_TOP_Z = -1.0
HEAD_HEIGHT = 22.0
HEAD_RIM_DIAMETER = 52.0
HEAD_BODY_DIAMETER = 47.0
BELL_RIM_DIAMETER = 38.0
STEM_DIAMETER = 4.8
STEM_AXIS_Z = -10.5
STEM_TIP_X = 70.0
SUPPORT_PAD_DIAMETER = 39.0  # covers the Ø38 bell rim

# Top controls
START_STOP_X = 80.0
START_STOP_PLUNGER_HEIGHT = 7.16  # plunger top above the PCB top; the drawing gives 7.20 ± 0.25
STATUS_LIGHT_X = 12.0
FILTER_SWITCH_X = 24.0
FILTER_SWITCH_BODY = (13.0, 3.6, 3.5)  # C&K JS203011SCQN, x along the travel
FILTER_SWITCH_ACTUATOR = (1.5, 1.5, 2.0)  # on top of the body
FILTER_SWITCH_TRAVEL = 2.0  # per position; positions at x 22, 24 and 26
FILTER_SWITCH_TERMINAL_SPAN = (9.2, 7.5)  # gull-wing terminals: outer pad edges in x, lead span in y
KNOB_SOCKET_DEPTH = 1.5  # the knob extender takes this much of the actuator

# Round display: Waveshare 1.28inch LCD Module (SKU 19192), behind Start/Stop and the wheels, screwed to
# the PCB. Its outline and stack come from Waveshare's 3D model of the module: a Ø37.5 × 1.6 board with
# a tab towards +x, the Ø35.5 × 2.0 display glass in front of it and four 3.5 square posts 2.5 long
# behind it, M2 standoffs at the vendor's mounting points. Four M2 countersunk screws come up through
# the PCB, through printed spacers, into the standoffs; their heads lie in countersinks in the PCB
# bottom, flush with it. The glass face stays DISPLAY_FRONT_GAP below the top wall, so the housing
# never touches the module. At x 51.0 the board keeps 0.8 to the H2 and H3 top bosses and to the
# Start/Stop cap.
DISPLAY_CENTRE = (51.0, 0.0)
DISPLAY_WINDOW_DIAMETER = 33.6  # active area Ø32.4 and 0.6 per side for the lateral tolerance
DISPLAY_GLASS = (35.5, 2.0)  # diameter, thickness
DISPLAY_GLASS_TAB = (20.7, 6.3)  # reach from the centre towards +x, half width
DISPLAY_BOARD = (37.5, 1.6)  # diameter, thickness
DISPLAY_BOARD_TAB = (21.7, 8.5)
DISPLAY_POSTS = (9.3, 13.35, 3.5, 2.5, 1.7)  # |x| and |y| from the centre, square size, height, hole diameter
# Waveshare gives no tolerances for the module; the budget takes the board ±0.16 (±10 %), the glass
# ±0.10 and the standoffs ±0.10.
DISPLAY_STACK_TOLERANCE = 0.36
# Glass face to the top wall: the top boss (the top shell rests on the PCB top), the spacer length and
# the module stack, plus 0.05, so that the glass never reaches the wall.
DISPLAY_FRONT_GAP = 2 * 0.15 + DISPLAY_STACK_TOLERANCE + 0.05
DISPLAY_FRONT_Z = INNER_Z_MAX - DISPLAY_FRONT_GAP
# Display screws: M2 x 6 with an ultra-low head under a plain hole, Misumi CBSTSE2-6 (head Ø4.0, 0.5
# high, length +0/−0.4) or NBK SETS-M2-6 (head Ø4.0, 0.5 ± 0.1 high, no length tolerance stated; a lot
# whose screws measure at most 6.0 under the head).
DISPLAY_SCREW = (2.0, 6.0, 4.0, 0.6)  # diameter, length under the head, head diameter, head height at most
DISPLAY_SCREW_LENGTH_RANGE = (5.6, 6.0)
DISPLAY_SCREW_HOLE = 2.2  # through the PCB, without plating
DISPLAY_SCREW_HOLE_TOLERANCE = 0.13  # JLCPCB drill tolerance upwards
DISPLAY_SCREW_PITCH = 0.4
# Usable thread depth of the module standoffs: Waveshare's model has blind Ø1.7 bores 2.5 deep, without
# thread, and Waveshare states no depth; the design takes 2.4, the bore less the standoff tolerance.
# The spacer height follows the depth measured on the module (README, Display).
DISPLAY_STANDOFF_THREAD = 2.4
DISPLAY_SCREW_TIP_CLEARANCE = 0.2  # from the screw tip to the end of the usable thread
DISPLAY_SCREW_FULL_THREAD = 0.6  # 1.5 pitches engaged beyond the screw's one-pitch lead-in
DISPLAY_SPACER = (4.6, 2.2)  # outer and inner diameter of the printed spacers between the PCB and the standoffs
# The rear spacer at −y is a half ring over its whole height, open towards S4 (−x); the front spacers
# are half rings from the PCB up to the height of the guide cross bar on the side towards the board
# centre line, whole above it.
# Shift of a spacer against the PCB: the screw in its PCB hole, drill tolerance included, the spacer
# bore on the screw, and the print tolerance of the spacer outline.
DISPLAY_SPACER_SHIFT = (DISPLAY_SCREW_HOLE + DISPLAY_SCREW_HOLE_TOLERANCE - DISPLAY_SCREW[0]) / 2 + (DISPLAY_SPACER[1] + 0.15 - DISPLAY_SCREW[0]) / 2 + 0.15
# Cover lens flush with the top face: glass bonded into a pocket with a ring of transfer adhesive.
LENS = (35.8, 0.7, 0.06)  # diameter, glass thickness, adhesive thickness
LENS_POCKET = (LENS[0] + 0.2, LENS[1] + LENS[2])  # diameter, depth
# Display connection J4: eight wire pads at 1.5 pitch in a row along y on the PCB top, just behind the
# rear edge of the module board, so they stay reachable with the module screwed on. Eight single wires,
# each DISPLAY_HARNESS_LENGTH between its joints, connect them to the former connector pads on the
# module back. They run along the module back, held there by the cross bar of the printed guide DSPG,
# turn down through DISPLAY_HARNESS_DROP, which stays free of parts, and turn again onto the pads.
DISPLAY_CONNECTOR = (30.8, 32.1, -6.25, 5.15, 1.5)  # pads: x range, y range, height of the solder joints with the wire ends
DISPLAY_PAD_X = 31.45
DISPLAY_PAD_Y = (4.70, -5.80)  # pad 1 and pad 8; the pads lie at 1.5 pitch between them
DISPLAY_PAD_COUNT = 8
# Pins of the removed PH2.0 connector on the module back, at 2.0 pitch: pin 1 (BL) at +y, pin 8 (VCC)
# at −y, with the display face up and its tab towards +x. J4 pad k connects to module pin 9 − k, so
# the harness reverses its order: the wires run as a flat band along the module back, gather into a
# bundle behind the module board and fan out onto the J4 pads.
DISPLAY_MODULE_PINS_X = 43.5  # pad row of the removed connector, at the centre of its body in the vendor model
DISPLAY_MODULE_PIN_Y = (7.0, -7.0)  # pin 1 and pin 8
DISPLAY_HARNESS = (DISPLAY_CENTRE[0] - DISPLAY_BOARD[0] / 2, 45.0, -10.0, 10.0)  # x and y range along the module back
DISPLAY_HARNESS_DROP = (DISPLAY_CONNECTOR[1], DISPLAY_CONNECTOR[1] + 4.1, -7.0, 6.0)  # x and y range of the bundle and the fan to J4
# Cooner Wire AS155-30: 30 AWG, 41 x 46 AWG silver-plated copper, silicone, outer diameter 0.81. The
# maker publishes no bend radius; the route bends each wire at 1.8 or more on its centre line, about
# 2.2 times its diameter, once at assembly.
DISPLAY_WIRE = (0.81, 1.8)  # outer diameter, smallest bend radius on the centre line
DISPLAY_HARNESS_LENGTH = (23.0, 0.3)  # every wire between its joints, cut tolerance
DISPLAY_GUIDE_BAR_X = (42.0, 43.5)  # cross bar of the guide between the rear spacers, under the harness
DISPLAY_GUIDE_DEPTH = 1.2  # of the cross bar, below the standoff ends
DISPLAY_UNDER_HEIGHT = 4.5  # PCB top-side parts under the module board stay this low
DISPLAY_POST_PAD_DIAMETER = 5.0  # pads free of parts on the PCB top under the spacers


def display_post_centres() -> list[tuple[float, float]]:
    centre_x, centre_y = DISPLAY_CENTRE
    post_x, post_y = DISPLAY_POSTS[:2]
    return [(centre_x + sign_x * post_x, centre_y + sign_y * post_y) for sign_x in (-1, 1) for sign_y in (-1, 1)]


def display_heights() -> tuple[float, float, float]:
    """Glass bottom, board bottom and post bottom of the display module."""
    glass_bottom = DISPLAY_FRONT_Z - DISPLAY_GLASS[1]
    board_bottom = glass_bottom - DISPLAY_BOARD[1]
    return glass_bottom, board_bottom, board_bottom - DISPLAY_POSTS[3]
KNOB_PROUD = 2.0  # knob extender top above the top face
KNOB_STEM = (4.0, 3.6)  # x along the travel, y across it; the part through the top-wall slot
FILTER_SLOT = (KNOB_STEM[0] + 2 * FILTER_SWITCH_TRAVEL + 0.5, 4.0)  # x, y
# Skirt of the knob under the top wall: in every position it covers the slot with 0.25 overlap.
KNOB_SKIRT = (FILTER_SLOT[0] + 2 * FILTER_SWITCH_TRAVEL + 0.5, 6.0)  # x, y
KNOB_SKIRT_TOP_Z = INNER_Z_MAX - 0.3

# Wheels
WHEEL_AXIS_X = 84.0
WHEEL_AXIS_Y = 15.5
WHEEL_DIAMETER = 18.8  # the largest wheel that keeps 0.5 to the H4 and H5 top bosses
WHEEL_THICKNESS = 3.0
ENCODER_HEIGHT = 2.8  # 2.7 body and the 0.1 step beyond it; the drawing gives no tolerance on either
WHEEL_BOTTOM_Z = PCB_TOP_Z + ENCODER_HEIGHT + 0.3
# Relief in the wheel underside over the encoder: Ø11.0 covers the 5.7 × 6.2 body around the
# off-centre shaft (corner radius 4.67) and leaves 0.6 above the encoder top.
WHEEL_RELIEF_DIAMETER = 11.0
WHEEL_RELIEF_DEPTH = 0.3
WHEEL_TOP_Z = WHEEL_BOTTOM_Z + WHEEL_THICKNESS
# Wheel chord at the inner wall face and 0.5 at each end.
WHEEL_SLOT_HALF_LENGTH = math.sqrt((WHEEL_DIAMETER / 2) ** 2 - (INNER_Y_HALF - WHEEL_AXIS_Y) ** 2) + 0.5
WHEEL_SLOT_X = (WHEEL_AXIS_X - WHEEL_SLOT_HALF_LENGTH, WHEEL_AXIS_X + WHEEL_SLOT_HALF_LENGTH)
# Below the wheel the window leaves room for the wheel to sag on its loose hex until the shaft end
# meets the PCB (0.5), for the thinnest board and the lowest printed boss under it, and 0.2 more.
WHEEL_SAG = 0.5
WHEEL_SLOT_Z = (WHEEL_BOTTOM_Z - WHEEL_SAG - PCB_THICKNESS_TOLERANCE - PRINTED_HEIGHT_TOLERANCE - 0.2, WHEEL_TOP_Z + 0.5)
# The wheel turns on the lower end of the Ø5.0 collar of the top shell, in a bore in its top face.
WHEEL_BORE_DIAMETER = 5.1
WHEEL_BORE_DEPTH = 1.4
WHEEL_PIN_DIAMETER = 5.0
WHEEL_COLLAR_DIAMETER = 5.0
# Guard ribs above and below each wheel window stand this far beyond the wheel rim.
WHEEL_GUARD_BEYOND_RIM = 0.2
WHEEL_AXIAL_PLAY = 0.2
TONGUE_CLEARANCE = 0.15  # between a bottom-shell tongue and the edges of the top-shell opening it closes

# Rear openings (y, z of the axis)
JACK_AXIS = (-11.0, PCB_TOP_Z + 2.5)
JACK_OPENING_DIAMETER = 5.4
# Counterbore around the jack opening: its floor lies behind the jack nose face (x 0.2), so a plug
# body up to Ø9.9 seats on the nose.
JACK_COUNTERBORE = (10.0, 0.4)  # diameter, depth

# Rear connectors
USB_FRONT_X = 1.85  # shell front of J2
USB_AXIS_Y = 5.5
USB_SHELL = (7.35, 8.94, 3.31)  # x, y, z
# Recess around the USB-C opening, larger than the 12.85 × 7.0 plug overmould of the USB Type-C
# specification by more than 0.05 per side.
USB_RECESS = (13.2, 7.4, 0.4)  # y, z, depth
# J2 shell stakes, plated through holes with pads on both sides: x ranges and y ranges of the pads
# relative to the shell front and the axis
USB_STAKE_PADS_X = ((1.70, 3.50), (5.23, 7.33))
USB_STAKE_PADS_Y = (4.87, 3.82)  # outer and inner |y| of the pads from the axis
USB_STAKE_PROTRUSION = 0.1  # the 0.95 ± 0.15 stakes end inside the 1.6 board; bottom pad with its solder
# J3, JST B2B-PH-K-S, through hole, hand-soldered, on the PCB bottom: body 5.9 along the pin row and
# 4.5 across it, the pin row 1.7 from one face; with the PHR-2 plug 8.0 below the PCB.
CELL_CONNECTOR_BODY = (4.3, 8.8, -6.88, -0.98)  # x_min, x_max, y_min, y_max on the PCB bottom
CELL_CONNECTOR_MATED_HEIGHT = 8.0
CELL_CONNECTOR_PINS = ((6.0, -4.93), (6.0, -2.93))
# 0.5 square pins, 3.4 below the seating plane on the PCB bottom: they end at the same height for every
# board thickness and stand 1.64 to 1.96 beyond the PCB top of a 1.76 to 1.44 board.
CELL_CONNECTOR_PIN_LENGTH = 3.4
CELL_CONNECTOR_PIN_ENVELOPE = 1.6  # diameter of each pin with its pad and hand-soldered fillet on the PCB top

# Antenna
MODULE_X = (96.5, 122.0)
ANTENNA_DEPTH = 6.0
ANTENNA_CLEARANCE = 15.0


@dataclass
class Part:
    reference: str
    name: str
    category: str  # housing, pcb, component, chestpiece, keepout
    solid: Solid
    side: str = "-"
    orientation: str = "-"
    source: str = "-"
    metal: bool = False
    protrudes: bool = False
    contract_point: tuple[float, float] | None = None
    tags: set[str] = field(default_factory=set)


# The display module with its spacers, screws and harness is mounted on the PCB before the PCB goes in.
DISPLAY_ON_PCB = ("DSP1", "DSPG", "DSPF", "HRN1", "DSPS1", "DSPS2", "DSPS3", "DSPS4")
# Footprints on the PCB that stay empty: C29 to C32 at the encoders.
PCB_PARTS_NOT_FITTED = ("C29", "C30", "C31", "C32")
PCB_MOUNTED_PARTS = (
    "U1", "MK1", "SW1", "SW1-LEADS", "D1", "SW2", "SW2-ACT", "J1", "J1-NOSE", "J2", "J2-STAKES", "D2", "S3", "S4", "J3", "E1", "E2",
    "J4", "U14",
)


@dataclass(frozen=True)
class AssemblyStep:
    """One step of the assembly order.

    The parts arrive in their assembled position along the reverse of ``removal_direction``. A
    check sweeps them out along ``removal_direction`` over ``distance`` against every part that
    an earlier step has placed.
    """

    action: str
    references: tuple[str, ...]
    removal_direction: tuple[float, float, float]
    distance: float


# The top shell lies face down with its inserts pressed in; every later part is laid into it from
# above, which is +z in housing coordinates, until the housing is turned over for the rear light
# pipe, the adapter, the chestpiece and the cell.
ASSEMBLY_BASE = ("HSG-T", "PIN-W1", "PIN-W2") + tuple(f"BOSS-T-{hole}" for hole in MOUNTING_HOLES) + tuple(f"INS-{hole}" for hole in MOUNTING_HOLES)
ASSEMBLY_SEQUENCE = (
    AssemblyStep("status light pipe pressed into the top shell from outside, before the shell lies face down", ("LP1",), (0.0, 0.0, 1.0), 12.0),
    AssemblyStep("cover lens bonded into its pocket from outside", ("LENS1",), (0.0, 0.0, 1.0), 5.0),
    AssemblyStep("Start/Stop cap laid into its hole from inside", ("CAP1",), (0.0, 0.0, -1.0), 15.0),
    AssemblyStep("filter knob extender laid into its slot from inside", ("KNOB1",), (0.0, 0.0, -1.0), 15.0),
    AssemblyStep("volume wheels put onto their bearing collars", ("W1", "W2"), (0.0, 0.0, -1.0), 15.0),
    AssemblyStep("PCB with the display module screwed on and its harness soldered to J4, laid in face down, encoder shafts onto the wheel hexes", ("PCB",) + DISPLAY_ON_PCB + PCB_MOUNTED_PARTS, (0.0, 0.0, -1.0), 20.0),
    AssemblyStep(
        "bottom shell laid on with its cover-screw and adapter inserts",
        ("HSG-B", "BOSS-BC", "INS-BC", "BOSS-AD1", "BOSS-AD2", "INS-AD1", "INS-AD2") + tuple(f"BOSS-B-{hole}" for hole in MOUNTING_HOLES),
        (0.0, 0.0, -1.0),
        20.0,
    ),
    AssemblyStep("five M2.5 x 16 screws driven in from the underside", tuple(f"SCR-{hole}" for hole in MOUNTING_HOLES), (0.0, 0.0, -1.0), 20.0),
    AssemblyStep("charge light pipe pressed in horizontally from the rear, the housing still upside down", ("LP2",), (-1.0, 0.0, 0.0), 6.0),
    AssemblyStep("gasket and chestpiece adapter fitted from below", ("GASKET1", "AD1"), (0.0, 0.0, -1.0), 20.0),
    AssemblyStep("two M2 x 6 adapter screws driven in from below", ("SCR-AD1", "SCR-AD2"), (0.0, 0.0, -1.0), 12.0),
    AssemblyStep("support pad bonded under the front end", ("PAD1",), (0.0, 0.0, -1.0), 3.0),
    AssemblyStep("chestpiece stem pushed into the adapter", ("CP1", "CP1-STEM"), (1.0, 0.0, 0.0), 15.0),
    AssemblyStep("cell plugged in and laid into the bay", ("BT1",), (0.0, 0.0, -1.0), 16.0),
    AssemblyStep("battery cover laid on", ("BC1",), (0.0, 0.0, -1.0), 6.0),
    AssemblyStep("battery cover screw driven in", ("SCR-BC",), (0.0, 0.0, -1.0), 12.0),
)


def box(x_min, x_max, y_min, y_max, z_min, z_max) -> Solid:
    return Pos((x_min + x_max) / 2, (y_min + y_max) / 2, (z_min + z_max) / 2) * Box(
        x_max - x_min, y_max - y_min, z_max - z_min
    )


def cylinder_z(center_x, center_y, diameter, z_min, z_max) -> Solid:
    return Pos(center_x, center_y, (z_min + z_max) / 2) * Cylinder(diameter / 2, z_max - z_min)


def cylinder_x(center_y, center_z, diameter, x_min, x_max) -> Solid:
    return Pos((x_min + x_max) / 2, center_y, center_z) * (Rot(0, 90, 0) * Cylinder(diameter / 2, x_max - x_min))


def rounded_box(x_min, x_max, y_min, y_max, z_min, z_max, plan_radius, edge_radius=0.0) -> Solid:
    solid = box(x_min, x_max, y_min, y_max, z_min, z_max)
    solid = fillet(solid.edges().filter_by(Axis.Z), plan_radius)
    if edge_radius > 0:
        solid = fillet(solid.edges().filter_by(Axis.Z, reverse=True), edge_radius)
    return solid


def stadium_x(center_y, center_z, width, height, x_min, x_max) -> Solid:
    """Opening through a wall normal to x, long axis along y."""
    straight = width - height
    core = box(x_min, x_max, center_y - straight / 2, center_y + straight / 2, center_z - height / 2, center_z + height / 2)
    left = cylinder_x(center_y + straight / 2, center_z, height, x_min, x_max)
    right = cylinder_x(center_y - straight / 2, center_z, height, x_min, x_max)
    return core + left + right


def pcb_plan(growth: float, z_min: float, z_max: float) -> Solid:
    """The PCB outline without its notch and holes, grown by ``growth`` on every edge."""
    board = box(PCB_X_MIN - growth, PCB_X_MAX + growth, -PCB_Y_HALF - growth, PCB_Y_HALF + growth, z_min, z_max)
    rear_edges = board.edges().filter_by(Axis.Z).filter_by_position(Axis.X, PCB_X_MIN - growth - 0.01, PCB_X_MIN - growth + 0.01)
    board = fillet(rear_edges, PCB_RADIUS_REAR + growth)
    front_edges = board.edges().filter_by(Axis.Z).filter_by_position(Axis.X, PCB_X_MAX + growth - 0.01, PCB_X_MAX + growth + 0.01)
    return fillet(front_edges, PCB_RADIUS_FRONT + growth)


def inner_cavity() -> Solid:
    return rounded_box(INNER_X_MIN, INNER_X_MAX, -INNER_Y_HALF, INNER_Y_HALF, INNER_Z_MIN, INNER_Z_MAX, RADIUS_PLAN_CORNER - WALL_SIDE)


def pcb_edge_relief() -> Solid:
    """Relief in the walls along the PCB edge, so that a board at the maximum outline tolerance,
    shifted by the hole play, still clears them; it removes only wall material, not the bosses."""
    growth = PCB_X_MIN - INNER_X_MIN + PCB_REAR_WALL_RELIEF
    return pcb_plan(growth, PCB_BOTTOM_Z - 0.3, PCB_TOP_Z + 0.3) - inner_cavity()


def pcb_outline() -> Solid:
    board = pcb_plan(0.0, PCB_BOTTOM_Z, PCB_TOP_Z)
    notch_x_min, notch_x_max, notch_y_min, notch_y_max = PCB_NOTCH
    board -= box(notch_x_min - 1, notch_x_max, notch_y_min, notch_y_max, PCB_BOTTOM_Z - 1, PCB_TOP_Z + 1)
    for hole_x, hole_y in MOUNTING_HOLES.values():
        board -= cylinder_z(hole_x, hole_y, MOUNTING_HOLE_DIAMETER, PCB_BOTTOM_Z - 1, PCB_TOP_Z + 1)
    board -= cylinder_z(*ACOUSTIC_HOLE, ACOUSTIC_HOLE_DIAMETER, PCB_BOTTOM_Z - 1, PCB_TOP_Z + 1)
    for pin_x, pin_y in CELL_CONNECTOR_PINS:
        board -= cylinder_z(pin_x, pin_y, CELL_CONNECTOR_PIN_ENVELOPE, PCB_BOTTOM_Z - 1, PCB_TOP_Z + 1)  # J3 pins with their pads
    for post_x, post_y in display_post_centres():
        board -= display_screw_hole(post_x, post_y)
    return board


def housing_openings() -> list[Solid]:
    rear_outer, rear_inner = -1.0, WALL_REAR + 0.01
    top_outer, top_inner = BODY_HEIGHT + 1.0, INNER_Z_MAX - 0.01
    jack_y, jack_z = JACK_AXIS
    jack_half = JACK_OPENING_DIAMETER / 2
    openings = [
        # Rear end: 3.5 mm jack as a U-notch open down to the split, USB-C with plug-overmould
        # recess, charge light pipe
        cylinder_x(jack_y, jack_z, JACK_OPENING_DIAMETER, rear_outer, rear_inner),
        box(rear_outer, rear_inner, jack_y - jack_half, jack_y + jack_half, SHELL_SPLIT_Z, jack_z),
        stadium_x(5.5, PCB_TOP_Z + 1.73, 8.8, 3.0, rear_outer, rear_inner),
        usb_recess(),
        jack_counterbore(),
        cylinder_x(-3.0, PCB_TOP_Z + 0.3, 2.92, rear_outer, rear_inner),
        # Top: Start/Stop cap, status light pipe with flange counterbore, filter slide slot, thumb rest
        cylinder_z(START_STOP_X, 0.0, 10.6, top_inner, top_outer),
        cylinder_z(STATUS_LIGHT_X, 0.0, 2.92, top_inner, top_outer),
        cylinder_z(STATUS_LIGHT_X, 0.0, 3.6, BODY_HEIGHT - 0.8, top_outer),
        box(FILTER_SWITCH_X - FILTER_SLOT[0] / 2, FILTER_SWITCH_X + FILTER_SLOT[0] / 2, -FILTER_SLOT[1] / 2, FILTER_SLOT[1] / 2, top_inner, top_outer),
        cylinder_z(*CHESTPIECE_AXIS, 20.0, BODY_HEIGHT - 0.8, top_outer),
        # Display: window through the top wall and the pocket of the cover lens
        cylinder_z(*DISPLAY_CENTRE, DISPLAY_WINDOW_DIAMETER, top_inner, top_outer),
        cylinder_z(*DISPLAY_CENTRE, LENS_POCKET[0], BODY_HEIGHT - LENS_POCKET[1], top_outer),
        # Bottom: adapter column
        cylinder_z(*ACOUSTIC_HOLE, ADAPTER_COLUMN_DIAMETER + 0.4, -1.0, WALL_BOTTOM + 0.01),
    ]
    for side in (1, -1):
        # The wheel rim stands out of the side wall, so its slot is open down to the split.
        openings.append(side_wall_region(side, *WHEEL_SLOT_X, SHELL_SPLIT_Z, WHEEL_SLOT_Z[1]))
    return openings


def jack_counterbore() -> Solid:
    jack_y, jack_z = JACK_AXIS
    diameter, depth = JACK_COUNTERBORE
    return cylinder_x(jack_y, jack_z, diameter, -1.0, depth)


def usb_recess() -> Solid:
    width, height, depth = USB_RECESS
    axis_z = PCB_TOP_Z + 1.73
    return box(-1.0, depth, USB_AXIS_Y - width / 2, USB_AXIS_Y + width / 2, axis_z - height / 2, axis_z + height / 2)


def side_wall_region(side: int, x_min: float, x_max: float, z_min: float, z_max: float) -> Solid:
    inner, outer = side * (INNER_Y_HALF - 0.01), side * (BODY_WIDTH / 2 + 1.0)
    return box(x_min, x_max, min(inner, outer), max(inner, outer), z_min, z_max)


def bottom_shell_tongues(shell: Solid) -> Solid:
    """Wall pieces of the bottom shell that close the jack notch and the wheel slots from the split up.

    ``shell`` is the closed housing wall; the tongues are cut from it.
    """
    jack_y, jack_z = JACK_AXIS
    jack_half = JACK_OPENING_DIAMETER / 2
    gap = TONGUE_CLEARANCE
    # The jack tongue ends below the jack nose with the thinnest board on the lowest printed boss.
    jack_tongue_top = min(jack_z - jack_half, PCB_TOP_Z - PCB_THICKNESS_TOLERANCE - PRINTED_HEIGHT_TOLERANCE - 0.1)
    tongues = shell & box(-1.0, WALL_REAR + 0.01, jack_y - jack_half + gap, jack_y + jack_half - gap, SHELL_SPLIT_Z - 0.5, jack_tongue_top)
    tongues -= jack_counterbore()
    for side in (1, -1):
        tongues += shell & side_wall_region(side, WHEEL_SLOT_X[0] + gap, WHEEL_SLOT_X[1] - gap, SHELL_SPLIT_Z - 0.5, WHEEL_SLOT_Z[0])
    return tongues


def wall_ribs(center_x, center_y, z_min) -> Solid:
    """Ribs that carry a boss above the battery cover from the rear wall and the nearer side wall."""
    side_wall_y = math.copysign(INNER_Y_HALF + 0.5, center_y)
    to_side = box(center_x - 1.0, center_x + 1.0, min(center_y, side_wall_y), max(center_y, side_wall_y), z_min, PCB_BOTTOM_Z)
    to_rear = box(INNER_X_MIN - 0.5, center_x, center_y - 1.0, center_y + 1.0, z_min, PCB_BOTTOM_Z)
    # Above the split the walls belong to the top shell, so the ribs stop short of them there.
    below_split = box(-1, BODY_LENGTH + 1, -BODY_WIDTH, BODY_WIDTH, -1, SHELL_SPLIT_Z)
    inside_cavity = rounded_box(
        INNER_X_MIN + TONGUE_CLEARANCE, INNER_X_MAX - TONGUE_CLEARANCE, -INNER_Y_HALF + TONGUE_CLEARANCE, INNER_Y_HALF - TONGUE_CLEARANCE,
        SHELL_SPLIT_Z - 0.1, BODY_HEIGHT, RADIUS_PLAN_CORNER - WALL_SIDE - TONGUE_CLEARANCE,
    )
    return (to_side + to_rear) & (below_split + inside_cavity)


def housing_parts() -> list[Part]:
    outer = rounded_box(0, BODY_LENGTH, -BODY_WIDTH / 2, BODY_WIDTH / 2, 0, BODY_HEIGHT, RADIUS_PLAN_CORNER, RADIUS_EDGE)
    inner = inner_cavity()
    closed_wall = outer - inner
    shell = closed_wall
    for opening in housing_openings():
        shell -= opening
    shell -= pcb_edge_relief()

    cover_region = box(COVER[0], COVER[1], COVER[2], COVER[3], -1.0, WALL_BOTTOM)
    cover = shell & cover_region
    cover += cylinder_z(*COVER_SCREW, COVER_PAD_DIAMETER, WALL_BOTTOM, COVER_PAD_TOP_Z)
    cover -= cylinder_z(*COVER_SCREW, 5.6, -1.0, COVER_COUNTERBORE_DEPTH)
    cover -= cylinder_z(*COVER_SCREW, 2.8, -1.0, COVER_PAD_TOP_Z + 1.0)
    cover -= box(CELL_POCKET[0], CELL_POCKET[1], CELL_POCKET[2], CELL_POCKET[3], CELL_SEAT_Z, WALL_BOTTOM + 0.01)
    body = shell - cover_region
    top_shell = body & box(-1, BODY_LENGTH + 1, -BODY_WIDTH, BODY_WIDTH, SHELL_SPLIT_Z, BODY_HEIGHT + 1)
    bottom_shell = body & box(-1, BODY_LENGTH + 1, -BODY_WIDTH, BODY_WIDTH, -1, SHELL_SPLIT_Z - SPLIT_GAP)
    bottom_shell -= box(CELL_POCKET[0], CELL_POCKET[1], CELL_POCKET[2], CELL_POCKET[3], -1, WALL_BOTTOM + 0.01)
    bottom_shell += box(BULKHEAD_X[0], BULKHEAD_X[1], -INNER_Y_HALF, INNER_Y_HALF, WALL_BOTTOM, SHELL_SPLIT_Z)
    bottom_shell += bottom_shell_tongues(closed_wall) - pcb_edge_relief()
    for insert_x, insert_y in ADAPTER_INSERTS:
        bottom_shell -= cylinder_z(insert_x, insert_y, ADAPTER_INSERT_HOLE[0], -1.0, WALL_BOTTOM + 0.01)

    parts: list[Part] = []

    for reference, (hole_x, hole_y) in MOUNTING_HOLES.items():
        bottom_start = WALL_BOTTOM + 1.0 if hole_x < COVER[1] else WALL_BOTTOM
        bottom_boss = cylinder_z(hole_x, hole_y, BOSS_DIAMETER, bottom_start, PCB_BOTTOM_Z)
        if bottom_start > WALL_BOTTOM:
            bottom_boss += wall_ribs(hole_x, hole_y, bottom_start)
        bottom_boss -= cylinder_z(hole_x, hole_y, 2.8, bottom_start - 1, PCB_BOTTOM_Z + 1)
        if bottom_start == WALL_BOTTOM:
            counterbore = cylinder_z(hole_x, hole_y, 5.6, -1.0, 4.4)
            screw_head_seat = 4.4
            bottom_shell -= counterbore + cylinder_z(hole_x, hole_y, 2.8, -1.0, WALL_BOTTOM + 0.01)
        else:
            counterbore = cylinder_z(hole_x, hole_y, 5.6, bottom_start - 1, bottom_start + 2.4)
            screw_head_seat = bottom_start + 2.4
        bottom_boss -= counterbore
        top_boss = cylinder_z(hole_x, hole_y, BOSS_DIAMETER, PCB_TOP_Z, INNER_Z_MAX)
        top_boss -= cylinder_z(hole_x, hole_y, 4.0, PCB_TOP_Z - 1, PCB_TOP_Z + 6.7)
        parts.append(Part(f"BOSS-B-{reference}", f"Bottom-shell boss {reference}", "housing", bottom_boss, tags={"boss", reference}))
        parts.append(Part(f"BOSS-T-{reference}", f"Top-shell boss {reference}", "housing", top_boss, tags={"boss", reference}))
        parts.append(
            Part(
                f"SCR-{reference}",
                f"ISO 7045 M2.5 x 16 screw {reference}",
                "component",
                cylinder_z(hole_x, hole_y, 5.0, screw_head_seat - 2.1, screw_head_seat)
                + cylinder_z(hole_x, hole_y, 2.5, screw_head_seat, screw_head_seat + 16.0),
                metal=True,
                tags={"in-boss", reference},
            )
        )
        parts.append(
            Part(
                f"INS-{reference}",
                f"ruthex RX-M2.5x5.7 insert {reference}",
                "component",
                cylinder_z(hole_x, hole_y, INSERT_OUTER_DIAMETER, PCB_TOP_Z, PCB_TOP_Z + 5.7),
                metal=True,
                tags={"in-boss", reference},
            )
        )
    cover_boss = cylinder_z(*COVER_SCREW, BOSS_DIAMETER, COVER_PAD_TOP_Z, PCB_BOTTOM_Z)
    cover_boss += wall_ribs(*COVER_SCREW, COVER_PAD_TOP_Z)
    cover_boss -= cylinder_z(*COVER_SCREW, 4.0, WALL_BOTTOM, COVER_PAD_TOP_Z + 6.7)
    parts.append(Part("BOSS-BC", "Battery cover screw boss", "housing", cover_boss, tags={"boss", "BC"}))
    parts.append(
        Part(
            "SCR-BC",
            "ISO 7045 M2.5 x 6 screw, battery cover",
            "component",
            cylinder_z(*COVER_SCREW, 5.0, COVER_COUNTERBORE_DEPTH - 2.1, COVER_COUNTERBORE_DEPTH)
            + cylinder_z(*COVER_SCREW, 2.5, COVER_COUNTERBORE_DEPTH, COVER_COUNTERBORE_DEPTH + 6.0),
            metal=True,
            tags={"in-boss", "BC"},
        )
    )
    parts.append(
        Part(
            "INS-BC",
            "ruthex RX-M2.5x5.7 insert, cover screw",
            "component",
            cylinder_z(*COVER_SCREW, INSERT_OUTER_DIAMETER, COVER_PAD_TOP_Z, COVER_PAD_TOP_Z + 5.7),
            metal=True,
            tags={"in-boss", "BC"},
        )
    )
    hole_diameter, hole_depth = ADAPTER_INSERT_HOLE
    head_diameter, head_height = ADAPTER_SCREW_HEAD
    for index, (insert_x, insert_y) in enumerate(ADAPTER_INSERTS, start=1):
        boss = cylinder_z(insert_x, insert_y, ADAPTER_BOSS_DIAMETER, WALL_BOTTOM, ADAPTER_BOSS_TOP_Z)
        boss -= cylinder_z(insert_x, insert_y, hole_diameter, WALL_BOTTOM - 1, hole_depth)
        parts.append(Part(f"BOSS-AD{index}", f"Adapter insert boss {index}", "housing", boss, tags={"boss", f"AD{index}"}))
        parts.append(
            Part(
                f"INS-AD{index}",
                f"ruthex RX-M2x4 insert {index}, pressed in from the underside, at its knurl diameter",
                "component",
                cylinder_z(insert_x, insert_y, ADAPTER_INSERT_OUTER_DIAMETER, 0.0, ADAPTER_INSERT_LENGTH),
                metal=True,
                tags={"in-boss", f"AD{index}"},
            )
        )
        head_seat = -ADAPTER_FLANGE_THICKNESS
        parts.append(
            Part(
                f"SCR-AD{index}",
                f"ISO 7045 M2 x {ADAPTER_SCREW_LENGTH:g} screw {index}, adapter",
                "component",
                cylinder_z(insert_x, insert_y, head_diameter, head_seat - head_height, head_seat)
                + cylinder_z(insert_x, insert_y, 2.0, head_seat, head_seat + ADAPTER_SCREW_LENGTH),
                metal=True,
                protrudes=True,
                tags={"in-boss", f"AD{index}"},
            )
        )
    for side, reference in ((1, "PIN-W1"), (-1, "PIN-W2")):
        collar_bottom = WHEEL_TOP_Z + WHEEL_AXIAL_PLAY
        pin = cylinder_z(WHEEL_AXIS_X, side * WHEEL_AXIS_Y, WHEEL_PIN_DIAMETER, WHEEL_TOP_Z - WHEEL_BORE_DEPTH + WHEEL_AXIAL_PLAY, collar_bottom)
        pin += cylinder_z(WHEEL_AXIS_X, side * WHEEL_AXIS_Y, WHEEL_COLLAR_DIAMETER, collar_bottom, INNER_Z_MAX)
        parts.append(Part(reference, "Wheel bearing collar (top shell)", "housing", pin, tags={"pin", f"W{1 if side > 0 else 2}"}))
    return [
        Part("HSG-T", "Top shell", "housing", top_shell, source="contract §2"),
        Part("HSG-B", "Bottom shell", "housing", bottom_shell, source="contract §2"),
        Part("BC1", "Battery cover", "housing", cover, source="contract §8"),
    ] + parts


def component_parts() -> list[Part]:
    top = PCB_TOP_Z
    bottom = PCB_BOTTOM_Z
    stem_reach = KNOB_STEM[0] / 2 + FILTER_SWITCH_TRAVEL  # the knob's travel envelope
    skirt_reach = KNOB_SKIRT[0] / 2 + FILTER_SWITCH_TRAVEL
    acoustic_x, acoustic_y = ACOUSTIC_HOLE
    parts = [
        Part(
            "U1",
            "ESP32-S3-WROOM-1-N16R8 module",
            "component",
            box(MODULE_X[0], MODULE_X[1], -9.0, 9.0, top, top + 3.25),
            side="top",
            orientation="antenna end +x, antenna area beyond the PCB front edge",
            source="Espressif WROOM-1 datasheet v1.8, Fig. 10-1, 11-1",
            metal=True,
        ),
        Part(
            "MK1",
            "T5848 microphone, bottom port",
            "component",
            # The port lies 0.71 off the package centre along its 3.50 length; either orientation along x.
            box(acoustic_x - 1.75 - MICROPHONE_PORT_OFFSET, acoustic_x + 1.75 + MICROPHONE_PORT_OFFSET, acoustic_y - 1.325, acoustic_y + 1.325, top, top + 0.98),
            side="top",
            orientation="sound port down over the acoustic hole",
            source="TDK DS-000479 v1.1, Fig. 37, 39",
            contract_point=ACOUSTIC_HOLE,
        ),
        Part(
            "SW1",
            "Start/Stop TL1240RQ",
            "component",
            box(START_STOP_X - 3.0, START_STOP_X + 3.0, -3.0, 3.0, top, top + START_STOP_PLUNGER_HEIGHT),
            side="top",
            orientation="plunger up",
            source="E-Switch TL1240 catalogue p. 42",
            metal=True,
        ),
        Part(
            "DSP1",
            "Display Waveshare 1.28inch LCD Module (SKU 19192), PH2.0 connector removed",
            "component",
            display_module(),
            orientation="display face up, 0.76 below the top wall, board tab towards +x",
            source="Waveshare, 1.28inch LCD Module 3D drawing (0508.stp)",
            metal=True,
        ),
        Part(
            "DSPG",
            "Display harness guide: the two rear spacers with the cross bar between them",
            "component",
            display_guide(),
            orientation="spacers between the PCB and the rear standoffs, cross bar under the harness",
            source="derived",
        ),
        Part(
            "DSPF",
            "Display spacers between the PCB and the two front standoffs",
            "component",
            display_front_spacers(),
            orientation="vertical, on the screws",
            source="derived",
        ),
        Part(
            "DSPS1",
            "Display screw M2 x 6, ultra-low head, from the PCB bottom into a module standoff",
            "component",
            display_screw(*display_post_centres()[0]),
            orientation="head on the PCB bottom",
            source="NBK SETS-M2-6, Misumi CBSTSE2-6",
            metal=True,
        ),
        Part(
            "DSPS2",
            "Display screw M2 x 6, ultra-low head, from the PCB bottom into a module standoff",
            "component",
            display_screw(*display_post_centres()[1]),
            orientation="head on the PCB bottom",
            source="NBK SETS-M2-6, Misumi CBSTSE2-6",
            metal=True,
        ),
        Part(
            "DSPS3",
            "Display screw M2 x 6, ultra-low head, from the PCB bottom into a module standoff",
            "component",
            display_screw(*display_post_centres()[2]),
            orientation="head on the PCB bottom",
            source="NBK SETS-M2-6, Misumi CBSTSE2-6",
            metal=True,
        ),
        Part(
            "DSPS4",
            "Display screw M2 x 6, ultra-low head, from the PCB bottom into a module standoff",
            "component",
            display_screw(*display_post_centres()[3]),
            orientation="head on the PCB bottom",
            source="NBK SETS-M2-6, Misumi CBSTSE2-6",
            metal=True,
        ),

        Part(
            "HRN1",
            "Display harness: eight single wires soldered to J4 and to the module pads, with their joints",
            "component",
            display_harness(),
            orientation="from the module pads along the module back over the guide bar, down behind the module board to J4",
            source="derived",
            metal=True,
        ),
        Part(
            "LENS1",
            "Cover lens, glass, bonded flush into the top face",
            "component",
            cylinder_z(*DISPLAY_CENTRE, LENS[0], BODY_HEIGHT - LENS[1], BODY_HEIGHT),
            orientation="flush with the top face",
            source="derived",
        ),
        Part(
            "J4",
            "Display connection: eight SMD pads behind the module board with the harness wires soldered on",
            "component",
            box(*DISPLAY_CONNECTOR[:4], top, top + DISPLAY_CONNECTOR[4]),
            side="top",
            orientation="row along y, wires leave towards +x",
            source="derived",
            metal=True,
        ),
        Part(
            "U14",
            "Overheat switch zone on the PCB bottom over the cell bay",
            "component",
            cell_sensor_zone(bottom),
            side="bottom",
            orientation="towards the cell",
            source="derived",
            metal=True,
        ),
        Part(
            "D1",
            "Status RGB LED LTST-C19HE1WT",
            "component",
            box(STATUS_LIGHT_X - 0.8, STATUS_LIGHT_X + 0.8, -0.8, 0.8, top, top + 0.35),
            side="top",
            orientation="top emitting",
            source="Lite-On DS22-2008-0044; LCSC C458749",
        ),
        Part(
            "SW1-LEADS",
            "Start/Stop through-hole leads below the PCB, cut to 1.5",
            "component",
            box(START_STOP_X - 3.5, START_STOP_X + 3.5, -3.5, 3.5, bottom - 1.5, bottom),
            side="bottom",
            source="E-Switch TL1240 catalogue p. 42",
            metal=True,
            tags={"SW1"},
        ),
        Part(
            "SW2",
            "Filter slide JS203011SCQN body and gull-wing terminals",
            "component",
            filter_switch_body(),
            side="top",
            orientation="slide along x, terminal 1 towards -x",
            source="C&K JS series catalogue p. I-51",
            metal=True,
            contract_point=(FILTER_SWITCH_X, 0.0),
        ),
        Part(
            "SW2-ACT",
            "Filter slide actuator, travel envelope",
            "component",
            box(
                FILTER_SWITCH_X - FILTER_SWITCH_TRAVEL - FILTER_SWITCH_ACTUATOR[0] / 2,
                FILTER_SWITCH_X + FILTER_SWITCH_TRAVEL + FILTER_SWITCH_ACTUATOR[0] / 2,
                -FILTER_SWITCH_ACTUATOR[1] / 2,
                FILTER_SWITCH_ACTUATOR[1] / 2,
                top + FILTER_SWITCH_BODY[2],
                filter_switch_actuator_top_z(),
            ),
            side="top",
            source="C&K JS series catalogue p. I-51",
            tags={"SW2"},
        ),
        Part(
            "J1",
            "3.5 mm jack SJ-3524-SMT-TR body",
            "component",
            box(2.7, 17.2, -14.0, -8.0, top, top + 5.0),
            side="top",
            orientation="plug axis along x, opening -x",
            source="Same Sky SJ-352X-SMT, 2025-04-15",
            metal=True,
        ),
        Part(
            "J1-NOSE",
            "3.5 mm jack nose",
            "component",
            cylinder_x(-11.0, top + 2.5, 5.0, 0.2, 2.7),
            side="top",
            source="Same Sky SJ-352X-SMT, 2025-04-15",
            protrudes=True,
            tags={"J1"},
        ),
        Part(
            "J2",
            "USB-C USB4105-GF-A",
            "component",
            box(
                USB_FRONT_X, USB_FRONT_X + USB_SHELL[0], USB_AXIS_Y - USB_SHELL[1] / 2, USB_AXIS_Y + USB_SHELL[1] / 2,
                top, top + USB_SHELL[2],
            ),
            side="top",
            orientation="opening -x, shell front 0.15 behind the PCB edge",
            source="GCT USB4105 drawing rev B4",
            metal=True,
        ),
        Part(
            "J2-STAKES",
            "USB-C shell stakes and their pads on the PCB bottom",
            "component",
            usb_stake_pads(),
            side="bottom",
            source="GCT USB4105 drawing rev B4",
            metal=True,
            tags={"J2"},
        ),
        Part(
            "D2",
            "Charge LED LTST-S270KGKT (side view)",
            "component",
            box(3.0, 4.15, -3.8, -2.2, top, top + 0.6),
            side="top",
            orientation="emits -x",
            source="Lite-On LTST-S270KGKT; LCSC C125113",
        ),
        Part(
            "S3",
            "BOOT TS-1187A-B-A-B",
            "component",
            box(28.0 - 2.55, 28.0 + 2.55, -13.0 - 2.55, -13.0 + 2.55, top, top + 1.5),
            side="top",
            source="LCSC C318884",
            metal=True,
        ),
        Part(
            "S4",
            "RESET TS-1187A-B-A-B",
            "component",
            box(36.6 - 2.6, 36.6 + 2.6, -13.2 - 2.6, -13.2 + 2.6, top, top + 0.9)
            + box(36.6 - 1.85, 36.6 + 1.85, -13.2 - 1.85, -13.2 + 1.85, top, top + 1.38)
            + cylinder_z(36.6, -13.2, 2.0, top, top + 1.5),
            side="top",
            source="LCSC C318884",
            metal=True,
        ),
        Part(
            "J3",
            "Cell connector B2B-PH-K-S, through hole, mated with PHR-2, with its pins above the PCB",
            "component",
            cell_connector(),
            side="bottom",
            orientation="plug enters from below (-z)",
            source="JST PH catalogue TSSC017.01, pp. 1-2",
        ),
        Part(
            "BT1",
            "Cell Jauch LP103450JH+PCM+PTC",
            "component",
            box(*CELL),
            orientation="flat, leads at the rear end",
            source="chestpiece-and-mechanical-parts.md [27][29]",
            metal=True,
        ),
        Part(
            "LP1",
            "Status light pipe PLP2-375",
            "component",
            cylinder_z(STATUS_LIGHT_X, 0.0, 2.8, BODY_HEIGHT - 0.8 - 9.53, BODY_HEIGHT - 0.8)
            + cylinder_z(STATUS_LIGHT_X, 0.0, 3.3, BODY_HEIGHT - 0.8, BODY_HEIGHT),
            orientation="vertical, flange in a counterbore of the top",
            source="Bivar PLP2-XXX-D drawing; Mouser PLP2-375 (9.53 body)",
            protrudes=True,
        ),
        Part(
            "LP2",
            "Charge light pipe PLP2-100-D",
            "component",
            cylinder_x(-3.0, top + 0.3, 2.8, 0.0, 2.5) + cylinder_x(-3.0, top + 0.3, 3.3, -0.8, 0.0),
            orientation="horizontal through the rear wall, flange outside",
            source="Bivar PLP2-XXX-D drawing",
            protrudes=True,
        ),
        Part(
            "CAP1",
            "Start/Stop button cap with red ring",
            "component",
            cylinder_z(START_STOP_X, 0.0, 10.0, top + START_STOP_PLUNGER_HEIGHT, BODY_HEIGHT + 0.6)
            + cylinder_z(START_STOP_X, 0.0, 13.0, INNER_Z_MAX - 1.6, INNER_Z_MAX - 0.6),
            orientation="vertical, retaining flange under the top wall",
            source="derived",
            protrudes=True,
            tags={"SW1"},
        ),
        Part(
            "KNOB1",
            "Filter knob extender, travel envelope",
            "component",
            box(FILTER_SWITCH_X - stem_reach, FILTER_SWITCH_X + stem_reach, -KNOB_STEM[1] / 2, KNOB_STEM[1] / 2, INNER_Z_MAX - 1.5, BODY_HEIGHT + KNOB_PROUD)
            + box(FILTER_SWITCH_X - stem_reach - 0.5, FILTER_SWITCH_X + stem_reach + 0.5, -2.1, 2.1, filter_switch_actuator_top_z() - KNOB_SOCKET_DEPTH, INNER_Z_MAX - 1.4)
            + box(FILTER_SWITCH_X - skirt_reach, FILTER_SWITCH_X + skirt_reach, -KNOB_SKIRT[1] / 2, KNOB_SKIRT[1] / 2, INNER_Z_MAX - 1.4, KNOB_SKIRT_TOP_Z),
            orientation="slides along x with the actuator",
            source="derived",
            protrudes=True,
            tags={"SW2"},
        ),
        Part(
            "GASKET1",
            "Acoustic seal ring, compressed",
            "component",
            cylinder_z(acoustic_x, acoustic_y, 6.0, bottom - GASKET_COMPRESSED, bottom)
            - cylinder_z(acoustic_x, acoustic_y, 2.5, bottom - 1, bottom + 1),
            side="bottom",
            source="derived",
            contract_point=ACOUSTIC_HOLE,
            tags={"adapter"},
        ),
        Part(
            "AD1",
            "Chestpiece adapter (column, flange, neck)",
            "component",
            adapter_solid(),
            orientation="column through the bottom wall, neck below",
            source="derived; provisional below z = 0",
            protrudes=True,
            tags={"adapter"},
        ),
    ]
    for side, number in ((1, 1), (-1, 2)):
        axis_y = side * WHEEL_AXIS_Y
        body_inner, body_outer = axis_y - side * 3.7, axis_y + side * 2.5
        parts.append(
            Part(
                f"E{number}",
                f"Encoder EC05E1220401, {'left' if side > 0 else 'right'}",
                "component",
                box(WHEEL_AXIS_X - 2.85, WHEEL_AXIS_X + 2.85, min(body_inner, body_outer), max(body_inner, body_outer), top, top + ENCODER_HEIGHT),
                side="top",
                orientation="shaft vertical, terminals towards y = 0",
                source="Alps EC05E series sheet (LCSC C116648)",
                metal=True,
                contract_point=(WHEEL_AXIS_X, axis_y),
                tags={f"W{number}"},
            )
        )
        parts.append(
            Part(
                f"W{number}",
                f"Volume wheel, {'left' if side > 0 else 'right'}",
                "component",
                cylinder_z(WHEEL_AXIS_X, axis_y, WHEEL_DIAMETER, WHEEL_BOTTOM_Z, WHEEL_TOP_Z)
                - cylinder_z(WHEEL_AXIS_X, axis_y, WHEEL_BORE_DIAMETER, WHEEL_TOP_Z - WHEEL_BORE_DEPTH, WHEEL_TOP_Z + 1.0)
                - cylinder_z(WHEEL_AXIS_X, axis_y, WHEEL_RELIEF_DIAMETER, WHEEL_BOTTOM_Z - 1.0, WHEEL_BOTTOM_Z + WHEEL_RELIEF_DEPTH),
                orientation="parallel to the PCB, rim through the side slot, bore on the bearing collar",
                source="derived",
                protrudes=True,
                contract_point=(WHEEL_AXIS_X, axis_y),
                tags={f"W{number}"},
            )
        )
    return parts


def filter_switch_actuator_top_z() -> float:
    return PCB_TOP_Z + FILTER_SWITCH_BODY[2] + FILTER_SWITCH_ACTUATOR[2]


def filter_switch_body() -> Solid:
    length, width, height = FILTER_SWITCH_BODY
    terminal_length, terminal_span = FILTER_SWITCH_TERMINAL_SPAN
    body = box(FILTER_SWITCH_X - length / 2, FILTER_SWITCH_X + length / 2, -width / 2, width / 2, PCB_TOP_Z, PCB_TOP_Z + height)
    terminals = box(
        FILTER_SWITCH_X - terminal_length / 2, FILTER_SWITCH_X + terminal_length / 2, -terminal_span / 2, terminal_span / 2,
        PCB_TOP_Z, PCB_TOP_Z + 0.3,
    )
    return body + terminals


def usb_stake_pads() -> Solid:
    outer, inner = USB_STAKE_PADS_Y
    pads = []
    for x_min, x_max in USB_STAKE_PADS_X:
        for side in (1, -1):
            y_values = (USB_AXIS_Y + side * inner, USB_AXIS_Y + side * outer)
            pads.append(
                box(USB_FRONT_X + x_min, USB_FRONT_X + x_max, min(y_values), max(y_values), PCB_BOTTOM_Z - USB_STAKE_PROTRUSION, PCB_BOTTOM_Z)
            )
    solid = pads[0]
    for pad in pads[1:]:
        solid += pad
    return solid


def display_module() -> Solid:
    glass_bottom, board_bottom, post_bottom = display_heights()
    centre_x, centre_y = DISPLAY_CENTRE
    module = cylinder_z(centre_x, centre_y, DISPLAY_GLASS[0], glass_bottom, DISPLAY_FRONT_Z)
    module += box(centre_x, centre_x + DISPLAY_GLASS_TAB[0], centre_y - DISPLAY_GLASS_TAB[1], centre_y + DISPLAY_GLASS_TAB[1], glass_bottom, DISPLAY_FRONT_Z)
    module += cylinder_z(centre_x, centre_y, DISPLAY_BOARD[0], board_bottom, glass_bottom + 0.01)
    module += box(centre_x, centre_x + DISPLAY_BOARD_TAB[0], centre_y - DISPLAY_BOARD_TAB[1], centre_y + DISPLAY_BOARD_TAB[1], board_bottom, glass_bottom + 0.01)
    size, height = DISPLAY_POSTS[2], DISPLAY_POSTS[3]
    for post_x, post_y in display_post_centres():
        module += box(post_x - size / 2, post_x + size / 2, post_y - size / 2, post_y + size / 2, post_bottom, board_bottom + 0.01)
        module -= cylinder_z(post_x, post_y, DISPLAY_POSTS[4], post_bottom - 1, board_bottom)
    return module


def cell_sensor_zone(bottom: float) -> Solid:
    """The U14 zone below the PCB, without the display screw heads and 0.25 around them."""
    zone = box(*CELL_SENSOR_ZONE, bottom - CELL_BAY_PART_PROTRUSION_MAXIMUM, bottom)
    for post_x, post_y in display_post_centres():
        zone -= cylinder_z(post_x, post_y, DISPLAY_SCREW[2] + 2 * 0.25, bottom - 1, bottom + 1)
    return zone


def display_spacer(post_x: float, post_y: float) -> Solid:
    _, _, post_bottom = display_heights()
    spacer = cylinder_z(post_x, post_y, DISPLAY_SPACER[0], PCB_TOP_Z, post_bottom)
    return spacer - cylinder_z(post_x, post_y, DISPLAY_SPACER[1], PCB_TOP_Z - 1, post_bottom + 1)


def display_guide() -> Solid:
    """The two rear spacers and a cross bar between them, under the harness."""
    _, _, post_bottom = display_heights()
    (rear_x, low_y), (_, high_y) = sorted(display_post_centres())[:2]
    bar_x_min, bar_x_max = DISPLAY_GUIDE_BAR_X
    half = DISPLAY_SPACER[0] / 2
    guide = box(bar_x_min, bar_x_max, low_y, high_y, post_bottom - DISPLAY_GUIDE_DEPTH, post_bottom)
    for post_y in (low_y, high_y):
        guide += cylinder_z(rear_x, post_y, DISPLAY_SPACER[0], PCB_TOP_Z, post_bottom)
        guide -= cylinder_z(rear_x, post_y, DISPLAY_SPACER[1], PCB_TOP_Z - 1, post_bottom + 1)
    guide -= box(rear_x - 5, rear_x, low_y - 5, low_y + 5, PCB_TOP_Z - 1, post_bottom + 1)  # open towards S4
    return guide


def display_front_spacers() -> Solid:
    spacers = None
    _, _, post_bottom = display_heights()
    relief_top = post_bottom - DISPLAY_GUIDE_DEPTH
    for post_x, post_y in sorted(display_post_centres())[2:]:
        spacer = display_spacer(post_x, post_y)
        inward = box(post_x - 5, post_x + 5, post_y - 5, post_y, PCB_TOP_Z - 1, relief_top) if post_y > 0 \
            else box(post_x - 5, post_x + 5, post_y, post_y + 5, PCB_TOP_Z - 1, relief_top)
        spacer -= inward
        spacers = spacer if spacers is None else spacers + spacer
    return spacers


def display_screw_hole(post_x: float, post_y: float) -> Solid:
    """Plain screw hole through the PCB."""
    return cylinder_z(post_x, post_y, DISPLAY_SCREW_HOLE, PCB_BOTTOM_Z - 1, PCB_TOP_Z + 1)


def display_screw(post_x: float, post_y: float) -> Solid:
    """M2 ultra-low-head screw, its head on the PCB bottom; inside the standoff at the bore diameter."""
    diameter, length, head_diameter, head_height = DISPLAY_SCREW
    _, _, post_bottom = display_heights()
    head = cylinder_z(post_x, post_y, head_diameter, PCB_BOTTOM_Z - head_height, PCB_BOTTOM_Z)
    shank = cylinder_z(post_x, post_y, diameter, PCB_BOTTOM_Z - 0.01, post_bottom)
    thread = cylinder_z(post_x, post_y, DISPLAY_POSTS[4], post_bottom - 0.01, PCB_BOTTOM_Z + length)  # engaged in the standoff bore
    return head + shank + thread


def display_harness() -> Solid:
    """The harness: from the module pads along the module back, over the guide bar, down behind the
    rear edge of the module board to J4."""
    _, board_bottom, post_bottom = display_heights()
    along = box(*DISPLAY_HARNESS, post_bottom, board_bottom)
    drop = box(*DISPLAY_HARNESS_DROP, PCB_TOP_Z, board_bottom)
    fan = box(DISPLAY_CONNECTOR[0], DISPLAY_HARNESS_DROP[1], DISPLAY_HARNESS_DROP[2], DISPLAY_HARNESS_DROP[3], PCB_TOP_Z + DISPLAY_CONNECTOR[4], board_bottom)
    return along + drop + fan


def cell_connector() -> Solid:
    """J3 with the PHR-2 plug below the PCB and its two pins with their solder fillets above it."""
    x_min, x_max, y_min, y_max = CELL_CONNECTOR_BODY
    connector = box(x_min, x_max, y_min, y_max, PCB_BOTTOM_Z - CELL_CONNECTOR_MATED_HEIGHT, PCB_BOTTOM_Z)
    for pin_x, pin_y in CELL_CONNECTOR_PINS:
        connector += cylinder_z(pin_x, pin_y, CELL_CONNECTOR_PIN_ENVELOPE, PCB_BOTTOM_Z - 0.01, PCB_BOTTOM_Z + CELL_CONNECTOR_PIN_LENGTH)
    return connector


def adapter_solid() -> Solid:
    acoustic_x, acoustic_y = ACOUSTIC_HOLE
    column = cylinder_z(acoustic_x, acoustic_y, ADAPTER_COLUMN_DIAMETER, 0.0, PCB_BOTTOM_Z - GASKET_COMPRESSED)
    flange = box(64.5, 81.5, -10.0, 10.0, -2.0, 0.0) + box(75.5, 81.5, -12.5, 12.5, -2.0, 0.0)
    neck = box(64.5, 79.0, -6.0, 6.0, -14.5, -2.0)
    adapter = column + flange + neck
    adapter -= cylinder_x(0.0, STEM_AXIS_Z, STEM_DIAMETER, STEM_TIP_X - 0.5, CHESTPIECE_AXIS[0] - HEAD_BODY_DIAMETER / 2 + 0.5)
    adapter -= cylinder_z(acoustic_x, acoustic_y, 2.0, STEM_AXIS_Z, PCB_BOTTOM_Z)
    head_diameter, _ = ADAPTER_SCREW_HEAD
    for insert_x, insert_y in ADAPTER_INSERTS:
        adapter -= cylinder_z(insert_x, insert_y, 2.4, -ADAPTER_FLANGE_THICKNESS - 1.0, 1.0)
        adapter -= cylinder_z(insert_x, insert_y, head_diameter + 0.4, -20.0, -ADAPTER_FLANGE_THICKNESS)
    return adapter


def chestpiece_parts() -> list[Part]:
    axis_x, axis_y = CHESTPIECE_AXIS
    diaphragm_z = HEAD_TOP_Z - HEAD_HEIGHT
    rim = cylinder_z(axis_x, axis_y, HEAD_RIM_DIAMETER, diaphragm_z, diaphragm_z + 8.0)
    head_body = cylinder_z(axis_x, axis_y, HEAD_BODY_DIAMETER, diaphragm_z + 8.0, diaphragm_z + 17.0)
    bell = Pos(axis_x, axis_y, diaphragm_z + 17.0 + 2.5) * Cone(HEAD_BODY_DIAMETER / 2, BELL_RIM_DIAMETER / 2, 5.0)
    stem = cylinder_x(axis_y, STEM_AXIS_Z, STEM_DIAMETER, STEM_TIP_X, axis_x - HEAD_BODY_DIAMETER / 2 + 0.5)
    support_pad = cylinder_z(axis_x, axis_y, SUPPORT_PAD_DIAMETER, HEAD_TOP_Z, 0.0)
    return [
        Part(
            "PAD1",
            "Chestpiece support pad, elastomer",
            "chestpiece",
            support_pad,
            orientation="between the housing underside and the bell-side face",
            source="derived",
            contract_point=CHESTPIECE_AXIS,
        ),
        Part(
            "CP1",
            "Chestpiece Riester 13231 (provisional envelope)",
            "chestpiece",
            rim + head_body + bell,
            orientation="diaphragm down, bell side up, stem radial towards -x",
            source="Riester catalogue [1]; height and stem [unv]",
            metal=True,
            contract_point=CHESTPIECE_AXIS,
            tags={"chestpiece"},
        ),
        Part(
            "CP1-STEM",
            "Chestpiece stem (provisional)",
            "chestpiece",
            stem,
            source="US 4,598,417 [9] (OD 4.8); length and height [unv]",
            metal=True,
            tags={"adapter", "chestpiece"},
        ),
    ]


def keepout_parts() -> list[Part]:
    antenna_x_min = PCB_X_MAX
    antenna_x_max = MODULE_X[1]
    return [
        Part(
            "KO-ANT",
            "Antenna clearance, no metal (15 mm around the antenna area)",
            "keepout",
            box(
                antenna_x_min - ANTENNA_CLEARANCE,
                antenna_x_max + ANTENNA_CLEARANCE,
                -9.0 - ANTENNA_CLEARANCE,
                9.0 + ANTENNA_CLEARANCE,
                PCB_TOP_Z - ANTENNA_CLEARANCE,
                PCB_TOP_Z + 0.8 + ANTENNA_CLEARANCE,
            ),
            source="Espressif ESP32-S3 HW design guidelines, PCB layout",
        ),
        Part(
            "KO-SWELL",
            "Cell swelling space up to the thickness after cycling",
            "keepout",
            box(CELL_POCKET[0], CELL_POCKET[1], CELL_POCKET[2], CELL_POCKET[3], CELL[5], CELL_SWOLLEN_TOP_Z),
            source="Jauch MATD 246520 Rev 1.1",
        ),
        Part(
            "KO-UNDER-PCB",
            "PCB bottom over the cell bay: nothing but U14 in its zone, at most 0.6 below the PCB",
            "keepout",
            box(CELL_POCKET[0], CELL_POCKET[1], CELL_POCKET[2], CELL_POCKET[3], CELL_SWOLLEN_TOP_Z, PCB_BOTTOM_Z),
            source="derived",
        ),
        Part(
            "KO-SEAL",
            "Adapter seal land on the PCB bottom",
            "keepout",
            cylinder_z(*ACOUSTIC_HOLE, 10.0, PCB_BOTTOM_Z - 0.01, PCB_BOTTOM_Z),
            source="derived",
        ),
    ]


def pcb_parts() -> list[Part]:
    return [
        Part(
            "PCB",
            "PCB, 4 layers, 1.6 mm",
            "pcb",
            pcb_outline(),
            source="contract §3",
        )
    ]


def all_parts() -> list[Part]:
    return housing_parts() + pcb_parts() + component_parts() + chestpiece_parts() + keepout_parts()


def export(path: Path) -> None:
    groups: dict[str, list[Solid]] = {}
    for part in all_parts():
        part.solid.label = f"{part.reference} {part.name}"
        groups.setdefault(part.category, []).append(part.solid)
    children = []
    for category, solids in groups.items():
        group = Compound(children=solids)
        group.label = category
        children.append(group)
    assembly = Compound(children=children)
    assembly.label = "DigitalStethoscope interface envelope"
    export_step(assembly, str(path))


def print_table() -> None:
    print("| Ref | Part | Side | x min…max | y min…max | z min…max | PCB u, v (centre) | Orientation | Source |")
    print("|---|---|---|---|---|---|---|---|---|")
    for part in component_parts() + chestpiece_parts():
        bounding = part.solid.bounding_box()
        center_x = (bounding.min.X + bounding.max.X) / 2
        center_y = (bounding.min.Y + bounding.max.Y) / 2
        if part.contract_point:
            center_x, center_y = part.contract_point
        pcb_position = (
            f"{center_x - PCB_X_MIN:.2f}, {center_y + PCB_Y_HALF:.2f}" if part.side in ("top", "bottom") else "-"
        )
        print(
            f"| {part.reference} | {part.name} | {part.side} "
            f"| {bounding.min.X:.2f}…{bounding.max.X:.2f} | {bounding.min.Y:.2f}…{bounding.max.Y:.2f} "
            f"| {bounding.min.Z:.2f}…{bounding.max.Z:.2f} | {pcb_position} | {part.orientation} | {part.source} |"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--table", action="store_true", help="print the part table instead of writing STEP")
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("interface-envelope.step"))
    arguments = parser.parse_args()
    if arguments.table:
        print_table()
    else:
        export(arguments.output)
        print(f"wrote {arguments.output}")


if __name__ == "__main__":
    main()
