"""Snapshot the part prices and weights the prototype cost and mass tables use.

    python fetch_prices.py --pcb <pcb-rev-a checkout> --output prototype-prices.json

For every LCSC number of the JLCPCB BOM and of the hand-placed parts it stores the JLCPCB price
steps, the minimum quantity (leastPatchNumber), the attrition (lossNumber) and the minimum
purchase from the JLCPCB parts API, the catalogue weight from LCSC, and the ECB reference rate
of the US dollar. build_page.py reads the snapshot, so a page build needs no network.
"""

import argparse
import csv
import datetime
import json
import pathlib
import time
import urllib.request

JLCPCB_SEARCH = "https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList"
LCSC_DETAIL = "https://wmsc.lcsc.com/ftps/wm/product/detail?productCode={code}"
ECB_RATE = "https://data-api.ecb.europa.eu/service/data/EXR/D.USD.EUR.SP00.A?lastNObservations=1&format=csvdata"
HAND_PLACED = {"C116648": "EC05E1220401", "C6881018": "TL1240RQ"}
HEADERS = {"User-Agent": "Mozilla/5.0"}


def read_json(request):
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.load(response)
        except OSError:
            time.sleep(5 * (attempt + 1))
    raise SystemExit(f"request failed: {getattr(request, 'full_url', request)}")


def jlcpcb_part(code):
    body = json.dumps({"keyword": code, "currentPage": 1, "pageSize": 10}).encode()
    request = urllib.request.Request(JLCPCB_SEARCH, data=body, headers={**HEADERS, "Content-Type": "application/json"})
    hits = read_json(request)["data"]["componentPageInfo"]["list"] or []
    match = next((hit for hit in hits if hit.get("componentCode") == code), None)
    if match is None:
        return None
    return {
        "model": match.get("componentModelEn"),
        "library_type": {"base": "Basic", "expand": "Extended"}.get(match.get("componentLibraryType"), match.get("componentLibraryType")),
        "stock": int(match.get("stockCount") or 0),
        "price_steps": [[step["startNumber"], step["productPrice"]] for step in match.get("componentPrices") or []],
        "minimum_quantity": int(match.get("leastPatchNumber") or 0),
        "attrition": int(match.get("lossNumber") or 0),
        "minimum_purchase": int(match.get("minPurchaseNum") or 1),
    }


def lcsc_part(code):
    result = read_json(urllib.request.Request(LCSC_DETAIL.format(code=code), headers=HEADERS)).get("result") or {}
    steps = [[step["ladder"], step["usdPrice"]] for step in result.get("productPriceList") or []]
    return {"weight_grams": round(1000 * result["productWeight"], 4) if result.get("productWeight") else None,
            "price_steps_usd": steps}


def ecb_rate():
    with urllib.request.urlopen(urllib.request.Request(ECB_RATE, headers=HEADERS), timeout=30) as response:
        rows = list(csv.DictReader(response.read().decode().splitlines()))
    return {"date": rows[-1]["TIME_PERIOD"], "usd_per_euro": float(rows[-1]["OBS_VALUE"])}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pcb", required=True, type=pathlib.Path, help="checkout of product/pcb-rev-a")
    parser.add_argument("--output", required=True, type=pathlib.Path)
    arguments = parser.parse_args()
    bom = arguments.pcb / "Product/hardware/releases/rev-A/DigitalStethoscope-revA-BOM-JLCPCB.csv"
    with bom.open(encoding="utf-8") as handle:
        codes = [row["LCSC Part #"].strip() for row in csv.DictReader(handle) if row["LCSC Part #"].strip()]
    parts = {}
    for code in codes + list(HAND_PLACED):
        parts[code] = {"jlcpcb": jlcpcb_part(code), "lcsc": lcsc_part(code)}
        time.sleep(0.3)
    snapshot = {"read": datetime.date.today().isoformat(), "exchange_rate": ecb_rate(), "parts": parts}
    arguments.output.write_text(json.dumps(snapshot, indent=1) + "\n", encoding="utf-8")
    print(f"{len(parts)} parts written to {arguments.output}")


if __name__ == "__main__":
    main()
