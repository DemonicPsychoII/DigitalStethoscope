"""VT-03 and VT-06: L2_AUDIO listening paths, BPM session signals and BPM worker step on the host.

The harness compiles the production audio_processing.c, audio_bpm.c, bpm.c, filter.c and
filter_coefficients.c unchanged. The Zephyr threads, the semaphore and the report slots in
audio.c are not part of the host build.
"""

from pathlib import Path
import subprocess

import numpy
import pytest

import host_build

HERE = Path(__file__).resolve().parent
APPLICATION = HERE.parents[2]
DESIGN = "Development/system/design/AUDIO/audio-processing.md"
LISTENING_BASIS = (
    f"{DESIGN} (Listening paths and switching; Listening volume; Sample format); "
    "design/AUDIO/parameters.md (P08, P09)"
)
WORKER_BASIS = f"{DESIGN} (BPM worker); design/AUDIO/parameters.md (P05, P29-WORKER)"
SAMPLE_MAXIMUM = 8_388_607
SAMPLE_MINIMUM = -8_388_608
CROSSFADE_SAMPLES = 320
BLOCK_SIZE = 64
RAW, MURMUR, BPM = 0, 1, 2
SESSION_IDENTITY = 7
MINIMUM_BLOCKS = 240_000 // BLOCK_SIZE
OUTCOME_VALID, OUTCOME_INVALID, OUTCOME_CANCELLED = 1, 2, 0
REASON_NONE, REASON_ANALYSIS_LATE = 0, 6
HEART_RATE_BPM = 75.0

IDLE, COLLECTING, MINIMUM_REACHED = 0, 1, 2
BEGIN, UPDATE, MINIMUM, END = 0, 1, 2, 3
IGNORE, ACTION_BEGIN, ESTIMATE, REPORT_MINIMUM, CANCEL, FINALIZE = range(6)


@pytest.fixture(scope="module")
def harness(host_build_directory):
    target = host_build.build(
        host_build_directory("l2", "audio"),
        "audio",
        [
            HERE / "audio_harness.c",
            APPLICATION / "L2_application/L2_AUDIO/audio_processing.c",
            APPLICATION / "L2_application/L2_AUDIO/audio_bpm.c",
            APPLICATION / "L1_services/L1_BPM/bpm.c",
            APPLICATION / "L1_services/L1_FILTER/filter.c",
            APPLICATION / "L1_services/L1_FILTER/filter_coefficients.c",
        ],
        [
            APPLICATION / "common",
            APPLICATION / "L2_application/L2_AUDIO",
            APPLICATION / "L1_services/L1_BPM",
            APPLICATION / "L1_services/L1_FILTER",
        ],
        libraries=("m",),
    )

    def run(*arguments, samples=()):
        completed = subprocess.run(
            [str(target.path), *[str(item) for item in arguments]],
            input="\n".join(str(int(value)) for value in samples) + "\n",
            capture_output=True,
            text=True,
            timeout=120,
        )
        assert completed.returncode == 0, completed.stdout + completed.stderr
        return completed.stdout.splitlines()

    run.executable = target
    return run


def evidence(record_property, harness, scenario, basis, expected, vt_id):
    harness.executable.record_identity(record_property)
    record_property("scenario", scenario)
    record_property("vt_id", vt_id)
    record_property("basis", basis)
    record_property("expected", expected)


def listen(harness, samples, volume, path, *switches):
    lines = harness("listen", volume, path, *switches, samples=samples)
    table = numpy.array([[float(field) for field in line.split()] for line in lines])
    return table[:, 0].astype(numpy.int64), table[:, 1], table[:, 2], table[:, 3]


def to_output(values):
    rounded = numpy.sign(values) * numpy.floor(numpy.abs(values) + 0.5)
    return numpy.clip(rounded, SAMPLE_MINIMUM, SAMPLE_MAXIMUM).astype(numpy.int64)


def tone(count, frequency_hz, amplitude):
    time = numpy.arange(count) / 16000.0
    return numpy.round(amplitude * numpy.sin(2 * numpy.pi * frequency_hz * time))


def test_raw_at_unity_gain_passes_every_sample_unchanged(harness, record_property):
    evidence(
        record_property,
        harness,
        "Raw position, 80 % volume, known block including both 24-bit limits",
        LISTENING_BASIS,
        "output equals input",
        "VT-03",
    )
    generator = numpy.random.default_rng(3)
    samples = numpy.concatenate(
        [
            [SAMPLE_MINIMUM, SAMPLE_MAXIMUM, 0, -1, 1],
            generator.integers(SAMPLE_MINIMUM, SAMPLE_MAXIMUM, 1019),
        ]
    )
    output, _, _, _ = listen(harness, samples, 80, RAW)
    assert numpy.array_equal(output, samples)


def test_volume_scales_linearly_and_rounds_to_nearest(harness, record_property):
    evidence(
        record_property,
        harness,
        "Raw position at 40 % and 0 % volume",
        LISTENING_BASIS,
        "half of each sample rounded half away from zero; silence at 0 %",
        "VT-03",
    )
    samples = numpy.array(
        [3, -3, 5, -5, 1001, -1001, SAMPLE_MAXIMUM, SAMPLE_MINIMUM] * 8
    )
    half, _, _, _ = listen(harness, samples, 40, RAW)
    assert numpy.array_equal(half, to_output(samples * 0.5))
    silent, _, _, _ = listen(harness, samples, 0, RAW)
    assert not silent.any()


@pytest.mark.parametrize("volume", [81, 85, 90, 94, 95, 96, 100])
def test_raw_boost_increases_in_equal_decibel_steps_to_the_plateau(
    harness, record_property, volume
):
    evidence(
        record_property,
        harness,
        f"Raw position, {volume} % volume, quiet signal below the limiter knee",
        LISTENING_BASIS,
        "gain rises exponentially from unity to 16 times at 95 % and stays there",
        "VT-03",
    )
    samples = numpy.array([-330_000, -1001, 0, 1001, 330_000])
    output, _, _, _ = listen(harness, samples, volume, RAW)
    if volume >= 95:
        numpy.testing.assert_array_equal(output, samples * 16)
    else:
        gain = 16 ** ((volume - 80) / 15)
        numpy.testing.assert_allclose(output, to_output(samples * gain), rtol=0, atol=1)


def test_boosted_raw_soft_limits_both_polarities(harness, record_property):
    evidence(
        record_property,
        harness,
        "Raw position, maximum boost, peaks around the knee and up to both 24-bit limits",
        LISTENING_BASIS,
        "peaks within the knee stay linear; compression preserves sign and stays within the ceiling",
        "VT-03",
    )
    full_scale = -SAMPLE_MINIMUM
    knee = full_scale * 0.75
    ceiling = full_scale * 0.9375
    limiter_range = ceiling - knee
    knee_input = int(knee // 16)
    peaks = numpy.array(
        [
            1000,
            knee_input - 1,
            knee_input,
            knee_input + 1,
            500_000,
            1_000_000,
            SAMPLE_MAXIMUM,
        ]
    )
    samples = numpy.concatenate((peaks, -peaks, [SAMPLE_MINIMUM]))
    output, _, _, _ = listen(harness, samples, 100, RAW)

    boosted = samples * 16
    excess = numpy.maximum(numpy.abs(boosted) - knee, 0)
    compressed = knee + excess * limiter_range / (limiter_range + excess)
    expected = numpy.sign(boosted) * numpy.minimum(numpy.abs(boosted), compressed)
    numpy.testing.assert_allclose(output, to_output(expected), rtol=0, atol=1)
    below_knee = numpy.abs(boosted) <= knee
    numpy.testing.assert_array_equal(output[below_knee], boosted[below_knee])
    assert numpy.all(numpy.diff(output[: len(peaks)]) > 0)
    assert numpy.all(numpy.sign(output) == numpy.sign(samples))
    assert numpy.abs(output).max() < ceiling


def test_maximum_boost_leaves_bpm_analysis_input_unchanged(harness, record_property):
    evidence(
        record_property,
        harness,
        "BPM listening position at 0 % and 100 % volume",
        LISTENING_BASIS,
        "only playback changes; the analysis samples equal the independent BPM filter output at both settings",
        "VT-06",
    )
    samples = tone(2048, 90.0, 250_000)
    muted, _, _, _ = listen(harness, samples, 0, BPM)
    boosted, _, _, bpm_reference = listen(harness, samples, 100, BPM)
    assert not muted.any()
    numpy.testing.assert_allclose(
        boosted, to_output(bpm_reference * 16), rtol=0, atol=1
    )


def test_bpm_output_beyond_the_limit_saturates(harness, record_property):
    evidence(
        record_property,
        harness,
        "BPM position with an output beyond 8,388,607",
        LISTENING_BASIS,
        "output saturates at the 24-bit limits; no wrap-around",
        "VT-03",
    )
    square = numpy.where(
        (numpy.arange(3200) // 80) % 2 == 0, SAMPLE_MAXIMUM, SAMPLE_MINIMUM
    )
    output, _, _, bpm = listen(harness, square, 80, BPM)
    assert bpm.max() > SAMPLE_MAXIMUM
    assert output.max() == SAMPLE_MAXIMUM
    assert output.min() == SAMPLE_MINIMUM
    assert numpy.abs(output - to_output(bpm)).max() <= 1


def test_murmur_output_soft_limits_below_ceiling(harness, record_property):
    evidence(
        record_property,
        harness,
        "Murmur position with full-scale square wave stays within soft-limiter ceiling",
        LISTENING_BASIS,
        "output enters the soft-limiter knee above 75 % and stays within the 93.75 % ceiling; no wrap-around",
        "VT-03",
    )
    square = numpy.where(
        (numpy.arange(3200) // 80) % 2 == 0, SAMPLE_MAXIMUM, SAMPLE_MINIMUM
    )
    output, _, murmur, _ = listen(harness, square, 80, MURMUR)
    knee = SAMPLE_MAXIMUM * 0.75
    ceiling = SAMPLE_MAXIMUM * 0.9375
    assert murmur.max() > knee
    assert murmur.max() <= ceiling
    assert murmur.min() >= -ceiling
    assert numpy.abs(output - to_output(murmur)).max() <= 1


@pytest.mark.parametrize("path, column", [(MURMUR, 2), (BPM, 3)])
def test_each_band_path_plays_its_filter(harness, record_property, path, column):
    evidence(
        record_property,
        harness,
        f"{'Murmur' if path == MURMUR else 'BPM'} position plays its filter; the analysis input is the BPM filter",
        LISTENING_BASIS,
        "output equals the reference filter, rounded",
        "VT-03",
    )
    samples = tone(2048, 90.0, 2_000_000) + tone(2048, 2500.0, 1_000_000)
    columns = listen(harness, samples, 80, path)
    output, reference = columns[0], columns[column]
    assert numpy.abs(output - to_output(reference)).max() <= 1


def crossfade_expectation(start, previous, new):
    gain = numpy.arange(1, CROSSFADE_SAMPLES + 1) / CROSSFADE_SAMPLES
    return to_output(
        previous[start : start + CROSSFADE_SAMPLES] * (1 - gain)
        + new[start : start + CROSSFADE_SAMPLES] * gain
    )


def test_switch_fades_linearly_over_320_samples(harness, record_property):
    evidence(
        record_property,
        harness,
        "Switch from Raw to Murmur while a tone plays",
        LISTENING_BASIS,
        "for 320 samples (1 - g) Raw + g Murmur with g rising by 1/320; afterwards Murmur alone",
        "VT-03",
    )
    samples = tone(2048, 300.0, 3_000_000) + tone(2048, 3000.0, 1_000_000)
    start = 10 * BLOCK_SIZE
    output, raw, murmur, _ = listen(harness, samples, 80, RAW, 10, MURMUR)
    assert numpy.array_equal(output[:start], to_output(raw[:start]))
    fade = output[start : start + CROSSFADE_SAMPLES]
    assert numpy.abs(fade - crossfade_expectation(start, raw, murmur)).max() <= 1
    after = start + CROSSFADE_SAMPLES
    assert numpy.abs(output[after:] - to_output(murmur[after:])).max() <= 1


def test_switch_during_a_fade_starts_from_the_path_fading_in(harness, record_property):
    evidence(
        record_property,
        harness,
        "New position during a fade: Raw to Murmur, then BPM two blocks later",
        LISTENING_BASIS,
        "the first fade ends at once; a new 320-sample fade runs from Murmur to BPM",
        "VT-03",
    )
    samples = tone(2048, 120.0, 3_000_000)
    second = 12 * BLOCK_SIZE
    output, _, murmur, bpm = listen(harness, samples, 80, RAW, 10, MURMUR, 12, BPM)
    fade = output[second : second + CROSSFADE_SAMPLES]
    assert numpy.abs(fade - crossfade_expectation(second, murmur, bpm)).max() <= 1
    after = second + CROSSFADE_SAMPLES
    assert numpy.abs(output[after:] - to_output(bpm[after:])).max() <= 1


def test_clipped_and_silent_samples_are_counted(harness, record_property):
    evidence(
        record_property,
        harness,
        "Clipping and silence counts of an unfiltered block",
        f"{DESIGN} (Clipping and silence counts)",
        "samples at either 24-bit limit count as clipped, exact zeros as silent",
        "VT-06",
    )
    samples = [SAMPLE_MAXIMUM, SAMPLE_MINIMUM, SAMPLE_MAXIMUM - 1, 0, 0, 0, 1, -1]
    assert harness("counts", samples=samples) == ["2 3"]


def test_session_policy_matches_the_table(harness, record_property):
    evidence(
        record_property,
        harness,
        "Session policy function for every state, signal and length condition",
        f"{DESIGN} (Order and session policy)",
        "the actions and next states of the policy table",
        "VT-06",
    )
    expected = {}
    for reaches in (0, 1):
        for signal in (UPDATE, MINIMUM, END):
            expected[(IDLE, signal, reaches)] = (IGNORE, IDLE)
        for state in (IDLE, COLLECTING, MINIMUM_REACHED):
            expected[(state, BEGIN, reaches)] = (ACTION_BEGIN, COLLECTING)
        expected[(COLLECTING, UPDATE, reaches)] = (ESTIMATE, COLLECTING)
        expected[(MINIMUM_REACHED, UPDATE, reaches)] = (ESTIMATE, MINIMUM_REACHED)
        expected[(COLLECTING, MINIMUM, reaches)] = (REPORT_MINIMUM, MINIMUM_REACHED)
        expected[(MINIMUM_REACHED, MINIMUM, reaches)] = (IGNORE, MINIMUM_REACHED)
    expected[(COLLECTING, END, 1)] = (FINALIZE, IDLE)
    expected[(COLLECTING, END, 0)] = (CANCEL, IDLE)
    expected[(MINIMUM_REACHED, END, 1)] = (FINALIZE, IDLE)
    expected[(MINIMUM_REACHED, END, 0)] = (CANCEL, IDLE)
    actual = {}
    for line in harness("policy"):
        state, signal, reaches, action, next_state = (
            int(field) for field in line.split()
        )
        actual[(state, signal, reaches)] = (action, next_state)
    assert actual == expected


def session(harness, blocks, worker_every_blocks, with_handled=False):
    reports = []
    for line in harness("session", blocks, worker_every_blocks):
        fields = line.split()
        if with_handled or fields[0] != "handled":
            reports.append((fields[0], fields[1:]))
    return reports


def outcome_of(reports):
    outcomes = [fields for kind, fields in reports if kind == "outcome"]
    assert len(outcomes) == 1
    fields = outcomes[0]
    return {
        "identity": int(fields[0]),
        "kind": int(fields[1]),
        "beats_per_minute": float(fields[2]),
        "reason": int(fields[3]),
        "length": int(fields[4]),
        "covered": int(fields[5]),
        "accepted": int(fields[6]),
        "rejected": int(fields[7]),
        "late": int(fields[8]),
    }


def test_clean_session_gives_one_valid_result(harness, record_property):
    evidence(
        record_property,
        harness,
        "20 s session of heart-sound bursts at 75 BPM through the listening paths, session and worker",
        WORKER_BASIS,
        "one validity update per second from 8 s on, one minimum-length report, then a valid outcome within 1 BPM",
        "VT-06",
    )
    reports = session(harness, 5000, 1)
    kinds = [kind for kind, _ in reports]
    validity = [fields for kind, fields in reports if kind == "validity"]
    assert len(validity) == 13
    assert all(int(fields[0]) == SESSION_IDENTITY for fields in validity)
    assert kinds.count("minimum") == 1
    assert kinds[-1] == "outcome"
    assert kinds.index("minimum") < kinds.index("outcome")
    outcome = outcome_of(reports)
    assert outcome["identity"] == SESSION_IDENTITY
    assert outcome["kind"] == OUTCOME_VALID
    assert abs(outcome["beats_per_minute"] - HEART_RATE_BPM) <= 1.0
    assert outcome["length"] == 5000 * BLOCK_SIZE
    assert outcome["accepted"] + outcome["rejected"] == 13
    assert outcome["late"] == 0


@pytest.mark.parametrize(
    "blocks, expected_kind",
    [(MINIMUM_BLOCKS - 1, OUTCOME_CANCELLED), (MINIMUM_BLOCKS, OUTCOME_VALID)],
)
def test_end_one_block_around_the_minimum_length(
    harness, record_property, blocks, expected_kind
):
    evidence(
        record_property,
        harness,
        f"End {'one block before' if blocks < MINIMUM_BLOCKS else 'at'} the minimum length of 15 s",
        WORKER_BASIS,
        "cancelled without a minimum-length report before it; finalized with one report at it",
        "VT-06",
    )
    reports = session(harness, blocks, 1)
    outcome = outcome_of(reports)
    kinds = [kind for kind, _ in reports]
    assert outcome["kind"] == expected_kind
    assert kinds.count("minimum") == (1 if expected_kind == OUTCOME_VALID else 0)
    if expected_kind == OUTCOME_CANCELLED:
        assert outcome["beats_per_minute"] == 0.0
        assert outcome["reason"] == REASON_NONE


def test_worker_held_back_counts_every_due_update_once(harness, record_property):
    evidence(
        record_property,
        harness,
        "BPM worker held back for 2 s at a time during a 20 s session",
        WORKER_BASIS,
        "every due update is counted once, handled or analysis late; the end still reaches the worker",
        "VT-06",
    )
    outcome = outcome_of(session(harness, 5000, 500))
    assert outcome["accepted"] + outcome["rejected"] == 13
    assert outcome["late"] > 0


def test_begin_update_minimum_and_end_pending_together(harness, record_property):
    evidence(
        record_property,
        harness,
        "Begin, update, minimum length reached and end pending together",
        WORKER_BASIS,
        "the newest update is included before the outcome; one minimum-length report, then one outcome",
        "VT-06",
    )
    reports = session(harness, 5000, 0)
    assert [kind for kind, _ in reports] == ["validity", "minimum", "outcome"]
    outcome = outcome_of(reports)
    assert outcome["accepted"] + outcome["rejected"] == 13
    assert outcome["late"] == 12
    assert outcome["kind"] == OUTCOME_INVALID
    assert outcome["reason"] == REASON_ANALYSIS_LATE


def test_stop_below_the_minimum_with_a_pending_update_cancels_without_it(
    harness, record_property
):
    evidence(
        record_property,
        harness,
        "Stop at 12 s with an update record newer than the last handled one",
        WORKER_BASIS,
        "cancelled without a validity update; the last handled count reaches the update record",
        "VT-06",
    )
    reports = session(harness, 3000, 0, with_handled=True)
    assert [kind for kind, _ in reports] == ["outcome", "handled"]
    outcome = outcome_of(reports)
    assert outcome["kind"] == OUTCOME_CANCELLED
    assert outcome["accepted"] + outcome["rejected"] == 0
    last_handled, update_count = (int(field) for field in reports[-1][1])
    assert update_count == 1200
    assert last_handled == update_count
