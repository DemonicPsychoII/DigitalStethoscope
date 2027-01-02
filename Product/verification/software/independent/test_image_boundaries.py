"""Black-box tests for the image boundary verifier check_image.py.

Usage:
    python test_image_boundaries.py LIVE_BUILD_DIRECTORY TIMING_BUILD_DIRECTORY DIAGNOSTICS_BUILD_DIRECTORY

Each case runs the verifier through its command line on a private temporary copy of the
build artifacts. The given build directories are only read. Exit code 0 means every case
passed, 1 means at least one case failed, 2 means the inputs or the harness are unusable.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

VERIFIER = Path(__file__).resolve().parent.parent / "check_image.py"
TARGETS = ("live", "timing", "diagnostics")
VERIFIER_TIMEOUT_SECONDS = 300

REQUIRED_ARTIFACTS = (
    "zephyr/zephyr.bin",
    "zephyr/zephyr.elf",
    "zephyr/.config",
)
OPTIONAL_ARTIFACTS = (
    "zephyr/zephyr.meta",
    "zephyr/zephyr.dts",
    "zephyr/include/generated/zephyr/devicetree_generated.h",
    "sounds/heart.pcm",
    "sounds/murmur.pcm",
    "sounds/breathing.pcm",
    "zephyr/sounds/heart.pcm",
    "zephyr/sounds/murmur.pcm",
    "zephyr/sounds/breathing.pcm",
)
BINARY = "zephyr/zephyr.bin"
ELF = "zephyr/zephyr.elf"
CONFIG = "zephyr/.config"
DIAGNOSTICS_FORBIDDEN_SYMBOLS = ("CONFIG_NETWORKING", "CONFIG_I2S", "CONFIG_SETTINGS")


class HarnessError(Exception):
    """The inputs or the environment do not allow a meaningful test run."""


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def present_artifacts(build_directory: Path) -> list[str]:
    missing = [name for name in REQUIRED_ARTIFACTS if not (build_directory / name).is_file()]
    if missing:
        raise HarnessError(f"{build_directory}: missing {', '.join(missing)}")
    return list(REQUIRED_ARTIFACTS) + [
        name for name in OPTIONAL_ARTIFACTS if (build_directory / name).is_file()
    ]


def fingerprint(build_directory: Path, artifacts: list[str]) -> dict[str, str]:
    return {name: sha256_of(build_directory / name) for name in artifacts}


class Workspace:
    """Creates private copies of the artifacts of one build directory."""

    def __init__(self, root: Path, sources: dict[str, Path], artifacts: dict[str, list[str]]):
        self.root = root
        self.sources = sources
        self.artifacts = artifacts
        self.counter = 0

    def copy(self, target: str, folder_name: str | None = None) -> Path:
        self.counter += 1
        destination = self.root / (folder_name or f"case{self.counter:03d}_{target}")
        for name in self.artifacts[target]:
            (destination / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(self.sources[target] / name, destination / name)
        return destination


def run_verifier(target: str, build_directory: Path, report: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(VERIFIER), target, str(build_directory), "--output", str(report)],
        capture_output=True,
        text=True,
        errors="replace",
        timeout=VERIFIER_TIMEOUT_SECONDS,
    )


def output_excerpt(result: subprocess.CompletedProcess, line_count: int = 3) -> str:
    lines = [line for line in (result.stderr + "\n" + result.stdout).splitlines() if line.strip()]
    return " | ".join(lines[-line_count:]) if lines else "(no output)"


def expect_accept(target: str, build_directory: Path) -> tuple[bool, str]:
    report = build_directory.parent / f"{build_directory.name}_report.json"
    result = run_verifier(target, build_directory, report)
    if result.returncode != 0:
        return False, f"exit {result.returncode}, expected 0: {output_excerpt(result)}"
    try:
        content = json.loads(report.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return False, f"report {report.name} unreadable: {error}"
    binary = build_directory / BINARY
    expected_sha256 = sha256_of(binary)
    expected_bytes = binary.stat().st_size
    image = content.get("image") if isinstance(content, dict) else None
    problems = []
    if not isinstance(content, dict) or content.get("target") != target:
        problems.append(f"target {content.get('target') if isinstance(content, dict) else None!r} != {target!r}")
    if not isinstance(image, dict):
        problems.append("image object missing")
    else:
        reported_sha256 = image.get("sha256")
        if not isinstance(reported_sha256, str) or reported_sha256.lower() != expected_sha256:
            problems.append(f"image.sha256 {reported_sha256!r} != {expected_sha256}")
        if image.get("file_bytes") != expected_bytes:
            problems.append(f"image.file_bytes {image.get('file_bytes')!r} != {expected_bytes}")
    if problems:
        return False, "; ".join(problems)
    return True, f"exit 0, sha256 {expected_sha256[:16]}..., {expected_bytes} bytes"


def expect_reject(target: str, build_directory: Path) -> tuple[bool, str]:
    report = build_directory.parent / f"{build_directory.name}_report.json"
    result = run_verifier(target, build_directory, report)
    if result.returncode == 0:
        return False, f"exit 0, expected rejection: {output_excerpt(result)}"
    return True, f"exit {result.returncode}: {output_excerpt(result, 1)}"


def modify_file(path: Path, change) -> None:
    path.write_bytes(change(path.read_bytes()))


def flip_byte(offset_from_size):
    def change(content: bytes) -> bytes:
        offset = offset_from_size(len(content))
        return content[:offset] + bytes([content[offset] ^ 0x01]) + content[offset + 1:]

    return change


def enable_symbol(symbol: str):
    def change(content: bytes) -> bytes:
        kept = [
            line
            for line in content.decode("utf-8").splitlines()
            if not line.startswith(f"{symbol}=") and line.strip() != f"# {symbol} is not set"
        ]
        kept.append(f"{symbol}=y")
        return ("\n".join(kept) + "\n").encode("utf-8")

    return change


def append_not_set_comments(content: bytes) -> bytes:
    text = content.decode("utf-8")
    if not text.endswith("\n"):
        text += "\n"
    for symbol in DIAGNOSTICS_FORBIDDEN_SYMBOLS:
        text += f"# {symbol} is not set\n"
    return text.encode("utf-8")


def build_cases(workspace: Workspace, sources: dict[str, Path]):
    """Yields (name, function) pairs; each function returns (passed, detail)."""

    for target in TARGETS:
        yield f"accept clean {target} build", lambda t=target: expect_accept(t, workspace.copy(t))

    for target in TARGETS:
        def accept_with_spaces(t=target):
            return expect_accept(t, workspace.copy(t, f"build directory with spaces {t}"))

        yield f"accept {target} build in a path with spaces", accept_with_spaces

    def accept_not_set_comments():
        directory = workspace.copy("diagnostics")
        modify_file(directory / CONFIG, append_not_set_comments)
        return expect_accept("diagnostics", directory)

    yield "accept diagnostics with '# CONFIG_... is not set' lines for forbidden symbols", accept_not_set_comments

    for pins in ("spim2_default", "pilot_backlight_pin", "uart0_default"):
        def reject_wrong_signal(label=pins):
            directory = workspace.copy("live")
            path = directory / "zephyr/zephyr.dts"
            tree = path.read_text(encoding="utf-8")
            start = tree.index(label + ":")
            signal = re.search(r"pinmux\s*=\s*<\s*(0x[0-9a-fA-F]+)", tree[start:])
            if not signal:
                raise HarnessError(f"no pinmux for {label}")
            # Keep the low six GPIO bits and change only the output function.
            wrong = int(signal[1], 16) ^ (1 << 15)
            path.write_text(tree[:start + signal.start(1)] + hex(wrong) + tree[start + signal.end(1):],
                            encoding="utf-8")
            return expect_reject("live", directory)

        yield f"reject wrong peripheral function on the correct GPIO for {pins}", reject_wrong_signal

    for build_target in TARGETS:
        for claimed_target in TARGETS:
            if claimed_target != build_target:
                yield (
                    f"reject {build_target} build claimed as {claimed_target}",
                    lambda b=build_target, c=claimed_target: expect_reject(c, workspace.copy(b)),
                )

    yield "reject unknown target name", lambda: expect_reject("release", workspace.copy("live"))
    yield "reject target name in other case", lambda: expect_reject("LIVE", workspace.copy("live"))
    yield (
        "reject missing build directory",
        lambda: expect_reject("live", workspace.root / "missing_build_directory"),
    )

    binary_changes = {
        "binary truncated by one byte": lambda content: content[:-1],
        "binary truncated to half": lambda content: content[: len(content) // 2],
        "binary with appended padding": lambda content: content + b"\xff" * 16,
        "binary with one byte changed in the middle": flip_byte(lambda size: size // 2),
        "binary with first byte changed": flip_byte(lambda size: 0),
        "binary with last byte changed": flip_byte(lambda size: size - 1),
        "binary with byte changed 33 bytes before the end": flip_byte(lambda size: size - 33),
    }
    for target in TARGETS:
        for description, change in binary_changes.items():
            def reject_changed_binary(t=target, c=change):
                directory = workspace.copy(t)
                modify_file(directory / BINARY, c)
                return expect_reject(t, directory)

            yield f"reject {target}: {description}", reject_changed_binary

    for target in TARGETS:
        for name in (BINARY, ELF):
            def reject_missing(t=target, n=name):
                directory = workspace.copy(t)
                (directory / n).unlink()
                return expect_reject(t, directory)

            yield f"reject {target}: {name} missing", reject_missing

    for target in TARGETS:
        for foreign_target in TARGETS:
            if foreign_target == target:
                continue
            for name in (BINARY, ELF):
                def reject_swapped(t=target, f=foreign_target, n=name):
                    directory = workspace.copy(t)
                    shutil.copyfile(sources[f] / n, directory / n)
                    return expect_reject(t, directory)

                yield f"reject {target} build with {name} from {foreign_target}", reject_swapped

                def reject_swapped_claimed_foreign(t=target, f=foreign_target, n=name):
                    directory = workspace.copy(t)
                    shutil.copyfile(sources[f] / n, directory / n)
                    return expect_reject(f, directory)

                yield (
                    f"reject {target} build with {name} from {foreign_target} claimed as {foreign_target}",
                    reject_swapped_claimed_foreign,
                )

    for symbol in DIAGNOSTICS_FORBIDDEN_SYMBOLS:
        def reject_forbidden(s=symbol):
            directory = workspace.copy("diagnostics")
            modify_file(directory / CONFIG, enable_symbol(s))
            return expect_reject("diagnostics", directory)

        yield f"reject diagnostics with {symbol}=y", reject_forbidden


def check_inputs(sources: dict[str, Path], artifacts: dict[str, list[str]]) -> None:
    if not VERIFIER.is_file():
        raise HarnessError(f"verifier not found: {VERIFIER}")
    binaries = {target: sha256_of(sources[target] / BINARY) for target in TARGETS}
    if len(set(binaries.values())) != len(TARGETS):
        raise HarnessError("two build directories contain the same zephyr.bin; swap cases would be meaningless")
    diagnostics_config = (sources["diagnostics"] / CONFIG).read_text(encoding="utf-8").splitlines()
    enabled = [s for s in DIAGNOSTICS_FORBIDDEN_SYMBOLS if f"{s}=y" in diagnostics_config]
    if enabled:
        raise HarnessError(f"diagnostics build already enables {', '.join(enabled)}")


def main(arguments: list[str]) -> int:
    if len(arguments) != 3:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    sources = dict(zip(TARGETS, (Path(argument).resolve() for argument in arguments)))
    try:
        artifacts = {target: present_artifacts(sources[target]) for target in TARGETS}
        check_inputs(sources, artifacts)
    except HarnessError as error:
        print(f"HARNESS ERROR: {error}", file=sys.stderr)
        return 2
    originals = {target: fingerprint(sources[target], artifacts[target]) for target in TARGETS}

    print(f"verifier: {VERIFIER}")
    print(f"python:   {sys.executable}")
    for target in TARGETS:
        print(f"{target:12s}{sources[target]} ({len(artifacts[target])} artifacts)")

    failures = []
    total = 0
    with tempfile.TemporaryDirectory(prefix="image_boundaries_") as temporary:
        workspace = Workspace(Path(temporary), sources, artifacts)
        for name, case in build_cases(workspace, sources):
            total += 1
            try:
                passed, detail = case()
            except subprocess.TimeoutExpired:
                passed, detail = False, f"verifier timed out after {VERIFIER_TIMEOUT_SECONDS} s"
            except Exception as error:  # a crashing case is reported, the run continues
                passed, detail = False, f"harness exception {type(error).__name__}: {error}"
            print(f"{'PASS' if passed else 'FAIL'}  {name}\n      {detail}", flush=True)
            if not passed:
                failures.append(name)

    for target in TARGETS:
        if fingerprint(sources[target], artifacts[target]) != originals[target]:
            total += 1
            failures.append(f"original {target} build directory changed")
            print(f"FAIL  original {target} build directory unchanged")

    print(f"\n{total - len(failures)} of {total} cases passed")
    for name in failures:
        print(f"  failed: {name}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
