"""Run the production stream against deterministic host substitutes and measure its FIR response."""

import argparse
import array
import math
import os
from pathlib import Path
import random
import shutil
import subprocess

TESTS = Path(__file__).resolve().parent
STREAM = TESTS.parents[3] / "firmware/stream"
HEADERS = ("kernel", "devicetree", "device", "spinlock", "drivers/gpio", "drivers/i2s", "drivers/i2c",
           "drivers/pinctrl", "sys/util")


def compile_program(compiler, work, name, sources, sanitize):
    program = work / (name + (".exe" if os.name == "nt" else ""))
    includes = [work / "include", STREAM, STREAM.parent / "port", TESTS]
    if Path(compiler).stem.lower() == "cl":
        command = [compiler, "/nologo", "/std:c11", "/W4", "/WX", "/O2", "/D_CRT_SECURE_NO_WARNINGS"]
        command.extend("/I" + str(folder) for folder in includes)
        command.extend([*sources, "/Fe:" + str(program)])
    else:
        command = [compiler]
        if Path(compiler).stem.lower() == "zig":
            command.append("cc")
        command.extend(["-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-Wpedantic", "-Wshadow", "-Wconversion"])
        if os.name != "nt":
            command.append("-pthread")
        if sanitize:
            command.extend(["-g", "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                            "-fno-omit-frame-pointer", "-no-pie"])
        command.extend("-I" + str(folder) for folder in includes)
        command.extend([*sources, "-o", program])
    environment = dict(os.environ, ZIG_LOCAL_CACHE_DIR=str(work / "zig-local"),
                       TEMP=str(work), TMP=str(work), TMPDIR=str(work))
    subprocess.run(command, cwd=work, env=environment, check=True)
    return program


def check_stream(program, work):
    def run(*arguments):
        return subprocess.run([program, *arguments], cwd=work, check=True, timeout=30, stdout=subprocess.PIPE,
                              text=True).stdout.strip()

    print(run(), flush=True)
    print(run("revoked"), flush=True)
    print(run("clip-selection"), flush=True)
    print(run("selected-inhibit"), flush=True)
    # Each fault gets a fresh boot. Production has no facility to clear the inhibit latch.
    cases = run("list").splitlines()
    assert cases and len(cases) == len(set(cases))
    for case in cases:
        run(case)
    competing = sum(case.startswith("TEST_INHIBIT_") for case in cases)
    print(f"{len(cases)} isolated fault cases passed, including {competing} competing-thread inhibit cases.", flush=True)
    transfers = int(run("count"))
    assert transfers > 0
    for fault in ("nack", "busy"):
        for position in range(1, transfers + 1):
            run(fault, str(position))
    print(f"I2C NACK and bus acquisition failure each passed at all {transfers} transfer positions.", flush=True)


def check_filter(program, work):
    generator = random.Random(117)
    source = work / "stereo.bin"
    destination = work / "mono.bin"

    def convert(samples):
        assert len(samples) % 128 == 0
        stereo = array.array("i")
        assert stereo.itemsize == 4
        for sample in samples:
            assert sample % 4096 == 0
            stereo.extend([sample | generator.randrange(4096), generator.randrange(-(1 << 31), 1 << 31)])
        source.write_bytes(stereo.tobytes())
        subprocess.run([program, source, destination], cwd=work, check=True)
        mono = array.array("i")
        mono.frombytes(destination.read_bytes())
        assert len(mono) == len(samples) // 2
        assert all(sample % 256 == 0 for sample in mono)
        return mono.tolist()

    levels = [0, -4096, 4096, -(1 << 31), (1 << 31) - 4096, 0x45678000, -0x45678000]
    result = convert([value for value in levels for _ in range(256)])
    for index, value in enumerate(levels):
        assert result[128 * index + 64:128 * (index + 1)] == [value] * 64
    assert min(result) == -(1 << 31)
    assert max(result) == (1 << 31) - 256

    # Two input phases expose every coefficient of a decimating impulse response.
    amplitude = 1 << 30
    impulse = [0] * 512
    for offset in (0, 127, 256, 383):
        impulse[offset] = amplitude
    result = convert(impulse)
    odd = result[:47]
    even = result[63:111]
    assert result[47:63] == [0] * 16
    assert result[111:128] == [0] * 17
    assert result[128:] == result[:128]
    taps = [0] * 95
    taps[::2] = even
    taps[1::2] = odd
    assert taps == taps[::-1]
    assert max(taps) == taps[47]
    assert abs(sum(taps) - amplitude) <= 4096

    def magnitude(frequency):
        omega = math.tau * frequency / 32000
        response = taps[47] + 2 * math.fsum(taps[47 - index] * math.cos(index * omega) for index in range(1, 48))
        return abs(response / amplitude)

    pass_error = max(abs(20 * math.log10(magnitude(frequency))) for frequency in range(0, 6001, 5))
    stop_peak = 20 * math.log10(max(magnitude(frequency) for frequency in range(8000, 16001, 5)))
    assert pass_error < 0.001, pass_error
    assert stop_peak < -96, stop_peak
    print(f"Impulse response, 5 Hz grid: max |gain| error 0–6 kHz = {pass_error:.6f} dB, peak 8–16 kHz = {stop_peak:.2f} dB.")

    ratios = {}
    for frequency in [20, 100, 1000, 6000, 8000, 8250, 10000, 12000, 15900]:
        samples = [round(0.5 * (1 << 19) * math.cos(math.tau * frequency * i / 32000)) * 4096 for i in range(3328)]
        output = convert(samples)[64:]
        ratio = math.sqrt(2 * sum(value * value for value in output) / len(output)) / amplitude
        ratios[frequency] = 20 * math.log10(max(ratio, 1e-12))
        if frequency <= 6000:
            assert abs(ratios[frequency]) < 0.002, ratios
        else:
            assert ratios[frequency] < -90, ratios
    print("Signed sample alignment, saturation, ignored slot, cross-block history and nine tone checks passed.")


def main():
    if not __debug__:
        raise RuntimeError("Run Python without -O so all checks execute")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True, help="directory for generated headers, binaries and vectors")
    parser.add_argument("--cc", default=os.environ.get("CC"), help="path or name of a C compiler (gcc, clang, zig or cl)")
    parser.add_argument("--sanitize", action="store_true", help="enable AddressSanitizer and UndefinedBehaviorSanitizer on Linux")
    args = parser.parse_args()
    compiler = args.cc or next((path for name in ("cc", "clang", "gcc", "zig", "cl") if (path := shutil.which(name))), None)
    if not compiler:
        parser.error("provide a C compiler with --cc")
    if args.sanitize and os.name == "nt":
        parser.error("--sanitize needs a Linux GCC or Clang toolchain")
    work = args.work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    for header in HEADERS:
        path = work / "include" / "zephyr" / (header + ".h")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('#include "mock_zephyr.h"\n', encoding="ascii")
    stream_test = compile_program(compiler, work, "stream_test", [*sorted(STREAM.glob("*.c")), TESTS / "stream_test.c"],
                                  args.sanitize)
    check_stream(stream_test, work)
    filter_probe = compile_program(compiler, work, "filter_probe", [STREAM / "pilot_microphone.c", TESTS / "filter_probe.c"],
                                   args.sanitize)
    check_filter(filter_probe, work)


if __name__ == "__main__":
    main()
