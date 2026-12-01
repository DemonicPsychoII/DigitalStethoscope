"""Runs build_altium.pas in Altium Designer 26 without user interaction.

    python run_altium.py <exchange file> [stages]     stages: lib,sch,pcb,compile,outputs (default: all)

Altium Designer must not be running: the script starts X2.EXE with the scripting-system command line,
waits for the marker file and closes Altium again.
"""

from __future__ import annotations

import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent
ALTIUM = HERE.parent
HARDWARE = ALTIUM.parent
X2 = pathlib.Path(r"C:\Program Files\Altium\AD26\X2.EXE")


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
    script.write_text(text.replace(r"C:\Users\nicop\pcbwork\altium\build_settings.txt", str(settings)), encoding="utf-8")
    process = subprocess.Popen([str(X2), f"-RScriptingSystem:RunScriptFile(FileName={script}|ProcName=Run)"])
    deadline = time.time() + 1800
    while time.time() < deadline and not done.exists():
        time.sleep(3)
    time.sleep(3)
    subprocess.run(["taskkill", "/F", "/IM", "X2.EXE"], capture_output=True)
    process.wait(timeout=60)
    odb = HARDWARE / "releases" / "rev-A" / "altium-outputs" / "Fabrication" / "ODB"
    # The ODB++ output also writes an unpacked copy and a .tgz next to the zip; the zip is enough.
    shutil.rmtree(odb / "odb", ignore_errors=True)
    for archive in odb.glob("*.tgz"):
        archive.unlink()
    print("work folder:", work)
    if log.exists():
        print(log.read_text(encoding="utf-8", errors="replace"))
    return 0 if done.exists() else 1


if __name__ == "__main__":
    sys.exit(main())
