"""Run the independent B117P3-T software suite offline without a board, service or Zephyr installation."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import bench

SUITE = Path(__file__).resolve().parent
FIRMWARE = SUITE.parents[1] / "firmware"
LOOPS = {
    "heart": "0cdea614fee7041c722f4d8a40bab1bd306929eae8b908a8ee46d860de02033c",
    "murmur": "ae36af20d140dece9c48eb065ac47b9b8637fb641a49bcb24e0dff487d752589",
    "breathing": "4c9a7d3dcf099f4c199ad573f75c8cb13c532d4afcc348c988dbc2cc22f3a27d",
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cc", default="cc", help="GCC, Clang or Zig executable")
    parser.add_argument("--report", type=Path, help="write JSON outside the checkout")
    parser.add_argument("--sanitize", action="store_true", help="run C checks with ASan and UBSan on Linux")
    arguments = parser.parse_args()
    if arguments.sanitize and not sys.platform.startswith("linux"):
        parser.error("--sanitize needs a Linux GCC or Clang toolchain")
    sanitize = ["--sanitize"] if arguments.sanitize else []
    compiler = [arguments.cc]
    if Path(arguments.cc).stem.lower() == "zig":
        compiler.append("cc")
    observations = bench.review()
    runs: dict[str, dict[str, object]] = {}
    with tempfile.TemporaryDirectory(prefix="b117-suite-", ignore_cleanup_errors=True) as scratch:
        work = Path(scratch)
        sounds = work / "sounds"
        stages = {
            "manufacturing": [SUITE / "manufacturing/test_check_order.py", "-v"],
            "records": [SUITE / "test_bench.py", "-v"],
            "host": [SUITE / "checks/run_host.py", "--output", work / "host.json", *sanitize, *compiler],
            "stream": [SUITE / "stream/tests/run.py", "--work", work / "stream", "--cc", arguments.cc, *sanitize],
            "synthesis": [FIRMWARE / "sounds/generate_sounds.py", "--output", sounds],
            "audio": [SUITE / "sounds/check_audio.py", "--sounds", sounds],
            "transitions": [SUITE / "checks/transitions.py", "--clip", sounds / "heart.pcm", *sanitize, *compiler],
        }
        for name, command in stages.items():
            process = subprocess.run([sys.executable, "-B", *command], cwd=work, text=True,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            output = process.stdout
            passed = process.returncode == 0
            if name == "synthesis" and passed:
                for clip, expected in LOOPS.items():
                    actual = sha256((sounds / f"{clip}.pcm").read_bytes()).hexdigest()
                    output += f"{clip} {actual}\n"
                    passed = passed and actual == expected
            status = "PASS" if passed else "FAIL"
            runs[name] = {"status": status, "output": output}
            if name == "host" and passed:
                runs[name]["details"] = json.loads((work / "host.json").read_text(encoding="utf-8"))
            print(status, name, flush=True)
            if not passed or name != "audio":
                print(output.rstrip(), flush=True)
    print(f"PENDING {len(observations)} physical checks. No target execution or release.")
    if arguments.report:
        report = {"utc": datetime.now(timezone.utc).isoformat(), "software": runs, "physical": observations}
        arguments.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return int(any(run["status"] != "PASS" for run in runs.values()))


if __name__ == "__main__":
    raise SystemExit(main())
