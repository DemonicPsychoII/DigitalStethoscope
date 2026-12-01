"""VT-03: L1_FILTER band filters, envelope low-pass and generated coefficients.

The harness compiles the production filter.c and filter_coefficients.c unchanged.
The double-precision design uses SciPy for the Butterworth edges and the
analytical magnitude of the peaking sections.
"""

import math
from pathlib import Path
import subprocess
import sys

import numpy
import pytest
from scipy import signal

import host_build

HERE = Path(__file__).resolve().parent
APPLICATION = HERE.parents[2]
ROOT = APPLICATION.parents[3]
GENERATOR = ROOT / "Development/system/coding/tools/generate_filter_coefficients.py"
PARAMETERS = ROOT / "Development/system/design/AUDIO/parameters.md"
COEFFICIENTS = APPLICATION / "L1_services/L1_FILTER/filter_coefficients.c"
DESIGN = "Development/system/design/AUDIO/audio-processing.md"
COEFFICIENT_BASIS = f"{DESIGN} (Coefficients); design/AUDIO/parameters.md (P08)"
CHARACTERISTIC_BASIS = (
    f"{DESIGN} (Filter characteristics); design/AUDIO/parameters.md (P08)"
)
ENVELOPE_BASIS = (
    f"{DESIGN} (Analysis input reduction); design/AUDIO/parameters.md (P29-ENVELOPE)"
)
SAMPLE_RATE_HZ = 16000
BLOCK_SIZE = 64
EDGES_HZ = {"murmur": (62.0, 1000.0), "bpm": (40.0, 150.0)}
TONES_HZ = [
    10,
    20,
    31,
    39,
    40,
    50,
    63,
    80,
    100,
    125,
    150,
    200,
    250,
    300,
    315,
    400,
    500,
    630,
    800,
    1000,
    1250,
    1600,
    2000,
    2500,
    3150,
    4000,
]
GAIN_TOLERANCE_DB = 0.1
GAIN_FLOOR_DB = -40.0
TONE_AMPLITUDE = 1_000_000.0
FULL_SCALE = 2**23


@pytest.fixture(scope="module")
def harness(host_build_directory):
    target = host_build.build(
        host_build_directory("unit", "filter"),
        "filter",
        [
            HERE / "filter_harness.c",
            APPLICATION / "L1_services/L1_FILTER/filter.c",
            APPLICATION / "L1_services/L1_FILTER/filter_coefficients.c",
        ],
        [APPLICATION / "L1_services/L1_FILTER"],
    )

    def run(samples, *arguments):
        text = "\n".join(
            f"{value:.9g}" for value in numpy.asarray(samples, dtype=numpy.float32)
        )
        completed = subprocess.run(
            [str(target.path), *[str(item) for item in arguments]],
            input=text + "\n",
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert completed.returncode == 0, completed.stdout + completed.stderr
        return numpy.array([float(line) for line in completed.stdout.split()])

    run.executable = target
    return run


def evidence(record_property, harness, scenario, basis, expected, vt_id="VT-03"):
    if harness is not None:
        harness.executable.record_identity(record_property)
    record_property("scenario", scenario)
    record_property("vt_id", vt_id)
    record_property("basis", basis)
    record_property("expected", expected)


def butterworth_sections(high_pass_hz, low_pass_hz):
    return numpy.concatenate(
        [
            signal.butter(
                2, high_pass_hz, btype="highpass", fs=SAMPLE_RATE_HZ, output="sos"
            ),
            signal.butter(
                2, low_pass_hz, btype="lowpass", fs=SAMPLE_RATE_HZ, output="sos"
            ),
        ]
    )


def peaking_gain(frequency_hz, center_hz, gain_decibels, quality_factor):
    frequency = math.tau * frequency_hz / SAMPLE_RATE_HZ
    center = math.tau * center_hz / SAMPLE_RATE_HZ
    amplitude = 10.0 ** (gain_decibels / 40.0)
    real = math.cos(frequency) - math.cos(center)
    imaginary = math.sin(frequency) * math.sin(center) / (2.0 * quality_factor)
    return math.hypot(real, amplitude * imaginary) / math.hypot(
        real, imaginary / amplitude
    )


def generator(*arguments):
    return subprocess.run(
        [sys.executable, str(GENERATOR), "--check", *arguments],
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_static_check_accepts_the_committed_coefficients(record_property):
    evidence(
        record_property,
        None,
        "static check regenerates the committed coefficient file",
        COEFFICIENT_BASIS,
        "no difference",
    )
    result = generator()
    assert result.returncode == 0, result.stderr


def test_static_check_fails_on_a_hand_edited_coefficient_file(
    tmp_path, record_property
):
    evidence(
        record_property,
        None,
        "coefficient file changed by hand",
        COEFFICIENT_BASIS,
        "static check fails",
    )
    edited = tmp_path / "filter_coefficients.c"
    original = COEFFICIENTS.read_text(encoding="utf-8")
    changed = original.replace("e-01f", "e-02f", 1)
    assert changed != original
    edited.write_text(changed, encoding="utf-8", newline="\n")
    result = generator("--output", str(edited))
    assert result.returncode == 1
    assert "differs from P08" in result.stderr


PARAMETER_CHANGES = [
    pytest.param("low-pass 1 kHz", "low-pass 800 Hz", id="murmur-low-pass-edge"),
    pytest.param("Make-up gain 4 dB", "Make-up gain 5 dB", id="make-up-gain"),
    pytest.param(
        "Peak 125 Hz, gain 3 dB, Q 1.2",
        "Peak 140 Hz, gain 3 dB, Q 1.2",
        id="low-mid-peak",
    ),
    pytest.param(
        "Peak 300 Hz, gain 4 dB, Q 1.0",
        "Peak 300 Hz, gain 5 dB, Q 1.1",
        id="murmur-peak",
    ),
    pytest.param(
        "high-pass 40 Hz and low-pass 150 Hz",
        "high-pass 50 Hz and low-pass 150 Hz",
        id="bpm-high-pass-edge",
    ),
    pytest.param("at 16 kHz", "at 8 kHz", id="sample-rate"),
]


@pytest.mark.parametrize("original, replacement", PARAMETER_CHANGES)
def test_static_check_fails_when_p08_changes_without_regenerating(
    tmp_path, record_property, original, replacement
):
    evidence(
        record_property,
        None,
        f"P08 changed without regenerating: {original} to {replacement}",
        COEFFICIENT_BASIS,
        "static check fails",
    )
    text = PARAMETERS.read_text(encoding="utf-8")
    assert original in text
    changed = tmp_path / "parameters.md"
    changed.write_text(
        text.replace(original, replacement, 1), encoding="utf-8", newline="\n"
    )
    result = generator("--parameters", str(changed))
    assert result.returncode == 1
    assert "differs from P08" in result.stderr or "P29-ENVELOPE states" in result.stderr


def test_static_check_fails_when_the_stated_envelope_coefficient_disagrees(
    tmp_path, record_property
):
    evidence(
        record_property,
        None,
        "P29-ENVELOPE coefficient changed without its edge",
        f"{DESIGN} (Coefficients); design/AUDIO/parameters.md (P29-ENVELOPE)",
        "static check fails",
    )
    text = PARAMETERS.read_text(encoding="utf-8")
    changed = tmp_path / "parameters.md"
    changed.write_text(
        text.replace("coefficient 0.001962", "coefficient 0.002000", 1),
        encoding="utf-8",
        newline="\n",
    )
    result = generator("--parameters", str(changed))
    assert result.returncode != 0
    assert "P29-ENVELOPE states 0.002000" in result.stderr


@pytest.mark.parametrize("kind", ["murmur", "bpm"])
def test_sine_gain_matches_the_double_precision_design(harness, record_property, kind):
    evidence(
        record_property,
        harness,
        f"sine tones {TONES_HZ[0]} Hz to {TONES_HZ[-1]} Hz through the {kind} filter",
        f"{CHARACTERISTIC_BASIS}; REQ-03",
        f"gain within {GAIN_TOLERANCE_DB} dB of the double-precision design above {GAIN_FLOOR_DB} dB",
    )
    sections = butterworth_sections(*EDGES_HZ[kind])
    settle = SAMPLE_RATE_HZ
    measure = SAMPLE_RATE_HZ
    time = numpy.arange(settle + measure) / SAMPLE_RATE_HZ
    checked = 0
    for frequency in TONES_HZ:
        tone = numpy.float32(
            TONE_AMPLITUDE * numpy.sin(2.0 * math.pi * frequency * time)
        )
        output = harness(tone, "band", kind, BLOCK_SIZE)
        gain_db = 20.0 * math.log10(
            numpy.sqrt(numpy.mean(output[settle:] ** 2))
            / numpy.sqrt(numpy.mean(tone[settle:].astype(float) ** 2))
        )
        _, response = signal.sosfreqz(sections, worN=[frequency], fs=SAMPLE_RATE_HZ)
        design_gain = abs(response[0])
        if kind == "murmur":
            design_gain *= 10.0 ** (4.0 / 20.0)
            design_gain *= peaking_gain(frequency, 125.0, 3.0, 1.2)
            design_gain *= peaking_gain(frequency, 300.0, 4.0, 1.0)
        design_db = 20.0 * math.log10(design_gain)
        if design_db > GAIN_FLOOR_DB:
            checked += 1
            assert abs(gain_db - design_db) <= GAIN_TOLERANCE_DB, (
                f"{frequency} Hz: {gain_db:.3f} dB, design {design_db:.3f} dB"
            )
    assert checked >= 10


@pytest.mark.parametrize("kind", ["murmur", "bpm"])
def test_block_size_and_in_place_processing_give_the_same_output(
    harness, record_property, kind
):
    evidence(
        record_property,
        harness,
        f"{kind} filter over the same samples in blocks of 64, 1 and 7 and in place",
        f"{DESIGN} (Library interfaces, L1_FILTER)",
        "identical outputs",
    )
    samples = numpy.random.default_rng(7).normal(0.0, 1_000_000.0, 4000)
    reference = harness(samples, "band", kind, BLOCK_SIZE)
    assert numpy.array_equal(harness(samples, "band", kind, 1), reference)
    assert numpy.array_equal(harness(samples, "band", kind, 7), reference)
    assert numpy.array_equal(harness(samples, "inplace", kind, BLOCK_SIZE), reference)


@pytest.mark.parametrize("kind", ["murmur", "bpm"])
def test_clear_resets_the_state_and_keeps_the_kind(harness, record_property, kind):
    evidence(
        record_property,
        harness,
        f"{kind} filter cleared after a run and run again",
        f"{DESIGN} (Library interfaces, L1_FILTER; Listening paths and switching)",
        "second run equals the first",
    )
    samples = numpy.random.default_rng(11).normal(0.0, 1_000_000.0, 2000)
    first = harness(samples, "band", kind, BLOCK_SIZE)
    both = harness(samples, "clear", kind, BLOCK_SIZE)
    assert numpy.array_equal(both, first)


def test_murmur_equalization_covers_vent_loss_without_boosting_sub_40_hz(
    harness, record_property
):
    evidence(
        record_property,
        harness,
        "low and mid-frequency tones through the Murmur filter",
        CHARACTERISTIC_BASIS,
        "sub-40 Hz is attenuated, 100–200 Hz gains 6–8 dB and 300 Hz gains 8–9 dB",
    )
    time = numpy.arange(2 * SAMPLE_RATE_HZ) / SAMPLE_RATE_HZ
    unequalized_sections = butterworth_sections(40.0, 1000.0)
    for frequency, minimum, maximum in (
        (10, -5.0, 0.0),
        (20, -5.0, 0.0),
        (39, -5.0, 0.0),
        (100, 6.0, 8.0),
        (160, 6.0, 8.0),
        (200, 6.0, 8.0),
        (300, 8.0, 9.0),
        (500, 5.0, 7.0),
        (800, 4.0, 5.0),
    ):
        tone = numpy.float32(TONE_AMPLITUDE * numpy.sin(math.tau * frequency * time))
        murmur = harness(tone, "band", "murmur", BLOCK_SIZE)[SAMPLE_RATE_HZ:]
        _, response = signal.sosfreqz(
            unequalized_sections, worN=[frequency], fs=SAMPLE_RATE_HZ
        )
        reference_amplitude = (TONE_AMPLITUDE / math.sqrt(2.0)) * abs(response[0])
        gain_db = 20.0 * math.log10(
            numpy.sqrt(numpy.mean(murmur**2)) / reference_amplitude
        )
        assert minimum <= gain_db <= maximum, (frequency, gain_db)


def test_murmur_peak_limiter_preserves_headroom_without_flattening_peaks(
    harness, record_property
):
    evidence(
        record_property,
        harness,
        "300 Hz tone and full-scale positive and negative transients",
        CHARACTERISTIC_BASIS,
        "low peaks stay linear; over-range peaks compress monotonically below 24-bit limits",
    )
    time = numpy.arange(8000) / SAMPLE_RATE_HZ
    tone = numpy.sin(math.tau * 300.0 * time)
    quiet = harness(TONE_AMPLITUDE * tone, "band", "murmur", BLOCK_SIZE)
    quiet_again = harness(2.0 * TONE_AMPLITUDE * tone, "band", "murmur", BLOCK_SIZE)
    numpy.testing.assert_allclose(quiet_again, 2.0 * quiet, rtol=1e-8, atol=0.1)

    over_range = FULL_SCALE * quiet / TONE_AMPLITUDE
    loud = harness((FULL_SCALE - 1) * tone, "band", "murmur", BLOCK_SIZE)
    assert numpy.max(numpy.abs(over_range)) > FULL_SCALE
    assert numpy.max(loud) < 0.9375 * FULL_SCALE
    assert numpy.min(loud) > -0.9375 * FULL_SCALE
    over_knee = numpy.flatnonzero(over_range > 0.75 * FULL_SCALE)
    assert over_knee.size > 1
    crest = over_knee[numpy.argsort(over_range[over_knee])][
        [0, len(over_knee) // 2, -1]
    ]
    assert 0.75 * FULL_SCALE < loud[crest[0]] < loud[crest[1]] < loud[crest[2]]

    square = numpy.where((numpy.arange(3200) // 80) % 2, -FULL_SCALE, FULL_SCALE - 1)
    limited = harness(square, "band", "murmur", BLOCK_SIZE)
    assert numpy.max(numpy.abs(limited)) < 0.9375 * FULL_SCALE
    assert numpy.array_equal(harness(square, "inplace", "murmur", 7), limited)


def test_envelope_low_pass_follows_the_one_pole_recurrence(harness, record_property):
    coefficient = 1.0 - math.exp(-2.0 * math.pi * 5.0 / SAMPLE_RATE_HZ)
    evidence(
        record_property,
        harness,
        "rectified noise through the two one-pole envelope low-passes",
        ENVELOPE_BASIS,
        f"output of two one-pole low-passes with coefficient {coefficient:.6f}, block size has no effect",
        vt_id="VT-06",
    )
    samples = numpy.abs(
        numpy.random.default_rng(5).normal(0.0, 1_000_000.0, 32000)
    ).astype(numpy.float32)
    output = harness(samples, "envelope", BLOCK_SIZE)
    first = 0.0
    second = 0.0
    expected = numpy.empty(len(samples))
    for index, value in enumerate(samples.astype(float)):
        first += coefficient * (value - first)
        second += coefficient * (first - second)
        expected[index] = second
    assert numpy.max(numpy.abs(output - expected)) <= 1e-4 * numpy.max(expected)
    assert numpy.array_equal(harness(samples, "envelope", 1), output)
    constant = harness(numpy.full(32000, 1000.0), "envelope", BLOCK_SIZE)
    assert abs(constant[-1] - 1000.0) <= 1e-4 * 1000.0
