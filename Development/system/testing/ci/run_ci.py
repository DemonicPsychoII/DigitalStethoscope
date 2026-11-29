#!/usr/bin/env python3
"""Shared fail-fast entry point for local and GitHub CI quality gates."""

from __future__ import annotations

import argparse
import json
import os
import py_compile
import shutil
import subprocess
import sys
from pathlib import Path

import firmware_release
import yaml
import toolchain_path  # noqa: F401
from build_support import BOARD, bin_dir, build_env, toolchain_workspace

ROOT = Path(__file__).resolve().parents[4]
APP = ROOT / "Development/system/coding/app"
FILTER_COEFFICIENT_GENERATOR = (
    ROOT / "Development/system/coding/tools/generate_filter_coefficients.py"
)
ARTIFACTS = ROOT / "artifacts"


def summary(line: str) -> None:
    target = os.environ.get("GITHUB_STEP_SUMMARY")
    if target:
        with Path(target).open("a", encoding="utf-8") as stream:
            stream.write(line + "\n")


def run(
    argv: list[str],
    *,
    cwd: Path = ROOT,
    log: Path | None = None,
    env_overrides: dict[str, str] | None = None,
) -> None:
    print("+", subprocess.list2cmdline(argv), flush=True)
    env = os.environ.copy()
    workspace = toolchain_workspace()
    if (workspace / "zephyr").is_dir():
        # CI commands run from the application repository, outside the
        # West workspace. Point West at the pinned Zephyr checkout explicitly.
        env = build_env(workspace)
    if env_overrides:
        env.update(env_overrides)
    if log:
        log.parent.mkdir(parents=True, exist_ok=True)
        # Stream while writing the log, so long builds show progress as they run.
        with (
            log.open("w", encoding="utf-8", newline="\n") as stream,
            subprocess.Popen(
                argv,
                cwd=cwd,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                encoding="utf-8",
                errors="replace",
            ) as process,
        ):
            for line in process.stdout:
                stream.write(line)
                sys.stdout.write(line)
                sys.stdout.flush()
        result = process
    else:
        result = subprocess.run(argv, cwd=cwd, env=env)
    if result.returncode:
        raise SystemExit(
            f"stage command failed ({result.returncode}): {subprocess.list2cmdline(argv)}"
        )


def west() -> str:
    workspace = toolchain_workspace()
    candidate = bin_dir(workspace) / ("west.exe" if os.name == "nt" else "west")
    if candidate.is_file():
        return str(candidate)
    found = shutil.which("west")
    if found:
        return found
    raise SystemExit(
        f"west was not found on PATH or in the pinned toolchain workspace {workspace}"
    )


def generated_output(relative: str) -> bool:
    path = "/" + relative.replace("\\", "/")
    # These maintained headers substitute the Zephyr API in host scenarios.
    host_headers = "/Development/system/coding/app/tests/host/include/zephyr/"
    return (
        any(
            part == "build" or part.startswith("build-")
            for part in path.split("/")[:-1]
        )
        or any(token in path for token in ("/.west/", "twister-out"))
        or ("/zephyr/" in path and not path.startswith(host_headers))
        or path.endswith((".elf", ".bin", ".map"))
    )


def static() -> None:
    ARTIFACTS.joinpath("ci").mkdir(parents=True, exist_ok=True)
    run(["git", "diff", "--check", "HEAD"])
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).split(b"\0")
    for raw in filter(None, tracked):
        rel = raw.decode("utf-8")
        if generated_output(rel):
            raise SystemExit(f"generated/build output is tracked: {rel}")
        if rel.startswith("preThesis/06-bringup-zephyr/"):
            continue
        path = ROOT / rel
        if not path.is_file():
            continue
        if path.stat().st_size > 5 * 1024 * 1024:
            raise SystemExit(f"unexpected tracked file over 5 MiB: {rel}")
        if path.suffix == ".py":
            py_compile.compile(str(path), doraise=True)
        if path.suffix == ".json":
            json.loads(path.read_text(encoding="utf-8"))
        if path.suffix in {".yaml", ".yml"}:
            yaml.safe_load(path.read_text(encoding="utf-8"))
    # Format all maintained application sources.
    python_sources = (
        "Development/system/testing",
        "Development/system/coding/tools/toolchain",
        "Development/system/coding/tools/generate_filter_coefficients.py",
    )
    run([sys.executable, "-m", "ruff", "check", *python_sources])
    run([sys.executable, "-m", "ruff", "format", "--check", *python_sources])
    # The L1_FILTER coefficients must match P08 of the AUDIO design parameters.
    run([sys.executable, str(FILTER_COEFFICIENT_GENERATOR), "--check"])
    clang_format = shutil.which("clang-format")
    if clang_format and (APP / "CMakeLists.txt").is_file():
        maintained_sources = sorted(
            str(path)
            for path in APP.rglob("*")
            if path.is_file() and path.suffix in {".c", ".h"}
        )
        if not maintained_sources:
            raise SystemExit("no maintained C sources were discovered for formatting")
        run([clang_format, "--dry-run", "--Werror", *maintained_sources])
    elif (APP / "CMakeLists.txt").is_file() and os.environ.get("CI"):
        raise SystemExit("clang-format is required in CI")
    workflow_validators()
    summary("### Static checks: PASS")


def workflow_validators() -> None:
    commands = {
        "actionlint": ["actionlint", "-color"],
        "shellcheck": [
            "shellcheck",
            "Development/system/testing/ci/setup_zephyr.sh",
            "Development/Toolchain/zephyr-env.sh",
            ".github/agent-gate/revert-last-merge.sh",
        ],
    }
    for tool, command in commands.items():
        if shutil.which(tool):
            run(command)
        elif sys.platform == "win32" and not os.environ.get("CI"):
            print(f"SKIP {tool}: pinned installer supports Linux; CI runs this check.")
        else:
            raise SystemExit(f"{tool} is required; run validation_tools.py first")


def publish_local_firmware(
    build: firmware_release.Identity, manifest: dict, release: Path
) -> None:
    """Publish only after all local build profiles succeed; hosted CI stays credential-free.

    Like the homelab's GitHub builds, the new build is uploaded completely before the
    previous one is retired, so the `local` channel always holds one complete build.
    """
    publisher = shutil.which("cloud-publish")
    if os.environ.get("GITHUB_ACTIONS") == "true" or not publisher:
        return
    stamp = build.built_at.replace("-", "").replace(":", "")
    build_id = f"local-{stamp}-{build.commit[:12]}"
    try:
        for entry in manifest["files"]:
            argv = [
                publisher,
                *("--project", firmware_release.PROJECT, "--version", entry["version"]),
                *("--commit", build.commit, "--board", BOARD),
                *("--source", "local", "--trigger", "local"),
                *("--profile", entry["profile"], "--build", build_id),
                *("--parts", str(len(manifest["files"])), "--built-at", build.built_at),
            ]
            if build.dirty:
                argv.append("--dirty")
            if build.branch:
                argv += ["--branch", build.branch]
            run([*argv, str(release / entry["name"])])
    except SystemExit:
        # Remove this build's partial upload; the previous complete build stays.
        subprocess.run([publisher, "--retire", "local", "--build", build_id])
        raise
    run([publisher, "--retire", "local", "--keep", build_id])


def retain_firmware_evidence(build_dir: Path, evidence: Path) -> None:
    evidence.mkdir(parents=True, exist_ok=True)
    for source, name in [
        (build_dir / "zephyr/.config", ".config"),
        (
            build_dir / "zephyr/include/generated/zephyr/devicetree_generated.h",
            "devicetree_generated.h",
        ),
        (build_dir / "zephyr/zephyr.elf", "zephyr.elf"),
        (build_dir / "zephyr/zephyr.bin", "zephyr.bin"),
        (build_dir / "zephyr/zephyr.map", "zephyr.map"),
    ]:
        if not source.is_file():
            raise SystemExit(f"required firmware evidence missing: {source}")
        shutil.copy2(source, evidence / name)


def build_application(identity: firmware_release.Identity) -> None:
    # west's pristine step runs the cleanup script of the Zephyr recorded in the old
    # build cache; after a workspace change that Zephyr may no longer exist.
    shutil.rmtree(ROOT / "build-ci-app", ignore_errors=True)
    run(
        [
            west(),
            "build",
            "--pristine=always",
            "-b",
            BOARD,
            str(APP),
            "-d",
            str(ROOT / "build-ci-app"),
            "--",
            identity.cmake_arg("application"),
        ],
        log=ARTIFACTS / "firmware" / "app-build.log",
    )
    retain_firmware_evidence(
        ROOT / "build-ci-app", ARTIFACTS / "firmware" / "application"
    )


def build() -> None:
    identity = firmware_release.identity(ROOT)
    build_application(identity)
    out = ROOT / "build-ci-app"
    evidence = ARTIFACTS / "firmware" / "application"
    for report in ("ram", "rom"):
        run(
            [west(), "build", "-d", str(out), "-t", f"{report}_report"],
            log=evidence / f"{report}-report.txt",
        )
    release = ARTIFACTS / "firmware-release"
    manifest = firmware_release.stage(
        identity, [("application", out / "zephyr/zephyr.bin")], release, BOARD
    )
    publish_local_firmware(identity, manifest, release)
    summary(
        "### Application build: PASS\n\n"
        f"Build identity: `{identity.version('application')}`. "
        "See the retained RAM/ROM reports and application evidence."
    )


def main() -> None:
    # Windows consoles and pipes default to a legacy code page; tool output is UTF-8.
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    stages = {"static": static, "build": build}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", nargs="?", choices=("all", *stages), default="all")
    parser.add_argument("--application", action="store_true")
    args = parser.parse_args()
    if args.application and args.stage != "build":
        parser.error("component selection is supported only for build")
    requested = args.stage
    selected = list(stages) if requested == "all" else [requested]
    for name in selected:
        if name not in stages:
            raise SystemExit(
                f"usage: {Path(sys.argv[0]).name} [all|{'|'.join(stages)}]"
            )
        print(f"\n== {name} ==", flush=True)
        stages[name]()


if __name__ == "__main__":
    main()
