"""Check the archived session summaries using the exported ECG and acoustic rates."""

import csv
import math
from pathlib import Path


def read_rows(filename):
    with Path(__file__).with_name(filename).open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def verify(dataset):
    sessions = read_rows(f"{dataset}_req06_session_detail.csv")
    summaries = read_rows(f"{dataset}_req06_sessions.csv")
    for summary in summaries:
        population = summary["population"]
        method = summary["method"]
        total = missing = within = 0
        for session in sessions:
            if session["population"] != population:
                continue
            total += 1
            reference = float(session["reference_bpm"])
            estimate = float(session[f"{method}:median"])
            if math.isnan(estimate):
                missing += 1
            elif abs(estimate - reference) <= max(5, 0.1 * reference):
                within += 1
        counts = (total, missing, within)
        expected = tuple(int(summary[key]) for key in ("sessions", "no_valid", "within_median"))
        if not total or counts != expected:
            raise ValueError(f"{dataset} {population} {method}: {counts} != {expected}")
        print(f"{dataset} {population} {method}: {within}/{total}, {missing} missing")


if __name__ == "__main__":
    for dataset in ("ephnogram", "senssmarttech"):
        verify(dataset)
