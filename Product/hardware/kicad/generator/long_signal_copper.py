"""Lays the long signals that cross the board on In2 (L3) as fixed copper before the autorouter runs.

Run with KiCad's Python after route_usb_pair.py:  "<KiCad 9>/bin/python.exe" long_signal_copper.py
The script routes the nets of design.LONG_SIGNALS with repair_routes.py on F.Cu, In2.Cu and B.Cu while
temporary guards forbid tracks on the outer layers over the middle of the board (GUARD_U), so that each
net crosses it on In2 (L3), 0.116 mm above the ground plane on In3 (L4). The In2 keep-outs of
board.py keep these tracks away from the converter, the DAC and the microphone block. The guards are
removed afterwards and the copper of the long signals is locked.
"""

from __future__ import annotations

import json
import pathlib
import subprocess
import sys

import pcbnew

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import board as board_builder  # noqa: E402

GUARD_U = (61.0, 88.0)  # between the DAC, the expander and the microphone block on one side and the module
GUARD_NAME = "temporary long-signal guard"
JOB = HERE / "repairs" / "30-long-signals.json"  # written from design.LONG_SIGNALS


def remove_named_zones(path: pathlib.Path, name: str) -> int:
    """Deletes the zone blocks with the given name from the board file."""
    text = path.read_text(encoding="utf-8")
    removed = 0
    while True:
        marker = text.find(f'(name "{name}")')
        if marker < 0:
            return removed
        start = text.rfind("(zone", 0, marker)
        depth = 0
        for index in range(start, len(text)):
            if text[index] == "(":
                depth += 1
            elif text[index] == ")":
                depth -= 1
                if depth == 0:
                    end = index + 1
                    break
        line_start = text.rfind("\n", 0, start) + 1
        text = text[:line_start] + text[end:].lstrip(" \t").lstrip("\r\n")
        path.write_text(text, encoding="utf-8")
        removed += 1


def main() -> None:
    board_file = board_builder.BOARD_FILE
    board = pcbnew.LoadBoard(str(board_file))
    u0, u1 = GUARD_U
    board_builder.rule_area(board, GUARD_NAME, [(u0, -1), (u1, -1), (u1, board_builder.design.BOARD_WIDTH + 1),
                                                (u0, board_builder.design.BOARD_WIDTH + 1)],
                            [pcbnew.F_Cu, pcbnew.B_Cu], tracks=True, vias=False, footprints=False, pour=False)
    pcbnew.SaveBoard(str(board_file), board)
    del board
    JOB.write_text(json.dumps([{"nets": list(board_builder.design.LONG_SIGNALS), "layers": ["F.Cu", "In2.Cu", "B.Cu"]}],
                              indent=1) + "\n", encoding="utf-8")
    kicad_python = sys.executable
    subprocess.run([kicad_python, str(HERE / "repair_routes.py"), str(board_file), str(JOB)], check=False)
    print(f"{remove_named_zones(board_file, GUARD_NAME)} guards removed")
    board = pcbnew.LoadBoard(str(board_file))
    nets = set(board_builder.design.LONG_SIGNALS)
    locked = 0
    for item in board.GetTracks():
        if item.GetNetname() in nets:
            item.SetLocked(True)
            locked += 1
    pcbnew.SaveBoard(str(board_file), board)
    print(f"{locked} long-signal tracks and vias locked")
    job = json.loads(JOB.read_text(encoding="utf-8"))
    print("long signals:", ", ".join(job[0]["nets"]))


if __name__ == "__main__":
    main()
