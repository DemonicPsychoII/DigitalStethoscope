"""Build the review dossier page (index.html) from the product sources.

The figures and tables come from the files of the source branches; the text around them
names the file and section each one comes from. Each source is read from its rev-B folder
when the branch has one, otherwise from rev-A.

    python build_page.py --pcb <pcb-rev-a checkout> --mechanics <mechanics-rev-a checkout> \
        --interface <electromechanical-interface checkout> \
        [--firmware-report <checkout>/Product/production/review-dossier/answers/firmware-power-audio.md] --output ..

tools/rebuild.py fetches the branches, checks them out and runs this script.
"""

import argparse
import csv
import html
import json
import pathlib
import re
import subprocess

import component_functions
import device_mass
import prototype_cost

REPOSITORY = "https://github.com/DemonicPsychoII/DigitalStethoscope"
ASSEMBLY_PLAN = "https://homelab-server.tail15fafc.ts.net:8092/p/stethoscope-assembly-plan-rev-a/"
PART_DATABASE_PROJECT = "https://homelab-server.tail15fafc.ts.net:8094/en/project/7/info"
WATERMARK = "Created by Claude-Opus-5.5 on behalf of Nico running in T3 Code through Claude Code."
REVISION = "B"
REVISION_FOLDERS = ("rev-B", "rev-A")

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


def revision_folder(parent):
    """First existing folder of REVISION_FOLDERS under parent, and its name."""
    for name in REVISION_FOLDERS:
        if (parent / name).is_dir():
            return parent / name, name
    raise SystemExit(f"no {' or '.join(REVISION_FOLDERS)} under {parent}")


def release_file(release, suffix):
    matches = sorted(release.glob(f"*{suffix}"))
    if not matches:
        raise SystemExit(f"no *{suffix} in {release}")
    return matches[0]


def build_bill_of_materials(pcb_product, mechanics_product, bom_path, manifest, prices, order):
    rows = []
    placed_lines = placed_parts = 0
    ordered = {row[0]: row for row in order["parts"]}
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
            order_row = ordered.get(lcsc)
            rows.append([
                "PCBA (JLCPCB)",
                html.escape(line["Comment"]),
                html.escape(", ".join(designators)),
                f'<a href="https://www.lcsc.com/product-detail/{lcsc}.html">{lcsc}</a> · {library_cell}',
                str(len(designators)),
                f"{order_row[7]} for {prototype_cost.ASSEMBLED_BOARDS} boards" if order_row else "",
                "JLCPCB buys from LCSC",
                f"US$ {order_row[8]}" if order_row else "",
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
                inline_markdown(row["Per device"]) if row["Per device"] not in ("–", "-") else "–",
                inline_markdown(row["Shop links (verified)"]),
                inline_markdown(row["Price"]),
            ])

    for part in manifest["parts"]:
        printed = part.get("printed")
        rows.append([
            "Printed parts" if printed else "Cut parts",
            html.escape(part["name"]),
            html.escape(part["reference"]),
            html.escape(part["material"]),
            str(part.get("copies", 1)) if part["reference"] != "FIX1" else "fixture",
            str(part.get("copies", 1)) if part["reference"] != "FIX1" else "1",
            "printed on the P1S" if printed else "cut from the silicone sheet",
            "filament or sheet above",
        ])
    header = ["Group", "Item", "Reference", "MPN / LCSC", "Per device", "Order for 1 prototype", "Supplier", "Unit price"]
    return {"table": table(header, rows, "bom filterable"), "placed_lines": placed_lines, "placed_parts": placed_parts}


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


# Colour of each filament as the ordering list names it.
FILAMENT_COLOURS = {"Bambu PETG Basic": "Gray (30107)", "Bambu PETG Translucent": "translucent (colourless)",
                    "Bambu TPU 95A HF": "not named in the ordering list"}


def materials_table(manifest, print_directory, printed_mass):
    profiles = print_directory / "profiles"
    rows = []
    for plate in manifest["plates"]:
        process = json.loads((profiles / f"process_{plate['name']}.json").read_text(encoding="utf-8"))
        filament = json.loads((profiles / f"filament_{plate['name']}.json").read_text(encoding="utf-8"))
        product = filament.get("inherits", plate["filament_profile"]).split(" @")[0]
        for entry in plate["parts"]:
            reference, _, copies = entry.partition(" × ")
            part = next(item for item in manifest["parts"] if item["reference"] == reference)
            mass = printed_mass.get(reference)
            designed = part.get("designed_supports", 0)
            supports = f"slicer off; {designed} designed" if designed else "slicer off; none designed"
            grams = f"{mass['grams']:.2f}" if mass else "fixture, not in the device"
            if mass and "support_grams" in mass:
                grams += f" (+ {mass['support_grams']:.2f} support, removed)"
            rows.append([
                f"<b>{html.escape(reference)}</b> {html.escape(part['name'])}" + (f" × {copies}" if copies and copies != "1" else ""),
                html.escape(product), html.escape(FILAMENT_COLOURS.get(product, "not named")), html.escape(plate["name"]),
                f"{process['layer_height']} mm (first {process['initial_layer_print_height']})",
                f"{process['sparse_infill_density']} {process['sparse_infill_pattern']}, {process['wall_loops']} walls, "
                f"{process['top_shell_layers']}/{process['bottom_shell_layers']} top/bottom layers",
                supports + ("; brim" if process.get("brim_type", "no_brim") != "no_brim" else ""),
                f"{filament['filament_density'][0]} g/cm³",
                grams,
            ])
    return table(["Part", "Filament", "Colour", "Plate", "Layer height", "Infill and shells", "Supports", "Density", "Filament g"],
                 rows, "compact stack materials")


def markdown_to_html(text):
    """Headings, paragraphs, lists, tables and code blocks of a Markdown report."""
    fence = "`" * 3
    lines = text.splitlines()
    output, paragraph, index = [], [], 0

    def flush():
        if paragraph:
            output.append("<p>" + inline_markdown(" ".join(paragraph)) + "</p>")
            paragraph.clear()

    list_item = re.compile(r"^\s*([-*]|\d+\.) ")
    while index < len(lines):
        line = lines[index]
        stripped = line.strip()
        if stripped.startswith(fence):
            flush()
            block = []
            index += 1
            while index < len(lines) and not lines[index].strip().startswith(fence):
                block.append(html.escape(lines[index]))
                index += 1
            output.append('<pre class="code">' + "\n".join(block) + "</pre>")
        elif re.match(r"^#{1,6} ", stripped):
            flush()
            level = min(len(stripped) - len(stripped.lstrip("#")) + 2, 5)
            output.append(f"<h{level}>{inline_markdown(stripped.lstrip('#').strip())}</h{level}>")
        elif stripped.startswith("|") and index + 1 < len(lines) and re.match(r"^\|[\s:|-]+\|$", lines[index + 1].strip()):
            flush()
            header = [inline_markdown(cell) for cell in split_row(stripped)]
            index += 2
            rows = []
            while index < len(lines) and lines[index].strip().startswith("|"):
                rows.append([inline_markdown(cell) for cell in split_row(lines[index])])
                index += 1
            output.append(table(header, rows, "compact"))
            continue
        elif list_item.match(stripped):
            flush()
            ordered = stripped[0].isdigit()
            items = []
            while index < len(lines) and list_item.match(lines[index]):
                item = list_item.sub("", lines[index])
                index += 1
                while index < len(lines) and lines[index].startswith("  ") and not list_item.match(lines[index]):
                    item += " " + lines[index].strip()
                    index += 1
                items.append("<li>" + inline_markdown(item) + "</li>")
            tag_name = "ol" if ordered else "ul"
            output.append(f"<{tag_name}>" + "".join(items) + f"</{tag_name}>")
            continue
        elif stripped in ("", "---"):
            flush()
        else:
            paragraph.append(stripped)
        index += 1
    flush()
    return "\n".join(output)


def firmware_section(report_path):
    if not report_path or not report_path.is_file():
        return ""
    body = markdown_to_html(report_path.read_text(encoding="utf-8"))
    link = source_link("product/firmware-rev-a-build", "Product/production/review-dossier/answers/firmware-power-audio.md",
                       "answers/firmware-power-audio.md")
    return ('<section id="firmware"><h2><span class="number">9</span>Firmware, power and audio</h2>'
            f'<div class="report">{body}</div>{source_note(link + " (branch product/firmware-rev-a-build)")}</section>')


def open_links_in_new_tab(page):
    """The page runs inside a sandboxed iframe, and the sites it links to refuse to be framed,
    so every link to another page opens a new tab."""
    return re.sub(r'<a (?![^>]*\btarget=)([^>]*href="(?:https?://|img/)[^"]*")', r'<a target="_blank" rel="noopener" \1', page)


def checkout_head(checkout):
    try:
        return subprocess.run(["git", "-C", str(checkout), "rev-parse", "--short=8", "HEAD"], capture_output=True,
                              text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pcb", required=True, type=pathlib.Path, help="checkout of product/pcb-rev-a")
    parser.add_argument("--mechanics", required=True, type=pathlib.Path, help="checkout of product/mechanics-rev-a")
    parser.add_argument("--interface", required=True, type=pathlib.Path, help="checkout of product/electromechanical-interface")
    parser.add_argument("--firmware-report", type=pathlib.Path, help="answers/firmware-power-audio.md of product/firmware-rev-a-build")
    parser.add_argument("--prices", type=pathlib.Path, default=pathlib.Path(__file__).parent / "prototype-prices.json")
    parser.add_argument("--output", required=True, type=pathlib.Path)
    arguments = parser.parse_args()

    pcb_product = arguments.pcb / "Product"
    mechanics_product = arguments.mechanics / "Product"
    interface_product = arguments.interface / "Product"
    release, release_revision = revision_folder(pcb_product / "hardware/releases")
    exports, exports_revision = revision_folder(mechanics_product / "mechanical/exports")
    release_path = f"Product/hardware/releases/{release_revision}"
    exports_path = f"Product/mechanical/exports/{exports_revision}"
    bom_path = release_file(release, "-BOM-JLCPCB.csv")
    cpl_path = release_file(release, "-CPL-JLCPCB.csv")

    design_notes = (pcb_product / "hardware/design-notes.md").read_text(encoding="utf-8")
    mechanical_readme = (mechanics_product / "mechanical/README.md").read_text(encoding="utf-8")
    fit_check_text = (exports / "fit-check.md").read_text(encoding="utf-8")
    fit_check_board_text = (exports / "fit-check-board.md").read_text(encoding="utf-8")
    manifest = json.loads((exports / "manifest.json").read_text(encoding="utf-8"))
    kicad_pcb_text = (pcb_product / "hardware/kicad/DigitalStethoscope.kicad_pcb").read_text(encoding="utf-8")
    placement_count = sum(1 for _ in cpl_path.open(encoding="utf-8")) - 1
    prices = json.loads(arguments.prices.read_text(encoding="utf-8"))

    cost = prototype_cost.build(bom_path, kicad_pcb_text, prices, table)
    hand_weights = sum(prices["parts"][code]["lcsc"]["weight_grams"] * count for code, count in (("C6881018", 1), ("C116648", 2)))
    mass = device_mass.build(exports / "print", manifest, prices, list(prototype_cost.bom_lines(bom_path)), hand_weights, table)
    components_table, design_part_count = component_functions.build(pcb_product, table)
    bill = build_bill_of_materials(interface_product, mechanics_product, bom_path, manifest, prices, cost["order"])
    plates_table, printed_grams = print_plates(mechanical_readme)
    fit_groups, fit_summary = fit_check_table(fit_check_text)
    fit_board_groups, fit_board_summary = fit_check_table(fit_check_board_text)
    plates_by_part = {}
    for plate in manifest["plates"]:
        for entry in plate["parts"]:
            plates_by_part[entry.split(" ")[0]] = plate["name"]
    board_tools, housing_tools = tooling_tables(design_notes, mechanical_readme)
    template = (pathlib.Path(__file__).parent / "page_template.html").read_text(encoding="utf-8")

    def release_link(suffix, label):
        return source_link(BRANCH_PCB, f"{release_path}/{release_file(release, suffix).name}", label)

    links = {
        "DESIGN_NOTES": source_link(BRANCH_PCB, "Product/hardware/design-notes.md", "hardware/design-notes.md"),
        "DESIGN_PY": source_link(BRANCH_PCB, "Product/hardware/kicad/generator/design.py", "kicad/generator/design.py"),
        "RELEASE_README": source_link(BRANCH_PCB, f"{release_path}/README.md", f"hardware/releases/{release_revision}/README.md"),
        "INTERFACE": source_link(BRANCH_INTERFACE, "Product/mechanical/electromechanical-interface.md", "mechanical/electromechanical-interface.md"),
        "MECHANICAL_README": source_link(BRANCH_MECHANICS, "Product/mechanical/README.md", "mechanical/README.md"),
        "FIT_CHECK": source_link(BRANCH_MECHANICS, f"{exports_path}/fit-check.md", f"mechanical/exports/{exports_revision}/fit-check.md"),
        "FIT_CHECK_BOARD": source_link(BRANCH_MECHANICS, f"{exports_path}/fit-check-board.md", f"mechanical/exports/{exports_revision}/fit-check-board.md"),
        "MANIFEST": source_link(BRANCH_MECHANICS, f"{exports_path}/manifest.json", "manifest.json"),
        "ORDERING_LIST": source_link(BRANCH_INTERFACE, "Product/production/ordering-list.md", "production/ordering-list.md"),
        "BOM_CSV": source_link(BRANCH_PCB, f"{release_path}/{bom_path.name}", bom_path.name),
        "CPL_CSV": source_link(BRANCH_PCB, f"{release_path}/{cpl_path.name}", cpl_path.name),
        "GERBER_ZIP": release_link("-gerber.zip", "Gerber + drill ZIP"),
        "ODB_ZIP": release_link("-ODB++.zip", "ODB++ ZIP"),
        "SCHEMATIC_PDF": release_link("-schematic.pdf", "schematic PDF"),
        "ASSEMBLY_TOP_PDF": release_link("-assembly-top.pdf", "assembly drawing top"),
        "ASSEMBLY_BOTTOM_PDF": release_link("-assembly-bottom.pdf", "assembly drawing bottom"),
        "BOARD_STEP": release_link("-board.step.zip", "board STEP ZIP"),
        "JLCPCB_PARTS": source_link(BRANCH_PCB, "Product/hardware/kicad/jlcpcb-parts.json", "kicad/jlcpcb-parts.json"),
        "OVERLAY": source_link(BRANCH_PCB, "Product/firmware/boards/digital_stethoscope_rev_a.overlay", "firmware/boards/digital_stethoscope_rev_a.overlay"),
        "KICAD_PCB": source_link(BRANCH_PCB, "Product/hardware/kicad/DigitalStethoscope.kicad_pcb", "kicad/DigitalStethoscope.kicad_pcb"),
        "GERBER_JOB": source_link(BRANCH_PCB, f"{release_path}/gerber/DigitalStethoscope-job.gbrjob", "gerber/DigitalStethoscope-job.gbrjob"),
        "CHESTPIECE_JSON": source_link(BRANCH_MECHANICS, "Product/mechanical/chestpiece-adapter/chestpiece-parameters.json", "chestpiece-parameters.json"),
        "PARTS_REQUIREMENTS": source_link(BRANCH_INTERFACE, "Product/requirements/chestpiece-and-mechanical-parts.md", "requirements/chestpiece-and-mechanical-parts.md"),
        "REQUIREMENTS_README": source_link(BRANCH_PCB, "Product/requirements/README.md", "requirements/README.md"),
        "MVP_REQUIREMENTS": source_link(BRANCH_PCB, "Development/system/requirements/system-requirements.md", "MVP system-requirements.md"),
        "PRINT_FILES": f'<a href="{REPOSITORY}/tree/{BRANCH_MECHANICS}/{exports_path}/print">exports/{exports_revision}/print</a>',
        "PRINT_PROFILES": f'<a href="{REPOSITORY}/tree/{BRANCH_MECHANICS}/{exports_path}/print/profiles">print/profiles</a>',
        "EXPORTS_URL": f"{REPOSITORY}/tree/{BRANCH_MECHANICS}/{exports_path}",
        "ASSEMBLY_PLAN_URL": ASSEMBLY_PLAN,
        "PART_DATABASE_URL": PART_DATABASE_PROJECT,
        "REPOSITORY": REPOSITORY,
    }
    release_readme = (release / "README.md").read_text(encoding="utf-8")
    order_options = markdown_table_after(release_readme, r"^## Order options")
    not_placed = markdown_table_after(release_readme, r"^## Parts JLCPCB does not place")
    order = cost["order"]
    contributors = ", ".join(f"{name} € {value:.2f}" for name, value in cost["contributors"][:4])
    firmware_present = bool(arguments.firmware_report and arguments.firmware_report.is_file())
    values = {
        "REVISION": REVISION,
        "RELEASE_REVISION": release_revision,
        "EXPORTS_REVISION": exports_revision,
        "HEAD_PCB": checkout_head(arguments.pcb),
        "HEAD_MECHANICS": checkout_head(arguments.mechanics),
        "HEAD_INTERFACE": checkout_head(arguments.interface),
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
        "MATERIALS_TABLE": materials_table(manifest, exports / "print", mass["printed"]),
        "MASS_TABLE": mass["table"],
        "MASS_HANDLE": f"{mass['handle']:.0f}",
        "MASS_HANDLE_BAND": f"{mass['handle_band']:.0f}",
        "MASS_TOTAL": f"{mass['total']:.0f}",
        "MASS_BAND": f"{mass['band']:.0f}",
        "MASS_PRINTED": f"{mass['printed_total']:.1f}",
        "MASS_PCB": f"{mass['pcb']['laminate'] + mass['pcb']['copper'] + mass['pcb']['components'] + hand_weights + 0.3:.1f}",
        "COMPONENTS_TABLE": components_table,
        "DESIGN_PART_COUNT": str(design_part_count),
        "BOM_TABLE": bill["table"],
        "BOM_LINES": str(bill["placed_lines"]),
        "BOM_PARTS": str(bill["placed_parts"]),
        "PLACEMENTS": str(placement_count),
        "COST_SUMMARY": cost["summary"],
        "COST_JLCPCB": cost["jlcpcb"],
        "COST_PARTS": cost["parts"],
        "COST_HAND": cost["hand"],
        "COST_PURCHASES": cost["purchases"],
        "COST_SHIPPING": cost["shipping"],
        "PROTOTYPE_TOTAL": f"{cost['total']:.2f}",
        "PROTOTYPE_ESTIMATE_SHARE": f"{cost['estimate_share']:.2f}",
        "PROTOTYPE_CONTRIBUTORS": contributors,
        "JLCPCB_GROSS": f"{cost['jlcpcb_gross']:.2f}",
        "ECONOMIC_GROSS": f"{cost['economic_gross']:.2f}",
        "PCB_WIDE_DELTA": f"{cost['pcb_wide_delta']:.2f}",
        "EXCHANGE_RATE": f"{cost['rate']:.4f}",
        "EXCHANGE_RATE_DATE": cost["rate_date"],
        "PRICES_READ": prices["read"],
        "JOINTS": str(order["joints"]),
        "UNIQUE_LINES": str(order["unique_lines"]),
        "EXTENDED_LINES": str(order["extended_lines"]),
        "LEADLESS": str(order["leadless"]),
        "ASSEMBLED_BOARDS": str(prototype_cost.ASSEMBLED_BOARDS),
        "FEE_SCHEDULE": html.escape(prototype_cost.FEE_SCHEDULE),
        "CAPABILITIES_SOURCE": html.escape(prototype_cost.CAPABILITIES),
        "FIRMWARE_SECTION": firmware_section(arguments.firmware_report),
        "FIRMWARE_NAV": '<a href="#firmware">9 Firmware</a>' if firmware_present else "",
        "WATERMARK": WATERMARK,
    }
    values.update(links)
    page = template
    for key, value in values.items():
        page = page.replace("{{" + key + "}}", value)
    leftover = re.findall(r"\{\{[A-Z_]+\}\}", page)
    if leftover:
        raise SystemExit(f"unfilled placeholders: {sorted(set(leftover))}")
    page = open_links_in_new_tab(page)
    (arguments.output / "index.html").write_text(page, encoding="utf-8", newline="\n")
    print("wrote", arguments.output / "index.html", f"(release {release_revision}, exports {exports_revision})")
    print(f"one prototype EUR {cost['total']:.2f}; mass {mass['handle']:.1f} +- {mass['handle_band']:.1f} g without, "
          f"{mass['total']:.1f} +- {mass['band']:.1f} g with chestpiece")


if __name__ == "__main__":
    main()
