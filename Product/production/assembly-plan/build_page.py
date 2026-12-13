"""Builds the files the assembly plan page loads, and the single-file page.

- models/assembly-rev-B.js: models/parts.json and models/assembly-rev-B.glb as a classic script.
- vendor/three-0.170.0/modules.js: the vendored three.js modules as a classic script.
- dist/index.html: index.html with plan-data.js and both scripts inlined.

index.html opens from a plain folder copy as file://, without a server or network: a browser runs classic
scripts from file:// but neither fetches files nor loads module files there.
"""

from __future__ import annotations

import base64
import json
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


def write(path: Path, text: str) -> None:
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(text.encode("utf-8"))
    print(f"{path} {path.stat().st_size / 1e6:.2f} MB")


def main() -> int:
    page = (DIRECTORY / "index.html").read_text(encoding="utf-8")
    for script in (PLAN_SCRIPT, MODEL_SCRIPT, THREE_SCRIPT):
        if script not in page:
            raise SystemExit(f"index.html lacks {script}")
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
