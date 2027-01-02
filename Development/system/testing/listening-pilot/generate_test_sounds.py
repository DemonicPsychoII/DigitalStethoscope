"""Reproduce the six synthetic WAV fixtures from the 16 kHz listening pilot.

S1 and S2 use damped low-frequency oscillations. Band-limited noise models a
systolic murmur with a crescendo-decrescendo envelope. Background noise
includes 50 Hz mains hum. The historical peak of -3 dBFS is a digital file
level. This tool performs no playback or acoustic calibration.

Run python generate_test_sounds.py NEW_DIRECTORY with the standard library.
"""

import argparse
import math
import random
import struct
import wave
from pathlib import Path

SAMPLE_RATE_HERTZ = 16000
DURATION_SECONDS = 10.0
PEAK_LEVEL = 10 ** (-3 / 20)


def damped_tone(frequencies_hertz, length_seconds, decay_seconds, phase_offset):
    sample_count = int(length_seconds * SAMPLE_RATE_HERTZ)
    attack_samples = int(0.006 * SAMPLE_RATE_HERTZ)
    samples = []
    for index in range(sample_count):
        time_seconds = index / SAMPLE_RATE_HERTZ
        envelope = math.exp(-time_seconds / decay_seconds) * min(1.0, index / attack_samples)
        value = sum(math.sin(2 * math.pi * frequency * time_seconds + phase_offset * number)
                    for number, frequency in enumerate(frequencies_hertz, start=1))
        samples.append(envelope * value / len(frequencies_hertz))
    return samples


def bandpass_noise(sample_count, low_hertz, high_hertz, generator):
    """White noise through a second-order high-pass and low-pass pair (RBJ biquads)."""
    def biquad(samples, kind, corner_hertz):
        omega = 2 * math.pi * corner_hertz / SAMPLE_RATE_HERTZ
        alpha = math.sin(omega) / (2 * 0.707)
        cosine = math.cos(omega)
        if kind == "low":
            b = [(1 - cosine) / 2, 1 - cosine, (1 - cosine) / 2]
        else:
            b = [(1 + cosine) / 2, -(1 + cosine), (1 + cosine) / 2]
        a = [1 + alpha, -2 * cosine, 1 - alpha]
        output = []
        input_history = [0.0, 0.0]
        output_history = [0.0, 0.0]
        for sample in samples:
            value = (b[0] * sample + b[1] * input_history[0] + b[2] * input_history[1]
                     - a[1] * output_history[0] - a[2] * output_history[1]) / a[0]
            input_history = [sample, input_history[0]]
            output_history = [value, output_history[0]]
            output.append(value)
        return output

    noise = [generator.gauss(0.0, 1.0) for _ in range(sample_count)]
    filtered = biquad(biquad(noise, "high", low_hertz), "low", high_hertz)
    root_mean_square = math.sqrt(sum(value * value for value in filtered) / len(filtered))
    return [value / root_mean_square for value in filtered]


def heart_sound(beats_per_minute, murmur_level, background_level, seed):
    generator = random.Random(seed)
    sample_count = int(DURATION_SECONDS * SAMPLE_RATE_HERTZ)
    signal = [0.0] * sample_count

    def add(samples, start_seconds, gain):
        start = int(start_seconds * SAMPLE_RATE_HERTZ)
        for offset, value in enumerate(samples):
            if 0 <= start + offset < sample_count:
                signal[start + offset] += gain * value

    murmur_source = bandpass_noise(sample_count, 120.0, 450.0, generator) if murmur_level else None
    beat_seconds = 60.0 / beats_per_minute
    # Systole lasts roughly a third of the cycle at resting heart rates.
    systole_seconds = 0.08 + 0.28 * beat_seconds
    beat_start = 0.25
    while beat_start < DURATION_SECONDS:
        add(damped_tone([45.0, 62.0], 0.14, 0.035, generator.random()), beat_start, 1.0)
        add(damped_tone([70.0, 95.0], 0.10, 0.025, generator.random()), beat_start + systole_seconds, 0.75)
        if murmur_source:
            murmur_start = beat_start + 0.07
            murmur_length = systole_seconds - 0.10
            first = int(murmur_start * SAMPLE_RATE_HERTZ)
            length = int(murmur_length * SAMPLE_RATE_HERTZ)
            for offset in range(length):
                position = first + offset
                if position >= sample_count:
                    break
                envelope = 1.0 - abs(2.0 * offset / length - 1.0)
                signal[position] += murmur_level * envelope * murmur_source[position]
        beat_start += beat_seconds * (1.0 + generator.uniform(-0.02, 0.02))

    if background_level:
        hiss = bandpass_noise(sample_count, 30.0, 2000.0, generator)
        for index in range(sample_count):
            time_seconds = index / SAMPLE_RATE_HERTZ
            hum = (math.sin(2 * math.pi * 50 * time_seconds) + 0.5 * math.sin(2 * math.pi * 100 * time_seconds)
                   + 0.25 * math.sin(2 * math.pi * 150 * time_seconds)) / 1.75
            signal[index] += background_level * (0.6 * hiss[index] + 0.8 * hum)

    fade_samples = int(0.02 * SAMPLE_RATE_HERTZ)
    for index in range(fade_samples):
        factor = index / fade_samples
        signal[index] *= factor
        signal[-1 - index] *= factor
    peak = max(abs(value) for value in signal)
    return [value * PEAK_LEVEL / peak for value in signal]


def write_wave(path, samples):
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(SAMPLE_RATE_HERTZ)
        output.writeframes(b"".join(struct.pack("<h", round(value * 32767)) for value in samples))


SOUNDS = {
    "R1-normal.wav": dict(beats_per_minute=72, murmur_level=0.0, background_level=0.0, seed=1),
    "R2-murmur.wav": dict(beats_per_minute=72, murmur_level=0.16, background_level=0.0, seed=2),
    "T1-normal.wav": dict(beats_per_minute=66, murmur_level=0.0, background_level=0.0, seed=3),
    "T2-systolic-murmur.wav": dict(beats_per_minute=78, murmur_level=0.12, background_level=0.0, seed=4),
    "T3-noisy-normal.wav": dict(beats_per_minute=70, murmur_level=0.0, background_level=0.06, seed=5),
    "T4-noisy-murmur.wav": dict(beats_per_minute=74, murmur_level=0.12, background_level=0.06, seed=6),
}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_folder", type=Path, help="New directory for the six WAV files")
    output_folder = parser.parse_args().output_folder
    try:
        output_folder.mkdir(parents=True)
    except FileExistsError:
        parser.error("Choose a new directory to preserve existing files.")
    for file_name, parameters in SOUNDS.items():
        write_wave(output_folder / file_name, heart_sound(**parameters))
        print(file_name)


if __name__ == "__main__":
    main()
