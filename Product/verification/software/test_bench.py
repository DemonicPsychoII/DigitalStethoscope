"""Fixture records must stay incomplete until attributable, matching evidence exists."""

import csv
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest

import bench


class RecordTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.path = self.folder / "record.csv"
        self.rows = bench.read_record(bench.TEMPLATE)
        self.fields = list(self.rows[0])

    def review(self) -> dict[str, str]:
        with self.path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=self.fields)
            writer.writeheader()
            writer.writerows(self.rows)
        return bench.review(self.path)

    def test_incomplete(self) -> None:
        self.assertEqual(list(self.review().values()), ["PENDING"] * 48)
        self.rows[0]["Disposition"] = "FAIL"
        self.rows[1]["Disposition"] = "PASS"
        results = self.review()
        self.assertEqual(results["A01"], "FAIL")
        self.assertEqual(results["A02"], "INCONCLUSIVE")

    def test_definition_changes(self) -> None:
        self.fields.append("Disposition")
        with self.assertRaises(ValueError):
            self.review()
        self.fields.pop()
        self.rows[0]["Trace profile"] = "startup"
        with self.assertRaises(ValueError):
            self.review()
        self.rows.pop()
        with self.assertRaises(ValueError):
            self.review()

    def test_thermistor_requires_uncertainty(self) -> None:
        row = next(item for item in self.rows if item["Check"] == "B05")
        for field in self.fields[7:]:
            row[field] = "fixture"
        row["Disposition"] = "PASS"
        row["Ambient degC"] = "25"
        row["Observed result and units"] = "10.0 kOhm"
        row["Evidence file and hash"] = "result.csv " + sha256(b"example").hexdigest()
        (self.folder / "result.csv").write_bytes(b"example")
        row["Absolute uncertainty and units"] = ""
        self.assertEqual(self.review()["B05"], "INCONCLUSIVE")
        row["Absolute uncertainty and units"] = "0.02 kOhm"
        self.assertEqual(self.review()["B05"], "PASS")

    def test_evidence(self) -> None:
        row = next(item for item in self.rows if item["Check"] == "D01")
        for field in self.fields[7:]:
            row[field] = "fixture"
        row["Disposition"] = "PASS"
        row["Image SHA-256"] = "a" * 64
        row["Pilot source digest"] = "b" * 64
        row["Firmware branch and commit"] = "branch " + "c" * 40
        row["Evidence file and hash"] = "result.csv " + sha256(b"example").hexdigest()
        self.assertEqual(self.review()["D01"], "INCONCLUSIVE")
        evidence = self.folder / "result.csv"
        evidence.write_bytes(b"example")
        self.assertEqual(self.review()["D01"], "PASS")
        evidence.write_bytes(b"different")
        self.assertEqual(self.review()["D01"], "INCONCLUSIVE")
        self.rows[0]["Board serial"] = "another-unit"
        with self.assertRaises(ValueError):
            self.review()


if __name__ == "__main__":
    unittest.main()
