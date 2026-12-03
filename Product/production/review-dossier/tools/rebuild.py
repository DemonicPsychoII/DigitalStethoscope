"""Rebuild the review dossier from the current heads of its source branches.

    python tools/rebuild.py [--prices] [--images] [--sources <directory>]

Fetches the source branches, puts each into a detached worktree under --sources (default: the
temporary directory), and runs build_page.py. --prices refreshes tools/prototype-prices.json from
the JLCPCB, LCSC and ECB services first; --images regenerates the board renders, the schematic
sheets and the housing renders. A branch that does not exist yet, such as the firmware report
branch, is skipped.
"""

import argparse
import os
import pathlib
import subprocess
import sys
import tempfile

TOOLS = pathlib.Path(__file__).resolve().parent
DOSSIER = TOOLS.parent
REPOSITORY_ROOT = DOSSIER.parents[2]
SOURCES = {
    "pcb": "product/pcb-rev-a",
    "mechanics": "product/mechanics-rev-a",
    "interface": "product/electromechanical-interface",
    "product": "epic/product",
    "firmware": "product/firmware-rev-a-build",
}
FIRMWARE_REPORT = "Product/production/review-dossier/answers/firmware-power-audio.md"
KICAD_CLI = pathlib.Path(os.environ.get("KICAD_CLI", pathlib.Path.home() / "AppData/Local/Programs/KiCad/9.0/bin/kicad-cli.exe"))
RENDER_PYTHON = pathlib.Path(os.environ.get("RENDER_PYTHON", pathlib.Path.home() / "venvs/build123d/Scripts/python.exe"))


def git(*arguments, check=True):
    return subprocess.run(["git", "-C", str(REPOSITORY_ROOT), *arguments], capture_output=True, text=True, check=check)


def checkout(name, branch, sources):
    if git("rev-parse", "--verify", "--quiet", f"origin/{branch}", check=False).returncode != 0:
        print(f"skip {name}: origin/{branch} does not exist")
        return None
    directory = sources / name
    if (directory / ".git").exists():
        subprocess.run(["git", "-C", str(directory), "checkout", "--quiet", "--detach", f"origin/{branch}"], check=True)
    else:
        git("worktree", "add", "--detach", "--force", str(directory), f"origin/{branch}")
    head = subprocess.run(["git", "-C", str(directory), "rev-parse", "--short=8", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    print(f"{name}: origin/{branch} at {head}")
    return directory


def run(*command):
    print("+", " ".join(str(part) for part in command))
    subprocess.run([str(part) for part in command], check=True)


def regenerate_images(pcb, mechanics, product):
    from PIL import Image

    kicad = pcb / "Product/hardware/kicad"
    run(KICAD_CLI, "sch", "export", "svg", "-o", DOSSIER / "img/schematic", kicad / "DigitalStethoscope.kicad_sch")
    board = kicad / "DigitalStethoscope.kicad_pcb"
    renders = {
        "pcb-top": ["--side", "top", "--width", "2400", "--height", "820", "--zoom", "3.0"],
        "pcb-bottom": ["--side", "bottom", "--width", "2400", "--height", "820", "--zoom", "3.0"],
        "pcb-3d": ["--side", "top", "--rotate", "-45,0,25", "--perspective", "--zoom", "1.5", "--width", "2400", "--height", "1300"],
    }
    with tempfile.TemporaryDirectory() as scratch:
        for name, options in renders.items():
            png = pathlib.Path(scratch) / f"{name}.png"
            run(KICAD_CLI, "pcb", "render", *options, "--quality", "high", "--background", "transparent", "-o", png, board)
            Image.open(png).save(DOSSIER / f"img/pcb/{name}.webp", quality=88)
    models = product / "Product/production/assembly-plan/models"
    glb = next(path for path in (models / "assembly-rev-B.glb", models / "assembly-rev-A.glb") if path.is_file())
    run(RENDER_PYTHON, TOOLS / "render_models.py", "--mechanical", mechanics / "Product/mechanical", "--assembly-glb", glb,
        "--output", DOSSIER / "img/render")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sources", type=pathlib.Path, default=pathlib.Path(tempfile.gettempdir()) / "review-dossier-sources")
    parser.add_argument("--prices", action="store_true", help="refresh tools/prototype-prices.json first")
    parser.add_argument("--images", action="store_true", help="regenerate the board, schematic and housing images")
    arguments = parser.parse_args()
    arguments.sources.mkdir(parents=True, exist_ok=True)
    git("fetch", "--quiet", "origin")
    checkouts = {name: checkout(name, branch, arguments.sources) for name, branch in SOURCES.items()}
    for name in ("pcb", "mechanics", "interface"):
        if checkouts[name] is None:
            raise SystemExit(f"origin/{SOURCES[name]} is required")
    if arguments.prices:
        run(sys.executable, TOOLS / "fetch_prices.py", "--pcb", checkouts["pcb"], "--output", TOOLS / "prototype-prices.json")
    if arguments.images:
        regenerate_images(checkouts["pcb"], checkouts["mechanics"], checkouts["product"])
    command = [sys.executable, TOOLS / "build_page.py", "--pcb", checkouts["pcb"], "--mechanics", checkouts["mechanics"],
               "--interface", checkouts["interface"], "--output", DOSSIER]
    if checkouts["firmware"] is not None and (checkouts["firmware"] / FIRMWARE_REPORT).is_file():
        command += ["--firmware-report", checkouts["firmware"] / FIRMWARE_REPORT]
    run(*command)


if __name__ == "__main__":
    main()
