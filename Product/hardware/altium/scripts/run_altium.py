"""Runs build_altium.pas in Altium Designer 26 without user interaction.

    python run_altium.py <exchange file> [stages]     stages: lib,sch,pcb,compile,outputs (default: all),
                                                     verify, drc
With both 'pcb' and 'outputs', the output job runs in a second session on the saved project. After the outputs,
altium_output_checks.py compares them with the KiCad release files, run through uv; a difference fails the run.

Altium Designer must not be running: the script starts X2.EXE with the scripting-system command line,
waits for the marker file and ends that Altium process again, and no other. Afterwards the absolute paths
that Altium writes into its documents and outputs become paths relative to the repository root, and the
user profile becomes %USERPROFILE%, so that no file names a local folder.

After the 'pcb' stage the PCB's online and batch design rule checks get the rule kinds of the exchange
file's RULE records, and nothing else: silkscreen, solder mask and component clearance stay out of them.
'verify' prints the layer stack, rules, keep-outs, locked copper and rule tests of the built PCB; 'drc' runs
the batch design rule check of the output job and prints its summary. The report goes to the work folder;
the report in the release folder stays as it was.
"""

from __future__ import annotations

import html
import io
import os
import pathlib
import re
import shutil
import struct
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
PCB_DOCUMENT = ALTIUM / "DigitalStethoscope.PcbDoc"
REPORTS = HARDWARE / "releases" / "rev-B" / "altium-outputs" / "Reports"
OUTPUT_CHECKS = ["uv", "run", "--python", "3.12", "--with", "gerbonara", "--with", "numpy", "--with", "scipy",
                 "--with", "pillow", "python", str(HERE / "altium_output_checks.py")]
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


def altium_processes() -> list[int]:
    output = subprocess.run(["tasklist", "/FI", "IMAGENAME eq X2.EXE", "/FO", "CSV", "/NH"], capture_output=True, text=True).stdout
    return [int(line.split('","')[1]) for line in output.splitlines() if line.startswith('"X2.EXE"')]


def run_script(script: pathlib.Path, done: pathlib.Path, timeout: float) -> bool:
    """Runs a DelphiScript procedure Run in a new Altium instance, waits for the marker file and ends that
    instance. Returns whether the marker appeared."""
    if altium_processes():
        raise SystemExit("Altium Designer is running; close it first")
    process = subprocess.Popen([str(X2), f"-RScriptingSystem:RunScriptFile(FileName={script}|ProcName=Run)"])
    deadline = time.time() + timeout
    while time.time() < deadline and not done.exists():
        time.sleep(3)
    time.sleep(3)
    subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
    process.wait(timeout=60)
    return done.exists()


def set_design_rule_check_sets(document: pathlib.Path, rule_kinds: list[str]) -> None:
    """Writes the rule kinds into the online and batch rule sets of the PCB's design rule checker options.
    The scripting interface has no access to these options, so the stream of the compound file is rewritten."""
    import pythoncom
    from win32com import storagecon

    mode = storagecon.STGM_READWRITE | storagecon.STGM_SHARE_EXCLUSIVE
    storage = pythoncom.StgOpenStorage(str(document), None, mode, None, 0)
    options = storage.OpenStorage("Design Rule Checker Options6", None, mode, None, 0)
    stream = options.OpenStream("Data", None, mode, 0)
    size = stream.Stat()[2]
    data = stream.Read(size)
    text = data[4:].decode("latin-1")
    kinds = ",".join(sorted(rule_kinds, key=int))
    for key in ("RULESETTOCHECK", "ONLINERULESETTOCHECK"):
        text, count = re.subn(rf"\|{key}=[0-9,]*\|", f"|{key}={kinds}|", text)
        if count != 1:
            raise SystemExit(f"{key} not found in the design rule checker options of {document}")
    body = text.encode("latin-1")
    stream.SetSize(4 + len(body))
    stream.Seek(0, 0)
    stream.Write(struct.pack("<I", len(body)) + body)
    stream.Commit(0)
    del stream
    options.Commit(0)
    del options
    storage.Commit(0)
    del storage
    print("design rule check sets:", kinds)


def report_summary(report: pathlib.Path) -> str:
    """The summary of an Altium design rule check report: total and the rules with violations."""
    text = report.read_text(encoding="utf-8", errors="replace")
    total = re.search(r"Rule Violations:</td>\s*<td[^>]*></td>\s*<td[^>]*>(\d+)", text)
    lines = [f"rule violations: {total.group(1) if total else '?'}"]
    for name, count in re.findall(r'<td class="column1"><a href="#[^"]*">([^<]*)</a></td>\s*<td class="column2">(\d+)</td>', text):
        lines.append(f"  {count:>5}  {html.unescape(name)}")
    if "DRC was stopped" in text:
        lines.append("  the check stopped at its violation limit")
    return "\n".join(lines)


def main() -> int:
    data = pathlib.Path(sys.argv[1]).resolve()
    stages = sys.argv[2] if len(sys.argv) > 2 else "lib,sch,pcb,compile,outputs"
    names = stages.split(",")
    if "pcb" in names and "outputs" in names:
        # The output job runs in a new session on the saved project: in the session that built the PCB,
        # Altium plots the internal planes before it has joined the vias to the split planes, and runs the
        # design rule check before the rule kinds are set.
        built = session(data, ",".join(name for name in names if name != "outputs"))
        result = session(data, "compile,outputs") if built == 0 else built
    else:
        result = session(data, stages)
    if result == 0 and "outputs" in names:
        result = subprocess.run(OUTPUT_CHECKS).returncode
    return result


def session(data: pathlib.Path, stages: str) -> int:
    """One Altium session with the given stages; 0 if it finished."""
    work = pathlib.Path(tempfile.mkdtemp(prefix="altium-build-"))
    settings = work / "build_settings.txt"
    done = work / "done.txt"
    log = work / "build.log"
    rule_kinds = work / "drc-rule-kinds.txt"
    verification = work / "verification.txt"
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
        f"DrcRuleKinds={rule_kinds}",
        f"Verification={verification}",
    ]) + "\r\n", encoding="utf-8")
    script = work / "build_altium.pas"
    text = (HERE / "build_altium.pas").read_text(encoding="utf-8")
    script.write_text(text.replace("%BUILD_SETTINGS%", str(settings)), encoding="utf-8")
    kept_reports = {path: path.read_bytes() for path in REPORTS.rglob("*") if path.is_file()} if "drc" in stages else {}
    finished = run_script(script, done, 1800)
    if kept_reports:
        for path in REPORTS.rglob("*"):
            if path.is_file() and path.read_bytes() != kept_reports.get(path):
                shutil.copy(path, work / path.name)
                print("design rule check report:", work / path.name)
                print(report_summary(work / path.name))
                if path in kept_reports:
                    path.write_bytes(kept_reports[path])
                else:
                    path.unlink()
    if "pcb" in stages and rule_kinds.exists():
        set_design_rule_check_sets(PCB_DOCUMENT, rule_kinds.read_text(encoding="utf-8").split())
    odb = HARDWARE / "releases" / "rev-B" / "altium-outputs" / "Fabrication" / "ODB"
    # The ODB++ output also writes an unpacked copy and a .tgz next to the zip; the zip is enough.
    shutil.rmtree(odb / "odb", ignore_errors=True)
    for archive in odb.glob("*.tgz"):
        archive.unlink()
    print("files with local paths made relative:", remove_local_paths([ALTIUM, HARDWARE / "releases" / "rev-B" / "altium-outputs"]))
    print("work folder:", work)
    if log.exists():
        print(log.read_text(encoding="utf-8", errors="replace"))
    if verification.exists():
        print(verification.read_text(encoding="utf-8", errors="replace"))
    return 0 if finished else 1


if __name__ == "__main__":
    sys.exit(main())
