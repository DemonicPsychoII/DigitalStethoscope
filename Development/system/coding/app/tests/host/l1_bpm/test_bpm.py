"""VT-06: L1_BPM envelope, window estimate and session result on the host.

The harness compiles the production bpm.c, filter.c and filter_coefficients.c
unchanged; it includes bpm.c to feed stage E with given window decisions and to
set the correlation around a refined peak. Envelopes are synthetic and seeded.
"""

import math
from pathlib import Path
import subprocess

import numpy
import pytest

import host_build

HERE = Path(__file__).resolve().parent
APPLICATION = HERE.parents[2]
DESIGN = "Development/system/design/AUDIO/audio-processing.md"
STAGE_A = (
    f"{DESIGN} (Analysis input reduction); design/AUDIO/parameters.md (P29-ENVELOPE)"
)
STAGE_B = f"{DESIGN} (Stage B: window); design/AUDIO/parameters.md (P29-WINDOW)"
STAGE_C = (
    f"{DESIGN} (Stage C: period estimate); design/AUDIO/parameters.md (P29-SEARCH)"
)
STAGE_D = (
    f"{DESIGN} (Stage D: window decision); design/AUDIO/parameters.md (P29-DECISION)"
)
STAGE_E = f"{DESIGN} (Session result); design/AUDIO/parameters.md (P07)"
SAMPLE_RATE_HZ = 16000
SAMPLES_PER_VALUE = 160
VALUES_PER_SECOND = 100
WINDOW_SIZE = 800
UPDATE_INTERVAL = 100
WINDOW_SAMPLES = WINDOW_SIZE * SAMPLES_PER_VALUE
SESSION_15_S = 15 * SAMPLE_RATE_HZ
BLOCK_SIZE = 64
CLIPPED_1_5_PERCENT = int(0.015 * WINDOW_SAMPLES)


class Decision:
    def __init__(self, fields):
        self.count = int(fields[1])
        self.accepted = fields[2] == "1"
        self.beats_per_minute = float(fields[3])
        self.strength = float(fields[4])
        self.reason = fields[5]
        self.first_sample = int(fields[6])
        self.last_sample = int(fields[7])
        self.held_shift = int(fields[8])

    def __repr__(self):
        return f"{self.count}:{self.reason}:{self.beats_per_minute:.2f}:{self.strength:.3f}"


@pytest.fixture(scope="module")
def harness(host_build_directory):
    target = host_build.build(
        host_build_directory("unit", "bpm"),
        "bpm",
        [
            HERE / "bpm_harness.c",
            APPLICATION / "L1_services/L1_FILTER/filter.c",
            APPLICATION / "L1_services/L1_FILTER/filter_coefficients.c",
        ],
        [APPLICATION / "L1_services/L1_FILTER", APPLICATION / "L1_services/L1_BPM"],
        libraries=("m",),
    )

    def run(*commands):
        completed = subprocess.run(
            [str(target.path)],
            input="\n".join(commands) + "\n",
            capture_output=True,
            text=True,
            timeout=120,
        )
        assert completed.returncode == 0, completed.stdout + completed.stderr
        return completed.stdout.splitlines()

    run.executable = target
    return run


def evidence(record_property, harness, scenario, basis, expected):
    harness.executable.record_identity(record_property)
    record_property("scenario", scenario)
    record_property("vt_id", "VT-06")
    record_property("basis", basis)
    record_property("expected", expected)


def numbers(values):
    return " ".join(f"{value:.9g}" for value in values)


def values_command(values, clipped=0, silent=0):
    return f"values {clipped} {silent} {numbers(values)}"


def window_command(count, values, clipped=0, silent=0):
    assert len(values) == WINDOW_SIZE
    return f"window {count} {clipped} {silent} {numbers(values)}"


def decisions(lines):
    return [Decision(line.split()) for line in lines if line.startswith("decision ")]


def state(lines):
    rows = [line for line in lines if line.startswith("state ")]
    return dict(item.split("=") for item in rows[-1].split()[1:])


def bump(time, width):
    return numpy.exp(-0.5 * (time / width) ** 2)


def heart_envelope(
    segments, second_ratio=0.0, second_offset=0.35, width=0.03, noise=0.02, seed=1
):
    """Envelope at 100 values per second: one bump per beat, optionally a second heart sound."""
    generator = numpy.random.default_rng(seed)
    parts = []
    phase = 0.0
    for beats_per_minute, seconds in segments:
        time = numpy.arange(int(seconds * VALUES_PER_SECOND)) / VALUES_PER_SECOND
        period = 60.0 / beats_per_minute
        values = numpy.zeros_like(time)
        beat = phase
        while beat < seconds + period:
            values += bump(time - beat, width)
            if second_ratio:
                values += second_ratio * bump(
                    time - beat - second_offset * period, width
                )
            beat += period
        phase = beat - seconds
        parts.append(values)
    values = numpy.concatenate(parts)
    return (values + noise * generator.random(len(values)) + 0.05).astype(numpy.float32)


def assert_refined_within_half_shift(accepted):
    for decision in accepted:
        period = 6000.0 / decision.beats_per_minute
        assert abs(period - decision.held_shift) <= 0.5 + 1e-3, decision


def test_stage_a_reduces_tone_bursts_at_75_bpm(harness, record_property):
    evidence(
        record_property,
        harness,
        "100 Hz tone bursts repeating at 75 BPM through the BPM filter and stage A for 10 s",
        f"{STAGE_A}; REQ-06",
        "100 envelope values per second; the envelope repeats every 80 values",
    )
    seconds = 10
    time = numpy.arange(seconds * SAMPLE_RATE_HZ) / SAMPLE_RATE_HZ
    burst_samples = SAMPLE_RATE_HZ // 10
    beat_samples = SAMPLE_RATE_HZ * 60 // 75
    gate = numpy.zeros(len(time))
    for start in range(0, len(time), beat_samples):
        gate[start : start + burst_samples] = numpy.hanning(burst_samples)[
            : len(time) - start
        ]
    audio = (2_000_000.0 * gate * numpy.sin(2.0 * math.pi * 100.0 * time)).astype(
        numpy.float32
    )
    lines = harness("begin", f"audio {BLOCK_SIZE} {numbers(audio)}")
    counts = [int(line.split()[1]) for line in lines if line.startswith("count ")]
    assert counts == [
        (block + 1) * BLOCK_SIZE // SAMPLES_PER_VALUE
        for block in range(len(audio) // BLOCK_SIZE)
    ]
    values = numpy.array(
        [float(line.split()[2]) for line in lines if line.startswith("value ")]
    )
    assert len(values) == seconds * VALUES_PER_SECOND
    settled = values[2 * VALUES_PER_SECOND :]
    assert settled.max() > 10.0 * settled.min()
    repeat_error = numpy.max(numpy.abs(settled[80:] - settled[:-80]))
    assert repeat_error <= 1e-3 * settled.max()
    accepted = [decision for decision in decisions(lines) if decision.accepted]
    assert accepted and all(
        abs(decision.beats_per_minute - 75.0) <= 1.0 for decision in accepted
    )


@pytest.mark.parametrize("beats_per_minute", [35, 60, 120, 190])
def test_synthetic_envelope_rate_is_estimated(
    harness, record_property, beats_per_minute
):
    evidence(
        record_property,
        harness,
        f"synthetic envelope repeating at {beats_per_minute} BPM for 20 s through stages B to D",
        f"{STAGE_B}; {STAGE_C}; {STAGE_D}; REQ-06",
        "each window accepted within 1 BPM; first estimate after 800 values (8 s), then one per 100 values",
    )
    values = heart_envelope([(beats_per_minute, 20)], second_ratio=0.0)
    result = decisions(harness("begin", values_command(values)))
    assert [decision.count for decision in result] == list(
        range(WINDOW_SIZE, 2001, UPDATE_INTERVAL)
    )
    for decision in result:
        assert decision.accepted, decision
        assert abs(decision.beats_per_minute - beats_per_minute) <= 1.0, decision
        assert (
            decision.first_sample == (decision.count - WINDOW_SIZE) * SAMPLES_PER_VALUE
        )
        assert decision.last_sample == decision.count * SAMPLES_PER_VALUE - 1
    assert_refined_within_half_shift(result)


SHAPE_CASES = [
    pytest.param(
        60,
        {"second_ratio": 0.6, "second_offset": 0.4},
        60,
        id="60-bpm-second-bump-not-120",
    ),
    pytest.param(150, {"width": 0.05}, 150, id="150-bpm-merged-not-75"),
]


@pytest.mark.parametrize("beats_per_minute, shape, expected", SHAPE_CASES)
def test_heart_sound_shape_neither_doubles_nor_halves_the_rate(
    harness, record_property, beats_per_minute, shape, expected
):
    evidence(
        record_property,
        harness,
        f"synthetic envelope at {beats_per_minute} BPM, shape {shape}",
        f"{STAGE_C}; {STAGE_D} (faster-rate check); REQ-06",
        f"{expected} BPM in every window",
    )
    values = heart_envelope([(beats_per_minute, 20)], **shape)
    result = decisions(harness("begin", values_command(values)))
    assert result
    for decision in result:
        assert decision.accepted, decision
        assert abs(decision.beats_per_minute - expected) <= 1.0, decision


def rival_window(seed):
    return 1.1 * heart_envelope([(70, 8)], seed=seed) + heart_envelope(
        [(105, 8)], seed=seed + 1
    )


def held_70_bpm_commands():
    stable = heart_envelope([(70, 20)])
    return ["begin"] + [
        window_command(
            WINDOW_SIZE + UPDATE_INTERVAL * index,
            stable[UPDATE_INTERVAL * index : UPDATE_INTERVAL * index + WINDOW_SIZE],
        )
        for index in range(10)
    ]


def test_held_rate_survives_three_rival_windows(harness, record_property):
    evidence(
        record_property,
        harness,
        "10 windows at 70 BPM, then 3 windows whose highest peak is a 105 BPM rival",
        f"{STAGE_D} (hold rule)",
        "70 BPM held in all 3 windows",
    )
    rivals = [
        window_command(1800 + UPDATE_INTERVAL * index, rival_window(10 + index))
        for index in range(3)
    ]
    alone = decisions(harness("begin", window_command(WINDOW_SIZE, rival_window(10))))
    assert abs(alone[0].beats_per_minute - 105.0) <= 1.5, (
        "the rival window must be dominated by the rival"
    )
    result = decisions(harness(*held_70_bpm_commands(), *rivals))
    assert all(abs(decision.beats_per_minute - 70.0) <= 1.0 for decision in result[:10])
    for decision in result[10:]:
        assert decision.accepted, decision
        assert abs(decision.beats_per_minute - 70.0) <= 1.0, decision


def test_held_rate_switches_on_the_tenth_disagreement(harness, record_property):
    evidence(
        record_property,
        harness,
        "10 windows at 70 BPM, then 10 windows whose highest peak is a 105 BPM rival "
        "while the held 70 BPM peak still qualifies",
        f"{STAGE_D} (hold rule)",
        "70 BPM held in rival windows 1 to 9; 105 BPM in rival window 10",
    )
    rivals = [
        window_command(1800 + UPDATE_INTERVAL * index, rival_window(10))
        for index in range(10)
    ]
    result = decisions(harness(*held_70_bpm_commands(), *rivals))
    assert len(result) == 20
    for decision in result[10:19]:
        assert decision.accepted, decision
        assert abs(decision.beats_per_minute - 70.0) <= 1.0, decision
    assert result[19].accepted, result[19]
    assert abs(result[19].beats_per_minute - 105.0) <= 1.5, result[19]


def test_rate_jump_is_followed_within_18_updates(harness, record_property):
    evidence(
        record_property,
        harness,
        "envelope at 70 BPM for 20 s, then 110 BPM for 30 s",
        f"{STAGE_D} (hold rule)",
        "110 BPM within 18 updates after the jump and from then on",
    )
    jump_count = 20 * VALUES_PER_SECOND
    values = heart_envelope([(70, 20), (110, 30)])
    result = decisions(harness("begin", values_command(values)))
    before = [decision for decision in result if decision.count <= jump_count]
    after = [decision for decision in result if decision.count > jump_count]
    assert all(abs(decision.beats_per_minute - 70.0) <= 1.0 for decision in before)
    for decision in after[17:]:
        assert decision.accepted, decision
        assert abs(decision.beats_per_minute - 110.0) <= 1.0, decision


def test_window_with_too_many_clipped_samples_is_rejected(harness, record_property):
    evidence(
        record_property,
        harness,
        f"60 BPM window with {CLIPPED_1_5_PERCENT} clipped samples (1.5 %)",
        f"{STAGE_D} (checks); REQ-08",
        "rejected with clipping, no BPM value",
    )
    values = heart_envelope([(60, 8)])
    result = decisions(
        harness(
            "begin", window_command(WINDOW_SIZE, values, clipped=CLIPPED_1_5_PERCENT)
        )
    )
    assert (result[0].accepted, result[0].reason, result[0].beats_per_minute) == (
        False,
        "clipping",
        0.0,
    )
    at_limit = decisions(
        harness(
            "begin", window_command(WINDOW_SIZE, values, clipped=WINDOW_SAMPLES // 100)
        )
    )
    assert at_limit[0].accepted


def test_window_of_exact_zeros_is_rejected_without_microphone_signal(
    harness, record_property
):
    evidence(
        record_property,
        harness,
        "window of exact zeros, every microphone sample silent",
        f"{STAGE_D} (checks); REQ-08",
        "rejected with no microphone signal, no BPM value",
    )
    zeros = numpy.zeros(WINDOW_SIZE)
    result = decisions(
        harness("begin", window_command(WINDOW_SIZE, zeros, silent=WINDOW_SAMPLES))
    )
    assert (result[0].accepted, result[0].reason, result[0].beats_per_minute) == (
        False,
        "no-microphone-signal",
        0.0,
    )


WITHOUT_PATTERN_CASES = [
    pytest.param(numpy.zeros(WINDOW_SIZE), id="mean-zero"),
    pytest.param(numpy.full(WINDOW_SIZE, 3.0), id="all-equal"),
    pytest.param(numpy.linspace(1.0, 2.0, WINDOW_SIZE), id="no-peak"),
]


@pytest.mark.parametrize("values", WITHOUT_PATTERN_CASES)
def test_window_without_a_pattern_or_peak_has_no_repeat(
    harness, record_property, values
):
    evidence(
        record_property,
        harness,
        "window with mean 0, all values equal, or a ramp without a correlation peak",
        f"{STAGE_C} (log step, peaks); {STAGE_D} (checks)",
        "rejected with no repeat, no BPM value",
    )
    result = decisions(harness("begin", window_command(WINDOW_SIZE, values)))
    assert (result[0].accepted, result[0].reason, result[0].beats_per_minute) == (
        False,
        "no-repeat",
        0.0,
    )


def test_window_above_the_range_is_rejected(harness, record_property):
    evidence(
        record_property,
        harness,
        "synthetic envelope at 203 BPM, peak at shift 30",
        f"{STAGE_D} (refinement, checks)",
        "rejected with outside range, no BPM value",
    )
    result = decisions(
        harness("begin", window_command(WINDOW_SIZE, heart_envelope([(203, 8)])))
    )
    assert (result[0].accepted, result[0].reason, result[0].beats_per_minute) == (
        False,
        "outside-range",
        0.0,
    )


def pulse_envelope(period_values, length, width_values=2.0):
    """Envelope with one bump every period_values values, also between envelope values."""
    index = numpy.arange(length)
    values = numpy.full(length, 0.1)
    beat = 0.0
    while beat < length + period_values:
        values += bump(index - beat, width_values)
        beat += period_values
    return values.astype(numpy.float32)


@pytest.mark.parametrize("beats_per_minute", [30, 200])
def test_exact_range_limit_session_is_valid(harness, record_property, beats_per_minute):
    evidence(
        record_property,
        harness,
        f"synthetic envelope repeating at exactly {beats_per_minute} BPM for a 15 s session",
        f"{STAGE_D} (refinement, checks); {STAGE_E}; REQ-06",
        f"valid, {beats_per_minute:.1f} BPM",
    )
    period_values = 6000 // beats_per_minute
    repeat = numpy.arange(period_values)
    one_period = 0.1 + bump(numpy.minimum(repeat, period_values - repeat), 2.0)
    repeats = -(-1500 // period_values)
    values = numpy.tile(one_period, repeats)[:1500].astype(numpy.float32)
    lines = harness("begin", values_command(values), f"finalize {SESSION_15_S}")
    result = decisions(lines)
    assert [decision.count for decision in result] == list(
        range(WINDOW_SIZE, 1501, UPDATE_INTERVAL)
    )
    for decision in result:
        assert decision.accepted, decision
        assert decision.beats_per_minute == pytest.approx(beats_per_minute, abs=1e-4)
    session = result_of(lines)
    assert session["valid"], session
    assert session["beats_per_minute"] == pytest.approx(beats_per_minute, abs=1e-4)


ABOVE_RANGE_BEATS_PER_MINUTE = [202, 205, 250, 300]


@pytest.mark.parametrize("beats_per_minute", ABOVE_RANGE_BEATS_PER_MINUTE)
def test_window_repeating_above_the_range_is_rejected(
    harness, record_property, beats_per_minute
):
    evidence(
        record_property,
        harness,
        f"synthetic envelope repeating at {beats_per_minute} BPM for 8 s",
        f"{STAGE_C} (peaks); {STAGE_D} (highest peak, faster-rate check, checks); REQ-06",
        "rejected with outside range, no BPM value",
    )
    values = pulse_envelope(6000.0 / beats_per_minute, WINDOW_SIZE)
    result = decisions(harness("begin", window_command(WINDOW_SIZE, values)))
    assert (result[0].accepted, result[0].reason, result[0].beats_per_minute) == (
        False,
        "outside-range",
        0.0,
    )


@pytest.mark.parametrize("beats_per_minute", ABOVE_RANGE_BEATS_PER_MINUTE)
def test_session_repeating_above_the_range_is_rejected(
    harness, record_property, beats_per_minute
):
    evidence(
        record_property,
        harness,
        f"synthetic envelope repeating at {beats_per_minute} BPM for a 15 s session",
        f"{STAGE_C} (peaks); {STAGE_D} (highest peak, faster-rate check, checks); {STAGE_E}; REQ-06",
        "every window rejected with outside range, no BPM value; session invalid",
    )
    values = pulse_envelope(6000.0 / beats_per_minute, 1500)
    lines = harness("begin", values_command(values), f"finalize {SESSION_15_S}")
    result = decisions(lines)
    assert len(result) == 8
    for decision in result:
        assert (decision.accepted, decision.reason, decision.beats_per_minute) == (
            False,
            "outside-range",
            0.0,
        ), decision
    session = result_of(lines)
    assert not session["valid"], session
    assert session["beats_per_minute"] == 0.0, session


def test_hold_rule_ignores_peaks_below_the_range(harness, record_property):
    evidence(
        record_property,
        harness,
        "200 BPM for 10 s, then 111.1 BPM with a second bump of 0.55 at half its period for 21 s",
        f"{STAGE_D} (highest peak; hold rule only over shifts 30 to 200); REQ-06",
        "every window fully at 111.1 BPM accepted; session valid at 111.1 BPM",
    )
    index = numpy.arange(3100)
    values = numpy.full(3100, 0.1)
    for beat in range(0, 1000, 30):
        values += bump(index - beat, 2.0)
    for beat in range(1000, 3100 + 54, 54):
        values += bump(index - beat, 2.0) + 0.55 * bump(index - beat - 27, 2.0)
    lines = harness(
        "begin", values_command(values.astype(numpy.float32)), "finalize 496000"
    )
    late = [decision for decision in decisions(lines) if decision.count >= 1800]
    assert [decision.count for decision in late] == list(range(1800, 3101, UPDATE_INTERVAL))
    for decision in late:
        assert decision.accepted, decision
        assert decision.beats_per_minute == pytest.approx(111.1, abs=1e-4)
    session = result_of(lines)
    assert session["valid"], session
    assert session["beats_per_minute"] == pytest.approx(111.1, abs=1e-4)


def white_noise(seed, length):
    return (
        numpy.random.default_rng(seed)
        .normal(0.0, 100_000.0, length)
        .astype(numpy.float32)
    )


def test_white_noise_window_is_rejected(harness, record_property):
    evidence(
        record_property,
        harness,
        "white microphone noise for 8 s through the BPM filter and stage A, seeds 0 to 4",
        f"{STAGE_D} (checks); REQ-08",
        "rejected with weak repeat or no repeat, no BPM value",
    )
    for seed in range(5):
        noise = white_noise(seed, WINDOW_SAMPLES)
        result = decisions(harness("begin", f"audio {BLOCK_SIZE} {numbers(noise)}"))
        assert len(result) == 1
        assert not result[0].accepted, (seed, result[0])
        assert result[0].reason in {"weak-repeat", "no-repeat"}


def test_white_noise_session_is_invalid(harness, record_property):
    evidence(
        record_property,
        harness,
        "white microphone noise for a whole 15 s session through the BPM filter and stage A, "
        "20 different noise signals (seeds 100 to 119)",
        f"{STAGE_D} (checks, strength limit); {STAGE_E}; REQ-08",
        "every session invalid, no BPM value",
    )
    for seed in range(100, 120):
        lines = harness(
            "begin",
            f"audio {BLOCK_SIZE} {numbers(white_noise(seed, SESSION_15_S))}",
            f"finalize {SESSION_15_S}",
        )
        assert [decision.count for decision in decisions(lines)] == list(
            range(WINDOW_SIZE, 1501, UPDATE_INTERVAL)
        ), seed
        result = result_of(lines)
        assert not result["valid"], (seed, result)
        assert result["beats_per_minute"] == 0.0, (seed, result)


def collect_commands(windows):
    commands = ["begin"]
    for index, window in enumerate(windows):
        first = index * UPDATE_INTERVAL * SAMPLES_PER_VALUE
        last = first + WINDOW_SAMPLES - 1
        if isinstance(window, str):
            commands.append(f"collect-rejected {window} {first} {last}")
        else:
            commands.append(f"collect {window} {first} {last}")
    return commands


def result_of(lines):
    fields = [line.split() for line in lines if line.startswith("result ")][-1]
    return {
        "valid": fields[1] == "1",
        "beats_per_minute": float(fields[2]),
        "reason": fields[3],
        "covered": int(fields[4]),
    }


SESSION_CASES = [
    pytest.param(
        [71.0, 71.2, 71.4, 71.6, 71.8, 72.0, 72.2, 90.0],
        {
            "valid": True,
            "beats_per_minute": 71.7,
            "reason": "none",
            "covered": SESSION_15_S,
        },
        "valid, 71.7 BPM",
        id="eight-accepted-median",
    ),
    pytest.param(
        [
            72.0,
            72.0,
            72.0,
            "weak-repeat",
            72.0,
            "weak-repeat",
            "weak-repeat",
            "weak-repeat",
        ],
        {
            "valid": True,
            "beats_per_minute": 72.0,
            "reason": "none",
            "covered": 12 * SAMPLE_RATE_HZ,
        },
        "valid; 4 of 8 accepted covering 12 s",
        id="four-of-eight-covering-12-s",
    ),
    pytest.param(
        [72.0, 72.0, 72.0] + ["weak-repeat"] * 5,
        {
            "valid": False,
            "beats_per_minute": 0.0,
            "reason": "weak-repeat",
            "covered": 10 * SAMPLE_RATE_HZ,
        },
        "invalid, weak repeat, no BPM value",
        id="three-of-eight-weak-repeat",
    ),
    pytest.param(
        [72.0] + ["weak-repeat"] * 6 + [72.0],
        {
            "valid": False,
            "beats_per_minute": 0.0,
            "reason": "weak-repeat",
            "covered": SESSION_15_S,
        },
        "invalid, weak repeat; 2 of 8 accepted covering all 15 s",
        id="first-and-last-of-eight-covering-15-s",
    ),
    pytest.param(
        [72.0, 72.0] + ["weak-repeat"] * 6,
        {
            "valid": False,
            "beats_per_minute": 0.0,
            "reason": "weak-repeat",
            "covered": 9 * SAMPLE_RATE_HZ,
        },
        "invalid, weak repeat; coverage 9 s",
        id="example-rubbing-9-to-13-s",
    ),
    pytest.param(
        ["clipping"] * 8,
        {"valid": False, "beats_per_minute": 0.0, "reason": "clipping", "covered": 0},
        "invalid, clipping; coverage 0",
        id="example-knock-at-7-s",
    ),
    pytest.param(
        [72.0] * 4 + ["clipping"] * 4,
        {
            "valid": False,
            "beats_per_minute": 0.0,
            "reason": "clipping",
            "covered": 11 * SAMPLE_RATE_HZ,
        },
        "invalid, clipping; coverage 11 s, 73 %",
        id="example-knock-at-12-s",
    ),
    pytest.param(
        [
            "analysis-late",
            "analysis-late",
            "weak-repeat",
            "weak-repeat",
            "no-repeat",
            "no-repeat",
            "clipping",
            "clipping",
        ],
        {"valid": False, "beats_per_minute": 0.0, "reason": "clipping", "covered": 0},
        "equal counts: clipping comes first in the check table",
        id="tie-clipping-first",
    ),
    pytest.param(
        [
            "analysis-late",
            "analysis-late",
            "outside-range",
            "outside-range",
            "weak-repeat",
            "weak-repeat",
            "no-microphone-signal",
            "no-repeat",
        ],
        {
            "valid": False,
            "beats_per_minute": 0.0,
            "reason": "outside-range",
            "covered": 0,
        },
        "equal counts: outside range before weak repeat, analysis late last",
        id="tie-analysis-late-last",
    ),
]


@pytest.mark.parametrize("windows, expected, description", SESSION_CASES)
def test_session_result(harness, record_property, windows, expected, description):
    evidence(
        record_property,
        harness,
        f"15 s session with the window decisions {windows}",
        f"{STAGE_E}; REQ-06; REQ-08",
        description,
    )
    result = result_of(harness(*collect_commands(windows), f"finalize {SESSION_15_S}"))
    assert result["valid"] == expected["valid"]
    assert result["reason"] == expected["reason"]
    assert result["covered"] == expected["covered"]
    assert result["beats_per_minute"] == pytest.approx(
        expected["beats_per_minute"], abs=1e-4
    )


def test_skipped_windows_count_as_analysis_late(harness, record_property):
    evidence(
        record_property,
        harness,
        "3 accepted windows, then 5 skipped windows in a 15 s session",
        f"{STAGE_E} (collection); design/AUDIO/parameters.md (P07)",
        "invalid with analysis late; 8 window decisions",
    )
    lines = harness(
        *collect_commands([72.0, 72.0, 72.0]),
        "skip 5",
        "state",
        f"finalize {SESSION_15_S}",
    )
    counts = state(lines)
    assert (counts["accepted"], counts["rejected"], counts["analysis-late"]) == (
        "3",
        "5",
        "5",
    )
    assert result_of(lines)["reason"] == "analysis-late"


REFINEMENT_CASES = [
    pytest.param(30, (0.49, 0.5, 0.5006), 30.5, id="rising-after-limited-to-plus-half"),
    pytest.param(
        30, (0.5006, 0.5, 0.49), 29.5, id="rising-before-limited-to-minus-half"
    ),
    pytest.param(
        100,
        (0.2, 0.5, 0.49),
        100.0 + 0.5 * (0.2 - 0.49) / (0.2 - 1.0 + 0.49),
        id="inside-the-limit",
    ),
    pytest.param(100, (0.5, 0.4, 0.5), 100.0, id="no-downward-curvature"),
]


@pytest.mark.parametrize("shift, neighbourhood, expected", REFINEMENT_CASES)
def test_refinement_stays_within_half_a_shift(
    harness, record_property, shift, neighbourhood, expected
):
    evidence(
        record_property,
        harness,
        f"unweighted correlation {neighbourhood} around the weighted peak at shift {shift}",
        f"{STAGE_D} (refinement)",
        f"period {expected:.4f}, within 0.5 of the shift",
    )
    lines = harness(f"refine {shift} {numbers(neighbourhood)}")
    period = float(lines[0].split()[1])
    assert period == pytest.approx(expected, abs=1e-4)
    assert abs(period - shift) <= 0.5


def test_long_runs_of_equal_values(harness, record_property):
    evidence(
        record_property,
        harness,
        "window after the log step with 600 zeros, then a pattern; and a 60 BPM square-wave envelope",
        f"{STAGE_C} (normalised autocorrelation)",
        "no negative energy, no division by zero; correlation 0 where an overlapping part has no energy",
    )
    pattern = numpy.sin(2.0 * math.pi * numpy.arange(200) / 50.0)
    after_log_step = numpy.concatenate([numpy.zeros(600), pattern])
    correlation = numpy.array(
        [
            float(value)
            for value in harness(f"correlate {numbers(after_log_step)}")[0].split()[1:]
        ]
    )
    assert numpy.all(numpy.isfinite(correlation))
    assert numpy.all(numpy.abs(correlation) <= 1.0 + 1e-5)
    assert correlation[200 - 19] == 0.0 and correlation[201 - 19] == 0.0
    square = numpy.tile(numpy.r_[numpy.full(30, 3.0), numpy.full(70, 1.0)], 8)
    result = decisions(harness("begin", window_command(WINDOW_SIZE, square)))
    assert result[0].accepted and abs(result[0].beats_per_minute - 60.0) <= 1.0, result[
        0
    ]
    assert math.isfinite(result[0].strength)


COPY_CASES = [
    pytest.param(50, True, id="50-values-written-copy-intact"),
    pytest.param(100, True, id="100-values-written-last-intact"),
    pytest.param(101, False, id="101-values-written-analysis-late"),
]


@pytest.mark.parametrize("written, intact", COPY_CASES)
def test_copy_detects_overwritten_windows(harness, record_property, written, intact):
    evidence(
        record_property,
        harness,
        f"{written} envelope values written after the update of count 900, "
        "after the first value of the copy and before the copy completes",
        f"{STAGE_B}; {DESIGN} (BPM worker, envelope store)",
        "copy equals the window"
        if intact
        else "copy reports the window late; the worker skips stages C and D",
    )
    fields = harness(f"copy 900 {written}")[0].split()
    assert fields[0] == "copy"
    assert int(fields[3]) == 900 + written, "the writes must happen during the copy"
    assert fields[1] == ("1" if intact else "0")
    if intact:
        assert fields[2] == "1", "the copy must equal the window"


def test_session_begin_after_a_finalized_session_starts_from_zero(
    harness, record_property
):
    evidence(
        record_property,
        harness,
        "session of 20 s at 60 BPM finalized, then a new session begins",
        f"{STAGE_E}; {DESIGN} (Clipping and silence counts: session begin)",
        "histogram, counts, coverage and hold rule start from zero; the first update is 800",
    )
    values = heart_envelope([(60, 20)])
    lines = harness(
        "begin",
        values_command(values),
        f"finalize {20 * SAMPLE_RATE_HZ}",
        "begin",
        "state",
        values_command(values[:900]),
    )
    assert result_of(lines)["valid"]
    counts = state(lines)
    assert all(value == "0" for value in counts.values()), counts
    second_session = decisions(lines)[-2:]
    assert [decision.count for decision in second_session] == [800, 900]
    assert second_session[0].first_sample == 0


def test_clipped_window_leaves_the_hold_state_unchanged(harness, record_property):
    evidence(
        record_property,
        harness,
        "70 BPM held with one disagreement, then a window with 1.5 % clipped samples",
        f"{STAGE_D} (checks, hold rule)",
        "rejected with clipping; held shift and both hold counters unchanged",
    )
    commands = held_70_bpm_commands() + [
        window_command(1800, rival_window(20)),
        "state",
    ]
    clipped = window_command(
        1900, heart_envelope([(110, 8)]), clipped=CLIPPED_1_5_PERCENT
    )
    lines = harness(*commands, clipped, "state")
    before = state(lines[: len(lines) - 1])
    after = state(lines)
    assert before["disagreements"] == "1"
    assert decisions(lines)[-1].reason == "clipping"
    for field in ("held", "disagreements", "weak"):
        assert after[field] == before[field], field
