"""Inspect the delivered B117 WAVs and raw buffers independently of synthesis."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import wave

import numpy as np
from numpy.typing import NDArray

Signal = NDArray[np.float64]
RATE = 16_000
FULL_SCALE = 32768
LOOPS = {"heart": (19, 485), "murmur": (19, 860), "breathing": (41, 1200)}
FIXTURES = ("reference_72bpm", "dropout", "quiet", "interference")


def check(condition: bool | np.bool_, message: str) -> None:
    if not condition:
        raise ValueError(message)


def decibels(ratio: float) -> float:
    return round(20 * float(np.log10(ratio)), 4)


def rms(samples: Signal) -> float:
    return float(np.sqrt(np.mean(samples**2)))


def read_audio(path: Path, loop: bool) -> Signal:
    frames = (10 if loop else 30) * RATE
    with wave.open(str(path), "rb") as stream:
        actual = stream.getparams()[:5]
        check(actual == (1, 2, RATE, frames, "NONE"), f"{path.name} format {actual}")
        payload = stream.readframes(frames)
    check(len(payload) == frames * 2, f"{path.name} truncated")
    if loop:
        check(
            path.with_suffix(".pcm").read_bytes() == payload,
            f"{path.name} raw/WAV mismatch",
        )
    return np.frombuffer(payload, dtype="<i2").astype(np.float64)


def measure(name: str, samples: Signal) -> dict[str, object]:
    check(samples.any(), f"{name} contains only silence")
    spectrum = np.fft.rfft(samples)
    power = np.abs(spectrum) ** 2
    power[1:-1] *= 2
    power /= power.sum()
    frequency = np.fft.rfftfreq(samples.size, 1 / RATE)
    # The original Nyquist bin splits into positive and negative frequencies.
    spectrum[-1] *= 0.5
    interpolated = 4 * np.fft.irfft(spectrum, n=4 * samples.size)
    peak = float(np.max(np.abs(samples)))
    interpolated_peak = float(np.max(np.abs(interpolated)))
    level = rms(samples)
    check(interpolated_peak < 0.60 * FULL_SCALE, f"{name} peak headroom")
    check(abs(samples.mean()) < 0.1, f"{name} DC offset")
    summary: dict[str, object] = {
        "samples": samples.size,
        "rms_dbfs": decibels(level / FULL_SCALE),
        "sample_peak_dbfs": decibels(peak / FULL_SCALE),
        "peak_4x_dbfs": decibels(interpolated_peak / FULL_SCALE),
        "crest_db": decibels(peak / level),
        "mean_codes": round(float(samples.mean()), 6),
        "centroid_hz": round(float(np.sum(power * frequency)), 2),
        "dominant_bin_hz": round(float(frequency[power.argmax()]), 2),
        "dominant_bin_percent": round(100 * float(power.max()), 4),
        "band_40_150_hz_percent": round(
            100 * float(power[(frequency >= 40) & (frequency <= 150)].sum()), 3
        ),
    }
    if name in LOOPS:
        low, high = LOOPS[name]
        outside = float(power[(frequency < low) | (frequency >= high)].sum())
        difference = samples - np.roll(samples, 1)
        curvature = difference - np.roll(difference, 1)
        seam_energy = rms(np.r_[difference[-80:], difference[:80]])
        check(14 < decibels(peak / level) < 21, f"{name} crest")
        check(-27.01 <= decibels(level / FULL_SCALE) <= -25.99, f"{name} level")
        check(outside < 1e-6 and power.max() < 0.03, f"{name} leakage or dominant tone")
        check(abs(difference[0]) <= rms(difference), f"{name} seam step")
        check(max(abs(curvature[:2])) <= 2 * rms(curvature), f"{name} seam slope")
        check(seam_energy < rms(difference), f"{name} seam transient")
        summary.update(
            {
                "outside_band_db_relative": decibels(outside**0.5),
                "band_limits_hz": [low, high],
                "wrap_step_codes": int(difference[0]),
                "wrap_curvature_codes": curvature[:2].astype(int).tolist(),
                "wrap_10ms_difference_rms_relative_db": decibels(
                    seam_energy / rms(difference)
                ),
            }
        )
    return summary


def event_peaks(samples: Signal, frame: int, threshold: float) -> list[int]:
    """Group energetic frames, bridging gaps of one frame inside a sound."""
    energy = np.mean(samples.reshape(-1, frame) ** 2, axis=1)
    active = np.flatnonzero(energy > (FULL_SCALE * 10 ** (threshold / 20)) ** 2)
    groups = np.split(active, np.flatnonzero(np.diff(active) > 2) + 1)
    return [
        int(group[energy[group].argmax()]) * frame for group in groups if group.size
    ]


def check_structure(signals: dict[str, Signal]) -> dict[str, object]:
    heart = signals["heart"]
    reference = signals["reference_72bpm"]
    peaks = np.array(event_peaks(heart, 320, -28))
    check(peaks.size == 24, "Expected twelve pairs of heart sounds")
    delay = peaks[1::2] - peaks[::2]
    intervals = np.diff(np.r_[peaks[::2], peaks[0] + heart.size])
    check(
        np.all((delay >= 0.24 * RATE) & (delay <= 0.36 * RATE)), "Heart sound spacing"
    )
    check(
        np.all((intervals >= 0.75 * RATE) & (intervals <= 0.92 * RATE)), "Beat spacing"
    )
    check(
        len(event_peaks(reference, 320, -28)) == 72,
        "Expected 36 pairs in the reference",
    )

    regions = heart[peaks[:, None] + np.arange(-round(0.05 * RATE), round(0.12 * RATE))]
    energy = np.mean(regions**2, axis=1)
    check(np.all(energy[::2] > energy[1::2]), "First heart sound must dominate")
    frequency = np.fft.rfftfreq(regions.shape[1], 1 / RATE)
    power = np.abs(np.fft.rfft(regions, axis=1)) ** 2
    centroids = np.sum(power * frequency, axis=1) / power.sum(axis=1)
    check(
        np.all(centroids[1::2] > centroids[::2]), "Second heart sound must be brighter"
    )
    middle = peaks[::2, None] + np.arange(round(0.10 * RATE), round(0.19 * RATE))
    contrast = decibels(rms(signals["murmur"][middle]) / rms(heart[middle]))
    check(contrast > 12, "Insufficient energy between the sounds of each pair")
    breath = event_peaks(signals["breathing"], 800, -35)
    check(len(breath) == 4, "Expected two inspiration/expiration cycles")

    dropout = signals["dropout"]
    check(not dropout[10 * RATE : 20 * RATE].any(), "Dropout contains nonzero samples")
    outside = np.r_[0 : 10 * RATE - 320, 20 * RATE + 320 : 30 * RATE]
    check(
        np.array_equal(reference[outside], dropout[outside]),
        "Dropout alters intact signal",
    )
    check(abs(decibels(rms(signals["quiet"]) / FULL_SCALE) + 54) < 0.01, "Quiet level")
    residual = signals["interference"] - reference
    snr = decibels(rms(reference) / rms(residual))
    check(abs(snr + 3) < 0.01, "Interference SNR")
    check(
        np.argmax(np.abs(np.fft.rfft(residual))) == 50 * 30, "Missing 50 Hz component"
    )
    return {
        "heart_pairs": peaks.size // 2,
        "heart_peak_spacing_ms": [
            int(value) * 1000 / RATE for value in (delay.min(), delay.max())
        ],
        "beat_peak_spacing_ms": [
            int(value) * 1000 / RATE for value in (intervals.min(), intervals.max())
        ],
        "first_to_second_level_db": decibels(rms(regions[::2]) / rms(regions[1::2])),
        "first_second_median_centroids_hz": [
            round(float(np.median(centroids[index::2])), 2) for index in (0, 1)
        ],
        "murmur_mid_interval_gain_db": contrast,
        "breath_peak_seconds": [index / RATE for index in breath],
        "reference_pairs": 36,
        "dropout_seconds": [10, 20],
        "interference_snr_db": snr,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sounds", type=Path, default=Path(__file__).resolve().parent)
    folder = parser.parse_args().sounds
    signals: dict[str, Signal] = {}
    measurements: dict[str, dict[str, object]] = {}
    digests: dict[str, str] = {}
    for name in (*LOOPS, *FIXTURES):
        path = (folder if name in LOOPS else folder / "tests") / f"{name}.wav"
        signals[name] = read_audio(path, name in LOOPS)
        measurements[name] = measure(name, signals[name])
        for file in [path, path.with_suffix(".pcm")] if name in LOOPS else [path]:
            digests[file.relative_to(folder).as_posix()] = hashlib.sha256(
                file.read_bytes()
            ).hexdigest()
    report = {
        "sample_rate_hz": RATE,
        "structure": check_structure(signals),
        "measurements": measurements,
        "sha256": digests,
    }
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
