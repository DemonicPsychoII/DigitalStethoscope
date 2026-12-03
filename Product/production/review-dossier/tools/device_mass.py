"""Mass of one assembled device, with the derivation of every line and an uncertainty band.

Printed parts: filament extruded per object in the sliced plates (gcode.3mf), times the filament
cross-section and the density of the slicer's filament profile, without the purge line and the
designed supports. PCB: laminate and copper volumes times their densities, plus the LCSC
catalogue weight of every placed part. Bought parts: data-sheet values or geometry.
"""

import math
import re
import zipfile

FILAMENT_DIAMETER = 1.75
FR4_DENSITY = 1.85  # g/cm³; laminate data sheets give 1.8–1.9
COPPER_DENSITY = 8.96
STAINLESS_DENSITY = 7.9  # 1.4301 (A2), EN 10088-1
BRASS_DENSITY = 8.5
ALUMINIUM_DENSITY = 2.7
SLICER_UNCERTAINTY = 0.05
COMPONENT_UNCERTAINTY = 0.30

# Designed support tubes of HSG-B (parts.py): outer and inner diameter, height in mm.
SUPPORT_TUBES = [(5.8, 3.6, 5.4 - 0.25), (6.6, 4.8, 2.0 + 1.5 - 0.25)]

# Copper per layer: thickness in mm and covered fraction of the board (estimate from the layer use).
COPPER_LAYERS = [("top, GND pour", 0.035, 0.6), ("In1, GND plane", 0.0152, 0.9), ("In2, signals and 3V3 pour", 0.0152, 0.6),
                 ("bottom, GND pour", 0.035, 0.6)]


def filament_grams(length_millimetres, density):
    return length_millimetres * math.pi * (FILAMENT_DIAMETER / 2) ** 2 * density / 1000


def plate_extrusion(gcode_3mf):
    """Filament length per object name, and the length outside any object (purge line)."""
    with zipfile.ZipFile(gcode_3mf) as archive:
        gcode = archive.read("Metadata/plate_1.gcode").decode(errors="replace").splitlines()
        info = archive.read("Metadata/slice_info.config").decode()
    names = dict(re.findall(r'identify_id="(\d+)" name="([^"]+)"', info))
    density = None
    current, lengths, relative = None, {}, True
    for line in gcode:
        if density is None and line.startswith("; filament_density"):
            density = float(re.split(r"[:=]", line, maxsplit=1)[1].split(",")[0])
        if line.startswith("; start printing object"):
            current = names.get(re.search(r"id: (\d+)", line).group(1))
        elif line.startswith("; stop printing object"):
            current = None
        elif line.startswith("M82"):
            relative = False
        elif line.startswith("M83"):
            relative = True
        elif relative and line.startswith(("G0", "G1", "G2", "G3")):
            match = re.search(r" E(-?[\d.]+)", line.split(";")[0])
            if match:
                lengths[current] = lengths.get(current, 0.0) + float(match.group(1))
    slicer_grams = float(re.search(r'used_g="([\d.]+)"', info).group(1))
    return lengths, density, slicer_grams


def printed_parts(print_directory, manifest):
    """Grams per printed device part, keyed by reference; the nest FIX1 is left out."""
    purge = None
    plates = {}
    for plate in manifest["plates"]:
        path = print_directory / f"{plate['name']}.gcode.3mf"
        lengths, density, slicer_grams = plate_extrusion(path)
        plates[plate["name"]] = (lengths, density, slicer_grams, plate)
        if len([name for name in lengths if name]) > 0 and None in lengths:
            purge = lengths[None]
    parts = {}
    for name, (lengths, density, slicer_grams, plate) in plates.items():
        references = [entry.split(" ")[0] for entry in plate["parts"]]
        if references == ["FIX1"]:
            continue
        labelled = {key: value for key, value in lengths.items() if key}
        if labelled:
            for object_name, length in labelled.items():
                reference = object_name.split(" ")[0]
                parts.setdefault(reference, {"grams": 0.0, "plate": name, "density": density, "slicer_plate_grams": slicer_grams})
                parts[reference]["grams"] += filament_grams(length, density)
        else:
            length = lengths.get(None, 0.0) - (purge or 0.0)
            parts[references[0]] = {"grams": filament_grams(length, density), "plate": name, "density": density,
                                    "slicer_plate_grams": slicer_grams}
    if "HSG-B" in parts:
        density = parts["HSG-B"]["density"]
        support = sum(math.pi / 4 * (outer ** 2 - inner ** 2) * height for outer, inner, height in SUPPORT_TUBES) * density / 1000
        parts["HSG-B"]["support_grams"] = support
        parts["HSG-B"]["grams"] -= support
    return parts, purge


def pcb_mass(prices, bom_lines):
    length, width, thickness = 11.43, 3.6, 0.16
    area = length * width
    copper = sum(area * layer_thickness / 10 * coverage * COPPER_DENSITY for _, layer_thickness, coverage in COPPER_LAYERS)
    copper_volume = sum(area * layer_thickness / 10 * coverage for _, layer_thickness, coverage in COPPER_LAYERS)
    laminate = (area * thickness - copper_volume) * FR4_DENSITY
    components = 0.0
    missing = []
    for line in bom_lines:
        weight = prices["parts"].get(line["code"], {}).get("lcsc", {}).get("weight_grams")
        if weight is None:
            missing.append(line["code"])
            continue
        components += weight * len(line["designators"])
    return {"area": area, "laminate": laminate, "copper": copper, "components": components, "missing": missing}


def screw_grams(diameter, length, head_diameter, head_height):
    head = math.pi / 4 * head_diameter ** 2 * head_height * 0.8
    shank = math.pi / 4 * diameter ** 2 * length * 0.85
    return (head + shank) * STAINLESS_DENSITY / 1000


def insert_grams(outer, inner, length):
    return math.pi / 4 * (outer ** 2 - inner ** 2) * length * BRASS_DENSITY / 1000


def build(print_directory, manifest, prices, bom_lines, hand_placed_weights, table):
    printed, purge = printed_parts(print_directory, manifest)
    pcb = pcb_mass(prices, bom_lines)
    rows = []
    items = []  # (group, name, grams, uncertainty, basis)

    def add(group, name, grams, uncertainty, basis):
        items.append((group, name, grams, uncertainty, basis))

    for reference, data in printed.items():
        basis = f"{data['plate']}: extruded filament of the object × {FILAMENT_DIAMETER} mm filament × {data['density']} g/cm³ (slicer profile)"
        if "support_grams" in data:
            basis += f"; minus {data['support_grams']:.2f} g of the two designed support tubes"
        if reference in ("CAP1", "PAD1"):
            basis += f"; minus the {purge:.0f} mm purge line" if purge else ""
        add("Printed parts", reference, data["grams"], data["grams"] * SLICER_UNCERTAINTY, basis)

    add("PCB", "FR-4 laminate", pcb["laminate"], pcb["laminate"] * 0.05,
        f"{pcb['area']:.1f} cm² × 0.16 cm × {FR4_DENSITY} g/cm³ (estimate: laminate data sheets give 1.8–1.9 g/cm³)")
    add("PCB", "Copper, 4 layers", pcb["copper"], pcb["copper"] * 0.35,
        "35 / 15.2 / 15.2 / 35 µm (JLC04161H-7628) × covered share 60 / 90 / 60 / 60 % (estimate) × 8.96 g/cm³")
    add("PCB", "Placed parts", pcb["components"], pcb["components"] * COMPONENT_UNCERTAINTY,
        "LCSC catalogue weight of every BOM line × its designator count, read " + prices["read"])
    add("PCB", "Hand-placed SW1, E1, E2", hand_placed_weights, hand_placed_weights * COMPONENT_UNCERTAINTY,
        "LCSC catalogue weight of TL1240RQ (C6881018) and EC05E1220401 (C116648)")
    add("PCB", "Solder", 0.3, 0.2, "estimate: paste for about 400 joints")

    add("Bought parts", "Cell", 35.0, 1.0, "Jauch LP103450JH+PCM+PTC data sheet, 35 g")
    add("Bought parts", "Cell plug PHR-2 + 2 × SPH-002T", 0.15, 0.1, "estimate")
    screws = 5 * screw_grams(2.5, 16, 5.0, 1.75) + screw_grams(2.5, 6, 5.0, 1.75) + 2 * screw_grams(2.0, 6, 4.0, 1.6)
    add("Bought parts", "Screws: 5 × M2.5×16, 1 × M2.5×6, 2 × M2×6", screws, screws * 0.2,
        "ISO 7045 head (dk 5.0 / 4.0, k 1.75 / 1.6) and shank volume × 7.9 g/cm³ (A2)")
    inserts = 6 * insert_grams(3.9, 2.5, 5.7) + 2 * insert_grams(3.2, 2.0, 4.0)
    add("Bought parts", "Inserts: 6 × RX-M2.5x5.7, 2 × RX-M2x4", inserts, inserts * 0.3,
        "brass sleeve Ø3.9/2.5 × 5.7 and Ø3.2/2.0 × 4.0 mm × 8.5 g/cm³")
    light_pipes = (math.pi / 4 * 3.0 ** 2 * (9.5 + 2.5) + 2 * math.pi / 4 * 4.0 ** 2 * 0.5) * 1.2 / 1000
    add("Bought parts", "Light pipes PLP2-375, PLP2-100-D", light_pipes, light_pipes * 0.5,
        "Ø3 mm rods 9.5 + 2.5 mm with flange × 1.2 g/cm³ (polycarbonate)")
    gasket = math.pi / 4 * (6.0 ** 2 - 2.5 ** 2) * 1.0 * 1.15 / 1000
    add("Bought parts", "Gasket ring", gasket, gasket * 0.2, "Ø6.0 / Ø2.5 × 1.0 mm × 1.15 g/cm³ (silicone)")
    add("Bought parts", "Polyimide pull tab, adhesive", 0.1, 0.1, "estimate")

    handle_items = list(items)
    steel_head = 54.0 * STAINLESS_DENSITY / (STAINLESS_DENSITY - ALUMINIUM_DENSITY)
    add("Chestpiece", "Riester 13231 stainless-steel head", steel_head, 10.0,
        "Riester gives the complete duplex 2.0 as 151 g (steel head) and 97 g (aluminium head); same geometry, so "
        f"head = 54 g × {STAINLESS_DENSITY} / ({STAINLESS_DENSITY} − {ALUMINIUM_DENSITY})")

    def total(entries):
        return sum(entry[2] for entry in entries), math.sqrt(sum(entry[3] ** 2 for entry in entries))

    handle_total, handle_band = total(handle_items)
    full_total, full_band = total(items)
    for group, name, grams, uncertainty, basis in items:
        rows.append([group, name, f"{grams:.2f}", f"± {uncertainty:.2f}", basis])
    rows.append(["<b>Device without chestpiece</b>", "", f"<b>{handle_total:.1f}</b>", f"<b>± {handle_band:.1f}</b>", "uncertainties combined as root sum of squares"])
    rows.append(["<b>Device with chestpiece</b>", "", f"<b>{full_total:.1f}</b>", f"<b>± {full_band:.1f}</b>", ""])
    return {"table": table(["Group", "Item", "g", "Band", "Derivation"], rows, "compact mass"),
            "handle": handle_total, "handle_band": handle_band, "total": full_total, "band": full_band,
            "printed": printed, "printed_total": sum(data["grams"] for data in printed.values()), "pcb": pcb}
