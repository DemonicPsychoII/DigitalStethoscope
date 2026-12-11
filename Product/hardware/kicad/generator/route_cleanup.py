"""Removes redundant copper the autorouter leaves after route.py import.

Run with KiCad's Python after route.py import:  "<KiCad 9>/bin/python.exe" route_cleanup.py

- A track that duplicates another track of its net on the same layer, with the same ends and width, is
  deleted.
- An unlocked track of a Supply net narrower than 0.5 mm that is not a neck-down (shorter than 1 mm and
  ending on a pad, plane_checks.py) is deleted when its net keeps the same copper islands without it:
  Freerouting narrows a Supply track where it squeezes a second path between fine-pitch pins next to one
  that is already there.
"""

from __future__ import annotations

import pathlib
import sys

import pcbnew

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import board as board_builder  # noqa: E402
import plane_checks  # noqa: E402
import repair_routes  # noqa: E402


def main() -> None:
    board_file = board_builder.BOARD_FILE
    board = pcbnew.LoadBoard(str(board_file))
    seen = set()
    duplicates = set()
    for track in board.GetTracks():
        if repair_routes.is_via(track):
            key = ("via", track.GetNetCode(), track.GetPosition().x, track.GetPosition().y)
        else:
            ends = tuple(sorted([(track.GetStart().x, track.GetStart().y), (track.GetEnd().x, track.GetEnd().y)]))
            key = ("track", track.GetNetCode(), track.GetLayer(), ends, track.GetWidth())
        if key in seen:
            duplicates.add(track.m_Uuid.AsString())
        else:
            seen.add(key)
    pads = plane_checks.pad_points(board)
    wide_nets = set(board_builder.NET_CLASS_PATTERNS["Supply"])
    narrow = []
    for track in board.GetTracks():
        if repair_routes.is_via(track) or track.IsLocked() or track.GetNetname() not in wide_nets:
            continue
        if pcbnew.ToMM(track.GetWidth()) >= plane_checks.WIDE_MINIMUM - 1e-6:
            continue
        if pcbnew.ToMM(track.GetLength()) < plane_checks.NECK_LIMIT and plane_checks.ends_on_pad(track, pads[track.GetNetname()]):
            continue
        narrow.append(track)
    removed = set()
    for track in narrow:
        code = track.GetNetCode()
        baseline = len(repair_routes.islands(board, code, track.GetNetname() in repair_routes.PLANE_LAYERS,
                                             duplicates | removed))
        candidate = removed | duplicates | {track.m_Uuid.AsString()}
        if len(repair_routes.islands(board, code, track.GetNetname() in repair_routes.PLANE_LAYERS, candidate)) <= baseline:
            removed.add(track.m_Uuid.AsString())
        else:
            start = track.GetStart()
            print(f"kept {track.GetNetname()} {pcbnew.ToMM(track.GetWidth()):.2f} mm at "
                  f"({pcbnew.ToMM(start.x) - board_builder.ORIGIN_X:.2f}, {board_builder.ORIGIN_Y - pcbnew.ToMM(start.y):.2f}): it carries a connection")
    del board
    count = repair_routes.remove_by_uuid(board_file, duplicates | removed)
    print(f"{len(duplicates)} duplicate and {len(removed)} narrow supply tracks removed ({count} in the file)")


if __name__ == "__main__":
    main()
