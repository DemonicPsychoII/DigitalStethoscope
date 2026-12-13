"""Builds the files the assembly plan page loads, and the single-file page.

- models/assembly-rev-B.js: models/parts.json and models/assembly-rev-B.glb as a classic script.
- vendor/three-0.170.0/modules.js: the vendored three.js modules as a classic script.
- dist/index.html: index.html with plan-data.js and both scripts inlined.

Before it writes them, it checks that every quantity of the page's bill of materials equals the quantity of its
row in the ordering list; the page's totals come from bomTotals of plan-data.js, run with Node.js.

index.html opens from a plain folder copy as file://, without a server or network: a browser runs classic
scripts from file:// but neither fetches files nor loads module files there.
"""

from __future__ import annotations

import base64
import json
import re
import subprocess
import sys
from pathlib import Path

DIRECTORY = Path(__file__).resolve().parent
THREE = DIRECTORY / "vendor" / "three-0.170.0"
# Import map name and vendored file of each module the page imports.
THREE_MODULES = {
    "three": "three.module.min.js",
    "three/addons/controls/OrbitControls.js": "OrbitControls.js",
    "three/addons/loaders/GLTFLoader.js": "GLTFLoader.js",
    "three/addons/utils/BufferGeometryUtils.js": "BufferGeometryUtils.js",
}
RELATIVE_IMPORT = ("'../utils/BufferGeometryUtils.js'", "'three/addons/utils/BufferGeometryUtils.js'")
PLAN_SCRIPT = '<script src="plan-data.js" data-inline="plan"></script>'
MODEL_SCRIPT = '<script src="models/assembly-rev-B.js" data-inline="model"></script>'
THREE_SCRIPT = '<script src="vendor/three-0.170.0/modules.js" data-inline="three"></script>'
ORDERING_LIST = DIRECTORY.parent / "ordering-list.md"
# Prints the page's bill-of-materials totals and the catalogue, computed as the page computes them.
TOTALS_SCRIPT = """
const fs = require("fs");
const window = {};
new Function("window", fs.readFileSync(process.argv[1], "utf8"))(window);
const plan = window.ASSEMBLY_PLAN;
const totals = Object.fromEntries([...plan.bomTotals(plan.STEPS, plan.BOM)].map(([key, entry]) => [key, entry.quantity]));
process.stdout.write(JSON.stringify({ totals, catalogue: plan.BOM }));
"""


def script_literal(value) -> str:
    """JSON for a script: no "</" that would end the script element in an inlined page."""
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/")


def three_modules() -> str:
    sources = {}
    for name, file_name in THREE_MODULES.items():
        source = (THREE / file_name).read_text(encoding="utf-8")
        if file_name == "GLTFLoader.js":
            if RELATIVE_IMPORT[0] not in source:
                raise SystemExit(f"{file_name} lacks the import {RELATIVE_IMPORT[0]}")
            source = source.replace(*RELATIVE_IMPORT)
        sources[name] = source
    return f"window.THREE_MODULES = {script_literal(sources)};\n"


def model_script() -> str:
    parts = json.loads((DIRECTORY / "models" / "parts.json").read_text(encoding="utf-8"))
    model = base64.b64encode((DIRECTORY / "models" / "assembly-rev-B.glb").read_bytes()).decode("ascii")
    return f"window.ASSEMBLY_MODEL = {script_literal({'parts': parts, 'glbBase64': model})};\n"


def ordering_rows() -> list[dict[str, str]]:
    """The rows of the ordering list's tables: MPN, per device and buy cells."""
    rows, header = [], None
    for line in ORDERING_LIST.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            header = None
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if header is None:
            header = cells
        elif not set(cells[0]) <= set("-: "):
            rows.append(dict(zip(header, cells)))
    return [row for row in rows if "MPN" in row]


def check_bill_of_materials() -> int:
    """Every total of the page's bill of materials equals the quantity of its ordering-list row."""
    result = subprocess.run(["node", "-e", TOTALS_SCRIPT, str(DIRECTORY / "plan-data.js")], capture_output=True, text=True, encoding="utf-8")
    if result.returncode:
        raise SystemExit(f"bill of materials: {result.stderr.strip()}")
    data = json.loads(result.stdout)
    rows, failures, checked = ordering_rows(), [], 0
    for key, total in data["totals"].items():
        item = data["catalogue"][key]
        if item.get("printed") or item.get("source"):
            continue
        order = item.get("order")
        if not order:
            failures.append(f"{key}: no ordering-list row")
            continue
        matching = [row for row in rows if order["row"] in row["MPN"]]
        if len(matching) != 1:
            failures.append(f"{key}: {len(matching)} ordering-list rows contain {order['row']!r}")
            continue
        cell = matching[0]["Per device" if order["quantity"] == "per device" else "Buy"]
        number = re.match(r"\d+", cell)
        if not number or int(number.group()) != total:
            failures.append(f"{key}: page {total}, ordering list {order['quantity']} {cell!r}")
        checked += 1
    if failures:
        raise SystemExit("bill of materials differs from the ordering list:\n  " + "\n  ".join(failures))
    print(f"bill of materials: {checked} totals equal the ordering list")
    return checked


def write(path: Path, text: str) -> None:
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(text.encode("utf-8"))
    print(f"{path} {path.stat().st_size / 1e6:.2f} MB")


def main() -> int:
    page = (DIRECTORY / "index.html").read_text(encoding="utf-8")
    for script in (PLAN_SCRIPT, MODEL_SCRIPT, THREE_SCRIPT):
        if script not in page:
            raise SystemExit(f"index.html lacks {script}")
    check_bill_of_materials()
    modules, model = three_modules(), model_script()
    write(THREE / "modules.js", modules)
    write(DIRECTORY / "models" / "assembly-rev-B.js", model)
    plan = (DIRECTORY / "plan-data.js").read_text(encoding="utf-8")
    page = page.replace(PLAN_SCRIPT, f"<script>\n{plan}\n</script>")
    page = page.replace(MODEL_SCRIPT, f"<script>{model}</script>")
    page = page.replace(THREE_SCRIPT, f"<script>{modules}</script>")
    write(DIRECTORY / "dist" / "index.html", page)
    return 0


if __name__ == "__main__":
    sys.exit(main())
