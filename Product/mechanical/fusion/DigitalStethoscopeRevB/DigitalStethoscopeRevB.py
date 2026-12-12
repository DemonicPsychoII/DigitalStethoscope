"""Fusion script: builds the revision B designs of the DigitalStethoscope housing in Fusion.

* Chestpiece adapter: rebuilt natively from features whose sizes are user parameters. The
  provisional chestpiece values come from chestpiece-adapter/chestpiece-parameters.json; change
  them under Modify > Change Parameters and the adapter follows.
* Housing: the parts of exports/rev-B/step imported as components in their assembly position.

Run it from Utilities > Add-Ins > Scripts and Add-Ins > Scripts (+, select this folder, Run).
It saves housing/housing-rev-B.f3d and chestpiece-adapter/chestpiece-adapter-rev-B.f3d.
"""

import json
import os
import traceback

import adsk.core
import adsk.fusion

MECHANICAL_DIRECTORY = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PARAMETER_FILE = os.path.join(MECHANICAL_DIRECTORY, "chestpiece-adapter", "chestpiece-parameters.json")
STEP_DIRECTORY = os.path.join(MECHANICAL_DIRECTORY, "exports", "rev-B", "step")
HOUSING_ARCHIVE = os.path.join(MECHANICAL_DIRECTORY, "housing", "housing-rev-B.f3d")
ADAPTER_ARCHIVE = os.path.join(MECHANICAL_DIRECTORY, "chestpiece-adapter", "chestpiece-adapter-rev-B.f3d")

HOUSING_PARTS = [
    "HSG-T_top-shell",
    "HSG-B_bottom-shell",
    "BC1_battery-cover",
    "W1_volume-wheel",
    "CAP1_start-stop-cap",
    "KNOB1_filter-knob-extender",
    "PAD1_chestpiece-support-pad",
    "AD1_chestpiece-adapter",
    "GASKET1_acoustic-gasket",
    "DSPF_display-spacer-frame",
    "CUP1_cutoff-cup",
]

# Fixed interface of electromechanical-interface.md, in millimetres
WHEEL_AXIS_Y = 15.5  # the wheels at y ±15.5
CHESTPIECE_AXIS_X = 103.0
HEAD_TOP_Z = -1.0
ACOUSTIC_HOLE_X = 69.0
COLUMN_DIAMETER = 9.0
COLUMN_TOP_Z = 13.25
SEAL_RIM_INNER_DIAMETER = 7.4
SEAL_RIM_HEIGHT = 0.4
FLANGE = (64.5, 81.5, 10.0)  # x range and half width
FLANGE_EARS = (75.5, 13.0)  # x start and half width
FLANGE_THICKNESS = 2.0
NECK_REAR_X = 64.5
NECK_HALF_WIDTH = 6.0
NECK_FRONT_GAP = 0.5
WALL_BELOW_BORE = 1.6
CHANNEL_DIAMETER = 2.1  # 2.0 nominal plus the print allowance
INSERT_POSITIONS = [(79.0, 10.5), (79.0, -10.5)]
SCREW_CLEARANCE = 2.4
SCREW_HEAD_RECESS = 4.4

CENTIMETRE_PER_MILLIMETRE = 0.1


def millimetres(value):
    return adsk.core.ValueInput.createByReal(value * CENTIMETRE_PER_MILLIMETRE)


def expression(text):
    return adsk.core.ValueInput.createByString(text)


def point(x, y, z=0.0):
    return adsk.core.Point3D.create(x * CENTIMETRE_PER_MILLIMETRE, y * CENTIMETRE_PER_MILLIMETRE, z * CENTIMETRE_PER_MILLIMETRE)


def on_sketch(sketch, model_point):
    """Model point projected onto the sketch plane, in sketch coordinates."""
    projected = sketch.modelToSketchSpace(model_point)
    return adsk.core.Point3D.create(projected.x, projected.y, 0)


def new_design(app, name):
    document = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
    design = adsk.fusion.Design.cast(app.activeProduct)
    design.designType = adsk.fusion.DesignTypes.ParametricDesignType
    design.fusionUnitsManager.distanceDisplayUnits = adsk.fusion.DistanceUnits.MillimeterDistanceUnits
    return document, design


def add_user_parameters(design, parameters):
    user_parameters = design.userParameters
    comments = {
        "stem_outer_diameter": "chestpiece stem outer diameter",
        "stem_length_beyond_head_body": "stem length from the head body to the tip",
        "stem_axis_above_diaphragm": "stem axis height above the diaphragm plane",
        "head_height": "diaphragm plane to bell-side face",
        "head_body_diameter": "head body diameter at the stem",
        "stem_bore_allowance": "added to the stem diameter for the press-fit bore",
    }
    data = json.load(open(PARAMETER_FILE, encoding="utf-8"))["parameters"]
    for name, comment in comments.items():
        entry = data[name]
        text = f"{comment}; {entry['status']}; replaced by: {entry['replaced_by']}"
        user_parameters.add(name, millimetres(float(entry["value"])), "mm", text)


def offset_plane(component, base_plane, offset_text, name):
    planes = component.constructionPlanes
    plane_input = planes.createInput()
    plane_input.setByOffset(base_plane, expression(offset_text))
    plane = planes.add(plane_input)
    plane.name = name
    plane.isLightBulbOn = False
    return plane


def extrude_profile(component, profile, distance_text, operation, participants=None, symmetric=False):
    extrudes = component.features.extrudeFeatures
    extrude_input = extrudes.createInput(profile, operation)
    if symmetric:
        extrude_input.setSymmetricExtent(expression(distance_text), True)
    else:
        extrude_input.setDistanceExtent(False, expression(distance_text))
    if participants is not None:
        extrude_input.participantBodies = participants
    return extrudes.add(extrude_input)


def extrude_to(component, profile, target, operation, participants=None):
    """Extrudes towards -x, from a plane parallel to y-z up to the target plane."""
    extrudes = component.features.extrudeFeatures
    extrude_input = extrudes.createInput(profile, operation)
    extent = adsk.fusion.ToEntityExtentDefinition.create(target, False)
    extrude_input.setOneSideExtent(extent, adsk.fusion.ExtentDirections.NegativeExtentDirection)
    if participants is not None:
        extrude_input.participantBodies = participants
    return extrudes.add(extrude_input)


def smallest_profile(sketch):
    return min((sketch.profiles.item(index) for index in range(sketch.profiles.count)), key=lambda profile: profile.areaProperties().area)


def largest_profile(sketch):
    return max((sketch.profiles.item(index) for index in range(sketch.profiles.count)), key=lambda profile: profile.areaProperties().area)


def dimensioned_circle(sketch, center_model, diameter_text, center_offset_text, axis_model):
    """Circle on ``sketch`` whose diameter and distance from the sketch origin are parameter expressions.

    The centre lies on the line through the sketch origin along ``axis_model`` (a model direction).
    """
    center = on_sketch(sketch, center_model)
    circle = sketch.sketchCurves.sketchCircles.addByCenterRadius(center, 0.1)
    origin = sketch.originPoint
    guide = sketch.sketchCurves.sketchLines.addByTwoPoints(origin, circle.centerSketchPoint)
    guide.isConstruction = True
    direction = sketch.modelToSketchSpace(adsk.core.Point3D.create(axis_model[0], axis_model[1], axis_model[2]))
    reference = sketch.modelToSketchSpace(adsk.core.Point3D.create(0, 0, 0))
    vertical = abs(direction.y - reference.y) > abs(direction.x - reference.x)
    constraints = sketch.geometricConstraints
    if vertical:
        constraints.addVertical(guide)
    else:
        constraints.addHorizontal(guide)
    dimensions = sketch.sketchDimensions
    text_point = adsk.core.Point3D.create(center.x + 0.3, center.y + 0.3, 0)
    diameter = dimensions.addDiameterDimension(circle, text_point)
    diameter.parameter.expression = diameter_text
    distance = dimensions.addDistanceDimension(
        origin, circle.centerSketchPoint, adsk.fusion.DimensionOrientations.AlignedDimensionOrientation, text_point
    )
    distance.parameter.expression = center_offset_text
    return circle


def build_adapter(app):
    document, design = new_design(app, "Chestpiece adapter rev B")
    root = design.rootComponent
    parameters = json.load(open(PARAMETER_FILE, encoding="utf-8"))
    add_user_parameters(design, parameters)
    new_body = adsk.fusion.FeatureOperations.NewBodyFeatureOperation
    join = adsk.fusion.FeatureOperations.JoinFeatureOperation
    cut = adsk.fusion.FeatureOperations.CutFeatureOperation

    stem_axis_depth = "(1 mm + head_height - stem_axis_above_diaphragm)"  # below z 0
    bore = "(stem_outer_diameter + stem_bore_allowance)"
    neck_front = f"({CHESTPIECE_AXIS_X} mm - head_body_diameter / 2 - {NECK_FRONT_GAP} mm)"
    stem_tip = f"({CHESTPIECE_AXIS_X} mm - head_body_diameter / 2 - stem_length_beyond_head_body)"

    # Flange: fixed interface against the housing underside
    flange_sketch = root.sketches.add(root.xYConstructionPlane)
    flange_sketch.name = "flange"
    x_min, x_max, half = FLANGE
    ear_x, ear_half = FLANGE_EARS
    lead = ear_half - half  # the ears widen at 45°, so they print without support
    outline = [(x_min, -half), (ear_x - lead, -half), (ear_x, -ear_half), (x_max, -ear_half), (x_max, ear_half), (ear_x, ear_half), (ear_x - lead, half), (x_min, half)]
    lines = flange_sketch.sketchCurves.sketchLines
    for index in range(len(outline)):
        start, end = outline[index], outline[(index + 1) % len(outline)]
        lines.addByTwoPoints(point(*start), point(*end))
    flange = extrude_profile(root, flange_sketch.profiles.item(0), f"-{FLANGE_THICKNESS} mm", new_body)
    body = flange.bodies.item(0)
    body.name = "AD1 chestpiece adapter"

    # Column with the seal rim: fixed interface up to the gasket
    column_sketch = root.sketches.add(root.xYConstructionPlane)
    column_sketch.name = "column"
    column_sketch.sketchCurves.sketchCircles.addByCenterRadius(point(ACOUSTIC_HOLE_X, 0), COLUMN_DIAMETER / 2 * CENTIMETRE_PER_MILLIMETRE)
    extrude_profile(root, column_sketch.profiles.item(0), f"{COLUMN_TOP_Z} mm", join, [body])
    rim_plane = offset_plane(root, root.xYConstructionPlane, f"{COLUMN_TOP_Z} mm", "column top")
    rim_sketch = root.sketches.add(rim_plane)
    rim_sketch.name = "seal rim"
    circles = rim_sketch.sketchCurves.sketchCircles
    circles.addByCenterRadius(on_sketch(rim_sketch, point(ACOUSTIC_HOLE_X, 0, COLUMN_TOP_Z)), COLUMN_DIAMETER / 2 * CENTIMETRE_PER_MILLIMETRE)
    circles.addByCenterRadius(on_sketch(rim_sketch, point(ACOUSTIC_HOLE_X, 0, COLUMN_TOP_Z)), SEAL_RIM_INNER_DIAMETER / 2 * CENTIMETRE_PER_MILLIMETRE)
    extrude_profile(root, smallest_profile(rim_sketch), f"{SEAL_RIM_HEIGHT} mm", join, [body])

    # Neck: front face and depth follow the chestpiece parameters
    flange_bottom = offset_plane(root, root.xYConstructionPlane, f"-{FLANGE_THICKNESS} mm", "flange underside")
    neck_sketch = root.sketches.add(flange_bottom)
    neck_sketch.name = "neck"
    neck_sketch.sketchCurves.sketchLines.addTwoPointRectangle(
        on_sketch(neck_sketch, point(NECK_REAR_X, -NECK_HALF_WIDTH, -FLANGE_THICKNESS)),
        on_sketch(neck_sketch, point(90.0, NECK_HALF_WIDTH, -FLANGE_THICKNESS)),
    )
    neck_depth = f"-({stem_axis_depth} + {bore} / 2 + {WALL_BELOW_BORE} mm - {FLANGE_THICKNESS} mm)"
    neck = extrude_profile(root, neck_sketch.profiles.item(0), neck_depth, new_body)
    neck_body = neck.bodies.item(0)
    front_plane = offset_plane(root, root.yZConstructionPlane, neck_front, "neck front")
    trim_sketch = root.sketches.add(front_plane)
    trim_sketch.name = "neck front trim"
    trim_corner_a = on_sketch(trim_sketch, point(0, -20, -40))
    trim_corner_b = on_sketch(trim_sketch, point(0, 20, 5))
    trim_sketch.sketchCurves.sketchLines.addTwoPointRectangle(trim_corner_a, trim_corner_b)
    extrude_profile(root, trim_sketch.profiles.item(0), "30 mm", cut, [neck_body])
    combine_input = root.features.combineFeatures.createInput(body, adsk.core.ObjectCollection.create())
    combine_input.toolBodies.add(neck_body)
    combine_input.operation = join
    root.features.combineFeatures.add(combine_input)

    # Stem bore from the neck front to the stem tip, then the channel to the column and up to the gasket
    tip_plane = offset_plane(root, root.yZConstructionPlane, stem_tip, "stem tip")
    bore_sketch = root.sketches.add(front_plane)
    bore_sketch.name = "stem bore"
    dimensioned_circle(bore_sketch, point(80.0, 0, -10.5), bore, stem_axis_depth, (0, 0, -1))
    extrude_to(root, smallest_profile(bore_sketch), tip_plane, cut, [body])
    channel_sketch = root.sketches.add(tip_plane)
    channel_sketch.name = "channel to the column"
    dimensioned_circle(channel_sketch, point(70.0, 0, -10.5), f"{CHANNEL_DIAMETER} mm", stem_axis_depth, (0, 0, -1))
    column_axis_plane = offset_plane(root, root.yZConstructionPlane, f"{ACOUSTIC_HOLE_X - CHANNEL_DIAMETER / 2} mm", "channel end")
    extrude_to(root, smallest_profile(channel_sketch), column_axis_plane, cut, [body])
    axis_plane = offset_plane(root, root.xYConstructionPlane, f"-{stem_axis_depth} - {CHANNEL_DIAMETER / 2} mm", "channel bottom")
    riser_sketch = root.sketches.add(axis_plane)
    riser_sketch.name = "channel up to the gasket"
    riser_sketch.sketchCurves.sketchCircles.addByCenterRadius(on_sketch(riser_sketch, point(ACOUSTIC_HOLE_X, 0, -11.5)), CHANNEL_DIAMETER / 2 * CENTIMETRE_PER_MILLIMETRE)
    extrude_profile(root, smallest_profile(riser_sketch), f"{stem_axis_depth} + {CHANNEL_DIAMETER / 2} mm + {COLUMN_TOP_Z + 1} mm", cut, [body])

    # Screw holes and head recesses at the M2 inserts
    screw_sketch = root.sketches.add(root.xYConstructionPlane)
    screw_sketch.name = "screw holes"
    for insert_x, insert_y in INSERT_POSITIONS:
        screw_sketch.sketchCurves.sketchCircles.addByCenterRadius(point(insert_x, insert_y), SCREW_CLEARANCE / 2 * CENTIMETRE_PER_MILLIMETRE)
    for index in range(screw_sketch.profiles.count):
        extrude_profile(root, screw_sketch.profiles.item(index), f"-{FLANGE_THICKNESS + 1} mm", cut, [body])
    recess_sketch = root.sketches.add(flange_bottom)
    recess_sketch.name = "screw head recesses"
    for insert_x, insert_y in INSERT_POSITIONS:
        recess_sketch.sketchCurves.sketchCircles.addByCenterRadius(on_sketch(recess_sketch, point(insert_x, insert_y, -FLANGE_THICKNESS)), SCREW_HEAD_RECESS / 2 * CENTIMETRE_PER_MILLIMETRE)
    for index in range(recess_sketch.profiles.count):
        extrude_profile(root, recess_sketch.profiles.item(index), "-20 mm", cut, [body])
    return document, design, body


def add_part(app, root, stem, transform=None, name=None, mesh_directory=None):
    """Adds a part as a new component: its STEP file as solid bodies, or its STL as a mesh body.

    Returns the method that worked.
    """
    occurrence = root.occurrences.addNewComponent(transform or adsk.core.Matrix3D.create())
    component = occurrence.component
    component.name = name or stem
    import_manager = app.importManager
    errors = []
    for method in ("importToTarget2", "importToTarget"):
        try:
            options = import_manager.createSTEPImportOptions(os.path.join(STEP_DIRECTORY, f"{stem}.step"))
            getattr(import_manager, method)(options, component)
            return f"STEP via {method}"
        except Exception as error:
            errors.append(f"{method}: {error}")
    if mesh_directory:
        component.meshBodies.add(os.path.join(mesh_directory, f"{stem}.stl"), adsk.fusion.MeshUnits.MillimeterMeshUnit)
        return "STL mesh body (STEP import failed: " + "; ".join(errors) + ")"
    raise RuntimeError("; ".join(errors))


def build_housing(app, mesh_directory=None):
    document, design = new_design(app, "Housing rev B")
    root = design.rootComponent
    imported = {}
    for stem in HOUSING_PARTS:
        imported[stem] = add_part(app, root, stem, mesh_directory=mesh_directory)
    # The right wheel is the same part as the left one, moved from y +15.5 to y -15.5.
    transform = adsk.core.Matrix3D.create()
    transform.translation = adsk.core.Vector3D.create(0, -2 * WHEEL_AXIS_Y * CENTIMETRE_PER_MILLIMETRE, 0)
    imported["W2_volume-wheel"] = add_part(app, root, "W1_volume-wheel", transform, "W2_volume-wheel", mesh_directory)
    return document, design, imported


def parameter_check(design, body, changes=(("stem_outer_diameter", "5.2 mm"), ("head_height", "20 mm"))):
    """Changes user parameters, records the adapter volume and bounding box, and restores them."""
    parameters = design.userParameters
    original = {name: parameters.itemByName(name).expression for name, _ in changes}
    for name, value in changes:
        parameters.itemByName(name).expression = value
    adsk.doEvents()
    box = body.boundingBox
    result = {
        "changes": dict(changes),
        "volume_mm3": body.physicalProperties.volume * 1000.0,
        "z_min_mm": box.minPoint.z * 10.0,
    }
    for name, value in original.items():
        parameters.itemByName(name).expression = value
    adsk.doEvents()
    result["restored_volume_mm3"] = body.physicalProperties.volume * 1000.0
    return result


def save_archive(design, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    export_manager = design.exportManager
    export_manager.execute(export_manager.createFusionArchiveExportOptions(path))


def build_all(save=True, mesh_directory=None):
    app = adsk.core.Application.get()
    report = {"adapter": {}, "housing": {}}
    adapter_document, adapter_design, adapter_body = build_adapter(app)
    report["adapter"]["volume_mm3"] = adapter_body.physicalProperties.volume * 1000.0
    report["adapter"]["is_solid"] = adapter_body.isSolid
    report["adapter"]["parameters"] = {
        parameter.name: parameter.expression for parameter in adapter_design.userParameters
    }
    step_check = os.path.join(os.environ.get("TEMP", MECHANICAL_DIRECTORY), "fusion-adapter-check.step")
    adapter_design.exportManager.execute(adapter_design.exportManager.createSTEPExportOptions(step_check, adapter_design.rootComponent))
    report["adapter"]["step_check"] = step_check
    report["adapter"]["parameter_check"] = parameter_check(adapter_design, adapter_body)
    if save:
        save_archive(adapter_design, ADAPTER_ARCHIVE)
    housing_document, housing_design, imported = build_housing(app, mesh_directory)
    report["housing"]["imported"] = imported
    report["housing"]["occurrences"] = housing_design.rootComponent.allOccurrences.count
    if save:
        save_archive(housing_design, HOUSING_ARCHIVE)
        report["archives"] = [ADAPTER_ARCHIVE, HOUSING_ARCHIVE]
    return report


def run(context):
    ui = None
    try:
        app = adsk.core.Application.get()
        ui = app.userInterface
        report = build_all(save=True)
        ui.messageBox(f"Saved\n{ADAPTER_ARCHIVE}\n{HOUSING_ARCHIVE}\n\nAdapter volume {report['adapter']['volume_mm3']:.1f} mm³")
    except Exception:
        if ui:
            ui.messageBox("Failed:\n{}".format(traceback.format_exc()))
