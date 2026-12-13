"""Lays the nets the autorouter leaves open as fixed copper before it runs.

Run with KiCad's Python, with a job file of repairs/:
    "<KiCad 9>/bin/python.exe" hard_net_copper.py repairs/31-hard-nets.json      # after route_usb_pair.py
    "<KiCad 9>/bin/python.exe" hard_net_copper.py repairs/32-hard-signals.json   # after long_signal_return_vias.py
These nets sit in dense clusters (charger U3, fuel gauge U4, DAC U7, the microphone's 1.8 V island) or
cross them; once the autorouter has filled the space around the clusters, they find no path.
repair_routes.py lays them in the order of the job file while the board holds only copper laid by
construction. The first file holds the charger's supply connections, whose 0.4 mm pitch at U3 leaves no
room for two full-width tracks; it runs before the long signals. The second holds the 1.8 V supplies of
the DAC and the microphone, the ground vias of the clusters, the left headphone driver on F.Cu and the
signals; it runs after the long signals have left the DAC cluster.
The copper of these nets is locked afterwards.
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


def main() -> None:
    job_file = pathlib.Path(sys.argv[1]).resolve()
    board_file = board_builder.BOARD_FILE
    subprocess.run([sys.executable, str(HERE / "repair_routes.py"), str(board_file), str(job_file)], check=False)
    jobs = json.loads(job_file.read_text(encoding="utf-8"))
    nets = {net for job in jobs for net in job["nets"]}
    board = pcbnew.LoadBoard(str(board_file))
    locked = 0
    for item in board.GetTracks():
        if item.GetNetname() in nets and not item.IsLocked():
            item.SetLocked(True)
            locked += 1
    pcbnew.SaveBoard(str(board_file), board)
    print(f"{locked} tracks and vias of the hard nets locked")


if __name__ == "__main__":
    main()
