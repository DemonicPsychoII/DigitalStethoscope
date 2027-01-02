"""Check corruption outside the loadable payloads using copies of an ESP32-S3 build."""

import argparse
from pathlib import Path
import struct
import tempfile

from independent.test_image_boundaries import (
    BINARY,
    TARGETS,
    Workspace,
    expect_accept,
    present_artifacts,
    run_verifier,
)


def corruption_offsets(image: bytes) -> dict[str, int]:
    end = 24
    for _ in range(image[1]):
        end += 8 + struct.unpack_from("<I", image, end + 4)[0]
    after_checksum = (end | 15) + 1
    first_flash_payload = (after_checksum + 65535) & ~65535
    return {
        "write protect pin": 8,
        "minimum chip revision": 15,
        "maximum chip revision": 17,
        "checksum padding": end,
        "alignment length": after_checksum + 4,
        "mapped segment length": first_flash_payload - 4,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=TARGETS)
    parser.add_argument("build_directory", type=Path)
    arguments = parser.parse_args()
    target = arguments.target
    source = arguments.build_directory
    failures = 0
    with tempfile.TemporaryDirectory() as temporary:
        workspace = Workspace(
            Path(temporary), {target: source}, {target: present_artifacts(source)}
        )
        directory = workspace.copy(target)
        accepted, detail = expect_accept(target, directory)
        if not accepted:
            raise RuntimeError(f"Clean {target} rejected. {detail}")
        binary = directory / BINARY
        original = binary.read_bytes()
        for field, offset in corruption_offsets(original).items():
            changed = bytearray(original)
            changed[offset] ^= 0x40
            binary.write_bytes(changed)
            report = Path(temporary) / f"corrupt-{offset}.json"
            result = run_verifier(target, directory, report)
            passed = result.returncode != 0 and not report.exists()
            print("PASS" if passed else "FAIL", target, field)
            failures += int(not passed)
    return int(failures > 0)


if __name__ == "__main__":
    raise SystemExit(main())
