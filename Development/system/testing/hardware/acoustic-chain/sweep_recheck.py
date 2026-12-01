"""Re-check of the exciter frequency-response measurement: sweep method, single tones, low level.

Usage: sweep_recheck.py <session directory> <output JSON>

The session directory holds stimuli/manifest.json, test/ and round2/ as written by the exciter
session. The sweep analysis repeats the method of the original analysis (Farina deconvolution
with an inverse filter, capture clock correction, a window from 50 ms before to 500 ms after the
impulse peak, division by the deconvolved clean sweep), so its values are directly comparable.
Needs NumPy, SciPy and soundfile.
"""

from __future__ import annotations

import hashlib
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import soundfile
from scipy import signal

CAPTURE_RATE_HZ = 16000
# Impulse-response window of the original analysis: 50 ms before to 500 ms after the peak.
ANALYSED_WINDOW_SECONDS = (0.05, 0.5)
WINDOW_FADE_FRACTION = 0.2
FFT_LENGTH = 16384
NOISE_WINDOW_DELAY_SECONDS = 1.0
TONE_SETTLE_SECONDS = 0.3
TONE_END_MARGIN_SECONDS = 0.1
REFERENCE_FREQUENCY_HZ = 2500.0
# IEC 61260-1 base-ten band centres, labelled with the ISO 266 preferred numbers.
THIRD_OCTAVE_NOMINAL_HZ = (
    10, 12.5, 16, 20, 25, 31.5, 40, 50, 63, 80, 100, 125, 160, 200, 250, 315, 400, 500,
    630, 800, 1000, 1250, 1600, 2000, 2500, 3150, 4000,
)  # fmt: skip


@dataclass(frozen=True)
class Sweep:
    start_hz: float
    stop_hz: float
    seconds: float
    fade_in_seconds: float
    fade_out_seconds: float

    @property
    def logarithmic_span(self) -> float:
        return math.log(self.stop_hz / self.start_hz)

    def seconds_at(self, frequency_hz: float) -> float:
        return (
            self.seconds
            * math.log(frequency_hz / self.start_hz)
            / self.logarithmic_span
        )

    def frequency_at(self, seconds: float) -> float:
        return self.start_hz * math.exp(seconds * self.logarithmic_span / self.seconds)


@dataclass(frozen=True)
class SweepTrain:
    sweep: Sweep
    repetitions: int
    gap_seconds: float
    leading_silence_seconds: float

    @property
    def period_seconds(self) -> float:
        return self.sweep.seconds + self.gap_seconds

    def start_indices(self, rate_hz: float) -> list[int]:
        return [
            round(
                (self.leading_silence_seconds + index * self.period_seconds) * rate_hz
            )
            for index in range(self.repetitions)
        ]


def band_centre_hz(nominal_hz: float) -> float:
    """Exact base-ten midband frequency 1000 Hz x 10^(x/10) closest to a nominal value."""
    return 1000.0 * 10 ** (round(10 * math.log10(nominal_hz / 1000.0)) / 10)


def band_edges_hz(nominal_hz: float) -> tuple[float, float]:
    centre = band_centre_hz(nominal_hz)
    return centre * 10**-0.05, centre * 10**0.05


def train_from_manifest(entry: dict) -> SweepTrain:
    train = entry["train"]
    sweep = train["sweep"]
    return SweepTrain(
        sweep=Sweep(
            sweep["start_frequency_hz"],
            sweep["stop_frequency_hz"],
            sweep["duration_seconds"],
            sweep["fade_in_seconds"],
            sweep["fade_out_seconds"],
        ),
        repetitions=train["repetitions"],
        gap_seconds=train["gap_seconds"],
        leading_silence_seconds=train["leading_silence_seconds"],
    )


def low_boost_db(frequency_hz, boost: dict | None):
    """Pre-emphasis of the stimulus, as the stimulus generator applies it."""
    frequency_hz = np.asarray(frequency_hz, dtype=float)
    if not boost or boost["boost_db"] == 0:
        return np.zeros_like(frequency_hz)
    low, high = math.log(boost["full_below_hz"]), math.log(boost["zero_above_hz"])
    position = np.clip(
        (np.log(np.maximum(frequency_hz, 1e-3)) - low) / (high - low), 0, 1
    )
    return boost["boost_db"] * 0.5 * (1 + np.cos(np.pi * position))


def generate_sweep(sweep: Sweep, rate_hz: float) -> np.ndarray:
    sample_count = round(sweep.seconds * rate_hz)
    time_seconds = np.arange(sample_count) / rate_hz
    span = sweep.logarithmic_span
    phase = (
        2 * np.pi * sweep.start_hz * sweep.seconds / span
        * (np.exp(time_seconds * span / sweep.seconds) - 1)
    )  # fmt: skip
    envelope = np.ones(sample_count)
    fade_in = round(sweep.fade_in_seconds * rate_hz)
    fade_out = round(sweep.fade_out_seconds * rate_hz)
    envelope[:fade_in] = 0.5 * (1 - np.cos(np.pi * np.arange(fade_in) / fade_in))
    envelope[sample_count - fade_out :] = 0.5 * (
        1 + np.cos(np.pi * np.arange(1, fade_out + 1) / fade_out)
    )
    return np.sin(phase) * envelope


def inverse_filter(sweep: Sweep, rate_hz: float) -> np.ndarray:
    forward = generate_sweep(sweep, rate_hz)
    time_seconds = np.arange(forward.size) / rate_hz
    inverse = forward[::-1] * np.exp(
        -time_seconds * sweep.logarithmic_span / sweep.seconds
    )
    spectrum = np.abs(np.fft.rfft(signal.fftconvolve(forward, inverse)))
    frequencies = np.fft.rfftfreq(2 * forward.size - 1, 1 / rate_hz)
    centre = math.sqrt(sweep.start_hz * sweep.stop_hz)
    band = (frequencies > centre / 2) & (frequencies < centre * 2)
    return inverse / np.mean(spectrum[band])


def refine_peak(values: np.ndarray, index: int) -> float:
    before, peak, after = np.abs(values[index - 1 : index + 2])
    denominator = before - 2 * peak + after
    return (
        float(index)
        if denominator == 0
        else index + 0.5 * (before - after) / denominator
    )


def linear_peaks(impulse: np.ndarray, train: SweepTrain, rate_hz: float) -> list[float]:
    inverse_length = round(train.sweep.seconds * rate_hz)
    search_length = int(train.gap_seconds / 2 * rate_hz)
    peaks = []
    for start in train.start_indices(rate_hz):
        nominal = start + inverse_length - 1
        offset = int(np.argmax(np.abs(impulse[nominal : nominal + search_length])))
        peaks.append(refine_peak(impulse, nominal + offset))
    return peaks


def windowed_spectrum(
    impulse: np.ndarray, centre: int, rate_hz: float, window: tuple[float, float]
) -> np.ndarray:
    """Cut the impulse response from window[0] seconds before to window[1] seconds after
    the centre with half-Hann fades at both ends."""
    before = round(window[0] * rate_hz)
    after = round(window[1] * rate_hz)
    segment = np.zeros(before + after)
    start, stop = centre - before, centre + after
    source_start, source_stop = max(start, 0), min(stop, impulse.size)
    segment[source_start - start : source_stop - start] = impulse[
        source_start:source_stop
    ]
    fade_in = max(int(before * WINDOW_FADE_FRACTION), 1)
    fade_out = max(int(after * WINDOW_FADE_FRACTION), 1)
    segment[:fade_in] *= 0.5 * (1 - np.cos(np.pi * np.arange(fade_in) / fade_in))
    segment[segment.size - fade_out :] *= 0.5 * (
        1 + np.cos(np.pi * np.arange(1, fade_out + 1) / fade_out)
    )
    return np.fft.rfft(segment, FFT_LENGTH)


@dataclass
class SweepResponse:
    frequencies_hz: np.ndarray
    per_sweep: list[np.ndarray]
    noise_per_sweep: list[np.ndarray]
    clock_ratio: float

    @property
    def mean(self) -> np.ndarray:
        return np.mean(np.abs(self.per_sweep), axis=0)


def sweep_response(
    recording: np.ndarray,
    train: SweepTrain,
    rate_hz: float,
    amplitude: float,
    window: tuple[float, float] = ANALYSED_WINDOW_SECONDS,
) -> SweepResponse:
    """Complex response per sweep relative to the stimulus amplitude, and the same estimator
    applied one second after each impulse peak, where only noise remains."""
    inverse = inverse_filter(train.sweep, rate_hz)
    impulse = signal.fftconvolve(recording, inverse)
    peaks = linear_peaks(impulse, train, rate_hz)
    nominal = np.arange(len(peaks)) * train.period_seconds * rate_hz
    ratio = (
        float(np.polyfit(nominal, np.asarray(peaks), 1)[0]) if len(peaks) > 1 else 1.0
    )
    if ratio != 1.0:
        recording = signal.resample(recording, round(recording.size / ratio))
        impulse = signal.fftconvolve(recording, inverse)
        peaks = linear_peaks(impulse, train, rate_hz)
    clean = signal.fftconvolve(generate_sweep(train.sweep, rate_hz), inverse)
    reference = windowed_spectrum(clean, int(np.argmax(np.abs(clean))), rate_hz, window)
    noise_delay = round(NOISE_WINDOW_DELAY_SECONDS * rate_hz)
    per_sweep = [
        windowed_spectrum(impulse, round(peak), rate_hz, window) / reference / amplitude
        for peak in peaks
    ]
    noise = [
        windowed_spectrum(impulse, round(peak) + noise_delay, rate_hz, window)
        / reference
        / amplitude
        for peak in peaks
    ]
    frequencies = np.fft.rfftfreq(FFT_LENGTH, 1 / rate_hz)
    return SweepResponse(frequencies, per_sweep, noise, ratio)


def band_level_db(
    frequencies_hz: np.ndarray, magnitude: np.ndarray, nominal_hz: float
) -> float:
    low, high = band_edges_hz(nominal_hz)
    band = (frequencies_hz >= low) & (frequencies_hz <= high)
    return float(10 * np.log10(np.mean(np.abs(magnitude[band]) ** 2)))


def value_at_db(
    frequencies_hz: np.ndarray, magnitude: np.ndarray, frequency_hz: float
) -> float:
    return float(
        20
        * np.log10(np.abs(magnitude[np.argmin(np.abs(frequencies_hz - frequency_hz))]))
    )


def tone_fit(segment: np.ndarray, rate_hz: float, frequency_hz: float) -> float:
    """Amplitude of one sinusoid by least squares with a constant term."""
    time_seconds = np.arange(segment.size) / rate_hz
    basis = np.column_stack(
        [
            np.sin(2 * np.pi * frequency_hz * time_seconds),
            np.cos(2 * np.pi * frequency_hz * time_seconds),
            np.ones(segment.size),
        ]
    )
    coefficients, *_ = np.linalg.lstsq(basis, segment, rcond=None)
    return float(np.hypot(coefficients[0], coefficients[1]))


def tone_offset_seconds(
    samples: np.ndarray, rate_hz: float, schedule: list[dict]
) -> float:
    """Delay of the capture against the stimulus file, from the on/off pattern of the tones."""
    envelope_rate = 100
    hop = int(rate_hz // envelope_rate)
    blocks = samples[: samples.size // hop * hop].reshape(-1, hop)
    envelope = np.log10(np.sqrt(np.mean(blocks**2, axis=1)) + 1e-9)
    envelope[: int(0.8 * envelope_rate)] = np.median(envelope)
    pattern = np.zeros(envelope.size)
    for step in schedule:
        start = int(step["start_seconds"] * envelope_rate)
        pattern[start : start + int(step["seconds"] * envelope_rate)] = 1
    pattern -= pattern.mean()
    centred = envelope - envelope.mean()
    scores = [
        np.dot(centred[lag:], pattern[: pattern.size - lag])
        for lag in range(int(1.5 * envelope_rate))
    ]
    return int(np.argmax(scores)) / envelope_rate


class Session:
    def __init__(self, directory: Path):
        self.directory = directory
        manifest = json.loads(
            (directory / "stimuli" / "manifest.json").read_text("utf-8")
        )
        self.manifest = {entry["file"]: entry for entry in manifest}
        self.raw_files: dict[str, str] = {}
        self.sweeps: dict[Path, tuple[SweepResponse, dict]] = {}

    def load(self, run_directory: Path) -> tuple[dict, dict, np.ndarray]:
        record = json.loads((run_directory / "run.json").read_text("utf-8"))
        capture = run_directory / "capture.wav"
        digest = hashlib.sha256(capture.read_bytes()).hexdigest()
        self.raw_files[capture.relative_to(self.directory).as_posix()] = digest
        samples, rate = soundfile.read(capture)
        if rate != CAPTURE_RATE_HZ:
            raise SystemExit(f"{capture}: {rate} Hz, expected {CAPTURE_RATE_HZ} Hz")
        return record, self.manifest[record["file"]], samples

    @staticmethod
    def amplitude(entry: dict, record: dict) -> float:
        return 10 ** (entry["level_dbfs"] / 20) * record["volume_percent"] / 100

    def sweep(self, run_directory: Path) -> tuple[SweepResponse, dict]:
        if run_directory in self.sweeps:
            return self.sweeps[run_directory]
        record, entry, samples = self.load(run_directory)
        response = sweep_response(
            samples,
            train_from_manifest(entry),
            CAPTURE_RATE_HZ,
            self.amplitude(entry, record),
        )
        boost = db_to_gain(
            low_boost_db(response.frequencies_hz, entry.get("low_boost"))
        )
        response.per_sweep = [each / boost for each in response.per_sweep]
        response.noise_per_sweep = [each / boost for each in response.noise_per_sweep]
        self.sweeps[run_directory] = (response, entry)
        return response, entry

    def tones(self, run_directory: Path, clock_ratio: float = 1.0) -> list[dict]:
        """Single-tone levels. clock_ratio is the capture clock relative to the playback clock,
        as the sweep analysis estimates it; a tone of f Hz then lies at f / clock_ratio Hz in
        the capture."""
        record, entry, samples = self.load(run_directory)
        amplitude = self.amplitude(entry, record)
        offset = tone_offset_seconds(samples, CAPTURE_RATE_HZ, entry["schedule"])
        rows = []
        for index, step in enumerate(entry["schedule"]):
            frequency = step["frequency_hz"]
            captured_frequency = frequency / clock_ratio
            begin = step["start_seconds"] + offset
            start = int((begin + TONE_SETTLE_SECONDS) * CAPTURE_RATE_HZ)
            stop = int(
                (begin + step["seconds"] - TONE_END_MARGIN_SECONDS) * CAPTURE_RATE_HZ
            )
            segment = samples[start:stop]
            half = segment.size // 2
            gap_start = int((begin + step["seconds"] + 0.02) * CAPTURE_RATE_HZ)
            gap = samples[gap_start : gap_start + int(0.26 * CAPTURE_RATE_HZ)]
            boost_db = float(low_boost_db(frequency, entry.get("low_boost")))
            fundamental = tone_fit(segment, CAPTURE_RATE_HZ, captured_frequency)
            harmonics = {
                order: tone_fit(segment, CAPTURE_RATE_HZ, order * captured_frequency)
                for order in (2, 3)
                if order * frequency < CAPTURE_RATE_HZ / 2
            }
            rows.append(
                {
                    "frequency_hz": frequency,
                    "level_db": gain_to_db(fundamental / amplitude) - boost_db,
                    "capture_dbfs": gain_to_db(fundamental),
                    "peak_dbfs": gain_to_db(np.max(np.abs(segment))),
                    "periods_in_estimate": frequency * segment.size / CAPTURE_RATE_HZ,
                    "first_minus_second_half_db": gain_to_db(
                        tone_fit(segment[:half], CAPTURE_RATE_HZ, captured_frequency)
                        / tone_fit(segment[half:], CAPTURE_RATE_HZ, captured_frequency)
                    ),
                    "harmonic_db": {
                        str(order): gain_to_db(value / fundamental)
                        for order, value in harmonics.items()
                    },
                    "gap_after_tone_dbfs": (
                        gain_to_db(tone_fit(gap, CAPTURE_RATE_HZ, captured_frequency))
                        if index < len(entry["schedule"]) - 1
                        else None
                    ),
                }
            )
        return rows


def gain_to_db(value) -> float:
    return float(20 * np.log10(max(float(value), 1e-12)))


def db_to_gain(level_db):
    return 10 ** (np.asarray(level_db) / 20)


def method_parameters(session: Session) -> dict:
    """Sweep rate, dwell per third-octave band and the periods each estimate spans."""
    sweeps = {
        name: train_from_manifest(entry).sweep
        for name, entry in session.manifest.items()
        if entry["kind"] == "sweep-train" and entry.get("low_boost")
    }
    window_seconds = sum(ANALYSED_WINDOW_SECONDS)
    tone_seconds = 1.5 - TONE_SETTLE_SECONDS - TONE_END_MARGIN_SECONDS
    result = {
        "sweeps": {
            name: {
                "octaves_per_second": math.log2(sweep.stop_hz / sweep.start_hz)
                / sweep.seconds,
                "seconds_per_third_octave": sweep.seconds
                / (3 * math.log2(sweep.stop_hz / sweep.start_hz)),
                "frequency_at_end_of_fade_in_hz": sweep.frequency_at(
                    sweep.fade_in_seconds
                ),
            }
            for name, sweep in sweeps.items()
        },
        "impulse_window_seconds": window_seconds,
        "fft_bin_hz": CAPTURE_RATE_HZ / FFT_LENGTH,
        "tone_estimate_seconds": tone_seconds,
        "bands": [],
    }
    for nominal in THIRD_OCTAVE_NOMINAL_HZ:
        low, high = band_edges_hz(nominal)
        row = {
            "nominal_hz": nominal,
            "tone_periods": nominal * tone_seconds,
            "impulse_window_periods": nominal * window_seconds,
        }
        for name, sweep in sweeps.items():
            inside_low, inside_high = max(low, sweep.start_hz), min(high, sweep.stop_hz)
            if inside_high <= inside_low:
                row[name] = {
                    "dwell_seconds": 0.0,
                    "periods": 0.0,
                    "fraction_of_band_swept": 0.0,
                }
                continue
            # The phase advances by f dt and dt = T / ln(f2 / f1) df / f, so a band holds
            # (f_high - f_low) T / ln(f2 / f1) periods.
            row[name] = {
                "dwell_seconds": sweep.seconds_at(inside_high)
                - sweep.seconds_at(inside_low),
                "periods": (inside_high - inside_low)
                * sweep.seconds
                / sweep.logarithmic_span,
                "fraction_of_band_swept": math.log(inside_high / inside_low)
                / math.log(high / low),
            }
        result["bands"].append(row)
    return result


def synthetic_edge_test() -> list[dict]:
    """Sweep method and single-tone fit against the exact response of known high-pass systems.

    The second-order high-pass at 20 Hz has the slope the single tones show between 10 and
    20 Hz, about 9 dB per octave. The wider window starts 0.25 s before the peak, half the
    distance to the second-harmonic response of the 5 s sweep."""
    rate = CAPTURE_RATE_HZ
    systems = {
        "first-order high-pass 30 Hz": signal.butter(
            1, 30, "highpass", fs=rate, output="sos"
        ),
        "second-order high-pass 20 Hz": signal.butter(
            2, 20, "highpass", fs=rate, output="sos"
        ),
    }
    sweeps = {
        "5 s, 10 Hz to 8 kHz": Sweep(10, 8000, 5, 0.05, 0.01),
        "15 s, 10 Hz to 3 kHz": Sweep(10, 3000, 15, 0.05, 0.01),
        "5 s, 5 Hz to 8 kHz": Sweep(5, 8000, 5, 0.05, 0.01),
    }
    windows = {
        "-0.05 s to +0.5 s (analysed)": ANALYSED_WINDOW_SECONDS,
        "-0.25 s to +0.5 s": (0.25, 0.5),
    }
    probe_hz = (10, 12.5, 16, 20, 25, 31.5, 40)
    rows = []
    for system_name, sos in systems.items():
        truth = {
            frequency: gain_to_db(
                np.abs(signal.sosfreqz(sos, [frequency], fs=rate)[1][0])
            )
            for frequency in probe_hz
        }
        for sweep_name, sweep in sweeps.items():
            train = SweepTrain(
                sweep, repetitions=2, gap_seconds=2.0, leading_silence_seconds=1.0
            )
            stimulus = np.zeros(round((1.0 + 2 * train.period_seconds + 2.0) * rate))
            one = generate_sweep(sweep, rate)
            for start in train.start_indices(rate):
                stimulus[start : start + one.size] = one
            output = signal.sosfilt(sos, stimulus)
            for window_name, window in windows.items():
                response = sweep_response(output, train, rate, 1.0, window)
                rows.append(
                    {
                        "system": system_name,
                        "estimate": f"sweep {sweep_name}, window {window_name}",
                        "minus_truth_db": {
                            str(frequency): value_at_db(
                                response.frequencies_hz, response.mean, frequency
                            )
                            - truth[frequency]
                            for frequency in probe_hz
                        },
                    }
                )
        tone_errors = {}
        for frequency in probe_hz:
            tone_samples = round(1.5 * rate)
            edge = round(0.02 * rate)
            values = np.sin(2 * np.pi * frequency * np.arange(tone_samples) / rate)
            ramp = 0.5 - 0.5 * np.cos(np.pi * np.arange(edge) / edge)
            values[:edge] *= ramp
            values[-edge:] *= ramp[::-1]
            output = signal.sosfilt(sos, values)
            segment = output[
                round(TONE_SETTLE_SECONDS * rate) : round(
                    (1.5 - TONE_END_MARGIN_SECONDS) * rate
                )
            ]
            tone_errors[str(frequency)] = (
                gain_to_db(tone_fit(segment, rate, frequency)) - truth[frequency]
            )
        rows.append(
            {
                "system": system_name,
                "estimate": "single tone, 1.5 s",
                "minus_truth_db": tone_errors,
            }
        )
    return rows


def seat_band_levels(session: Session, configuration: Path) -> dict:
    """Third-octave band levels of every seat of one configuration, the standard deviation
    between the sweeps of each seat, and the noise level in each band."""
    seats = sorted(path for path in configuration.glob("seat-*") if path.is_dir())
    per_seat_levels, within_seat, noise_levels = [], [], []
    stimulus_name = None
    for seat in seats:
        run = next(
            path for path in seat.glob("sweeps-*") if (path / "capture.wav").exists()
        )
        stimulus_name = run.name
        response, _ = session.sweep(run)
        frequencies = response.frequencies_hz

        def bands(magnitude: np.ndarray) -> list[float]:
            return [
                band_level_db(frequencies, magnitude, nominal)
                for nominal in THIRD_OCTAVE_NOMINAL_HZ
            ]

        sweeps_db = np.array([bands(each) for each in response.per_sweep])
        noise_db = np.array([bands(each) for each in response.noise_per_sweep])
        per_seat_levels.append(bands(response.mean))
        within_seat.append(sweeps_db.std(axis=0, ddof=1))
        noise_levels.append(10 * np.log10(np.mean(10 ** (noise_db / 10), axis=0)))
    return {
        "stimulus": stimulus_name,
        "levels": np.array(per_seat_levels),
        "within_seat": np.array(within_seat),
        "noise": np.array(noise_levels),
    }


def spread_table(session: Session, configuration: Path) -> dict:
    """Spread between sweeps of one seat (noise and drift) against the spread between seats
    (coupling), and the band signal-to-noise ratio."""
    measured = seat_band_levels(session, configuration)
    levels, within_seat, noise_levels = (
        measured["levels"],
        measured["within_seat"],
        measured["noise"],
    )
    seats = levels.shape[0]
    stimulus_name = measured["stimulus"]
    reference_index = THIRD_OCTAVE_NOMINAL_HZ.index(REFERENCE_FREQUENCY_HZ)
    return {
        "configuration": configuration.relative_to(session.directory).as_posix(),
        "stimulus": stimulus_name,
        "seats": seats,
        "bands": [
            {
                "nominal_hz": nominal,
                "level_re_2500_hz_db": float(
                    levels[:, index].mean() - levels[:, reference_index].mean()
                ),
                "signal_to_noise_db": float(
                    np.mean(levels[:, index] - noise_levels[:, index])
                ),
                "within_seat_standard_deviation_db": float(
                    np.sqrt(np.mean(within_seat[:, index] ** 2))
                ),
                "between_seat_standard_deviation_db": float(
                    levels[:, index].std(ddof=1)
                )
                if seats > 1
                else None,
                "between_seat_range_db": float(np.ptp(levels[:, index])),
            }
            for index, nominal in enumerate(THIRD_OCTAVE_NOMINAL_HZ)
        ],
    }


def vent_difference(session: Session, round2: Path, open_mounts, closed_mounts) -> dict:
    """Closed minus open adapter per third-octave band. Seats are averaged per mount first;
    the range spans every pairing of a closed and an open mount."""

    def mount_levels(name: str) -> np.ndarray:
        return seat_band_levels(session, round2 / name)["levels"].mean(axis=0)

    open_levels = np.array([mount_levels(name) for name in open_mounts])
    closed_levels = np.array([mount_levels(name) for name in closed_mounts])
    pairs = closed_levels[:, None, :] - open_levels[None, :, :]
    return {
        "open_mounts": list(open_mounts),
        "closed_mounts": list(closed_mounts),
        "bands": [
            {
                "nominal_hz": nominal,
                "closed_minus_open_db": float(
                    closed_levels[:, index].mean() - open_levels[:, index].mean()
                ),
                "smallest_pair_db": float(pairs[:, :, index].min()),
                "largest_pair_db": float(pairs[:, :, index].max()),
            }
            for index, nominal in enumerate(THIRD_OCTAVE_NOMINAL_HZ)
        ],
    }


def main() -> int:
    directory, output = Path(sys.argv[1]), Path(sys.argv[2])
    session = Session(directory)
    test = directory / "test"
    round2 = directory / "round2"

    sweep_boosted, _ = session.sweep(test / "sweeps-4x-10Hz-8kHz-boost24-volume100")
    tone_run = test / "steps-24-10Hz-4kHz-boost24-volume100"
    tones_nominal = session.tones(tone_run)
    tones_corrected = session.tones(tone_run, sweep_boosted.clock_ratio)
    steps_against_sweep = []
    for nominal, corrected in zip(tones_nominal, tones_corrected, strict=True):
        frequency = nominal["frequency_hz"]
        sweep_db = value_at_db(
            sweep_boosted.frequencies_hz, sweep_boosted.mean, frequency
        )
        steps_against_sweep.append(
            {
                "frequency_hz": frequency,
                "sweep_db": sweep_db,
                "tone_minus_sweep_db": nominal["level_db"] - sweep_db,
                "clock_corrected_tone_minus_sweep_db": corrected["level_db"] - sweep_db,
            }
        )

    tone_runs = {
        "test, membrane, v14 0.8 mm vent": (tone_run, sweep_boosted.clock_ratio),
    }
    for name, folder in (
        ("round2, membrane seat 1, v14 0.8 mm vent", round2 / "membrane" / "seat-1"),
        ("round2, membrane seat 1, v14 closed", round2 / "membrane-closed" / "seat-1"),
        ("round2, bell seat 1, v14 0.8 mm vent", round2 / "bell" / "seat-1"),
    ):
        seat_sweep, _ = session.sweep(folder / "sweeps-4x-10Hz-8kHz")
        tone_runs[name] = (folder / "steps-24-10Hz-4kHz", seat_sweep.clock_ratio)
    tone_levels = {}
    for name, (run, clock_ratio) in tone_runs.items():
        rows = tones_corrected if run == tone_run else session.tones(run, clock_ratio)
        reference = next(
            row for row in rows if row["frequency_hz"] == REFERENCE_FREQUENCY_HZ
        )
        for row in rows:
            row["level_re_2500_hz_db"] = row["level_db"] - reference["level_db"]
        tone_levels[name] = {"clock_ratio": clock_ratio, "tones": rows}

    spread_configurations = [
        "membrane",
        "membrane-closed",
        "bell",
        "membrane-closed-sweep15-mount-1",
        "membrane-open-sweep15-mount-1",
        "membrane-open-sweep15-mount-2",
    ]
    result = {
        "method": method_parameters(session),
        "steps_against_sweep": steps_against_sweep,
        "sweep_clock_ratio": sweep_boosted.clock_ratio,
        "synthetic_edge_test": synthetic_edge_test(),
        "tones": tone_levels,
        "vent": {
            "5 s sweep": vent_difference(
                session,
                round2,
                ("membrane", "membrane-open-mount-2", "membrane-open-mount-3"),
                (
                    "membrane-closed",
                    "membrane-closed-mount-2",
                    "membrane-closed-mount-3",
                ),
            ),
            "15 s sweep": vent_difference(
                session,
                round2,
                ("membrane-open-sweep15-mount-1", "membrane-open-sweep15-mount-2"),
                ("membrane-closed-sweep15-mount-1",),
            ),
        },
        "spread": [
            spread_table(session, round2 / name) for name in spread_configurations
        ],
        "raw_files_sha256": session.raw_files,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
