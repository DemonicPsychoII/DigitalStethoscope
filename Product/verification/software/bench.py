"""Summarize a copy of the B117P3-T fixture record without performing a device operation."""

import argparse
from collections import Counter
import csv
from hashlib import sha256
from pathlib import Path
import re

TEMPLATE = Path(__file__).with_name("Bench-checks.csv")
TEMPLATE_SHA256 = "c365feb96b17ea261573a714aa7440fae9079cd2c35165e73b103c3298ea82d1"
IDENTIFIERS = [
    f"{group}{index:02d}"
    for group, count in zip("ABCDEFGHI", (5, 7, 5, 9, 5, 4, 6, 4, 3), strict=True)
    for index in range(1, count + 1)
]


def read_record(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if not reader.fieldnames or len(reader.fieldnames) != len(set(reader.fieldnames)):
            raise ValueError(f"{path.name} requires unique column names")
        rows = list(reader)
    if [row.get("Check") for row in rows] != IDENTIFIERS:
        raise ValueError(f"{path.name} requires each of the 48 checks in order")
    if any(None in row or None in row.values() for row in rows):
        raise ValueError(f"{path.name} has incomplete or extra fields")
    return rows


def evidence_matches(folder: Path, entry: str) -> bool:
    match = re.fullmatch(r"([a-zA-Z0-9][a-zA-Z0-9_.-]*) ([a-fA-F0-9]{64})", entry)
    if not match:
        return False
    evidence = folder / match[1]
    if not evidence.is_file() or evidence.resolve().parent != folder.resolve():
        return False
    digest = sha256()
    with evidence.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest() == match[2].lower()


def review(path: Path = TEMPLATE) -> dict[str, str]:
    canonical = TEMPLATE.read_text(encoding="utf-8-sig").encode("utf-8")
    if sha256(canonical).hexdigest() != TEMPLATE_SHA256:
        raise ValueError("The controlled B117P3-T checklist changed")
    originals = read_record(TEMPLATE)
    records = read_record(path)
    results = {}
    serials = set()
    for original, row in zip(originals, records, strict=True):
        check = original["Check"]
        if list(row) != list(original) or any(row[key] != original[key] for key in list(original)[:7]):
            raise ValueError(f"Changed acceptance criteria or columns at {check}")
        status = row["Disposition"].strip().upper()
        serial = row["Board serial"].strip()
        if serial:
            serials.add(serial)
        if status in ("UNTESTED", "PENDING", ""):
            status = "PENDING"
        elif status == "PASS":
            required = ["Board serial", "Board and component lot", "Station and calibration",
                        "Date and time with zone", "Observed result and units", "Evidence file and hash",
                        "Operator", "Reviewer"]
            if check == "B05" or check >= "C01":
                required += ["Absolute uncertainty and units", "Ambient degC"]
            if "C04" <= check <= "H04":
                required += ["Firmware branch and commit", "Pilot source digest", "Image SHA-256", "Port"]
                if not all(re.fullmatch(r"[a-fA-F0-9]{64}", row[field].strip())
                           for field in ("Image SHA-256", "Pilot source digest")):
                    status = "INCONCLUSIVE"
                if not re.search(r"\b[a-fA-F0-9]{40}\b", row["Firmware branch and commit"]):
                    status = "INCONCLUSIVE"
            if any(not row[name].strip() for name in required):
                status = "INCONCLUSIVE"
            if not evidence_matches(path.parent, row["Evidence file and hash"]):
                status = "INCONCLUSIVE"
        elif status not in ("FAIL", "INCONCLUSIVE"):
            raise ValueError(f"Unknown disposition at {check}")
        results[check] = status
    if len(serials) > 1:
        raise ValueError("Mixed board serials")
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path, nargs="?", default=TEMPLATE)
    observations = review(parser.parse_args().record)
    counts = Counter(observations.values())
    for status, count in counts.items():
        print(status, count, " ".join(check for check, value in observations.items() if value == status))
    print("Record completeness only. Independent physical and safety review required.")
    if counts["FAIL"]:
        return 1
    return 2 if counts["PENDING"] or counts["INCONCLUSIVE"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
