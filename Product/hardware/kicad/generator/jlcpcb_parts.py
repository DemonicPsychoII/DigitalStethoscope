"""Checks every LCSC number of design.py against the JLCPCB parts library and stores the result.

Run with any Python 3:  python jlcpcb_parts.py
Writes ../jlcpcb-parts.json: per LCSC number the manufacturer part JLCPCB lists, its library type
(Basic or Extended), the stock and the quantity one board needs. release.py takes the library type
for the BOM from this file. The script exits with an error if a number is unknown, belongs to a
different manufacturer part, or has less stock than one board needs.
"""

from __future__ import annotations

import datetime
import json
import pathlib
import sys
import time
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import design  # noqa: E402

SEARCH_URL = "https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList"
OUTPUT = pathlib.Path(__file__).resolve().parent.parent / "jlcpcb-parts.json"
LIBRARY_TYPES = {"base": "Basic", "expand": "Extended"}


def search(keyword: str) -> list[dict]:
    body = json.dumps({"keyword": keyword, "currentPage": 1, "pageSize": 10}).encode()
    request = urllib.request.Request(SEARCH_URL, data=body,
                                     headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.load(response)["data"]["componentPageInfo"]["list"] or []
        except OSError:
            time.sleep(5 * (attempt + 1))
    raise SystemExit(f"JLCPCB parts search failed for {keyword}")


def normalised(text: str) -> str:
    return "".join(character for character in text.upper() if character.isalnum())


def main() -> int:
    needed: dict[str, dict] = {}
    for item in design.PARTS:
        if not item.lcsc:
            continue
        entry = needed.setdefault(item.lcsc, {"manufacturer_part": item.manufacturer_part, "assembly": item.assembly,
                                              "references": []})
        entry["references"].append(item.reference)
    results = {}
    problems = []
    for code, entry in sorted(needed.items()):
        match = next((part for part in search(code) if part.get("componentCode") == code), None)
        quantity = len(entry["references"])
        placed = entry["assembly"] in (design.SMT, design.THROUGH_HOLE)
        if match is None:
            if placed:
                problems.append(f"{code} ({entry['manufacturer_part']}): not in the JLCPCB library")
            results[code] = {**entry, "quantity": quantity, "found": False}
            continue
        model = match.get("componentModelEn", "")
        stock = int(match.get("stockCount") or 0)
        result = {**entry, "quantity": quantity, "found": True, "jlcpcb_model": model,
                  "library_type": LIBRARY_TYPES.get(match.get("componentLibraryType"), match.get("componentLibraryType")),
                  "stock": stock, "manufacturer": match.get("componentBrandEn", "")}
        results[code] = result
        if normalised(entry["manufacturer_part"]).find(normalised(model)) < 0 and normalised(model).find(normalised(entry["manufacturer_part"])) < 0:
            problems.append(f"{code}: JLCPCB lists {model}, design.py names {entry['manufacturer_part']}")
        if placed and stock < quantity:
            problems.append(f"{code} ({model}): stock {stock} below the {quantity} one board needs")
    OUTPUT.write_text(json.dumps({"checked": datetime.date.today().isoformat(), "parts": results}, indent=2) + "\n",
                      encoding="utf-8")
    for problem in problems:
        print("PROBLEM", problem)
    print(f"{len(results)} LCSC numbers checked, {len(problems)} problems; written {OUTPUT}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
