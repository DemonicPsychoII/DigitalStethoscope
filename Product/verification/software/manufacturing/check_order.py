"""Verify B117P3-T quote identity and compare an optional supplier placement review."""

import argparse
import csv
import hashlib
import io
import json
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import NamedTuple


EXPECTED_SHA256 = {
    "B117P3-T-Gerber.zip": "c4d8f332c45a9938182812c9f7d3396b8ccad99959db55581303acfb3db942cb",
    "BOM.csv": "16169c86432106c8ee5277a5aa03909eda52ed84e049f1c725c90c88f11e5ba6",
    "CPL.csv": "95b30860493167357c939e6786d2512a72bc2a39ae054a6c7a20f6d639e1ff93",
}
REVIEW_COLUMNS = (
    "JLCPCB designator",
    "JLCPCB side",
    "JLCPCB code",
    "CPL X",
    "CPL Y",
    "CPL degrees",
)


class Placement(NamedTuple):
    side: str
    code: str
    x_mm: Decimal
    y_mm: Decimal
    degrees: Decimal


def _quoted_files(directory: Path) -> dict[str, bytes]:
    files = {name: (directory / name).read_bytes() for name in EXPECTED_SHA256}
    changed = [
        name
        for name, content in files.items()
        if hashlib.sha256(content).hexdigest() != EXPECTED_SHA256[name]
    ]
    if changed:
        raise ValueError("Files differ from the B117P3-T quote: " + ", ".join(changed))
    return files


def _csv_stream(content: bytes) -> io.StringIO:
    return io.StringIO(content.decode("utf-8-sig"), newline="")


def _placement(
    side: str, code: str, x_coordinate: str, y_coordinate: str, degrees: str
) -> Placement:
    return Placement(
        side,
        code,
        Decimal(x_coordinate.removesuffix("mm")),
        Decimal(y_coordinate.removesuffix("mm")),
        Decimal(degrees),
    )


def _expected_positions(files: dict[str, bytes]) -> dict[str, Placement]:
    codes = {
        reference: row["LCSC Part #"]
        for row in csv.DictReader(_csv_stream(files["BOM.csv"]))
        for reference in row["Designator"].split(",")
    }
    return {
        row["Designator"]: _placement(
            row["Layer"],
            codes[row["Designator"]],
            row["Mid X"],
            row["Mid Y"],
            row["Rotation"],
        )
        for row in csv.DictReader(_csv_stream(files["CPL.csv"]))
    }


def compare_review(content: bytes, expected: dict[str, Placement]) -> None:
    rows = csv.reader(_csv_stream(content), strict=True)
    if tuple(next(rows, ())) != REVIEW_COLUMNS:
        raise ValueError("Unexpected placement review columns")
    remaining = set(expected)
    for row in rows:
        if len(row) != len(REVIEW_COLUMNS):
            raise ValueError(f"Malformed placement on line {rows.line_num}")
        reference, side, code, x_coordinate, y_coordinate, degrees = row
        if reference not in remaining:
            raise ValueError(
                f"Unexpected or duplicate placement on line {rows.line_num}: {reference}"
            )
        try:
            actual = _placement(side, code, x_coordinate, y_coordinate, degrees)
            matches = actual == expected[reference]
        except InvalidOperation as error:
            raise ValueError(
                f"Invalid coordinate or rotation for {reference}"
            ) from error
        if not matches:
            raise ValueError(
                f"Mismatched placement for {reference}: expected {expected[reference]}, received {actual}"
            )
        remaining.remove(reference)
    if remaining:
        raise ValueError("Missing placements: " + ", ".join(sorted(remaining)))


def verify_order(directory: Path, review: Path | None) -> dict[str, object]:
    positions = _expected_positions(_quoted_files(directory))
    report: dict[str, object] = {
        "revision": "B117P3-T",
        "matched_input_sha256": EXPECTED_SHA256,
        "part_codes": len({part.code for part in positions.values()}),
        "placements_per_board": {
            side: sum(part.side == side for part in positions.values())
            for side in ("Top", "Bottom")
        },
        "placement_review": "NOT_PROVIDED",
        "physical_checks": "UNTESTED",
    }
    if review is not None:
        content = review.read_bytes()
        compare_review(content, positions)
        report["placement_review"] = "MATCHED"
        report["review_sha256"] = hashlib.sha256(content).hexdigest()
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "directory",
        type=Path,
        help="directory with the three quoted manufacturing inputs",
    )
    parser.add_argument(
        "--review", type=Path, help="normalized six-column placement review CSV"
    )
    arguments = parser.parse_args()
    try:
        report = verify_order(arguments.directory, arguments.review)
    except (OSError, ValueError, csv.Error) as error:
        print(f"HOLD: {error}", file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
