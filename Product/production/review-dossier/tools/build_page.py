"""Build the revision A review dossier page (index.html) from the product sources.

The figures and tables come from the files of the source branches; the text around them
names the file and section each one comes from.

    python build_page.py --pcb <pcb-rev-a checkout> --mechanics <mechanics-rev-a checkout> \
        --interface <electromechanical-interface checkout> --output ..
"""

import argparse
import csv
import html
import json
import pathlib
import re

REPOSITORY = "https://github.com/DemonicPsychoII/DigitalStethoscope"
ASSEMBLY_PLAN = "https://homelab-server.tail15fafc.ts.net:8092/p/stethoscope-assembly-plan-rev-a/"
PART_DATABASE_PROJECT = "https://homelab-server.tail15fafc.ts.net:8094/en/project/7/info"
WATERMARK = "Created by Claude-Opus-5.5 on behalf of Nico running in T3 Code through Claude Code."

BRANCH_PCB = "product/pcb-rev-a"
BRANCH_MECHANICS = "product/mechanics-rev-a"
BRANCH_INTERFACE = "product/electromechanical-interface"
BRANCH_ASSEMBLY = "feat/assembly-plan-rev-a"


def source_link(branch, path, label=None, anchor=""):
    url = f"{REPOSITORY}/blob/{branch}/{path}{anchor}"
    return f'<a href="{url}">{html.escape(label or path)}</a>'


def inline_markdown(text):
    text = html.escape(text, quote=False)
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2">\1</a>', text)
    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", r"\1", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = text.replace("&lt;br/&gt;", "<br>")
    return text


def split_row(line):
    cells = line.strip().strip("|").split("|")
    return [cell.strip() for cell in cells]


def markdown_table_after(text, heading_pattern):
    """First table after the first line that matches heading_pattern, as a list of dicts."""
    lines = text.splitlines()
    start = next(index for index, line in enumerate(lines) if re.search(heading_pattern, line))
    index = start + 1
    while not lines[index].startswith("|"):
        index += 1
    header = split_row(lines[index])
    rows = []
    index += 2
    while index < len(lines) and lines[index].startswith("|"):
        cells = split_row(lines[index])
        rows.append(dict(zip(header, cells)))
        index += 1
    return rows


def markdown_sections_with_tables(text):
    """Yield (section heading, rows) for every level-2 section that holds a table."""
    sections = re.split(r"^## ", text, flags=re.MULTILINE)[1:]
    for section in sections:
        heading = section.splitlines()[0].strip()
        if "|" not in section:
            continue
        yield heading, markdown_table_after("## " + section, re.escape(heading))


def table(header, rows, classes=""):
    head = "".join(f"<th>{cell}</th>" for cell in header)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    return f'<div class="table-wrap"><table class="{classes}"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def source_note(*links):
    return '<p class="source">Source: ' + "; ".join(links) + "</p>"


# Direct purchases for three prototypes in euro, as the ordering list prices them on 2026-12-01.
# (item, quantity, unit price in euro, basis of the price)
DIRECT_PURCHASE_COSTS = [
    ("Riester duplex 2.0, stainless steel (MBS)", 3, 56.27, "net"),
    ("JST PHR-2 (Mouser, from 10)", 10, 0.048, "incl. VAT"),
    ("JST SPH-002T-P0.5S (Mouser, from 10)", 20, 0.037, "incl. VAT"),
    ("Bivar PLP2-125", 3, 0.613, "incl. VAT"),
    ("Bivar PLP2-250", 3, 0.639, "incl. VAT"),
    ("Bivar PLP2-375", 3, 0.613, "incl. VAT"),
    ("Bivar PLP2-100-D", 5, 0.702, "incl. VAT"),
    ("ISO 7045 M2.5 × 6 A2, pack of 200", 1, 4.81, "gross"),
    ("ISO 7045 M2.5 × 16 A2, pack of 1000", 1, 12.35, "gross"),
    ("ISO 7045 M2 × 6 A2, pack of 200", 1, 4.72, "gross"),
    ("ruthex RX-M2.5x5.7, pack of 70", 1, 8.99, "gross"),
    ("ruthex RX-M2x4, pack of 70", 1, 8.99, "gross"),
    ("Silicone sheet 1.0 mm, 1 m²", 1, 46.30, "net"),
    ("Loctite 406, 20 g", 1, 29.99, "gross"),
    ("Loctite SF 770, 10 g", 1, 82.93, "gross"),
    ("Polyimide tape 18 mm × 33 m", 1, 28.90, "gross"),
    ("Bambu PETG Basic Gray, 1 kg", 1, 18.99, "gross"),
    ("Bambu PETG Translucent, 1 kg", 1, 16.99, "list price"),
    ("Bambu TPU 95A HF, 1 kg", 1, 20.99, "sale price"),
    ("StarTech USB2CC1M C-to-C cable (Reichelt)", 1, 16.00, "gross"),
    ("Delock 83600 A-to-C cable (Reichelt)", 1, 4.49, "gross"),
    ("Sennheiser HD 200 PRO", 1, 65.00, "gross"),
    ("E-Switch TL1240RQ (Mouser)", 5, 1.82, "incl. VAT"),
]


def build_bill_of_materials(pcb_product, mechanics_product):
    bom_path = pcb_product / "hardware/releases/rev-A/DigitalStethoscope-revA-BOM-JLCPCB.csv"
    rows = []
    placed_lines = placed_parts = 0
    with bom_path.open(encoding="utf-8") as handle:
        for line in csv.DictReader(handle):
            designators = [item for item in line["Designator"].split(",") if item]
            lcsc = line["LCSC Part #"].strip()
            if not lcsc:
                continue
            placed_lines += 1
            placed_parts += len(designators)
            library = line["JLCPCB Part Type"].strip()
            library_cell = f'<span class="tag warn">{library}</span>' if library == "unverified" else library
            rows.append([
                "PCBA (JLCPCB)",
                html.escape(line["Comment"]),
                html.escape(", ".join(designators)),
                f'<a href="https://www.lcsc.com/product-detail/{lcsc}.html">{lcsc}</a> · {library_cell}',
                str(len(designators)),
                str(3 * len(designators)),
                "JLCPCB buys from LCSC",
                "quoted at order",
            ])

    ordering = (pcb_product / "production/ordering-list.md").read_text(encoding="utf-8")
    category_names = {
        "Chestpiece and acoustics": "Chestpiece and acoustics",
        "Power": "Cell and cell plug",
        "Mechanical hardware": "Mechanical parts and consumables",
        "Printing": "Filament",
        "Test equipment": "Test equipment",
        "PCB parts JLCPCB cannot place": "Hand-placed PCB parts",
    }
    for heading, section_rows in markdown_sections_with_tables(ordering):
        if heading not in category_names:
            continue
        for row in section_rows:
            rows.append([
                category_names[heading],
                inline_markdown(row["Item"]),
                "",
                inline_markdown(row["MPN"]),
                inline_markdown(row["Per device"]),
                inline_markdown(row["3 prototypes"]),
                inline_markdown(row["Shop links (verified)"]),
                inline_markdown(row["Price"]),
            ])

    manifest = json.loads((mechanics_product / "mechanical/exports/rev-A/manifest.json").read_text(encoding="utf-8"))
    for part in manifest["parts"]:
        printed = part.get("printed")
        rows.append([
            "Printed parts" if printed else "Cut parts",
            html.escape(part["name"]),
            html.escape(part["reference"]),
            html.escape(part["material"]),
            str(part.get("copies", 1)) if part["reference"] != "FIX1" else "fixture",
            str(3 * part.get("copies", 1)) if part["reference"] != "FIX1" else "1",
            "printed on the P1S" if printed else "cut from the silicone sheet",
            "filament or sheet above",
        ])
    header = ["Group", "Item", "Reference", "MPN / LCSC", "Per device", "3 prototypes", "Supplier", "Unit price"]
    total = sum(quantity * price for _, quantity, price, _ in DIRECT_PURCHASE_COSTS)
    cost_rows = [[html.escape(name), str(quantity), f"{price:.3f}", f"{quantity * price:.2f}", basis]
                 for name, quantity, price, basis in DIRECT_PURCHASE_COSTS]
    cost_rows.append(["<b>Sum</b>", "", "", f"<b>{total:.2f}</b>", "mixed net and gross as listed"])
    return {
        "table": table(header, rows, "bom filterable"),
        "placed_lines": placed_lines,
        "placed_parts": placed_parts,
        "cost_table": table(["Item", "Quantity", "Unit €", "Line €", "Price basis"], cost_rows),
        "direct_total": total,
    }


def pin_map(design_notes):
    rows = markdown_table_after(design_notes, r"^## 3\. Pin map")
    return table(
        ["GPIO", "Module pin", "Net", "Function", "Level", "MVP pin"],
        [[inline_markdown(row[key]) for key in ("GPIO", "Module pin", "Net", "Function", "Level", "MVP")] for row in rows],
        "compact",
    )


def power_tree(design_notes):
    rows = markdown_table_after(design_notes, r"^## 2\. Power tree")
    return table(
        ["Rail", "Source", "Loads", "Current", "Derivation"],
        [[inline_markdown(row[key]) for key in ("Rail", "Source", "Loads", "Current", "Derivation")] for row in rows],
        "compact",
    )


DESIGN_DETAIL_TOPICS = [
    "RTC crystal", "ESD", "Jack detect", "Module supply", "DAC supplies", "Headphone coupling", "Test points",
    "Power latch", "USB lines", "VBUS surge", "Charger", "Cell temperature", "Cell protection", "Microphone",
    "DAC exposed pad", "Thermal vias", "Ground", "Strapping pins", "Programming", "Module",
]


def design_details(design_notes):
    rows = {row["Topic"]: row for row in markdown_table_after(design_notes, r"^## 4\. Design decisions")}
    items = []
    for topic in DESIGN_DETAIL_TOPICS:
        row = rows[topic]
        items.append(
            f'<details class="detail"><summary><b>{html.escape(topic)}</b> — {inline_markdown(row["Decision"])}</summary>'
            f'<p>{inline_markdown(row["Reason"])}</p></details>'
        )
    return "\n".join(items)


def tooling_tables(design_notes, mechanical_readme):
    board_rows = markdown_table_after(design_notes, r"^## 8\. Tooling")
    housing_rows = markdown_table_after(mechanical_readme, r"^## Tooling")
    board = table(["Tool", "Use", "Why this tool"],
                  [[inline_markdown(row["Tool"]), inline_markdown(row["Use"]), inline_markdown(row["Why this tool"])] for row in board_rows])
    housing = table(["Tool", "Use", "Reason"],
                    [[inline_markdown(row["Tool"]), inline_markdown(row["Use"]), inline_markdown(row["Reason"])] for row in housing_rows])
    return board, housing


def print_plates(mechanical_readme):
    rows = markdown_table_after(mechanical_readme, r"^## Print settings")
    grams = 0.0
    output = []
    for row in rows:
        plate = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", row["Plate"])
        output.append([html.escape(plate), inline_markdown(row["Parts"]), inline_markdown(row["Filament profile"]),
                       inline_markdown(row["Process"]), inline_markdown(row["Time"]), inline_markdown(row["Filament"])])
        if "assembly-nest" not in plate:
            grams += float(row["Filament"].split()[0])
    return table(["Plate", "Parts", "Filament profile", "Process", "Time", "Filament"], output), grams


def fit_check_table(fit_check_text):
    lines = [line for line in fit_check_text.splitlines() if line.startswith("| pass") or line.startswith("| fail")]
    groups = {}
    for line in lines:
        result, group, *_ = split_row(line)
        groups.setdefault(group, [0, 0])
        groups[group][0 if result == "pass" else 1] += 1
    summary_line = next(line for line in fit_check_text.splitlines() if "checks passed" in line)
    rows = [[html.escape(group), str(passed), str(failed)] for group, (passed, failed) in groups.items()]
    return table(["Group", "Pass", "Fail"], rows, "compact narrow"), summary_line.strip()


def fit_check_count(fit_check_text):
    """Passed and total checks of a fit-check report, as "passed / total"."""
    results = [split_row(line)[0] for line in fit_check_text.splitlines() if line.startswith(("| pass", "| fail"))]
    return f"{results.count('pass')} / {len(results)}"


def selected_fit_check_rows(fit_check_text, keys):
    output = []
    for line in fit_check_text.splitlines():
        if not line.startswith("| pass") and not line.startswith("| fail"):
            continue
        cells = split_row(line)
        if any(key in cells[2] for key in keys):
            output.append([html.escape(cells[0]), html.escape(cells[2]), html.escape(cells[3])])
    return table(["Result", "Check", "Detail"], output, "compact")


def parts_gallery(manifest, plates_by_part):
    cards = []
    for part in manifest["parts"]:
        reference = part["reference"]
        if not part.get("stl"):
            continue
        size = " × ".join(f"{value:g}" for value in part["print_size"])
        cards.append(
            f'<figure class="part"><img loading="lazy" src="img/render/part-{reference}.webp" alt="{html.escape(part["name"])}">'
            f'<figcaption><b>{reference}</b> {html.escape(part["name"])}<br><span>{html.escape(part["material"])} · '
            f'{size} mm print size · ×{part.get("copies", 1)} · {plates_by_part.get(reference, "")}</span><br>'
            f'<span class="muted">{html.escape(part.get("print_note", ""))}</span></figcaption></figure>'
        )
    return '<div class="gallery">' + "".join(cards) + "</div>"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pcb", required=True, type=pathlib.Path, help="checkout of product/pcb-rev-a")
    parser.add_argument("--mechanics", required=True, type=pathlib.Path, help="checkout of product/mechanics-rev-a")
    parser.add_argument("--interface", required=True, type=pathlib.Path, help="checkout of product/electromechanical-interface")
    parser.add_argument("--output", required=True, type=pathlib.Path)
    arguments = parser.parse_args()

    pcb_product = arguments.pcb / "Product"
    mechanics_product = arguments.mechanics / "Product"
    design_notes = (pcb_product / "hardware/design-notes.md").read_text(encoding="utf-8")
    mechanical_readme = (mechanics_product / "mechanical/README.md").read_text(encoding="utf-8")
    fit_check_text = (mechanics_product / "mechanical/exports/rev-A/fit-check.md").read_text(encoding="utf-8")
    fit_check_board_text = (mechanics_product / "mechanical/exports/rev-A/fit-check-board.md").read_text(encoding="utf-8")
    manifest = json.loads((mechanics_product / "mechanical/exports/rev-A/manifest.json").read_text(encoding="utf-8"))
    placement_count = sum(1 for _ in open(pcb_product / "hardware/releases/rev-A/DigitalStethoscope-revA-CPL-JLCPCB.csv", encoding="utf-8")) - 1

    bill = build_bill_of_materials(pcb_product, mechanics_product)
    plates_table, printed_grams = print_plates(mechanical_readme)
    fit_groups, fit_summary = fit_check_table(fit_check_text)
    fit_board_groups, fit_board_summary = fit_check_table(fit_check_board_text)
    plates_by_part = {}
    for plate in manifest["plates"]:
        for entry in plate["parts"]:
            plates_by_part[entry.split(" ")[0]] = plate["name"]
    board_tools, housing_tools = tooling_tables(design_notes, mechanical_readme)
    template = (pathlib.Path(__file__).parent / "page_template.html").read_text(encoding="utf-8")

    links = {
        "DESIGN_NOTES": source_link(BRANCH_PCB, "Product/hardware/design-notes.md", "hardware/design-notes.md"),
        "RELEASE_README": source_link(BRANCH_PCB, "Product/hardware/releases/rev-A/README.md", "hardware/releases/rev-A/README.md"),
        "INTERFACE": source_link(BRANCH_INTERFACE, "Product/mechanical/electromechanical-interface.md", "mechanical/electromechanical-interface.md"),
        "MECHANICAL_README": source_link(BRANCH_MECHANICS, "Product/mechanical/README.md", "mechanical/README.md"),
        "FIT_CHECK": source_link(BRANCH_MECHANICS, "Product/mechanical/exports/rev-A/fit-check.md", "mechanical/exports/rev-A/fit-check.md"),
        "FIT_CHECK_BOARD": source_link(BRANCH_MECHANICS, "Product/mechanical/exports/rev-A/fit-check-board.md", "mechanical/exports/rev-A/fit-check-board.md"),
        "MANIFEST": source_link(BRANCH_MECHANICS, "Product/mechanical/exports/rev-A/manifest.json", "manifest.json"),
        "ORDERING_LIST": source_link(BRANCH_PCB, "Product/production/ordering-list.md", "production/ordering-list.md"),
        "BOM_CSV": source_link(BRANCH_PCB, "Product/hardware/releases/rev-A/DigitalStethoscope-revA-BOM-JLCPCB.csv", "DigitalStethoscope-revA-BOM-JLCPCB.csv"),
        "CPL_CSV": source_link(BRANCH_PCB, "Product/hardware/releases/rev-A/DigitalStethoscope-revA-CPL-JLCPCB.csv", "DigitalStethoscope-revA-CPL-JLCPCB.csv"),
        "GERBER_ZIP": source_link(BRANCH_PCB, "Product/hardware/releases/rev-A/DigitalStethoscope-revA-gerber.zip", "Gerber + drill ZIP"),
        "ODB_ZIP": source_link(BRANCH_PCB, "Product/hardware/releases/rev-A/DigitalStethoscope-revA-ODB++.zip", "ODB++ ZIP"),
        "SCHEMATIC_PDF": source_link(BRANCH_PCB, "Product/hardware/releases/rev-A/DigitalStethoscope-revA-schematic.pdf", "schematic PDF"),
        "ASSEMBLY_TOP_PDF": source_link(BRANCH_PCB, "Product/hardware/releases/rev-A/DigitalStethoscope-revA-assembly-top.pdf", "assembly drawing top"),
        "ASSEMBLY_BOTTOM_PDF": source_link(BRANCH_PCB, "Product/hardware/releases/rev-A/DigitalStethoscope-revA-assembly-bottom.pdf", "assembly drawing bottom"),
        "BOARD_STEP": source_link(BRANCH_PCB, "Product/hardware/releases/rev-A/DigitalStethoscope-revA-board.step.zip", "board STEP ZIP"),
        "JLCPCB_PARTS": source_link(BRANCH_PCB, "Product/hardware/kicad/jlcpcb-parts.json", "kicad/jlcpcb-parts.json"),
        "OVERLAY": source_link(BRANCH_PCB, "Product/firmware/boards/digital_stethoscope_rev_a.overlay", "firmware/boards/digital_stethoscope_rev_a.overlay"),
        "KICAD_PCB": source_link(BRANCH_PCB, "Product/hardware/kicad/DigitalStethoscope.kicad_pcb", "kicad/DigitalStethoscope.kicad_pcb"),
        "GERBER_JOB": source_link(BRANCH_PCB, "Product/hardware/releases/rev-A/gerber/DigitalStethoscope-job.gbrjob", "gerber/DigitalStethoscope-job.gbrjob"),
        "CHESTPIECE_JSON": source_link(BRANCH_MECHANICS, "Product/mechanical/chestpiece-adapter/chestpiece-parameters.json", "chestpiece-parameters.json"),
        "PARTS_REQUIREMENTS": source_link(BRANCH_INTERFACE, "Product/requirements/chestpiece-and-mechanical-parts.md", "requirements/chestpiece-and-mechanical-parts.md"),
        "REQUIREMENTS_README": source_link(BRANCH_PCB, "Product/requirements/README.md", "requirements/README.md"),
        "MVP_REQUIREMENTS": source_link(BRANCH_PCB, "Development/system/requirements/system-requirements.md", "MVP system-requirements.md"),
        "PRINT_FILES": f'<a href="{REPOSITORY}/tree/{BRANCH_MECHANICS}/Product/mechanical/exports/rev-A/print">exports/rev-A/print</a>',
        "STEP_FILES": f'<a href="{REPOSITORY}/tree/{BRANCH_MECHANICS}/Product/mechanical/exports/rev-A/step">exports/rev-A/step</a>',
        "ASSEMBLY_PLAN_URL": ASSEMBLY_PLAN,
        "PART_DATABASE_URL": PART_DATABASE_PROJECT,
        "REPOSITORY": REPOSITORY,
    }
    release_readme = (pcb_product / "hardware/releases/rev-A/README.md").read_text(encoding="utf-8")
    order_options = markdown_table_after(release_readme, r"^## Order options")
    not_placed = markdown_table_after(release_readme, r"^## Parts JLCPCB does not place")
    values = {
        "ORDER_OPTIONS": table(["Option", "Value"], [[inline_markdown(row["Option"]), inline_markdown(row["Value"])] for row in order_options], "compact"),
        "NOT_PLACED": table(["Designator", "Part", "Supply", "Assembly"],
                            [[inline_markdown(row[key]) for key in ("Designator", "Part", "Supply", "Assembly")] for row in not_placed], "compact"),
        "PIN_MAP": pin_map(design_notes),
        "POWER_TREE": power_tree(design_notes),
        "DESIGN_DETAILS": design_details(design_notes),
        "BOARD_TOOLS": board_tools,
        "HOUSING_TOOLS": housing_tools,
        "PLATES_TABLE": plates_table,
        "PRINTED_GRAMS": f"{printed_grams:.1f}",
        "FIT_GROUPS": fit_groups,
        "FIT_SUMMARY": html.escape(fit_summary),
        "FIT_BOARD_GROUPS": fit_board_groups,
        "FIT_BOARD_SUMMARY": html.escape(fit_board_summary),
        "FIT_BOARD_COUNT": fit_check_count(fit_check_board_text),
        "FIT_COUNT": fit_check_count(fit_check_text),
        "FIT_ADAPTER": selected_fit_check_rows(fit_check_board_text, ["adapter", "gasket", "chestpiece", "acoustic", "support pad"]),
        "PARTS_GALLERY": parts_gallery(manifest, plates_by_part),
        "BOM_TABLE": bill["table"],
        "BOM_LINES": str(bill["placed_lines"]),
        "BOM_PARTS": str(bill["placed_parts"]),
        "PLACEMENTS": str(placement_count),
        "COST_TABLE": bill["cost_table"],
        "DIRECT_TOTAL": f"{bill['direct_total']:.2f}",
        "WATERMARK": WATERMARK,
    }
    values.update(links)
    page = template
    for key, value in values.items():
        page = page.replace("{{" + key + "}}", value)
    leftover = re.findall(r"\{\{[A-Z_]+\}\}", page)
    if leftover:
        raise SystemExit(f"unfilled placeholders: {sorted(set(leftover))}")
    (arguments.output / "index.html").write_text(page, encoding="utf-8", newline="\n")
    print("wrote", arguments.output / "index.html")


if __name__ == "__main__":
    main()
