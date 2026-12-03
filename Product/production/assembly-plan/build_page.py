"""Builds the self-contained assembly plan page: index.html with plan-data.js, models/parts.json and
models/assembly-rev-A.glb inlined, written to dist/index.html. three.js loads from a pinned CDN URL.
"""

from __future__ import annotations

import base64
import json
import sys
from pathlib import Path

DIRECTORY = Path(__file__).resolve().parent
PLAN_PLACEHOLDER = '<script src="plan-data.js" data-inline="plan"></script>'
MODEL_PLACEHOLDER = '<script data-inline="model"></script>'


def main() -> int:
    page = (DIRECTORY / "index.html").read_text(encoding="utf-8")
    plan = (DIRECTORY / "plan-data.js").read_text(encoding="utf-8")
    parts = json.loads((DIRECTORY / "models" / "parts.json").read_text(encoding="utf-8"))
    model = base64.b64encode((DIRECTORY / "models" / "assembly-rev-A.glb").read_bytes()).decode("ascii")
    for placeholder in (PLAN_PLACEHOLDER, MODEL_PLACEHOLDER):
        if placeholder not in page:
            raise SystemExit(f"index.html lacks {placeholder}")
    inline_model = json.dumps({"parts": parts, "glbBase64": model}, separators=(",", ":"))
    page = page.replace(PLAN_PLACEHOLDER, f"<script>\n{plan}\n</script>")
    page = page.replace(MODEL_PLACEHOLDER, f"<script>window.ASSEMBLY_MODEL = {inline_model};</script>")
    output = DIRECTORY / "dist" / "index.html"
    output.parent.mkdir(exist_ok=True)
    output.write_text(page, encoding="utf-8")
    print(f"{output} {output.stat().st_size / 1e6:.2f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
