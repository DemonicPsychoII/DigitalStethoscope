"""Generate the four-tap dependency map for the 40-degree Live rotation."""

import argparse
from math import cos, radians, sin
from pathlib import Path


SIDE = 240
BLOCK = 4
ANGLE = 40
TRACE = (31, 149, 209, 174)
FIXED_ONE = 65536
SINE = round(FIXED_ONE / 2 * sin(radians(ANGLE)))
COSINE = round(FIXED_ONE / 2 * cos(radians(ANGLE)))


def input_blocks(bounds):
    left, top, right, bottom = bounds
    return {(row, column): set()
            for row in range(top // BLOCK, bottom // BLOCK + 1)
            for column in range(left // BLOCK, right // BLOCK + 1)}


def inverse_transform(row, column):
    last = SIDE - 1
    return (last * (FIXED_ONE // 2 - COSINE - SINE) + 2 * (row * SINE + column * COSINE),
            last * (FIXED_ONE // 2 - COSINE + SINE) + 2 * (row * COSINE - column * SINE))


def pack_dependencies(targets, origins):
    first_row = min(row for row, _ in targets)
    assert max(row for row, _ in targets) - first_row < 3
    assert first_row + 2 < SIDE // BLOCK <= 64
    entry = first_row
    for row in range(first_row, first_row + 3):
        columns = [column for target_row, column in targets if target_row == row]
        if columns:
            first_column = min(columns)
            offset = first_column - origins[row // 2]
            assert 0 <= offset < 16 and max(columns) - origins[row // 2] < 16
            assert max(columns) - first_column < 3
            pattern = sum(1 << (column - first_column) for column in columns)
            entry |= (offset | (pattern << 4)) << (6 + 7 * (row - first_row))
    return entry


def build_map(bounds):
    blocks = input_blocks(bounds)
    last = SIDE - 1
    for row in range(SIDE):
        for column in range(SIDE):
            x, y = inverse_transform(row, column)
            if 0 <= x <= last * FIXED_ONE and 0 <= y <= last * FIXED_ONE:
                for tap_row in (y // FIXED_ONE, min(last, y // FIXED_ONE + 1)):
                    for tap_column in (x // FIXED_ONE, min(last, x // FIXED_ONE + 1)):
                        source = (tap_row // BLOCK, tap_column // BLOCK)
                        if source in blocks:
                            blocks[source].add((row // BLOCK, column // BLOCK))

    targets = set().union(*blocks.values())
    origins = []
    for band in range(SIDE // (2 * BLOCK)):
        columns = [column for row, column in targets if row // 2 == band]
        # An even origin keeps pairs of mask bits aligned with panel tiles.
        origins.append(min(columns, default=0) & ~1)
    return [pack_dependencies(block, origins) for block in blocks.values()], origins


def render():
    left, top, right, bottom = TRACE
    last = SIDE - 1
    reflected = (last - right, last - bottom, last - left, last - top)
    upright, inverted = build_map(TRACE), build_map(reflected)
    width = right // BLOCK - left // BLOCK + 1
    height = bottom // BLOCK - top // BLOCK + 1
    assert len(upright[0]) == len(inverted[0]) == width * height
    assert all(value < 1 << 27 for entries, _ in (upright, inverted) for value in entries)
    output = ["/* Generate with python generate_live_rotation.py. */",
              "enum {", f"    DISPLAY_LIVE_ANGLE = {ANGLE}, DISPLAY_LIVE_BLOCK_EDGE = {BLOCK},",
              f"    DISPLAY_LIVE_BLOCK_COLUMNS = {width}, DISPLAY_LIVE_BLOCK_ROWS = {height},",
              "    DISPLAY_LIVE_MASK_ROWS = DISPLAY_SIDE / DISPLAY_LIVE_BLOCK_EDGE,", "};", "",
              f"_Static_assert(DISPLAY_SIDE == {SIDE} && PANEL_WIDTH == {SIDE} && PANEL_STRIP_HEIGHT == {2 * BLOCK} &&",
              f"               DISPLAY_TRACE_LEFT == {left} && DISPLAY_TRACE_TOP == {top} &&",
              f"               DISPLAY_TRACE_RIGHT == {right} && DISPLAY_TRACE_BOTTOM == {bottom},",
              '               "Live rotation geometry");', "",
              "static const uint32_t display_liveDependencies[2][DISPLAY_LIVE_BLOCK_ROWS * DISPLAY_LIVE_BLOCK_COLUMNS] = {"]
    for entries, _ in (upright, inverted):
        output.append("    {")
        for start in range(0, len(entries), 8):
            output.append("        " + ", ".join(f"0x{value:07x}U" for value in entries[start:start + 8]) + ",")
        output.append("    },")
    output.extend(["};", "", "static const uint8_t display_liveOrigins[2][PANEL_BANDS] = {"])
    for _, origins in (upright, inverted):
        output.append("    {" + ", ".join(str(value) for value in origins) + "},")
    return "\n".join([*output, "};", ""])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="compare with the checked-in header")
    options = parser.parse_args()
    header = Path(__file__).with_name("pilot_display_live_rotation.h")
    expected = render()
    if options.check:
        if header.read_text(encoding="utf-8") != expected:
            parser.exit(1, f"{header.name} differs from generated geometry\n")
    else:
        header.write_text(expected, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
