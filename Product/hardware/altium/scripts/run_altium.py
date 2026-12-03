"""Runs build_altium.pas in Altium Designer 26 without user interaction.

    python run_altium.py <exchange file> [stages]     stages: lib,sch,pcb,compile,outputs (default: all)

Altium Designer must not be running: the script starts X2.EXE with the scripting-system command line,
waits for the marker file and closes Altium again. Afterwards the absolute paths that Altium writes
into its documents and outputs become paths relative to the repository root, and the user profile
becomes %USERPROFILE%, so that no file names a local folder.
"""

from __future__ import annotations

import io
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
ALTIUM = HERE.parent
HARDWARE = ALTIUM.parent
X2 = pathlib.Path(r"C:\Program Files\Altium\AD26\X2.EXE")
REPOSITORY = HARDWARE.parent.parent
TEXT_SUFFIXES = {".txt", ".rul", ".ldp", ".html", ".rep", ".extrep", ".drr", ".apr", ".apr_lib", ".csv", ".outjob", ".prjpcb"}
BINARY_SUFFIXES = {".pcbdoc", ".pcblib", ".schdoc", ".schlib"}


def local_prefixes() -> list[tuple[str, str]]:
    """(local prefix, replacement) pairs, longest first: the repository root and the user profile."""
    return [(str(REPOSITORY) + "\\", ""), (os.environ.get("USERPROFILE", r"C:\Users\nobody"), "%USERPROFILE%")]


def relative_text(data: bytes, encoding: str = "latin-1") -> bytes:
    text = data.decode(encoding)
    for prefix, replacement in local_prefixes():
        for variant in (prefix, prefix.replace("\\", "/")):
            text = text.replace(variant, replacement.replace("\\", "/") if "/" in variant else replacement)
    return text.encode(encoding)


def relative_binary(data: bytes) -> bytes:
    """Replaces each local prefix by a string of the same length, so that the record lengths of
    Altium's binary documents stay valid: ".\\" steps for the repository root, a padded
    %USERPROFILE% for the user profile."""
    for prefix, replacement in local_prefixes():
        for encoding in ("latin-1", "utf-16-le"):
            old = prefix.encode(encoding)
            if replacement:
                padded = replacement + "\\" * (len(prefix) - len(replacement))
            else:
                padded = ".\\" * (len(prefix) // 2) + "\\" * (len(prefix) % 2)
            new = padded.encode(encoding)
            assert len(new) == len(old)
            data = data.replace(old, new)
            data = data.replace(prefix.upper().encode(encoding), new)
    return data


def remove_local_paths(folders: list[pathlib.Path]) -> int:
    changed = 0
    for folder in folders:
        for path in folder.rglob("*"):
            if not path.is_file():
                continue
            suffix = path.suffix.lower()
            data = path.read_bytes()
            if suffix in TEXT_SUFFIXES:
                new = relative_text(data)
            elif suffix in BINARY_SUFFIXES:
                new = relative_binary(data)
            elif suffix in (".xlsx", ".zip"):
                source = zipfile.ZipFile(io.BytesIO(data))
                members = {member.filename: source.read(member) for member in source.infolist()}
                edited = {name: relative_text(content, "utf-8") if name.lower().endswith((".xml", ".rels", ".txt", ".rep")) else content
                          for name, content in members.items()}
                if edited == members:
                    continue
                buffer = io.BytesIO()
                with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as target:
                    for member in source.infolist():
                        target.writestr(member, edited[member.filename])
                new = buffer.getvalue()
            else:
                continue
            if new != data:
                path.write_bytes(new)
                changed += 1
    return changed


def main() -> int:
    data = pathlib.Path(sys.argv[1]).resolve()
    stages = sys.argv[2] if len(sys.argv) > 2 else "lib,sch,pcb,compile,outputs"
    work = pathlib.Path(tempfile.mkdtemp(prefix="altium-build-"))
    settings = work / "build_settings.txt"
    done = work / "done.txt"
    log = work / "build.log"
    settings.write_text("\r\n".join([
        f"Data={data}",
        f"Output={ALTIUM}\\",
        f"Models={HARDWARE / 'kicad' / '3dmodels'}\\",
        f"Project={ALTIUM / 'DigitalStethoscope.PrjPcb'}",
        f"OutJob={ALTIUM / 'DigitalStethoscope.OutJob'}",
        f"Netlist={work / 'altium-netlist.txt'}",
        f"Log={log}",
        f"Done={done}",
        f"Stage={stages}",
        f"Trace={1 if 'trace' in stages else 0}",
    ]) + "\r\n", encoding="utf-8")
    script = work / "build_altium.pas"
    text = (HERE / "build_altium.pas").read_text(encoding="utf-8")
    script.write_text(text.replace("%BUILD_SETTINGS%", str(settings)), encoding="utf-8")
    process = subprocess.Popen([str(X2), f"-RScriptingSystem:RunScriptFile(FileName={script}|ProcName=Run)"])
    deadline = time.time() + 1800
    while time.time() < deadline and not done.exists():
        time.sleep(3)
    time.sleep(3)
    subprocess.run(["taskkill", "/F", "/IM", "X2.EXE"], capture_output=True)
    process.wait(timeout=60)
    odb = HARDWARE / "releases" / "rev-B" / "altium-outputs" / "Fabrication" / "ODB"
    # The ODB++ output also writes an unpacked copy and a .tgz next to the zip; the zip is enough.
    shutil.rmtree(odb / "odb", ignore_errors=True)
    for archive in odb.glob("*.tgz"):
        archive.unlink()
    print("files with local paths made relative:", remove_local_paths([ALTIUM, HARDWARE / "releases" / "rev-B" / "altium-outputs"]))
    print("work folder:", work)
    if log.exists():
        print(log.read_text(encoding="utf-8", errors="replace"))
    return 0 if done.exists() else 1


if __name__ == "__main__":
    sys.exit(main())
