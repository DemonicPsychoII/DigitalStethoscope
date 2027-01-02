"""Verify the synthetic pilot sounds against the original six files."""

import hashlib
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path


GENERATOR = Path(__file__).with_name("generate_test_sounds.py")
EXPECTED = {
    "R1-normal.wav": "fbd3e428afda17fd35fdd27c245f9e574023e17d62e9451364a27f43ea77696c",
    "R2-murmur.wav": "9c9416ce72a11f334125c6d8c1854bc22a5627a72acf2bb5f5934f8e16456ceb",
    "T1-normal.wav": "c2de23b11154028df8d46455f00c3b4305d6c93d559ae761c83559278f543aad",
    "T2-systolic-murmur.wav": "9a38e047f787790015561bdd6f667ae504775cf87874c468f23476c059018bd0",
    "T3-noisy-normal.wav": "31c9390ed57e7a8124e987b00b31bfe662de1138e68b4914dbc24b78a139f4f3",
    "T4-noisy-murmur.wav": "a01562367f2c6340561e7093b18b4557c1e05e9bcceae85ece794a15d6fedb83",
}


class PilotSoundsTest(unittest.TestCase):
    def test_pilot_files(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "pilot sounds"
            subprocess.run([sys.executable, GENERATOR, output], check=True, capture_output=True)
            self.assertEqual({p.name for p in output.iterdir()}, set(EXPECTED))
            for name, digest in EXPECTED.items():
                with self.subTest(name=name):
                    path = output / name
                    with wave.open(str(path), "rb") as sound:
                        self.assertEqual(sound.getparams()[:4], (1, 2, 16000, 160000))
                    self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)

    def test_existing_directory_is_untouched(self):
        with tempfile.TemporaryDirectory() as folder:
            original = Path(folder) / "R1-normal.wav"
            original.write_bytes(b"keep")
            run = subprocess.run([sys.executable, GENERATOR, folder], capture_output=True)
            self.assertEqual(run.returncode, 2)
            self.assertEqual(list(Path(folder).iterdir()), [original])
            self.assertEqual(original.read_bytes(), b"keep")


if __name__ == "__main__":
    unittest.main()
