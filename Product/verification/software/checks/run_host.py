"""Run controller, display transport, access-key and renderer checks on an ordinary host."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from topology import generate
from transitions import extract

SUITE = Path(__file__).resolve().parents[1]
ROOT = SUITE.parents[1] / "firmware"
REPOSITORY = ROOT.parents[1]
UPSTREAM = REPOSITORY / "Development/system/coding/app"
AUDIO = UPSTREAM / "L2_application/L2_AUDIO"
FILTER = UPSTREAM / "L1_services/L1_FILTER"
BPM = UPSTREAM / "L1_services/L1_BPM"
CHECKS = SUITE / "checks"
INCLUDE = [CHECKS / "mock", ROOT / "port", ROOT / "core", ROOT / "display",
           UPSTREAM / "common", FILTER, BPM, AUDIO, ROOT.parent / "production"]
CONTROLS = [
    ROOT / "core/pilot.c", ROOT / "core/controls.c", ROOT / "core/encoder.c",
    ROOT / "core/schedule.c", ROOT / "core/monitor.c", FILTER / "filter.c",
    FILTER / "filter_coefficients.c", BPM / "bpm.c", AUDIO / "audio_processing.c", AUDIO / "audio_bpm.c",
]
PANEL = [ROOT / "core/panel.c", ROOT / "display/pilot_display.c"]
CASES = {
    "controls": [CHECKS / "test_controls.c", *CONTROLS],
    "shutdown": [CHECKS / "test_shutdown.c", *CONTROLS],
    "access": [CHECKS / "test_access.c", ROOT / "port/access.c"],
    "board": [CHECKS / "test_board.c", ROOT / "core/encoder.c", *PANEL],
    "diagnostics": [CHECKS / "test_diagnostics.c", ROOT / "core/encoder.c", *PANEL],
    "sprites": [CHECKS / "test_panel.c", ROOT / "core/panel.c"],
    "renderer": [SUITE / "display/tests/test_display.c", ROOT / "display/pilot_display.c"],
    "behavior": [SUITE / "independent/pilot_behavior.c", *CONTROLS, ROOT / "core/panel.c"],
    "selector": [CHECKS / "fixture.c", *CONTROLS, *PANEL],
    "orientation": [CHECKS / "switch_fixture.c", *CONTROLS, *PANEL],
}
GOLDEN = "f1a5cd037ee7afa670490044a2c45c58ce17ce74165d7fccceb0b6581954b9ff"


def fingerprint(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def require(value: object, reason: str) -> None:
    if not value:
        raise RuntimeError(reason)


def check_source() -> int:
    sys.path.insert(0, str(ROOT / "port"))
    import prepare

    entries = (ROOT / "upstream.sha256").read_text(encoding="utf-8-sig").splitlines()
    checked = 0
    for entry in entries:
        if entry and not entry.startswith("#"):
            digest, file = entry.split("  ", 1)
            require(fingerprint(UPSTREAM / file) == digest, file)
            checked += 1
    require(checked > 0, "source manifest empty")
    wifi = prepare.build_wifi()
    communications = prepare.build_communication()
    require(".security = WIFI_SECURITY_TYPE_NONE" not in wifi, "unprotected mode")
    require("WIFI_AUTH_WPA2_PSK" in wifi and "access_prepare(temporaryKey)" in wifi, "setup key")
    require("pool.ntp.org" not in communications and '"time.b117.test"' in communications, "time host")
    require(communications.count("communication_runSetup();") == 1, "unexpected setup trigger")
    require("storage_init();" not in communications, "settings are initialized by the application")
    require("COMMUNICATION_DELIVERY_POOR_SIGNAL" not in (ROOT / "port/runtime.c").read_text(),
            "a rejected window cannot request a delivery")
    return checked


def shutdown_fixture(folder: Path) -> None:
    import prepare

    runtime = (ROOT / "port/runtime.c").read_text(encoding="utf-8")
    access = (ROOT / "port/access.c").read_text(encoding="utf-8")
    communication = prepare.build_communication()
    functions = [
        extract(runtime, "#define AUDIO_START_TIMEOUT_MS ", "\n"),
        extract(runtime, "#define AUDIO_STOP_TIMEOUT_MS ", "\n"),
        extract(runtime, "static void mark_progress(", "\n}"),
        extract(runtime, "static bool expired(", "\n}"),
        extract(access, "void access_forget(", "\n}"),
        extract(communication, "bool pilot_radio_stopped(void)\n{", "\n}"),
        extract(communication, "static void communication_thread(void *arg1, void *arg2, void *arg3)\n{", "\n}"),
        extract(runtime, "static void stop_instrument(bool running)", "\n}"),
    ]
    (folder / "shutdown.inc").write_text("\n".join(functions), encoding="utf-8")


def run(compiler: list[str], sanitize: bool) -> dict:
    version = subprocess.check_output(compiler + ["--version"], text=True).splitlines()[0]
    results = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "compiler": version, "sanitizers": sanitize,
        "scope": "Portable C on host, simulated inputs. No physical panel, performance or radio claim.",
        "snapshot_files_matched": check_source(), "programs": {}, "transfers": {},
        "evidence_inputs": {},
    }
    sources = {src for batch in CASES.values() for src in batch}
    sources.update(ROOT / f"port/{file}" for file in ("prepare.py", "runtime.c", "board.c"))
    sources.add(ROOT.parent / "production/diagnostics/main.c")
    sources.add(CHECKS / "transitions.py")
    generator = ROOT / "display/generate_live_rotation.py"
    subprocess.run([sys.executable, "-B", str(generator), "--check"], check=True)
    sources.add(generator)
    for name in INCLUDE:
        sources.update(name.rglob("*.h"))
    results["evidence_inputs"] = {
        source.relative_to(REPOSITORY).as_posix(): fingerprint(source) for source in sorted(sources)
    }
    with TemporaryDirectory(prefix="b117-host-", ignore_cleanup_errors=True) as directory:
        folder = Path(directory)
        generate(folder)
        shutdown_fixture(folder)
        # Only the temporary compiler include tree mirrors Zephyr's header layout.
        shutil.copytree(CHECKS / "mock" / "zephyr_api", folder / "zephyr")
        for name, batch in CASES.items():
            output = folder / (name + ".exe")
            options = ["-O2", "-std=c17", "-UNDEBUG", "-Wall", "-Wextra", "-Werror", "-ffp-contract=off"]
            if sanitize:
                options += ["-O1", "-fno-omit-frame-pointer", "-fsanitize=address,undefined",
                            "-fno-sanitize-recover=all", "-no-pie"]
            command = (
                compiler + options + ["-I" + str(path) for path in [folder, *INCLUDE]]
                + [str(src) for src in batch] + ["-lm", "-o", str(output)]
            )
            subprocess.run(command, cwd=folder, check=True)
            frames = folder / "render.bin"
            args = [str(frames)] if name == "renderer" else []
            lines = subprocess.check_output([str(output), *args], cwd=folder, text=True).splitlines()
            results["programs"][name] = lines
            for line in lines:
                print(line)
                if line.startswith("TRACE "):
                    _, mode, *numbers = line.split()
                    count, total, peak, misses, windows, max_windows = map(int, numbers)
                    results["transfers"][mode] = {
                        "frames": count, "total_bytes": total,
                        "mean_bytes": round(total / count, 3), "peak_bytes": peak,
                        "peak_payload_ms_at_20MHz": round(1000 * 8 * peak / 20_000_000, 4),
                        "frames_wire_time_over_1_30s": misses,
                        "windows": windows, "max_windows_in_frame": max_windows,
                    }
                    require(misses == 0, f"{mode} exceeds wire budget")
            if name == "renderer":
                digest = fingerprint(frames)
                require(digest == GOLDEN, "reference frames changed")
                results["reference_frame_sha256"] = digest
                require(frames.stat().st_size == 74 * 240 * 240 * 2, "frame count")
    require(len(results["transfers"]) == 5, "incomplete panel stress run")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--sanitize", action="store_true", help="GCC/Clang ASan and UBSan on Linux")
    parser.add_argument("compiler", nargs="+", help="gcc, clang or the two arguments zig cc")
    arguments = parser.parse_args()
    evidence = run(arguments.compiler, arguments.sanitize)
    if arguments.output:
        arguments.output.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
