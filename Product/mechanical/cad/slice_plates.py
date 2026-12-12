"""Slices the print plates of revision B with the Bambu Studio command line.

Resolves the Bambu Studio system profiles named in export.PLATES into complete settings files,
applies the overrides below, writes them next to the sliced files so the job can be repeated,
and slices each plate into a .gcode.3mf for the Bambu Lab P1S with a 0.4 mm nozzle.

    python slice_plates.py
    python slice_plates.py --bambu-studio "C:/Program Files/Bambu Studio/bambu-studio.exe"
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import export

DEFAULT_BAMBU_STUDIO = Path("C:/Program Files/Bambu Studio/bambu-studio.exe")
MACHINE_PROFILE = "Bambu Lab P1S 0.4 nozzle"

# Designed supports are part of the models; the slicer adds none. Elephant-foot compensation keeps
# the first layer to size at the plate faces; thick bridges carry the thumb dish and the ceilings of the cutoff pocket.
PROCESS_OVERRIDES = {
    "enable_support": "0",
    "elefant_foot_compensation": "0.15",
    "thick_bridges": "1",
    "brim_type": "no_brim",
    "curr_bed_type": "Textured PEI Plate",  # the plate on the printer
}
PLATE_PROCESS_OVERRIDES = {
    "plate-2-small-parts": {"brim_type": "outer_only", "brim_width": "3"},
}
# Bambu's PETG Basic profile runs the overhang fan at 50 %; the bridged recesses and ceilings of the
# housing are designed for full overhang cooling.
FILAMENT_OVERRIDES = {
    "Bambu PETG Basic @BBL X1C": {"overhang_fan_speed": ["100"]},
}


def profile_index(profile_root: Path) -> dict[tuple[str, str], Path]:
    index = {}
    for kind in ("machine", "process", "filament"):
        for path in (profile_root / kind).rglob("*.json"):
            try:
                name = json.loads(path.read_text(encoding="utf-8")).get("name")
            except (json.JSONDecodeError, UnicodeDecodeError):
                continue
            if name:
                index[(kind, name)] = path
    return index


def resolve(index: dict[tuple[str, str], Path], kind: str, name: str) -> dict:
    """Merges a system profile with every profile it inherits from."""
    data = json.loads(index[(kind, name)].read_text(encoding="utf-8"))
    parent_name = data.get("inherits")
    merged = resolve(index, kind, parent_name) if parent_name else {}
    merged.update(data)
    merged.pop("inherits", None)
    return merged


def write_profile(path: Path, data: dict, name: str, system_name: str | None = None) -> Path:
    """Writes a complete profile; a user profile names the system profile it derives from, which
    Bambu Studio uses for its printer compatibility check."""
    data = dict(data)
    data["name"] = name
    if system_name is None:
        data["from"] = "system"
    else:
        data["from"] = "User"
        data["inherits"] = system_name
        data["is_custom_defined"] = "0"
    path.write_text(json.dumps(data, indent=4, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--bambu-studio", type=Path, default=DEFAULT_BAMBU_STUDIO)
    parser.add_argument("--exports", type=Path, default=export.DEFAULT_OUTPUT)
    arguments = parser.parse_args()

    profile_root = arguments.bambu_studio.parent / "resources" / "profiles" / "BBL"
    index = profile_index(profile_root)
    print_folder = arguments.exports / "print"
    profile_folder = print_folder / "profiles"
    profile_folder.mkdir(parents=True, exist_ok=True)

    machine = resolve(index, "machine", MACHINE_PROFILE)
    machine_path = write_profile(profile_folder / "machine_P1S-0.4.json", machine, MACHINE_PROFILE)

    failures = 0
    for plate in export.PLATES:
        process = resolve(index, "process", plate.process_profile)
        process.update(PROCESS_OVERRIDES)
        process.update(PLATE_PROCESS_OVERRIDES.get(plate.name, {}))
        process_path = write_profile(profile_folder / f"process_{plate.name}.json", process, f"{plate.process_profile} ({plate.name})", plate.process_profile)
        filament = resolve(index, "filament", plate.filament_profile)
        filament.update(FILAMENT_OVERRIDES.get(plate.filament_profile, {}))
        filament_path = write_profile(profile_folder / f"filament_{plate.name}.json", filament, f"{plate.filament_profile} ({plate.name})", plate.filament_profile)

        model = arguments.exports / "plates" / f"{plate.name}.3mf"
        output = print_folder / f"{plate.name}.gcode.3mf"
        command = [
            str(arguments.bambu_studio),
            "--arrange", "1",
            "--orient", "0",
            "--load-settings", f"{machine_path};{process_path}",
            "--load-filaments", str(filament_path),
            "--slice", "0",
            "--export-3mf", str(output),
            str(model),
        ]
        print(" ".join(f'"{part}"' if " " in part else part for part in command), flush=True)
        # Bambu Studio writes result.json into the working directory
        result = subprocess.run(command, capture_output=True, text=True, timeout=900, cwd=tempfile.gettempdir())
        if result.returncode != 0 or not output.exists():
            failures += 1
            print(f"FAILED {plate.name}: exit {result.returncode}\n{result.stdout[-2000:]}\n{result.stderr[-2000:]}", flush=True)
        else:
            print(f"sliced {plate.name} -> {output.name} ({output.stat().st_size // 1024} KiB)", flush=True)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
