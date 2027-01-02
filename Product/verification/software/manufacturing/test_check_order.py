"""Verify that a mismatched review cannot inherit the identity of the quoted board."""

import unittest
from decimal import Decimal

from check_order import Placement, compare_review

HEADER = b"JLCPCB designator,JLCPCB side,JLCPCB code,CPL X,CPL Y,CPL degrees\r\n"
SWITCH = b"SW2,Top,C2799350,68.9000mm,24.0000mm,90\r\n"
MODULE = b"U1,Bottom,C2913202,10.3900mm,24.0000mm,270\r\n"
POSITIONS = {
    "SW2": Placement("Top", "C2799350", Decimal("68.9"), Decimal("24"), Decimal("90")),
    "U1": Placement(
        "Bottom", "C2913202", Decimal("10.39"), Decimal("24"), Decimal("270")
    ),
}


class ReviewTests(unittest.TestCase):
    def test_order_and_equivalent_millimetres(self) -> None:
        compare_review(
            HEADER + MODULE + SWITCH.replace(b"68.9000mm", b"68.9"), POSITIONS
        )

    def test_physical_placement_changes(self) -> None:
        for original, change in (
            (b"68.9000mm", b"91.9000mm"),
            (b"24.0000mm", b"24.0010mm"),
            (b",90", b",270"),
            (b"Top", b"Bottom"),
            (b"C2799350", b"C318884"),
        ):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "SW2"):
                compare_review(
                    HEADER + SWITCH.replace(original, change) + MODULE, POSITIONS
                )

    def test_missing_duplicate_and_unexpected_references(self) -> None:
        for rows in (
            MODULE,
            SWITCH + SWITCH,
            SWITCH + MODULE + MODULE.replace(b"U1,", b"U2,"),
        ):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                compare_review(HEADER + rows, POSITIONS)

    def test_wrong_schema_and_invalid_coordinates(self) -> None:
        for content in (
            HEADER.replace(b"CPL X", b"X inches") + SWITCH + MODULE,
            HEADER + SWITCH.replace(b"24.0000mm", b"na") + MODULE,
            HEADER + SWITCH.replace(b"24.0000mm", b"NaN") + MODULE,
            HEADER + SWITCH.replace(b",90", b",90,") + MODULE,
        ):
            with self.subTest(content=content), self.assertRaises(ValueError):
                compare_review(content, POSITIONS)


if __name__ == "__main__":
    unittest.main()
