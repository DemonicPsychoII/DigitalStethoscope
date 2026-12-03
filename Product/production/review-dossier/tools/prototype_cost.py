"""Cost of one fully assembled revision A prototype, itemised.

The JLCPCB part follows the fee schedule and the instant quote named in FEE_SCHEDULE and PCB_QUOTE; the
part prices, minimum quantities and attrition come from the snapshot fetch_prices.py writes; the
direct purchases come from the ordering list prices of 2026-12-01.
"""

import csv
import re

VAT_RATE = 0.19
ASSEMBLED_BOARDS = 2
BARE_BOARDS = 5

FEE_SCHEDULE = ("JLCPCB, \"PCB Assembly Cost: What Does the Price Include?\", last updated 2026-10-22, "
                "https://jlcpcb.com/help/article/pcb-assembly-price, accessed 2026-12-03")
CAPABILITIES = ("JLCPCB, \"PCB Assembly Capabilities\", https://jlcpcb.com/capabilities/pcb-assembly-capabilities, "
                "accessed 2026-12-03")
ORDERING_LIST = "ordering list, shop page read 2026-12-01"

# Instant quote for 5 bare boards: 4 layers, 114.3 × 36 mm, 1.6 mm, FR-4 TG155, ENIG 1 µin, 1 oz / 0.5 oz,
# green, "Remove Mark", flying probe, standard build time. US dollars without VAT.
PCB_QUOTE = [
    ("Engineering fee", 25.00),
    ("Board, 5 pieces", 2.60),
    ("Surface finish ENIG", 17.10),
    ("Material FR-4 TG155", 3.41),
    ("Via covering", 0.00),
    ("Mark on PCB: Remove Mark", 0.00),
]
PCB_QUOTE_WIDE = 51.01  # the same quote at 114.3 × 70 mm, the smallest Standard PCBA board
SHIPPING_QUOTE = ("DHL Express (DDP) to Germany, quoted for 0.19 kg", 23.21)

STANDARD = {
    "setup": 51.12, "stencil": 16.42, "joint": 0.0016, "feeder": 1.53, "confirm_placement": 0.45,
    "packing_base": 0.50, "packing_per_square_centimetre": 0.00003, "minimum_assembly_per_board": 0.48,
}
ECONOMIC = {"setup": 8.18, "stencil": 1.53, "joint": 0.0016, "extended_feeder": 3.07, "confirm_placement": 0.45}
X_RAY_STEPS = [(10, 1.64), (50, 0.82), (200, 0.49), (500, 0.33), (1000, 0.25), (3000, 0.16), (99999, 0.082)]
LEADLESS_FOOTPRINTS = ("WSON", "VSON", "TDFN", "VQFN", "X1SON", "ESP32-S3-WROOM", "ICS-43434")

# Direct purchases for one device: item, supplier, quantity, unit price in euro, "net" or "gross",
# price source, use in the device, estimate note (empty when the price was read from the shop).
PURCHASES = [
    ("Riester duplex® 2.0, stainless-steel chestpiece 13231", "MBS Medizintechnik", 1, 56.27, "net", ORDERING_LIST, "chestpiece", ""),
    ("Jauch LP103450JH+PCM+PTC cell, 1900 mAh", "Endrich", 1, 15.00, "net", "no price published (inquiry)", "cell", "placeholder until Endrich quotes"),
    ("JST PHR-2 housing", "Mouser", 1, 0.089, "gross", ORDERING_LIST + " (Part-DB API)", "cell plug", ""),
    ("JST SPH-002T-P0.5S contact", "Mouser", 2, 0.098, "gross", ORDERING_LIST + " (Part-DB API)", "cell plug", ""),
    ("Bivar PLP2-375 light pipe", "Mouser", 1, 0.613, "gross", ORDERING_LIST + " (Part-DB API)", "status light", ""),
    ("Bivar PLP2-100-D light pipe", "Mouser", 1, 0.702, "gross", ORDERING_LIST + " (Part-DB API)", "charge light", ""),
    ("ISO 7045 M2.5 × 6 A2, pack of 200", "Schraubenhimmel", 1, 4.81, "gross", ORDERING_LIST, "1 cover screw", ""),
    ("ISO 7045 M2.5 × 16 A2, pack of 1000", "Schraubenhimmel", 1, 12.35, "gross", ORDERING_LIST, "5 housing screws", ""),
    ("ISO 7045 M2 × 6 A2, pack of 200", "Schraubenhimmel", 1, 4.72, "gross", ORDERING_LIST, "2 adapter screws", ""),
    ("ruthex RX-M2.5x5.7 inserts, pack of 70", "3DJake", 1, 8.99, "gross", ORDERING_LIST, "6 inserts", ""),
    ("ruthex RX-M2x4 inserts, pack of 70", "3DJake", 1, 8.99, "gross", ORDERING_LIST, "2 inserts", ""),
    ("Bambu PETG Basic Gray, 1 kg", "3DJake", 1, 18.99, "gross", ORDERING_LIST, "housing parts", ""),
    ("Bambu PETG Translucent, 1 kg", "Bambu Lab EU Store", 1, 16.99, "gross", ORDERING_LIST + " (list price)", "button cap", ""),
    ("Bambu TPU 95A HF, 1 kg", "Bambu Lab EU Store", 1, 20.99, "gross", ORDERING_LIST + " (sale price)", "support pad", ""),
    ("Silicone sheet 1.0 mm, 40 Shore A, 1 m²", "Kahmann & Ellerbrock", 1, 46.30, "net", ORDERING_LIST + " (minimum order)", "gasket ring", ""),
    ("Loctite 406, 20 g", "Reichelt", 1, 29.99, "gross", ORDERING_LIST, "pad and gasket bond", ""),
    ("Polyimide tape 18 mm × 33 m", "Reichelt", 1, 28.90, "gross", ORDERING_LIST, "cell pull tab", ""),
    ("Loctite SF 770 primer, 10 g", "RS Components", 1, 69.69, "net", ORDERING_LIST, "gasket primer", ""),
]

# Shipping per shop order in euro including VAT: (supplier, cost, source, estimate note).
SHOP_SHIPPING = [
    ("MBS Medizintechnik", 7.14, "MBS shipping terms, mbs-medizintechnik.com/versand, accessed 2026-12-03 (free from 119 € gross)", ""),
    ("3DJake", 5.79, "3DJake shipping costs, 3djake.de, accessed 2026-12-03 (free from 52.90 €)", ""),
    ("Mouser", 20.00, "Mouser's page refuses automated reads", "estimate"),
    ("Endrich", 9.90, "not published", "estimate"),
    ("Schraubenhimmel", 4.90, "shipping page moved (404)", "estimate"),
    ("Bambu Lab EU Store", 5.99, "shipping page moved (404)", "estimate"),
    ("Kahmann & Ellerbrock", 9.90, "not read", "estimate"),
    ("Reichelt", 5.95, "page answered 503", "estimate"),
    ("RS Components", 5.95, "page moved (404)", "estimate"),
]


def euro(value):
    return f"{value:,.2f}"


def price_for(steps, quantity):
    unit = steps[0][1]
    for start, price in steps:
        if quantity >= start:
            unit = price
    return unit


def x_ray_price(count):
    return next(price for limit, price in X_RAY_STEPS if count <= limit)


def joints_by_reference(kicad_pcb_text):
    joints = {}
    for block in re.split(r"\n\t\(footprint ", kicad_pcb_text)[1:]:
        reference = re.search(r'\(property "Reference" "([^"]+)"', block)
        if reference:
            pads = re.findall(r'\(pad "[^"]*" (smd|thru_hole)', block)
            joints[reference.group(1)] = len(pads)
    return joints


def bom_lines(bom_path):
    with bom_path.open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            code = row["LCSC Part #"].strip()
            if code:
                yield {"comment": row["Comment"], "designators": [item for item in row["Designator"].split(",") if item],
                       "footprint": row["Footprint"], "code": code}


def jlcpcb_order(bom_path, kicad_pcb_text, prices):
    """JLCPCB lines in US dollars without VAT for BARE_BOARDS boards with ASSEMBLED_BOARDS assembled."""
    joints = joints_by_reference(kicad_pcb_text)
    part_rows, parts_total, joint_count, leadless, extended_lines, missing = [], 0.0, 0, 0, 0, []
    lines = list(bom_lines(bom_path))
    for line in lines:
        snapshot = prices["parts"].get(line["code"], {}).get("jlcpcb")
        if not snapshot:
            missing.append(line["code"])
            continue
        per_board = len(line["designators"])
        needed = per_board * ASSEMBLED_BOARDS
        ordered = max(needed + snapshot["attrition"], snapshot["minimum_quantity"], snapshot["minimum_purchase"])
        unit = price_for(snapshot["price_steps"], ordered)
        parts_total += ordered * unit
        joint_count += sum(joints.get(reference, 0) for reference in line["designators"])
        if any(key in line["footprint"] for key in LEADLESS_FOOTPRINTS):
            leadless += per_board
        if snapshot["library_type"] == "Extended":
            extended_lines += 1
        part_rows.append([line["code"], line["comment"], ", ".join(line["designators"]), snapshot["library_type"],
                          str(needed), str(snapshot["attrition"]), str(snapshot["minimum_quantity"]), str(ordered),
                          f"{unit:.4f}", f"{ordered * unit:.2f}"])
    if missing:
        raise SystemExit(f"no price snapshot for {missing}; rerun fetch_prices.py")
    board_area = 11.43 * 3.6
    assembled_joints = joint_count * ASSEMBLED_BOARDS
    x_ray_count = leadless * ASSEMBLED_BOARDS
    smt = assembled_joints * STANDARD["joint"]
    surcharge = max(0.0, STANDARD["minimum_assembly_per_board"] * ASSEMBLED_BOARDS - smt)
    pcb_total = sum(value for _, value in PCB_QUOTE)
    unique_lines = len(lines)
    fees = "fee schedule"
    quote = "instant quote 2026-12-03"
    standard = [
        ("PCB, " + str(BARE_BOARDS) + " bare boards", f"{BARE_BOARDS}", pcb_total, quote),
        ("PCBA setup, double-sided (J3 on the bottom)", "1", STANDARD["setup"], fees),
        ("Stencil, double-sided assembly", "1", STANDARD["stencil"], fees),
        (f"SMT assembly, {joint_count} joints × {ASSEMBLED_BOARDS} boards", f"{assembled_joints} × {STANDARD['joint']}", smt, fees + "; joints from the KiCad pads"),
        ("Single-board assembly surcharge", "", surcharge, fees),
        ("Feeder loading, every unique part (Standard PCBA)", f"{unique_lines} × {STANDARD['feeder']}", unique_lines * STANDARD["feeder"], fees),
        (f"X-ray inspection of leadless parts, {leadless} per board", f"{x_ray_count} × {x_ray_price(x_ray_count)}", x_ray_count * x_ray_price(x_ray_count), fees + "; estimate"),
        ("Confirm parts placement", "1", STANDARD["confirm_placement"], fees),
        ("Packing", f"{STANDARD['packing_base']} + {STANDARD['packing_per_square_centimetre']} × {board_area * ASSEMBLED_BOARDS:.0f} cm²", STANDARD["packing_base"] + STANDARD["packing_per_square_centimetre"] * board_area * ASSEMBLED_BOARDS, fees),
        (f"Parts for {ASSEMBLED_BOARDS} boards, {unique_lines} lines (table below)", "", parts_total, "parts API " + prices["read"]),
        (SHIPPING_QUOTE[0], "1", SHIPPING_QUOTE[1], quote),
    ]
    economic_total = (pcb_total + ECONOMIC["setup"] + ECONOMIC["stencil"] + smt + surcharge
                      + extended_lines * ECONOMIC["extended_feeder"] + x_ray_count * x_ray_price(x_ray_count)
                      + ECONOMIC["confirm_placement"] + parts_total + SHIPPING_QUOTE[1])
    return {"lines": standard, "parts": part_rows, "parts_total": parts_total, "extended_lines": extended_lines,
            "unique_lines": unique_lines, "joints": joint_count, "leadless": leadless,
            "total_usd": sum(value for _, _, value, _ in standard), "economic_total_usd": economic_total}


def purchase_rows():
    rows = []
    for item, supplier, quantity, unit, basis, source, use, estimate in PURCHASES:
        line = quantity * unit
        net = line if basis == "net" else line / (1 + VAT_RATE)
        rows.append({"item": item, "supplier": supplier, "quantity": quantity, "unit": unit, "basis": basis,
                     "line": line, "net": net, "vat": net * VAT_RATE, "gross": net * (1 + VAT_RATE),
                     "source": source, "use": use, "estimate": estimate})
    return rows


def hand_placed_rows(prices):
    rate = prices["exchange_rate"]["usd_per_euro"]
    encoder = prices["parts"]["C116648"]["lcsc"]["price_steps_usd"][0][1] / rate
    switch_gross = 1.82
    return [
        {"item": "E-Switch TL1240RQ (SW1)", "supplier": "Mouser", "quantity": 1, "unit": switch_gross, "basis": "gross",
         "net": switch_gross / (1 + VAT_RATE), "source": ORDERING_LIST + " (Part-DB API)", "estimate": ""},
        {"item": "Alps Alpine EC05E1220401 (E1, E2)", "supplier": "Mouser", "quantity": 2, "unit": encoder, "basis": "net",
         "net": 2 * encoder, "source": f"LCSC C116648, US$ {prices['parts']['C116648']['lcsc']['price_steps_usd'][0][1]:.4f} on {prices['read']}",
         "estimate": "Mouser reports no price; LCSC price used"},
    ]


def html_escape(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def tag(text):
    return f' <span class="tag warn">{html_escape(text)}</span>' if text else ""


def build(bom_path, kicad_pcb_text, prices, table):
    """Return the HTML blocks of the cost section and the headline numbers."""
    rate = prices["exchange_rate"]["usd_per_euro"]
    order = jlcpcb_order(bom_path, kicad_pcb_text, prices)
    jlcpcb_rows = [[html_escape(name), quantity, f"{value:.2f}", f"{value / rate:.2f}", html_escape(source)]
                   for name, quantity, value, source in order["lines"]]
    jlcpcb_net_euro = order["total_usd"] / rate
    jlcpcb_vat = jlcpcb_net_euro * VAT_RATE
    jlcpcb_rows.append(["<b>Sum without VAT</b>", "", f"<b>{order['total_usd']:.2f}</b>", f"<b>{jlcpcb_net_euro:.2f}</b>", ""])
    jlcpcb_rows.append(["Import VAT 19 % on goods and shipping (DDP: JLCPCB collects it at checkout)", "", "",
                        f"{jlcpcb_vat:.2f}", "§ 21 UStG with § 11 UStG: customs value including transport to the EU border"])
    jlcpcb_rows.append(["<b>JLCPCB order, gross</b>", "", "", f"<b>{jlcpcb_net_euro + jlcpcb_vat:.2f}</b>", ""])
    jlcpcb_table = table(["Line", "Quantity × rate", "US$", "€ (net)", "Source"], jlcpcb_rows, "compact cost")

    parts_table = table(["LCSC", "Part", "Designators", "Library", f"Need ({ASSEMBLED_BOARDS} boards)", "Attrition",
                         "Minimum", "Ordered", "US$ each", "US$ line"], order["parts"], "compact cost")

    hand = hand_placed_rows(prices)
    hand_rows = []
    for row in hand:
        line_net = row["net"] if row["basis"] == "net" else row["net"]
        hand_rows.append([html_escape(row["item"]) + tag(row["estimate"]), row["supplier"], str(row["quantity"]),
                          f"{row['unit']:.3f} {row['basis']}", f"{line_net:.2f}", f"{line_net * VAT_RATE:.2f}",
                          f"{line_net * (1 + VAT_RATE):.2f}", html_escape(row["source"])])
    hand_net = sum(row["net"] for row in hand)

    purchases = purchase_rows()
    purchase_table_rows = [[html_escape(row["item"]) + tag(row["estimate"]), html_escape(row["supplier"]), str(row["quantity"]),
                            f"{row['unit']:.3f} {row['basis']}", f"{row['net']:.2f}", f"{row['vat']:.2f}", f"{row['gross']:.2f}",
                            html_escape(row["use"]), html_escape(row["source"])] for row in purchases]
    purchases_net = sum(row["net"] for row in purchases)
    shipping_gross = sum(cost for _, cost, _, _ in SHOP_SHIPPING)
    shipping_rows = [[html_escape(shop), f"{cost / (1 + VAT_RATE):.2f}", f"{cost - cost / (1 + VAT_RATE):.2f}", f"{cost:.2f}",
                      html_escape(source) + tag(note)] for shop, cost, source, note in SHOP_SHIPPING]
    shipping_rows.append(["<b>Sum</b>", f"{shipping_gross / (1 + VAT_RATE):.2f}", f"{shipping_gross - shipping_gross / (1 + VAT_RATE):.2f}",
                          f"<b>{shipping_gross:.2f}</b>", ""])
    hand_table = table(["Part", "Supplier", "Quantity", "Unit €", "Net €", "VAT €", "Gross €", "Price source"], hand_rows, "compact cost")
    purchase_table = table(["Item", "Supplier", "Quantity", "Unit €", "Net €", "VAT €", "Gross €", "Use", "Price source"],
                           purchase_table_rows, "compact cost")
    shipping_table = table(["Shop order", "Net €", "VAT €", "Gross €", "Source"], shipping_rows, "compact cost")

    jlcpcb_gross = jlcpcb_net_euro + jlcpcb_vat
    hand_gross = hand_net * (1 + VAT_RATE)
    purchases_gross = purchases_net * (1 + VAT_RATE)
    total = jlcpcb_gross + hand_gross + purchases_gross + shipping_gross
    estimate_gross = (hand[1]["net"] + PURCHASES[1][3]) * (1 + VAT_RATE) + sum(cost for _, cost, _, note in SHOP_SHIPPING if note)
    summary_rows = [
        ["JLCPCB: 5 bare boards, 2 assembled, parts, shipping", f"{jlcpcb_net_euro:.2f}", f"{jlcpcb_vat:.2f}", f"{jlcpcb_gross:.2f}"],
        ["Hand-placed PCB parts (Mouser)", f"{hand_net:.2f}", f"{hand_net * VAT_RATE:.2f}", f"{hand_gross:.2f}"],
        ["Chestpiece, cell, mechanical parts, consumables, filament", f"{purchases_net:.2f}", f"{purchases_net * VAT_RATE:.2f}", f"{purchases_gross:.2f}"],
        ["Shipping of the shop orders", f"{shipping_gross / (1 + VAT_RATE):.2f}", f"{shipping_gross - shipping_gross / (1 + VAT_RATE):.2f}", f"{shipping_gross:.2f}"],
        ["<b>One prototype</b>", f"<b>{jlcpcb_net_euro + hand_net + purchases_net + shipping_gross / (1 + VAT_RATE):.2f}</b>",
         f"<b>{jlcpcb_vat + (hand_net + purchases_net) * VAT_RATE + shipping_gross - shipping_gross / (1 + VAT_RATE):.2f}</b>", f"<b>{total:.2f}</b>"],
    ]
    summary_table = table(["Block", "Net €", "VAT €", "Gross €"], summary_rows, "compact narrow cost")
    contributors = sorted([
        ("JLCPCB order", jlcpcb_gross),
        ("chestpiece", purchases[0]["gross"]),
        ("SF 770 primer", purchases[-1]["gross"]),
        ("silicone sheet", purchases[14]["gross"]),
        ("shop shipping", shipping_gross),
        ("Loctite 406 and polyimide tape", purchases[15]["gross"] + purchases[16]["gross"]),
        ("filament", purchases[11]["gross"] + purchases[12]["gross"] + purchases[13]["gross"]),
    ], key=lambda item: -item[1])
    return {
        "summary": summary_table, "jlcpcb": jlcpcb_table, "parts": parts_table, "hand": hand_table,
        "purchases": purchase_table, "shipping": shipping_table, "total": total, "estimate_share": estimate_gross,
        "jlcpcb_gross": jlcpcb_gross, "order": order, "rate": rate, "rate_date": prices["exchange_rate"]["date"],
        "economic_gross": order["economic_total_usd"] / rate * (1 + VAT_RATE), "pcb_wide_delta": PCB_QUOTE_WIDE - sum(v for _, v in PCB_QUOTE),
        "contributors": contributors, "purchases_list": purchases,
    }
