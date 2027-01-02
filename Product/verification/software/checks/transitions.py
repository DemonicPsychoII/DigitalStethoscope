"""Replay control actions during the real audio worker's codec start and restart on a host."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

CHECKS = Path(__file__).resolve().parent
FIRMWARE = CHECKS.parents[2] / "firmware"
STREAM = FIRMWARE / "stream"
STUBS = CHECKS.parent / "stream/tests"


def extract(source, start, end):
    if source.count(start) != 1:
        raise ValueError(f"Expected one definition of {start}")
    position = source.index(start)
    return source[position:source.index(end, position) + len(end)]


def substitute(source, before, after):
    if source.count(before) != 1:
        raise ValueError(f"Unexpected clock mock at {before}")
    return source.replace(before, after)


def exercise(compiler, sanitize, clips):
    host = runpy.run_path(str(CHECKS / "run_host.py"))
    headers = runpy.run_path(str(STUBS / "run.py"))["HEADERS"]
    sources = [FIRMWARE / path for path in host["CASES"]["controls"][1:]]
    sources += sorted(STREAM.glob("*.c"))
    sources.append(CHECKS / "test_transitions.c")
    originals = [FIRMWARE / "port/runtime.c", STUBS / "stream_test.c"]
    inputs = set(sources + originals + [clips, Path(__file__), CHECKS / "run_host.py", STUBS / "run.py"])
    includes = [STREAM, STUBS, *(FIRMWARE / path for path in host["INCLUDE"])]
    for directory in includes:
        inputs.update(directory.rglob("*.h"))
    evidence = {
        "scope": "Production worker with a simulated clock, mocked buses and ideal locks. Digital samples only.",
        "compiler": subprocess.check_output(compiler + ["--version"], text=True).splitlines()[0],
        "sanitizers": sanitize,
        "inputs": {(file.relative_to(FIRMWARE.parents[1]).as_posix() if file != clips else "heart.pcm"): sha256(file.read_bytes()).hexdigest()
                   for file in sorted(inputs)},
        "cases": {},
    }
    with tempfile.TemporaryDirectory(prefix="audio transitions ", ignore_cleanup_errors=True) as temporary:
        work = Path(temporary)
        for header in headers:
            path = work / "zephyr" / (header + ".h")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('#include "mock_zephyr.h"\n', encoding="ascii")
        runtime, stream = [file.read_text(encoding="utf-8-sig") for file in originals]
        worker = "\n".join(extract(runtime, start, "\n}") for start in
                           ("static bool stream_permitted(void)\n{", "static bool lock_clip_source(void)\n{",
                            "static void run_audio(void *first,"))
        (work / "audio_worker.inc").write_text(worker + "\n", encoding="utf-8")
        stream = substitute(stream, "    test_TimeMs += 4;", "    test_TimeMs += 4;\n    apply_controls();")
        (work / "stream_mock.inc").write_text(stream, encoding="utf-8")
        executable = work / ("transitions.exe" if sys.platform == "win32" else "transitions")
        options = ["-O2", "-std=c17", "-Wall", "-Wextra", "-Werror", "-UNDEBUG", "-ffp-contract=off"]
        if sanitize:
            options += ["-g", "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                        "-fno-omit-frame-pointer", "-no-pie"]
        if sys.platform != "win32":
            options += ["-pthread"]
        flags = ["-I" + str(location) for location in [work, *includes]]
        subprocess.run(compiler + options + flags + sources + ["-lm", "-o", executable], cwd=work, check=True)
        for case in ("restart", "cancel", "record", "usb"):
            result = subprocess.check_output([executable, case, clips], cwd=work, timeout=30, text=True)
            print(case, result.strip())
            evidence["cases"][case] = json.loads(result)
    return evidence


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--clip", type=Path, required=True)
    parser.add_argument("--sanitize", action="store_true", help="Linux GCC/Clang sanitizer run")
    parser.add_argument("compiler", nargs="+")
    arguments = parser.parse_args()
    results = exercise(arguments.compiler, arguments.sanitize, arguments.clip.resolve())
    if arguments.output:
        arguments.output.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
