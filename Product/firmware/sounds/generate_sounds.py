"""Synthesize B117 demonstration loops and matching acoustic bench stimuli."""

from __future__ import annotations

import argparse
from pathlib import Path
import wave

import numpy as np
from numpy.typing import NDArray

Signal = NDArray[np.float64]
RATE = 16_000
LOOP_SECONDS = 10
TEST_SECONDS = 30
BEATS_PER_MINUTE = 72
REFERENCE_LEVEL = -26.0
INTERFERENCE_SNR = -3.0
SEED = 0xB117


def rms(samples: Signal) -> float:
    return float(np.sqrt(np.mean(np.square(samples))))


def at_level(samples: Signal, decibels: float) -> Signal:
    return samples * (10.0 ** (decibels / 20) / rms(samples))


def filtered(samples: Signal, low: float, high: float, stop: float) -> Signal:
    """Apply smooth band edges by circular convolution, keeping both ends adjacent."""
    frequencies = np.fft.rfftfreq(samples.size, 1 / RATE)
    rise = np.clip((frequencies - low) / (0.8 * low), 0, 1)
    fall = np.clip((stop - frequencies) / (stop - high), 0, 1)
    transfer = np.sin(np.minimum(rise, fall) * np.pi / 2) ** 2
    return np.fft.irfft(np.fft.rfft(samples) * transfer, n=samples.size)


def texture(
    generator: np.random.Generator,
    length: int,
    center: float,
    width_octaves: float,
) -> Signal:
    """Produce a continuous random band with a log-Gaussian amplitude spectrum."""
    frequencies = np.fft.rfftfreq(length, 1 / RATE)
    spectrum = np.fft.rfft(generator.standard_normal(length))
    spectrum[0] = 0
    distance = np.log2(frequencies[1:] / center) / width_octaves
    spectrum[1:] *= np.exp(-0.5 * distance**2)
    noise = np.fft.irfft(spectrum, n=length)
    return noise / rms(noise)


def swell(time: Signal, start: float, peak: float, end: float) -> Signal:
    rise = (time - start) / (peak - start)
    fall = (end - time) / (end - peak)
    return np.sin(np.clip(np.minimum(rise, fall), 0, 1) * np.pi / 2) ** 2


def heart_sound(
    generator: np.random.Generator, second: bool, respiration: float
) -> Signal:
    """Layer two staggered closures, damped modes and a short turbulent attack."""
    time = np.arange(round(0.23 * RATE)) / RATE
    scale = generator.uniform(0.956, 1.045)
    time = time / generator.uniform(0.965, 1.04)
    separation = (0.021 + 0.008 * respiration) if second else 0.019
    separation += generator.uniform(-0.002, 0.002)

    def mode(delay: float, frequency: float, attack: float, decay: float) -> Signal:
        elapsed = np.maximum(0, time - delay)
        tail = decay * generator.uniform(0.94, 1.06)
        envelope = (1 - np.exp(-elapsed / attack)) ** 2 * np.exp(-elapsed / tail)
        pitch = scale * frequency * generator.uniform(0.96, 1.04)
        cycles = pitch * (elapsed + 0.004 * (1 - np.exp(-elapsed / 0.025)))
        phase = generator.uniform(-0.45, 0.45)
        return envelope * np.sin(2 * np.pi * cycles + phase) / envelope.max()

    if second:
        sound = (
            0.72 * mode(0.000, 78, 0.005, 0.022)
            + 0.51 * mode(0.003, 112, 0.004, 0.017)
            + 0.20 * mode(0.006, 166, 0.003, 0.014)
            + 0.39 * mode(separation, 91, 0.005, 0.018)
            + 0.22 * mode(separation + 0.005, 141, 0.004, 0.012)
        )
        attack = swell(time, 0.001, 0.014, 0.078)
        body = swell(time, 0, 0.025, 0.102)
    else:
        sound = (
            0.54 * mode(0.000, 41, 0.012, 0.043)
            + 0.82 * mode(0.009, 58, 0.008, 0.035)
            + 0.33 * mode(0.013, 103, 0.005, 0.019)
            + 0.51 * mode(0.009 + separation, 73, 0.008, 0.032)
            + 0.21 * mode(0.015 + separation, 134, 0.005, 0.018)
            + 0.16 * mode(0.049, 48, 0.014, 0.034)
        )
        attack = swell(time, 0.007, 0.032, 0.105)
        body = swell(time, 0, 0.044, 0.153)

    sound += (
        0.145 * attack * texture(generator, time.size, 162 if second else 124, 0.80)
    )
    sound += 0.24 * body * texture(generator, time.size, 99 if second else 68, 0.72)
    fade = np.clip((0.213 - time) / 0.056, 0, 1)
    sound *= np.sin(np.pi * fade / 2) ** 2
    return sound / rms(sound)


def cardiac_pair(seconds: int, fixed_cadence: bool) -> tuple[Signal, Signal]:
    generator = np.random.default_rng(SEED + seconds)
    length = seconds * RATE
    time = np.arange(length) / RATE
    flow = np.sin(2 * np.pi * time / 5 + 0.5)
    background = 0.022 * texture(generator, length, 59, 0.91)
    background += (0.010 + 0.006 * flow) * texture(generator, length, 165, 0.83)
    heart = background.copy()
    turbulence = np.zeros_like(heart)
    lower = texture(generator, length, 154, 0.61)
    upper = texture(generator, length, 303, 0.58)
    roughness = 1 + 0.13 * np.tanh(texture(generator, length, 16, 0.85))

    count = seconds * BEATS_PER_MINUTE // 60
    intervals = np.full(count, 60 / BEATS_PER_MINUTE)
    if not fixed_cadence:
        angles = 4 * np.pi * np.arange(count) / count
        intervals += 0.021 * np.sin(angles + 0.4) + generator.normal(0, 0.004, count)
        intervals *= seconds / intervals.sum()
    onsets = np.rint((0.18 + np.cumsum(intervals) - intervals) * RATE).astype(int)

    for onset, interval in zip(onsets, intervals, strict=True):
        respiration = float(flow[onset])
        delay = 0.311 + 0.20 * (interval - 60 / BEATS_PER_MINUTE)
        delay += generator.uniform(-0.005, 0.005)
        first = heart_sound(generator, False, respiration)
        second = heart_sound(generator, True, respiration)
        first *= (1 - 0.053 * respiration) * generator.uniform(0.95, 1.05)
        second *= (0.58 + 0.035 * respiration) * generator.uniform(0.93, 1.07)
        heart[onset : onset + first.size] += first
        closing = onset + round(delay * RATE)
        heart[closing : closing + second.size] += second

        region = slice(onset, closing)
        elapsed = np.arange(closing - onset) / RATE
        peak = delay * generator.uniform(0.52, 0.61)
        strength = swell(elapsed, 0.046, peak, delay - 0.008) ** 0.70
        jet = 0.60 * lower[region] + (0.35 + 0.57 * strength) * upper[region]
        turbulence[region] = (
            strength * jet * roughness[region] * generator.uniform(0.92, 1.08)
        )

    heart = filtered(heart, 19, 315, 485)
    turbulence = filtered(turbulence, 69, 605, 860)
    murmur = heart + at_level(turbulence, -2.5) * rms(heart)
    return at_level(heart, REFERENCE_LEVEL), at_level(murmur, REFERENCE_LEVEL - 0.5)


def breathing() -> Signal:
    generator = np.random.default_rng(SEED + 1)
    length = RATE * LOOP_SECONDS
    time = np.arange(length) / RATE
    inhale = (
        swell(time, 0.145, 1.32, 2.035) ** 0.74
        + 0.91 * swell(time, 4.93, 6.24, 6.99) ** 0.78
    )
    exhale = (
        0.69 * swell(time, 2.105, 2.89, 4.635) ** 0.75
        + 0.73 * swell(time, 7.07, 7.92, 9.84) ** 0.81
    )
    flow = inhale + exhale
    variation = 1 + 0.13 * np.tanh(texture(generator, length, 5, 1.10))
    body = texture(generator, length, 127, 0.78)
    air = texture(generator, length, 244, 0.74)
    detail = texture(generator, length, 479, 0.62)
    breath = (0.53 * inhale + 0.73 * exhale) * body
    breath += flow * air + (0.57 * inhale**1.5 + 0.29 * exhale) * detail
    breath *= variation * (1 + 0.065 * np.tanh(texture(generator, length, 23, 0.78)))
    breath += 0.026 * texture(generator, length, 96, 0.84)
    return at_level(filtered(breath, 41, 840, 1200), REFERENCE_LEVEL - 1)


def bench_signals() -> dict[str, Signal]:
    reference, _ = cardiac_pair(TEST_SECONDS, True)
    generator = np.random.default_rng(SEED + 2)
    length = reference.size
    time = np.arange(length) / RATE

    dropout = reference.copy()
    fade = np.sin(np.linspace(0, np.pi / 2, RATE // 50)) ** 2
    dropout[10 * RATE - fade.size : 10 * RATE] *= fade[::-1]
    dropout[10 * RATE : 20 * RATE] = 0
    dropout[20 * RATE : 20 * RATE + fade.size] *= fade

    room = texture(generator, length, 118, 1.06)
    room += 0.33 * texture(generator, length, 365, 0.74)
    quiet = at_level(filtered(room, 22, 710, 1050), -54)

    rub = texture(generator, length, 78, 0.82)
    rub += 0.47 * texture(generator, length, 238, 0.87)
    rub *= 1 + 0.57 * np.tanh(texture(generator, length, 1.8, 1.3))
    hum = np.sin(2 * np.pi * 50 * time) + 0.28 * np.sin(2 * np.pi * 100 * time + 0.4)
    disturbance = filtered(rub + 0.81 * hum, 20, 710, 1050)
    interference = reference + at_level(disturbance, REFERENCE_LEVEL - INTERFERENCE_SNR)

    return {
        "reference_72bpm": reference,
        "dropout": dropout,
        "quiet": quiet,
        "interference": interference,
    }


def write_signal(path: Path, signal: Signal, *, embedded: bool, write_wave: bool = True) -> None:
    codes = np.rint(signal * 32768)
    if not np.all(np.abs(codes) < 32768):
        raise ValueError(f"{path.name} exceeds signed PCM range")
    payload = codes.astype("<i2").tobytes()
    if embedded:
        path.with_suffix(".pcm").write_bytes(payload)
    if not write_wave:
        return
    with wave.open(str(path.with_suffix(".wav")), "wb") as stream:
        stream.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        stream.writeframes(payload)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--embedded-only", action="store_true")
    options = parser.parse_args()
    destination = options.output
    tests = destination / "tests"
    destination.mkdir(parents=True, exist_ok=True)
    heart, murmur = cardiac_pair(LOOP_SECONDS, False)
    for name, signal in (
        ("heart", heart),
        ("murmur", murmur),
        ("breathing", breathing()),
    ):
        write_signal(destination / name, signal, embedded=True, write_wave=not options.embedded_only)
    if options.embedded_only:
        return
    tests.mkdir(exist_ok=True)
    for name, signal in bench_signals().items():
        write_signal(tests / name, signal, embedded=False)


if __name__ == "__main__":
    main()
