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
    Plane,
    Pos,
    Rectangle,
    Rot,
    Solid,
    Vector,
    export_step,
    extrude,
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
# The battery cover prints with its flat inner face on the plate, so everything it carries stands out of
# its outer face: a boss around the screw head and the pocket of the cell cutoff.
COVER_SCREW_BOSS_DIAMETER = 7.6
COVER_SCREW_BOSS_PROUD = 1.9  # below the cover's outer face
COVER_COUNTERBORE_DEPTH = 2.3  # from the boss face; the ISO 7045 M2.5 head, 2.1 high, sits flush
COVER_HEAD_SEAT_Z = COVER_COUNTERBORE_DEPTH - COVER_SCREW_BOSS_PROUD
COVER_BOSS_RIB_BOTTOM_Z = WALL_BOTTOM + 1.5  # lower end of the ribs from the bottom-shell boss to the walls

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
# The battery cover's inner face is flat at the cell seat; the bottom-shell boss of the cover screw
# stands on it.
COVER_BOSS_BOTTOM_Z = CELL_SEAT_Z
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
# U14 on the PCB bottom over the cell, coupled to the cell by Parker Chomerics THERM-A-GAP GEL 35VT,
# a silicone gel that its data sheet calls "fully cured", with "no secondary curing required". A printed gauge, FIX2, sets the dose: it lies on the PCB bottom
# around U14, registered on two display screw heads, and its top face stands U14_GEL_DOSE[1] above
# the PCB bottom. Gel dispensed onto U14 inside its Ø U14_GEL_DOSE[0] window, clear of the window wall,
# and drawn off flat along the gauge top forms a dome that reaches the thinnest accepted cell at the
# widest printed heights. Squeezed by a swollen cell, the gel flows aside over the PCB bottom.
U14_CENTRE = (53.2, -11.5)
U14_PACKAGE = (1.6, 1.6)  # TI TMP390 in SOT-563 (DRL), body
U14_GEL_DOSE = (8.0, 4.3)  # window diameter, height of the gauge top above the PCB bottom
U14_GEL_CONTACT_DIAMETER = 3.0  # smallest flat imprint of the cell on the gel over U14 after a trial closing
# The Jauch drawing gives only a maximum thickness for a new cell; the assembly measures each cell and
# accepts cells within this range.
CELL_THICKNESS_ACCEPTED = (9.0, CELL_THICKNESS_DELIVERED)
NTC_WIRE_CHANNEL = (2.5, 10.0, 3.0, 8.0)  # x range, y range; from the cover up to the PCB bottom
# Cell cutoff in RT2's lead: Sensata Airpax 67L040, a bimetal thermostat in a TO-220-2 package with a
# nickel-plated copper bracket, normally closed, open on rise at 40 ± 5 °C. Body and bracket 10.16 ± 0.13
# wide, 4.70 ± 0.25 thick, 15.24 long from the lead exit to the bracket end (29.59 ± 0.74 overall less the
# 14.35 leads); leads 0.76 × 0.33 at 5.08 pitch, 2.79 from the bracket face, cut to 4. Too tall for the
# rear face of the cell beside J3, it lies with its bracket flat on the cell's underside, the face that a
# warm surface or the sun on the battery cover heats first, its leads towards the cell's rear face. A
# pocket of the battery cover, printed in one piece with it, holds it free: the cell rests on the cover's
# inner face around the pocket, and nothing presses the part against the pouch. Its joints, each in its
# own heat-shrink sleeve, lie in the pocket's lead room behind the cell; its wires rise along the cell's
# rear face beside RT2, taped to it, and their spare length lies folded in the rear zone above.
CELL_CUTOFF_SIZE = (15.24, 10.16, 4.70)  # x (lead exit to bracket end), y (width), z (thickness)
CELL_CUTOFF_TOLERANCE = (0.74, 0.13, 0.25)
CELL_CUTOFF_ORIGIN = (13.0, 5.5)  # x of the lead exit, y of the centre line
CELL_CUTOFF_TAPE = 0.06  # polyimide tape over the body: below it and on its two long sides
CELL_CUTOFF_LEAD = (5.08, 0.76, 0.33, 2.79, 4.0)  # pitch, width, thickness, offset from the bracket face, length
CELL_CUTOFF_JOINT = (2.4, 6.0)  # heat-shrink sleeve over each lead and its joint: diameter, length from the lead exit
CELL_CUTOFF_WIRE = 0.8  # AWG 30 silicone wire, 11 × 0.08
CELL_CUTOFF_WIRE_BEND = 0.9  # inner radius where a wire leaves its sleeve and turns up
# Spare length of the cutoff's pad wire and RT2's second lead, folded between the rear wall and RT2, up to
# RT2's wire pads: x, y and z ranges.
CELL_CUTOFF_SLACK_ZONE = (2.5, 7.0, 2.5, 8.5, 4.0, 13.4)
CELL_CUTOFF_PAD_WIRE = 60.0  # length of the wire from RT2's wire pad 1 to the cutoff
RT2_WIRE_PADS = ((6.25, 4.23), (6.25, 6.77))  # pad 1 and pad 2 on the PCB bottom
# The Jauch drawing gives only the largest cell; the assembly measures each cell's length and width
# and accepts these ranges. A cell of the largest size has CELL_SHIFT of play in its bay along x and y;
# a shorter or narrower one moves further towards the front stop and towards −y, since the cutoff is
# placed from the cell's rear face and +y side, within CELL_CUTOFF_PLACEMENT, measured after taping.
CELL_LENGTH_ACCEPTED = (51.5, CELL[1] - CELL[0])
CELL_WIDTH_ACCEPTED = (34.0, CELL[3] - CELL[2])
CELL_SHIFT = (CELL_POCKET[1] - CELL_POCKET[0] - (CELL[1] - CELL[0])) / 2
CELL_CUTOFF_PLACEMENT = 0.3
PRINTED_PLANE_TOLERANCE = 0.15  # position and size of a printed wall in the plane of the plate
CUTOFF_POCKET_FREE = 0.1
CUTOFF_POCKET_SAG = 0.3  # the pocket's ceiling is bridged, as the top of the cover in its print orientation
CUTOFF_POCKET_WALL = 1.2
# The bridge rule of the fit check probes 0.1 below a ceiling, so the flat part of a ceiling spans at most
# this much; a 45° chamfer along its edges takes up the rest of the pocket's width.
CUTOFF_POCKET_BRIDGE_FLAT = 11.8
CUTOFF_POCKET_CEILING_CHAMFER_MINIMUM = 0.3
# The end walls of the body pocket and the lead room's rear wall stand back by this much more, for the
# cover's swing about its hooks, which carries the rear walls' lower parts and the front wall's upper part
# towards the cutoff, its joints and wires.
CUTOFF_POCKET_SWING_RELIEF = 0.25
CUTOFF_POCKET_EDGE_CHAMFER = 1.0  # outer edges of the pocket below the cover
CELL_TO_PCB_WORST_MINIMUM = 1.0  # cell after cycling to the PCB bottom, both printed heights at their worst
CELL_TO_BAY_PARTS_WORST_MINIMUM = 0.4  # cell after cycling to U14 under the PCB, the same
COVER = (0.0, 64.0, -19.0, 19.0)  # the cover forms the rear R3 edge below the bottom-wall top
BULKHEAD_X = (62.5, 64.0)

# Acoustic path and chestpiece (estimated head geometry)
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
START_STOP_CAP_PROUD = 1.0  # cap touch face above the top face
START_STOP_CAP_FLANGE_GAP = 0.75  # flat top of the cap's retaining flange below the top wall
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
# Thread depth of the module standoffs: Waveshare's model has blind Ø1.7 bores as long as the 2.5
# standoffs, and Waveshare states no thread depth. The assembly measures it: the bore depth of each
# standoff, the PCB thickness beside each hole, the spacer height at each post and the length of each
# screw, with a caliper reading to within DISPLAY_CALIPER_ERROR. The screw's insertion into its
# standoff, screw length − PCB − spacer, must leave DISPLAY_SCREW_TIP_CLEARANCE to the bore bottom and
# engage DISPLAY_SCREW_ENGAGEMENT; display_screw_choice() decides, for the measured values, whether a
# screw goes in as it is or is shortened, and which modules cannot take the screws.
DISPLAY_STANDOFF_BORE_MAXIMUM = DISPLAY_POSTS[3]  # the bore cannot be deeper than the standoff
DISPLAY_CALIPER_ERROR = 0.03  # per reading
DISPLAY_SCREW_TIP_CLEARANCE = 0.2  # from the screw tip to the bore bottom
DISPLAY_SCREW_ENGAGEMENT = 1.0  # insertion: the one-pitch lead-in and 1.5 pitches of full thread
DISPLAY_SCREW_FILING_TOLERANCE = 0.1  # a screw filed to length, measured again
DISPLAY_SCREW_MEASUREMENT_ERROR = 4 * DISPLAY_CALIPER_ERROR  # bore, PCB, spacer and screw readings


def display_screw_choice(bore: float, board: float, spacer: float, screw: float) -> tuple[str, float | None]:
    """The action for one display screw from the measured bore depth, PCB thickness, spacer height and
    screw length: ("as is", length), ("shorten", length to file to), ("longer screw", None) or
    ("module unusable", None)."""
    insertion = screw - board - spacer
    lowest = DISPLAY_SCREW_ENGAGEMENT + DISPLAY_SCREW_MEASUREMENT_ERROR
    highest = bore - DISPLAY_SCREW_TIP_CLEARANCE - DISPLAY_SCREW_MEASUREMENT_ERROR
    if highest - lowest < 2 * DISPLAY_SCREW_FILING_TOLERANCE:
        return "module unusable", None
    if insertion < lowest:
        return "longer screw", None
    if insertion <= highest:
        return "as is", screw
    return "shorten", board + spacer + highest - DISPLAY_SCREW_FILING_TOLERANCE


def display_standoff_bore_minimum() -> float:
    """The shallowest standoff bore that display_screw_choice() still accepts."""
    return DISPLAY_SCREW_ENGAGEMENT + 2 * DISPLAY_SCREW_MEASUREMENT_ERROR + DISPLAY_SCREW_TIP_CLEARANCE + 2 * DISPLAY_SCREW_FILING_TOLERANCE
DISPLAY_SPACER = (4.6, 2.2)  # outer and inner diameter of the printed spacer columns between the PCB and the standoffs
# The four spacer columns form one printed frame, DSPF, joined by a bar along each side and a cross
# bar at the front posts, below the standoff ends; one part on four screws cannot turn. The rear
# column at −y is a half ring over its whole height, open towards S4 (−x). At the foot of each column,
# below DISPLAY_SPACER_FOOT_HEIGHT, the quadrants towards low parts beside the columns stay open.
DISPLAY_FRAME_BAR = (1.5, 1.2)  # width, depth below the standoff ends
DISPLAY_SPACER_FOOT_HEIGHT = 1.0  # above the PCB top
# Open foot quadrants per column, by the signs of x and y from the column axis.
DISPLAY_SPACER_FOOT_OPEN = {
    (-1, -1): ((1, -1),),  # rear −y: C10
    (-1, 1): ((1, -1),),  # rear +y: R10
    (1, 1): ((1, -1), (-1, -1)),  # front +y: R59, the side towards the board centre line
    (1, -1): ((1, 1), (-1, 1)),  # front −y: the side towards the board centre line
}
# Shift of the frame against the PCB: the screw in its PCB hole, drill tolerance included, the column
# bore on the screw, and the print tolerance of the frame outline.
DISPLAY_SPACER_SHIFT = (DISPLAY_SCREW_HOLE + DISPLAY_SCREW_HOLE_TOLERANCE - DISPLAY_SCREW[0]) / 2 + (DISPLAY_SPACER[1] + 0.15 - DISPLAY_SCREW[0]) / 2 + 0.15
# Cover lens: a flat mineral watch glass Ø36.00 ± 0.1 × 1.0 bonded into a pocket with a ring of 3M
# 467MP transfer adhesive. The pocket leaves 1.24 of top wall around the window, so the glass stands
# LENS_PROUD above the top face.
LENS = (36.0, 1.0, 0.06)  # diameter, glass thickness, adhesive thickness
LENS_POCKET = (LENS[0] + 0.3, 0.76)  # diameter, depth
LENS_PROUD = LENS[1] + LENS[2] - LENS_POCKET[1]
# Display connection J4: eight wire pads at 1.5 pitch in a row along y on the PCB top, just behind the
# rear edge of the module board, so they stay reachable with the module screwed on. Eight single wires
# connect them to the pads of the removed PH2.0 connector on the module back. They run as a flat band
# along the module back, taped to it, gather into a bundle in DISPLAY_HARNESS_DROP, where the bundle
# turns down to the PCB and the wires cross, and fan out onto the J4 pads.
DISPLAY_CONNECTOR = (30.8, 32.1, -6.25, 5.15, 1.5)  # pads: x range, y range, height of the solder joints with the wire ends
DISPLAY_PAD_X = 31.45
DISPLAY_PAD_Y = (4.70, -5.80)  # pad 1 and pad 8; the pads lie at 1.5 pitch between them
DISPLAY_PAD_COUNT = 8
# Pads of the removed PH2.0 connector on the module back, at 2.0 pitch: pin 1 (BL) at +y, pin 8 (VCC)
# at −y, with the display face up and its tab towards +x. J4 pad k connects to module pin 9 − k, so the
# wires cross in the bundle. Waveshare gives no position for the pad row; on its back view of the
# module the solder pads lie between x 46.0 and 49.0. The assembly measures the row and cuts the wires
# to the length for it (display_wire_length()); the harness space covers DISPLAY_MODULE_PINS_X.
DISPLAY_MODULE_PINS_X = (45.5, 49.5)  # range of the wire joints on the module pads
DISPLAY_MODULE_PIN_Y = (7.0, -7.0)  # pin 1 and pin 8
DISPLAY_MODULE_JOINT_HEIGHT = 1.2  # wire end and solder below the module board
DISPLAY_HARNESS = (41.0, DISPLAY_MODULE_PINS_X[1] + 1.0, -8.0, 8.0)  # x and y range along the module back
DISPLAY_HARNESS_DROP = (DISPLAY_CONNECTOR[1], 41.0, -6.0, 7.0)  # x and y range where the bundle turns down, free of PCB parts
# 30 AWG wire with silicone insulation, outer diameter 0.80 to 0.81 (Cooner Wire AS155-30: 41 × 46 AWG;
# LightingWill and Fermerry 30 AWG: 11 × 0.08 mm). The makers publish no bend radius; the route bends
# each wire at 1.8 or more on its centre line, about 2.2 times its diameter, once at assembly.
DISPLAY_WIRE = (0.81, 1.8)  # outer diameter, smallest bend radius on the centre line
DISPLAY_WIRE_SLACK = (1.5, 3.5)  # every wire's length beyond its route, least and most
DISPLAY_WIRE_CUT_TOLERANCE = 0.3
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


DISPLAY_MODULE_PINS_MEASUREMENT_ERROR = 0.2  # pad row position measured with the caliper from the rear standoffs
DISPLAY_WIRE_TABLE_STEP = 0.5  # rows of the cut-length table, pad row position


def display_wire_bundle() -> tuple[float, float, float, float, float]:
    """The bundle in the drop: its diameter, the centre-line bend radius of the bundle, the x where it
    leaves the module back, the x where it reaches the PCB, and its centre y."""
    outer_diameter, bend = DISPLAY_WIRE
    bundle = 3.3 * outer_diameter  # eight round wires gathered into a round bundle
    radius = bend + bundle / 2 - outer_diameter / 2  # the inner wire of the bundle keeps the wire bend radius
    drop_x_min, drop_x_max, drop_y_min, drop_y_max = DISPLAY_HARNESS_DROP
    # Between the bundle on the PCB and the J4 pads each wire turns down onto its pad with its own radius.
    step = bundle / 2 - outer_diameter / 2
    fan_run = math.sqrt(step * (4 * bend - step))
    return bundle, radius, drop_x_max, drop_x_min + fan_run, (drop_y_min + drop_y_max) / 2


def s_curve(run: float, rise: float, radius: float) -> tuple[float, float] | None:
    """Two opposite arcs of the given radius joined by a straight line over a horizontal run and a
    vertical rise: the length of the curve and of its straight part, or None if it does not fit."""
    if rise <= 0:
        return run, run
    best = None
    low, high = 1e-6, math.pi / 2 - 1e-6
    for _ in range(100):
        angle = (low + high) / 2
        straight_by_rise = (rise - 2 * radius * (1 - math.cos(angle))) / math.sin(angle)
        straight_by_run = (run - 2 * radius * math.sin(angle)) / math.cos(angle)
        if straight_by_rise > straight_by_run:
            low = angle
        else:
            high = angle
        best = (angle, straight_by_run)
    angle, straight = best
    if straight < -1e-6:
        return None
    return 2 * radius * angle + straight, straight


def display_wire_route(pins_x: float, pad: int) -> float:
    """Route length of the wire from J4 pad ``pad`` to module pin 9 − pad, joint centre to joint centre:
    along the module back to the bundle, down the drop in the bundle's S-curve and across the fan."""
    outer_diameter, _ = DISPLAY_WIRE
    _, board_bottom, _ = display_heights()
    bundle, radius, top_x, bottom_x, centre_y = display_wire_bundle()
    pad_first, pad_last = DISPLAY_PAD_Y
    pin_first, pin_last = DISPLAY_MODULE_PIN_Y
    count = DISPLAY_PAD_COUNT
    pad_y = pad_first + (pad_last - pad_first) * (pad - 1) / (count - 1)
    pin = count + 1 - pad
    pin_y = pin_first + (pin_last - pin_first) * (pin - 1) / (count - 1)
    joint_z = board_bottom - outer_diameter / 2 - 0.1
    top_z = board_bottom - PRINTED_HEIGHT_TOLERANCE - 0.1 - bundle / 2  # spacer and standoffs at their lowest
    bottom_z = PCB_TOP_Z + bundle / 2
    along = math.dist((pins_x, pin_y, joint_z), (top_x, centre_y, top_z))
    curve = s_curve(top_x - bottom_x, top_z - bottom_z, radius)
    down = curve[0] if curve else math.inf
    fan = math.dist((bottom_x, centre_y, bottom_z), (DISPLAY_PAD_X, pad_y, PCB_TOP_Z + outer_diameter / 2))
    return along + down + fan


def display_wire_lengths() -> dict[float, list[float]]:
    """Cut length of each wire, pad 1 to 8, joint centre to joint centre, for each row of the measured
    pad row position: the route and the middle of DISPLAY_WIRE_SLACK, to 0.5."""
    low, high = DISPLAY_MODULE_PINS_X
    rows = {}
    count = int(round((high - low) / DISPLAY_WIRE_TABLE_STEP))
    for index in range(count + 1):
        pins_x = round(low + index * DISPLAY_WIRE_TABLE_STEP, 2)
        slack = sum(DISPLAY_WIRE_SLACK) / 2
        routes = [display_wire_route(pins_x, pad) for pad in range(1, DISPLAY_PAD_COUNT + 1)]
        rows[pins_x] = [round((route + slack) * 2) / 2 if math.isfinite(route) else math.inf for route in routes]
    return rows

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
DISPLAY_ON_PCB = ("DSP1", "DSPF", "HRN1", "DSPS1", "DSPS2", "DSPS3", "DSPS4")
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
    AssemblyStep(
        "cell plugged in and laid into the bay, the cutoff taped to its underside and its wires to its rear face",
        ("BT1", "CUT1", "CUT1-JOINTS", "CUT1-WIRES"),
        (0.0, 0.0, -1.0),
        16.0,
    ),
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
    cover -= box(COVER[0] - 1, COVER[1] + 1, COVER[2] - 1, COVER[3] + 1, CELL_SEAT_Z, WALL_BOTTOM + 1)
    cover += cylinder_z(*COVER_SCREW, COVER_SCREW_BOSS_DIAMETER, -COVER_SCREW_BOSS_PROUD, 0.01)
    cover += cutoff_pocket()
    cover -= cylinder_z(*COVER_SCREW, 5.6, -COVER_SCREW_BOSS_PROUD - 1.0, COVER_HEAD_SEAT_Z)
    cover -= cylinder_z(*COVER_SCREW, 2.8, -COVER_SCREW_BOSS_PROUD - 1.0, WALL_BOTTOM)
    cover -= cutoff_pocket_cavity()
    body = shell - cover_region
    top_shell = body & box(-1, BODY_LENGTH + 1, -BODY_WIDTH, BODY_WIDTH, SHELL_SPLIT_Z, BODY_HEIGHT + 1)
    bottom_shell = body & box(-1, BODY_LENGTH + 1, -BODY_WIDTH, BODY_WIDTH, -1, SHELL_SPLIT_Z - SPLIT_GAP)
    bottom_shell -= box(CELL_POCKET[0], CELL_POCKET[1], CELL_POCKET[2], CELL_POCKET[3], -1, WALL_BOTTOM + 0.01)
    bottom_shell += box(BULKHEAD_X[0], BULKHEAD_X[1], -INNER_Y_HALF, INNER_Y_HALF, WALL_BOTTOM, SHELL_SPLIT_Z)
    bottom_shell += bottom_shell_tongues(closed_wall) - pcb_edge_relief()
    # The rear wall comes down to the cover's flat inner face.
    bottom_shell += closed_wall & box(-1, WALL_REAR, COVER[2], COVER[3], CELL_SEAT_Z, WALL_BOTTOM + 0.01)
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
    cover_boss = cylinder_z(*COVER_SCREW, BOSS_DIAMETER, COVER_BOSS_BOTTOM_Z, PCB_BOTTOM_Z)
    cover_boss += wall_ribs(*COVER_SCREW, COVER_BOSS_RIB_BOTTOM_Z)
    cover_boss -= cylinder_z(*COVER_SCREW, 4.0, COVER_BOSS_BOTTOM_Z - 1.0, COVER_BOSS_BOTTOM_Z + 6.7)
    parts.append(Part("BOSS-BC", "Battery cover screw boss", "housing", cover_boss, tags={"boss", "BC"}))
    parts.append(
        Part(
            "SCR-BC",
            "ISO 7045 M2.5 x 6 screw, battery cover",
            "component",
            cylinder_z(*COVER_SCREW, 5.0, COVER_HEAD_SEAT_Z - 2.1, COVER_HEAD_SEAT_Z)
            + cylinder_z(*COVER_SCREW, 2.5, COVER_HEAD_SEAT_Z, COVER_HEAD_SEAT_Z + 6.0),
            metal=True,
            protrudes=True,
            tags={"in-boss", "BC"},
        )
    )
    parts.append(
        Part(
            "INS-BC",
            "ruthex RX-M2.5x5.7 insert, cover screw",
            "component",
            cylinder_z(*COVER_SCREW, INSERT_OUTER_DIAMETER, COVER_BOSS_BOTTOM_Z, COVER_BOSS_BOTTOM_Z + 5.7),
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
            "DSPF",
            "Display spacer frame: four spacer columns between the PCB and the module standoffs, joined by bars",
            "component",
            display_frame(),
            orientation="columns on the PCB around H6–H9, bars below the standoff ends",
            source="derived",
        ),
        Part(
            "DSPS1",
            "Display screw M2 x 6, ultra-low head, from the PCB bottom into a module standoff",
            "component",
            display_screw(*display_post_centres()[0]),
            orientation="head on the PCB bottom",
            source="Misumi CBSTSE2-6",
            metal=True,
        ),
        Part(
            "DSPS2",
            "Display screw M2 x 6, ultra-low head, from the PCB bottom into a module standoff",
            "component",
            display_screw(*display_post_centres()[1]),
            orientation="head on the PCB bottom",
            source="Misumi CBSTSE2-6",
            metal=True,
        ),
        Part(
            "DSPS3",
            "Display screw M2 x 6, ultra-low head, from the PCB bottom into a module standoff",
            "component",
            display_screw(*display_post_centres()[2]),
            orientation="head on the PCB bottom",
            source="Misumi CBSTSE2-6",
            metal=True,
        ),
        Part(
            "DSPS4",
            "Display screw M2 x 6, ultra-low head, from the PCB bottom into a module standoff",
            "component",
            display_screw(*display_post_centres()[3]),
            orientation="head on the PCB bottom",
            source="Misumi CBSTSE2-6",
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
            "Cover lens, glass, bonded into its pocket in the top face",
            "component",
            cylinder_z(*DISPLAY_CENTRE, LENS[0], BODY_HEIGHT + LENS_PROUD - LENS[1], BODY_HEIGHT + LENS_PROUD),
            orientation="0.30 proud of the top face",
            source="derived",
            protrudes=True,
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
            "CUT1",
            "Cell cutoff Sensata Airpax 67L040, bracket taped to the cell's underside, in RT2's lead",
            "component",
            cell_cutoff(),
            side="cell",
            orientation="bracket up against the cell, leads towards -x; below the housing's underside inside the cover's pocket",
            source="Sensata, Airpax 6700 Series data sheet, Rev. 05/14/2025, p. 3",
            metal=True,
            protrudes=True,
            tags={"cutoff"},
        ),
        Part(
            "CUT1-JOINTS",
            "Cutoff leads with their joints, each in a heat-shrink sleeve",
            "component",
            cutoff_joints(),
            side="cell",
            orientation="along -x from the lead exit, in the pocket's lead room behind the cell",
            metal=True,
            protrudes=True,
            tags={"cutoff"},
        ),
        Part(
            "CUT1-WIRES",
            "Cutoff wires from the sleeves up the cell's rear face, taped to it",
            "component",
            cutoff_wires(),
            side="cell",
            orientation="up from the lead room, along the cell's rear face beside RT2",
            protrudes=True,
            tags={"cutoff"},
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
            cylinder_z(START_STOP_X, 0.0, 10.0, top + START_STOP_PLUNGER_HEIGHT, BODY_HEIGHT + START_STOP_CAP_PROUD)
            + cylinder_z(START_STOP_X, 0.0, 13.0, top + START_STOP_PLUNGER_HEIGHT, INNER_Z_MAX - START_STOP_CAP_FLANGE_GAP),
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
            source="derived; estimated below z = 0",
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


def display_frame() -> Solid:
    """The four spacer columns, a bar along each side and a cross bar at the front posts."""
    _, _, post_bottom = display_heights()
    width, depth = DISPLAY_FRAME_BAR
    bar_bottom = post_bottom - depth
    foot_top = PCB_TOP_Z + DISPLAY_SPACER_FOOT_HEIGHT
    centres = display_post_centres()
    (rear_x, low_y), (_, high_y), (front_x, _), _ = sorted(centres)
    frame = box(rear_x, front_x, low_y - width / 2, low_y + width / 2, bar_bottom, post_bottom)
    frame += box(rear_x, front_x, high_y - width / 2, high_y + width / 2, bar_bottom, post_bottom)
    frame += box(front_x - width / 2, front_x + width / 2, low_y, high_y, bar_bottom, post_bottom)
    reach = DISPLAY_SPACER[0]
    for post_x, post_y in centres:
        frame += cylinder_z(post_x, post_y, DISPLAY_SPACER[0], PCB_TOP_Z, post_bottom)
        side = (1 if post_x > DISPLAY_CENTRE[0] else -1, 1 if post_y > DISPLAY_CENTRE[1] else -1)
        for sign_x, sign_y in DISPLAY_SPACER_FOOT_OPEN[side]:
            x_range = (post_x, post_x + reach) if sign_x > 0 else (post_x - reach, post_x)
            y_range = (post_y, post_y + reach) if sign_y > 0 else (post_y - reach, post_y)
            frame -= box(*x_range, *y_range, PCB_TOP_Z - 1, foot_top)
    for post_x, post_y in centres:
        frame -= cylinder_z(post_x, post_y, DISPLAY_SPACER[1], PCB_TOP_Z - 1, post_bottom + 1)
    frame -= box(rear_x - 5, rear_x, low_y - 5, low_y + 5, PCB_TOP_Z - 1, post_bottom + 1)  # open towards S4
    return frame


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
    """The harness: from the module pads along the module back, down through the drop, where the wires
    cross in a bundle, and onto J4."""
    _, board_bottom, post_bottom = display_heights()
    along = box(*DISPLAY_HARNESS, post_bottom, board_bottom)
    drop = box(*DISPLAY_HARNESS_DROP, PCB_TOP_Z, board_bottom)
    fan = box(DISPLAY_CONNECTOR[0], DISPLAY_HARNESS_DROP[0] + 0.01, DISPLAY_CONNECTOR[2], DISPLAY_CONNECTOR[3], PCB_TOP_Z + DISPLAY_CONNECTOR[4], board_bottom)
    return along + drop + fan


def cutoff_lead_axes() -> list[tuple[float, float]]:
    """y and z of the two lead axes of the cell cutoff."""
    pitch, _, _, offset, _ = CELL_CUTOFF_LEAD
    _, centre_y = CELL_CUTOFF_ORIGIN
    return [(centre_y + side * pitch / 2, CELL_SEAT_Z - offset) for side in (-1, 1)]


def cell_cutoff(largest: bool = False) -> Solid:
    """The cell cutoff, bracket flat against the cell's underside, with its two leads. ``largest`` gives the
    body alone at its largest, with the tape over it."""
    length, width, thickness = CELL_CUTOFF_SIZE
    lead_exit_x, centre_y = CELL_CUTOFF_ORIGIN
    top = CELL_SEAT_Z
    if largest:
        tolerance_length, tolerance_width, tolerance_thickness = CELL_CUTOFF_TOLERANCE
        half = width / 2 + tolerance_width + CELL_CUTOFF_TAPE
        return box(lead_exit_x, lead_exit_x + length + tolerance_length, centre_y - half, centre_y + half,
                   top - thickness - tolerance_thickness - CELL_CUTOFF_TAPE, top)
    part = box(lead_exit_x, lead_exit_x + length, centre_y - width / 2, centre_y + width / 2, top - thickness, top)
    _, lead_width, lead_thickness, _, lead_length = CELL_CUTOFF_LEAD
    for lead_y, lead_z in cutoff_lead_axes():
        part += box(lead_exit_x - lead_length, lead_exit_x + 0.01, lead_y - lead_width / 2, lead_y + lead_width / 2,
                    lead_z - lead_thickness / 2, lead_z + lead_thickness / 2)
    return part


def cutoff_joints() -> Solid:
    """The two leads with their joints, each inside its own heat-shrink sleeve."""
    diameter, length = CELL_CUTOFF_JOINT
    lead_exit_x, _ = CELL_CUTOFF_ORIGIN
    sleeves = [cylinder_x(lead_y, lead_z, diameter, lead_exit_x - length, lead_exit_x - 0.3) for lead_y, lead_z in cutoff_lead_axes()]
    return sleeves[0] + sleeves[1]


def tube(points: list[tuple[float, float, float]], diameter: float) -> Solid:
    """A wire of ``diameter`` along a polyline: a cylinder per segment and a ball at each bend."""
    radius = diameter / 2
    solid = None
    for start, end in zip(points, points[1:]):
        direction = Vector(*end) - Vector(*start)
        segment = Solid.make_cylinder(radius, direction.length, Plane(origin=start, z_dir=direction))
        solid = segment if solid is None else solid + segment
    for point in points[1:-1]:
        solid += Solid.make_sphere(radius, Plane(origin=point))
    return solid


def cutoff_wire_paths() -> list[list[tuple[float, float, float]]]:
    """Centre lines of the cutoff's two wires, from the end of each sleeve up the cell's rear face beside RT2
    to the folded spare length; the wire on the -y side goes to RT2's wire pad 1, the other is RT2's lead."""
    _, length = CELL_CUTOFF_JOINT
    lead_exit_x, centre_y = CELL_CUTOFF_ORIGIN
    rise_x = lead_exit_x - length - CELL_CUTOFF_WIRE_BEND
    rear_face_x = CELL[0] - CELL_CUTOFF_WIRE / 2 - 0.05
    slack_x, slack_y = CELL_CUTOFF_SLACK_ZONE[1] - 0.5, (CELL_CUTOFF_SLACK_ZONE[2] + CELL_CUTOFF_SLACK_ZONE[3]) / 2
    paths = []
    for side, (lead_y, lead_z) in zip((-1, 1), cutoff_lead_axes()):
        beside_ntc = lead_y + side * 0.6
        paths.append([
            (lead_exit_x - length, lead_y, lead_z),
            (rise_x, lead_y, lead_z + CELL_CUTOFF_WIRE_BEND),
            (rise_x, beside_ntc, 4.0),
            (rear_face_x, beside_ntc, 5.5),
            (rear_face_x, beside_ntc, CELL_NTC[5] + 0.5),
            (slack_x, slack_y + side * 1.5, 11.0),
        ])
    return paths


def cutoff_wires(to_slack: bool = True) -> Solid:
    """The cutoff's wires on the cell: from the sleeves to the top of their run up the cell's rear face;
    with ``to_slack`` also the free piece into the folded spare length."""
    solids = [tube(path if to_slack else path[:-1], CELL_CUTOFF_WIRE) for path in cutoff_wire_paths()]
    return solids[0] + solids[1]


def cutoff_motion() -> tuple[float, float, float, float]:
    """How far the cutoff and its joints can sit from their nominal place: towards −x, +x, −y and +y.
    The cell's play in its bay, the extra travel of the shortest and narrowest accepted cell, and the
    placement on the cell."""
    shorter = CELL_LENGTH_ACCEPTED[1] - CELL_LENGTH_ACCEPTED[0]
    narrower = CELL_WIDTH_ACCEPTED[1] - CELL_WIDTH_ACCEPTED[0]
    base = CELL_SHIFT + CELL_CUTOFF_PLACEMENT
    return base, base + shorter, base + narrower, base


def cutoff_pocket_corner_allowance() -> float:
    """Room a 45° face of the pocket keeps to the cutoff: a printed wall and a printed height can both
    move such a face towards the part, (0.15 + 0.15) / √2, and 0.1 more."""
    return (PRINTED_PLANE_TOLERANCE + PRINTED_HEIGHT_TOLERANCE) / math.sqrt(2) + CUTOFF_POCKET_FREE


def cutoff_pocket_chamfer(width: float) -> float:
    """Chamfer along a ceiling's edges that keeps its flat, bridged part within the bridge rule."""
    return max(CUTOFF_POCKET_CEILING_CHAMFER_MINIMUM, (width - CUTOFF_POCKET_BRIDGE_FLAT) / 2 + 0.02)


def cutoff_pocket_depth(chamfer: float) -> float:
    """Room below the cutoff or its joints: a printed height, the sag of the bridge and 0.1, and at least
    what keeps the chamfer's 45° face the corner allowance from a lower edge that sits the lateral room
    from the wall."""
    lateral = PRINTED_PLANE_TOLERANCE + CUTOFF_POCKET_FREE
    flat = PRINTED_HEIGHT_TOLERANCE + CUTOFF_POCKET_SAG + CUTOFF_POCKET_FREE
    return max(flat, math.sqrt(2) * cutoff_pocket_corner_allowance() - lateral + chamfer)


def cutoff_pocket_boxes() -> list[tuple[float, float, float, float, float, float]]:
    """The two parts of the pocket's inside: around the body, and the lead room behind it. Each is x and y
    ranges, the ceiling below the cover and the chamfer along the ceiling's edges."""
    length, _, _ = CELL_CUTOFF_SIZE
    tolerance_length, _, _ = CELL_CUTOFF_TOLERANCE
    lead_exit_x, centre_y = CELL_CUTOFF_ORIGIN
    x_minus, x_plus, y_minus, y_plus = cutoff_motion()
    room = PRINTED_PLANE_TOLERANCE + CUTOFF_POCKET_FREE
    body = cell_cutoff(largest=True).bounding_box()
    main_x = (lead_exit_x - x_minus - room - CUTOFF_POCKET_SWING_RELIEF, lead_exit_x + length + tolerance_length + x_plus + room + CUTOFF_POCKET_SWING_RELIEF)
    main_y = (body.min.Y - y_minus - room, body.max.Y + y_plus + room)
    main_chamfer = cutoff_pocket_chamfer(main_y[1] - main_y[0])
    main = (*main_x, *main_y, body.min.Z - cutoff_pocket_depth(main_chamfer), main_chamfer)
    joint_diameter, joint_length = CELL_CUTOFF_JOINT
    pitch, _, _, offset, _ = CELL_CUTOFF_LEAD
    lead_z = CELL_SEAT_Z - offset
    room_y = (centre_y - pitch / 2 - joint_diameter / 2 - y_minus - room, centre_y + pitch / 2 + joint_diameter / 2 + y_plus + room)
    room_rear = lead_exit_x - joint_length - CELL_CUTOFF_WIRE_BEND - CELL_CUTOFF_WIRE / 2 - x_minus - room - CUTOFF_POCKET_SWING_RELIEF
    room_chamfer = cutoff_pocket_chamfer(room_y[1] - room_y[0])
    lead_room = (room_rear, main_x[0] + 1.0, *room_y, lead_z - joint_diameter / 2 - cutoff_pocket_depth(room_chamfer), room_chamfer)
    return [main, lead_room]


def cutoff_pocket_margins() -> tuple[float, float]:
    """Room around the cutoff and its joints in the pocket at their worst position, along x and y and below
    the body."""
    main = cutoff_pocket_boxes()[0]
    return PRINTED_PLANE_TOLERANCE + CUTOFF_POCKET_FREE, cutoff_pocket_depth(main[5])


def chamfered_cavity(x_min, x_max, y_min, y_max, ceiling, chamfer) -> Solid:
    """Inside of a pocket from its ceiling up through the cover, the ceiling's edges chamfered at 45°."""
    upper = box(x_min, x_max, y_min, y_max, ceiling + chamfer - 0.01, WALL_BOTTOM + 1.0)
    face = Plane.XY.offset(ceiling) * Pos((x_min + x_max) / 2, (y_min + y_max) / 2) * Rectangle(x_max - x_min - 2 * chamfer, y_max - y_min - 2 * chamfer)
    return upper + extrude(face, amount=chamfer, taper=-45)


def chamfered_block(x_min, x_max, y_min, y_max, z_bottom, chamfer) -> Solid:
    """Outside of a pocket below the cover, its lower edges chamfered at 45°."""
    core = box(x_min, x_max, y_min, y_max, z_bottom + chamfer - 0.01, 0.01)
    face = Plane.XY.offset(z_bottom) * Pos((x_min + x_max) / 2, (y_min + y_max) / 2) * Rectangle(x_max - x_min - 2 * chamfer, y_max - y_min - 2 * chamfer)
    return core + extrude(face, amount=chamfer, taper=-45)


def cutoff_pocket_cavity() -> Solid:
    """The inside of the cutoff's pocket, open to the cell."""
    solids = [chamfered_cavity(x_min, x_max, y_min, y_max, ceiling, chamfer) for x_min, x_max, y_min, y_max, ceiling, chamfer in cutoff_pocket_boxes()]
    return solids[0] + solids[1]


def cutoff_pocket() -> Solid:
    """The pocket's walls and floor below the cover's outer face, solid; the cover subtracts the cavity."""
    wall = CUTOFF_POCKET_WALL
    # An outer edge chamfer more than 0.5 larger than the inner one would leave less than the wall at the corners.
    solids = [
        chamfered_block(x_min - wall, x_max + wall, y_min - wall, y_max + wall, ceiling - wall, min(CUTOFF_POCKET_EDGE_CHAMFER, chamfer + 0.5))
        for x_min, x_max, y_min, y_max, ceiling, chamfer in cutoff_pocket_boxes()
    ]
    return solids[0] + solids[1]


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
            "Chestpiece Riester 13231 (estimated envelope)",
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
            "Chestpiece stem (estimated)",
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
