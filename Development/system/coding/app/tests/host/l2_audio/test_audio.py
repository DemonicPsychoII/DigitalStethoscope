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
LIMITER_CEILING = int(0.85 * -SAMPLE_MINIMUM)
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


def listen(harness, samples, volume, path, *switches, command="listen"):
    lines = harness(command, volume, path, *switches, samples=samples)
    table = numpy.array([[float(field) for field in line.split()] for line in lines])
    return table[:, 0].astype(numpy.int64), table[:, 1], table[:, 2], table[:, 3]


def delayed(samples):
    return numpy.concatenate((numpy.zeros(BLOCK_SIZE, dtype=samples.dtype), samples))[
        : len(samples)
    ]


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
        "Raw position, 80 % volume, known samples below the limiter ceiling",
        LISTENING_BASIS,
        "output begins with 64 silent samples and then equals the input",
        "VT-03",
    )
    generator = numpy.random.default_rng(3)
    samples = numpy.concatenate(
        [
            [-LIMITER_CEILING, LIMITER_CEILING, 0, -1, 1],
            generator.integers(-LIMITER_CEILING, LIMITER_CEILING, 1019),
        ]
    )
    output, _, _, _ = listen(harness, samples, 80, RAW)
    assert numpy.array_equal(output, delayed(samples))


def test_partial_block_preserves_limiter_delay(harness, record_property):
    evidence(
        record_property,
        harness,
        "Raw playback in successive 37-sample calls",
        LISTENING_BASIS,
        "output begins with 64 silent samples and then equals the input",
        "VT-03",
    )
    samples = numpy.arange(1, 4 * 37 + 1) * -1000
    output, _, _, _ = listen(harness, samples, 80, RAW, command="partial")
    numpy.testing.assert_array_equal(output, delayed(samples))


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
        [3, -3, 5, -5, 1001, -1001, SAMPLE_MAXIMUM, SAMPLE_MINIMUM] * 16
    )
    half, _, _, _ = listen(harness, samples, 40, RAW)
    assert numpy.array_equal(half, delayed(to_output(samples * 0.5)))
    silent, _, _, _ = listen(harness, samples, 0, RAW)
    assert not silent.any()


@pytest.mark.parametrize("volume", range(81, 101))
def test_raw_boost_increases_in_equal_decibel_steps_to_the_plateau(
    harness, record_property, volume
):
    evidence(
        record_property,
        harness,
        f"Raw position, {volume} % volume, quiet signal below the limiter ceiling",
        LISTENING_BASIS,
        "gain rises exponentially from unity to 16 times at 95 % and stays there",
        "VT-03",
    )
    samples = numpy.array([-330_000, -1001, 0, 1001, 330_000] * 16)
    output, _, _, _ = listen(harness, samples, volume, RAW)
    if volume >= 95:
        numpy.testing.assert_array_equal(output, delayed(samples * 16))
    else:
        gain = 16 ** ((volume - 80) / 15)
        numpy.testing.assert_allclose(output, delayed(to_output(samples * gain)), rtol=0, atol=1)


def test_loud_peaks_are_limited_with_smooth_release(harness, record_property):
    evidence(
        record_property,
        harness,
        "Boosted Raw with two full-scale peaks followed by a quiet signal",
        LISTENING_BASIS,
        "both peaks stay within the ceiling and gain recovers smoothly",
        "VT-03",
    )
    samples = numpy.full(160 * BLOCK_SIZE, 1000)
    samples[BLOCK_SIZE : BLOCK_SIZE + 2] = [SAMPLE_MAXIMUM, SAMPLE_MINIMUM]
    output, _, _, _ = listen(harness, samples, 100, RAW)
    assert numpy.abs(output).max() == LIMITER_CEILING
    attack = output[BLOCK_SIZE : 2 * BLOCK_SIZE]
    expected_gain = numpy.linspace(1.0, 0.85 / 16, BLOCK_SIZE + 1)[1:]
    numpy.testing.assert_allclose(attack, to_output(16_000 * expected_gain), rtol=0, atol=1)
    assert output[2 * BLOCK_SIZE] >= LIMITER_CEILING - 2
    assert output[2 * BLOCK_SIZE + 1] == -LIMITER_CEILING
    release = output[3 * BLOCK_SIZE :]
    assert numpy.all(numpy.diff(release) >= 0)
    expected_next_gain = (0.85 / 16) / 0.973686
    assert abs(release[BLOCK_SIZE - 1] - round(16_000 * expected_next_gain)) <= 1
    assert release[-1] == 16_000


def test_limiter_distorts_a_boosted_sine_less_than_clipping(harness, record_property):
    evidence(
        record_property,
        harness,
        "125 Hz sine at maximum Raw boost",
        LISTENING_BASIS,
        "relative 1–4 kHz energy is lower than with hard clipping",
        "VT-03",
    )
    samples = tone(9 * 1024, 125.0, 1_000_000)
    output, _, _, _ = listen(harness, samples, 100, RAW)
    steady = samples[-8192 - BLOCK_SIZE : -BLOCK_SIZE]
    clipped = numpy.clip(steady * 16, -LIMITER_CEILING, LIMITER_CEILING)

    def harmonic_ratio(signal):
        spectrum = numpy.abs(numpy.fft.rfft(signal))
        frequencies = numpy.fft.rfftfreq(len(signal), 1 / 16000)
        return numpy.linalg.norm(spectrum[(frequencies >= 1000) & (frequencies <= 4000)]) / spectrum[64]

    assert harmonic_ratio(output[-8192:]) < harmonic_ratio(clipped) / 100


def test_volume_changes_ramp_over_one_block(harness, record_property):
    evidence(
        record_property,
        harness,
        "Raw playback changes from unity to mute, then back to unity",
        LISTENING_BASIS,
        "gain ramps linearly down and back up over one block each after the playback delay",
        "VT-03",
    )
    samples = numpy.full(6 * BLOCK_SIZE, 64_000)
    output, _, _, _ = listen(
        harness, samples, 80, RAW, 1, 0, 3, 80, command="volume"
    )
    blocks = output.reshape(-1, BLOCK_SIZE)
    assert not blocks[0].any()
    assert numpy.all(blocks[1] == 64_000)
    numpy.testing.assert_array_equal(blocks[2], numpy.arange(63, -1, -1) * 1000)
    assert not blocks[3].any()
    numpy.testing.assert_array_equal(blocks[4], numpy.arange(1, 65) * 1000)
    assert numpy.all(blocks[5] == 64_000)


def test_limited_playback_leaves_bpm_analysis_input_unchanged(harness, record_property):
    evidence(
        record_property,
        harness,
        "BPM listening position at 0 % and 100 % volume",
        LISTENING_BASIS,
        "the harness checks the analysis samples against an independent BPM filter at either setting",
        "VT-06",
    )
    samples = tone(2048, 90.0, 2_000_000)
    muted, _, _, bpm_reference = listen(harness, samples, 0, BPM)
    boosted, _, _, boosted_reference = listen(harness, samples, 100, BPM)
    assert not muted.any()
    assert not boosted[:BLOCK_SIZE].any()
    assert numpy.abs(boosted).max() == LIMITER_CEILING
    numpy.testing.assert_array_equal(boosted_reference, bpm_reference)


@pytest.mark.parametrize("path, column", [(MURMUR, 2), (BPM, 3)])
def test_band_paths_limit_loud_signals(harness, record_property, path, column):
    evidence(
        record_property,
        harness,
        "Full-scale square wave in a filtered listening position",
        LISTENING_BASIS,
        "both output polarities stay within the listening ceiling even at unity volume",
        "VT-03",
    )
    square = numpy.where(
        (numpy.arange(3200) // 80) % 2 == 0, SAMPLE_MAXIMUM, SAMPLE_MINIMUM
    )
    columns = listen(harness, square, 80, path)
    output, reference = columns[0], columns[column]
    assert numpy.abs(reference).max() > LIMITER_CEILING
    assert 0 < output.max() <= LIMITER_CEILING
    assert -LIMITER_CEILING <= output.min() < 0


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
    assert numpy.abs(output - delayed(to_output(reference))).max() <= 1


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
    samples = tone(2048, 300.0, 2_000_000) + tone(2048, 3000.0, 1_000_000)
    start = 10 * BLOCK_SIZE
    output, raw, murmur, _ = listen(harness, samples, 80, RAW, 10, MURMUR)
    assert numpy.array_equal(output[:start + BLOCK_SIZE], delayed(to_output(raw))[:start + BLOCK_SIZE])
    fade = output[start + BLOCK_SIZE : start + BLOCK_SIZE + CROSSFADE_SAMPLES]
    assert numpy.abs(fade - crossfade_expectation(start, raw, murmur)).max() <= 1
    after = start + CROSSFADE_SAMPLES
    assert numpy.abs(output[after + BLOCK_SIZE :] - to_output(murmur[after:-BLOCK_SIZE])).max() <= 1


def test_switch_during_a_fade_starts_from_the_path_fading_in(harness, record_property):
    evidence(
        record_property,
        harness,
        "New position during a fade: Raw to Murmur, then BPM two blocks later",
        LISTENING_BASIS,
        "the first fade ends at once; a new 320-sample fade runs from Murmur to BPM",
        "VT-03",
    )
    samples = tone(2048, 120.0, 2_000_000)
    second = 12 * BLOCK_SIZE
    output, _, murmur, bpm = listen(harness, samples, 80, RAW, 10, MURMUR, 12, BPM)
    fade = output[second + BLOCK_SIZE : second + BLOCK_SIZE + CROSSFADE_SAMPLES]
    assert numpy.abs(fade - crossfade_expectation(second, murmur, bpm)).max() <= 1
    after = second + CROSSFADE_SAMPLES
    assert numpy.abs(output[after + BLOCK_SIZE :] - to_output(bpm[after:-BLOCK_SIZE])).max() <= 1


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
