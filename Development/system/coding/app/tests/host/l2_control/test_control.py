"""VT-06: handoff of the BPM reports from L2_AUDIO to L2_CONTROL on the host.

The harness compiles the production control.c, control_error_policy.c, audio.c, audio_bpm.c,
audio_processing.c, bpm.c and filter.c unchanged. Host stand-ins replace the kernel objects, L1_I2S,
L1_PHYSICALINTERFACE and L2_COMMUNICATION; the harness plays the input handlers, the audio thread
and the BPM worker and runs one pass of the control thread after each step.
"""

from pathlib import Path
import subprocess

import pytest

import host_build

HERE = Path(__file__).resolve().parent
APPLICATION = HERE.parents[2]
DESIGN = "Development/system/design/AUDIO/audio-processing.md"
REPORTS_BASIS = f"{DESIGN} (Reports to L2_CONTROL); design/cross-module.md (P11)"
QUEUE_LENGTH = 16
AUDIO_EVENT_RESERVE = 2
LOCK_WAIT_STATUS = 3
RAW, MURMUR = 0, 1


@pytest.fixture(scope="module")
def harness(host_build_directory):
    target = host_build.build(
        host_build_directory("l2", "control"),
        "control",
        [
            HERE / "control_harness.c",
            APPLICATION / "L2_application/L2_CONTROL/control_error_policy.c",
            APPLICATION / "L2_application/L2_CONTROL/control_delivery_policy.c",
            APPLICATION / "L2_application/L2_AUDIO/audio_processing.c",
            APPLICATION / "L2_application/L2_AUDIO/audio_bpm.c",
            APPLICATION / "L1_services/L1_BPM/bpm.c",
            APPLICATION / "L1_services/L1_FILTER/filter.c",
            APPLICATION / "L1_services/L1_FILTER/filter_coefficients.c",
        ],
        [
            APPLICATION / "common",
            APPLICATION / "L2_application/L2_CONTROL",
            APPLICATION / "L2_application/L2_AUDIO",
            APPLICATION / "L2_application/L2_COMMUNICATION",
            APPLICATION / "L1_services/L1_BPM",
            APPLICATION / "L1_services/L1_FILTER",
            APPLICATION / "L1_services/L1_I2S",
            APPLICATION / "L1_services/L1_PHYSICALINTERFACE",
        ],
        libraries=("m",),
    )

    def run(scenario):
        completed = subprocess.run(
            [str(target.path), scenario], capture_output=True, text=True, timeout=60
        )
        return completed.returncode, completed.stdout.splitlines()

    run.executable = target
    return run


def evidence(record_property, harness, scenario, expected):
    harness.executable.record_identity(record_property)
    record_property("scenario", scenario)
    record_property("vt_id", "VT-06")
    record_property("basis", REPORTS_BASIS)
    record_property("expected", expected)


def trace(harness, scenario):
    status, lines = harness(scenario)
    assert status == 0, "\n".join(lines)
    return lines


def states(lines):
    """Map each step to (state, shown code) after its pass of the control thread."""
    return {
        fields[1]: (fields[2], fields[3])
        for fields in (line.split() for line in lines)
        if fields[0] == "state"
    }


def lines_after(lines, step):
    marker = next(
        i for i, line in enumerate(lines) if line.startswith(f"state {step} ")
    )
    return lines[marker + 1 :]


def lines_of_step(lines, step):
    """Lines that the step printed, from the end of the previous pass up to its own state line."""
    end = next(i for i, line in enumerate(lines) if line.startswith(f"state {step} "))
    start = max(
        (i for i, line in enumerate(lines[:end]) if line.startswith("state ")),
        default=-1,
    )
    return lines[start + 1 : end]


def test_outcome_after_audio_stopped_ends_analysing(harness, record_property):
    evidence(
        record_property,
        harness,
        "Session of 20 s: minimum length, Stop, AUDIO_STOPPED, then the valid outcome",
        "Listening shows MEASUREMENT_MINIMUM_REACHED, Analysing shows ANALYSIS_RUNNING, "
        "the outcome returns to Idle and Wi-Fi work resumes",
    )
    lines = trace(harness, "outcome_after_stopped")
    observed = states(lines)
    assert observed["boot"] == ("Idle", "IDLE")
    assert observed["started"] == ("Listening", "MEASUREMENT_RUNNING")
    assert observed["minimum"] == ("Listening", "MEASUREMENT_MINIMUM_REACHED")
    assert observed["stopped"] == ("Analysing", "ANALYSIS_RUNNING")
    assert observed["outcome"] == ("Idle", "IDLE")
    assert "command start 1" in lines_of_step(lines, "start")
    assert "communication submit heart_rate" in lines_of_step(lines, "outcome")
    assert "communication listening_stopped" in lines_of_step(lines, "outcome")
    assert any(line.startswith("log Heart rate 72.0 BPM") for line in lines)


def test_outcome_before_audio_stopped_is_kept_for_analysing(harness, record_property):
    evidence(
        record_property,
        harness,
        "Valid outcome in its slot before AUDIO_STOPPED is dispatched",
        "Stopping keeps the outcome; AUDIO_STOPPED ends the session in the same pass",
    )
    lines = trace(harness, "outcome_before_stopped")
    observed = states(lines)
    assert observed["outcome"] == ("Stopping", "ANALYSIS_RUNNING")
    assert observed["stopped"] == ("Idle", "IDLE")
    assert "communication listening_stopped" in lines_of_step(lines, "stopped")


def test_start_while_analysing_is_rejected(harness, record_property):
    evidence(
        record_property,
        harness,
        "Short press while Analysing",
        "Busy: INPUT_REJECTED, no Start to L2_AUDIO, Analysing stays until the outcome",
    )
    lines = trace(harness, "start_while_analysing")
    press = lines_of_step(lines, "press")
    assert "show INPUT_REJECTED" in press
    assert not any(line.startswith("command") for line in press)
    assert states(lines)["press"][0] == "Analysing"
    assert states(lines)["outcome"] == ("Idle", "IDLE")


def test_full_control_queue_does_not_delay_the_outcome(harness, record_property):
    evidence(
        record_property,
        harness,
        "Control event queue full when the outcome is ready",
        "validity updates stop at the audio-event reserve; the outcome is read from its slot; Busy ends",
    )
    lines = trace(harness, "full_queue")
    queued = [int(line.split()[1]) for line in lines if line.startswith("queued")]
    assert queued == [QUEUE_LENGTH - AUDIO_EVENT_RESERVE, QUEUE_LENGTH]
    assert states(lines)["outcome"] == ("Idle", "IDLE")


def test_validity_update_does_not_wait_for_the_input_event_lock(
    harness, record_property
):
    evidence(
        record_property,
        harness,
        "BPM worker publishes a validity update and the minimum length while another poster holds the input event lock",
        "the validity update is dropped without waiting; the minimum length still reaches L2_CONTROL",
    )
    status, lines = harness("validity_update_while_locked")
    assert status != LOCK_WAIT_STATUS, "the BPM worker waited for the input event lock"
    assert status == 0, "\n".join(lines)
    assert "queued 0" in lines
    assert states(lines)["minimum"] == ("Listening", "MEASUREMENT_MINIMUM_REACHED")


def test_halting_fault_during_analysing_discards_the_session(harness, record_property):
    evidence(
        record_property,
        harness,
        "Wi-Fi error, then a failed volume potentiometer while Analysing, then an invalid outcome",
        "the Wi-Fi error keeps Analysing; CONTROL_INPUT_FAILURE halts at once and resumes Wi-Fi work; "
        "the later outcome is taken from its slot and discarded",
    )
    lines = trace(harness, "halting_fault_during_analysing")
    observed = states(lines)
    assert observed["wifi_error"] == ("Analysing", "ANALYSIS_RUNNING")
    assert observed["volume_failure"] == ("Halted", "CONTROL_INPUT_FAILURE")
    assert "communication listening_stopped" in lines_of_step(lines, "volume_failure")
    assert observed["outcome"] == ("Halted", "CONTROL_INPUT_FAILURE")
    assert "outcome slot 0" in lines
    latched = next(line for line in lines if line.startswith("latched")).split()[1:]
    assert latched == ["JOIN_FAILURE", "CONTROL_INPUT_FAILURE"]
    assert not any(line.startswith("log Heart rate") for line in lines)


def test_halting_fault_and_outcome_in_one_pass(harness, record_property):
    evidence(
        record_property,
        harness,
        "Failed volume potentiometer and an invalid outcome arrive before the same pass of the control thread",
        "the inputs are checked before the outcome: Halted, MEASUREMENT_INVALID not latched",
    )
    lines = trace(harness, "halting_fault_with_outcome")
    assert states(lines)["outcome"] == ("Halted", "CONTROL_INPUT_FAILURE")
    latched = next(line for line in lines if line.startswith("latched")).split()[1:]
    assert latched == ["CONTROL_INPUT_FAILURE"]


def test_second_start_ignores_reports_of_the_first_session(harness, record_property):
    evidence(
        record_property,
        harness,
        "Minimum length and outcome of the first session arrive during the second session",
        "the second session keeps MEASUREMENT_RUNNING and waits in Analysing for its own outcome; "
        "a cancelled outcome returns to Idle",
    )
    lines = trace(harness, "second_start_ignores_stale_reports")
    observed = states(lines)
    assert observed["first_outcome"] == ("Idle", "IDLE")
    assert "command start 2" in lines_of_step(lines, "second_start")
    assert observed["stale_reports"] == ("Listening", "MEASUREMENT_RUNNING")
    assert observed["second_stopped"] == ("Analysing", "ANALYSIS_RUNNING")
    assert observed["second_outcome"] == ("Idle", "IDLE")
    assert any(
        line.startswith("log Session cancelled")
        for line in lines_after(lines, "second_stopped")
    )


def test_switch_change_at_start_keeps_the_new_path(harness, record_property):
    evidence(
        record_property,
        harness,
        "Switch moves from Raw to Murmur right after Start read the switch",
        "L2_AUDIO keeps the Murmur path; Start does not overwrite it",
    )
    lines = trace(harness, "switch_change_at_start")
    assert states(lines)["start"][0] == "Starting"
    assert f"path {MURMUR}" in lines


def test_receipt_published_before_start_counts_as_received(harness, record_property):
    evidence(
        record_property,
        harness,
        "In Sending, the server receipt is published just before the Start press",
        "the receipt is logged as received, no error is latched, nothing is cancelled "
        "and the press starts the next session",
    )
    lines = trace(harness, "receipt_before_start")
    observed = states(lines)
    assert observed["sending"] == ("Sending", "DELIVERY_SENDING")
    press = lines_of_step(lines, "press")
    assert "log Result received by the server" in press
    assert not any("cancelling the delivery" in line for line in press)
    assert "command start 2" in press
    assert "latched" in lines


def test_failure_published_before_start_latches_its_error(harness, record_property):
    evidence(
        record_property,
        harness,
        "In Sending, a delivery failure is published just before the Start press",
        "DELIVERY_FAILURE is latched, nothing is logged as cancelled and the press "
        "starts the next session",
    )
    lines = trace(harness, "failure_before_start")
    press = lines_of_step(lines, "press")
    assert not any("cancelling the delivery" in line for line in press)
    assert "command start 2" in press
    assert "latched DELIVERY_FAILURE" in lines


def test_start_while_sending_cancels_the_delivery_and_keeps_the_new_result(
    harness, record_property
):
    evidence(
        record_property,
        harness,
        "Start while the delivery job runs; the cancelled job then ends as failed",
        "the delivery is cancelled, DELIVERY_FAILURE is latched during the new session, "
        "and the new session's result is still submitted",
    )
    lines = trace(harness, "start_while_sending")
    press = lines_of_step(lines, "press")
    assert "log Start during sending: cancelling the delivery" in press
    assert "command start 2" in press
    assert "latched DELIVERY_FAILURE" in lines
    assert states(lines)["cancelled"][0] == "Listening"
    assert "communication submit heart_rate" in lines_of_step(lines, "second_outcome")


def test_error_latched_while_sending_takes_effect_when_the_job_ends(
    harness, record_property
):
    evidence(
        record_property,
        harness,
        "A Wi-Fi error is latched in Sending, then the server receipt arrives",
        "the error is shown at once, Sending continues until the receipt, then the "
        "device leaves Sending with the error still latched",
    )
    lines = trace(harness, "error_latched_while_sending")
    observed = states(lines)
    assert observed["wifi_error"] == ("Sending", "JOIN_FAILURE")
    assert observed["delivered"][0] == "Idle"
    assert "log Result received by the server" in lines_of_step(lines, "delivered")
    assert "latched JOIN_FAILURE" in lines
