"""VT-07 and VT-09: delivery decision of L2_CONTROL at the end of Analysing, on the host.

The harness compiles the production control_delivery_policy.c unchanged. The control
thread, its Sending state and the Start that cancels a delivery need Zephyr and remain
target checks.
"""

from pathlib import Path
import subprocess

import pytest

import host_build
from host_build import error_code

HERE = Path(__file__).resolve().parent
APPLICATION = HERE.parents[2]
DELIVERY = "Development/system/design/cross-module.md (Delivery decision and Sending)"
P07 = "Development/system/design/AUDIO/parameters.md (P07)"
P13 = "Development/system/design/COMMUNICATION/parameters.md (P13)"
CANCELLED, VALID, INVALID = 0, 1, 2
HEART_RATE, POOR_SIGNAL = 0, 1
NONE, PENDING, DELIVERED, FAILED, NO_CLOCK = range(5)
END_MICROSECONDS = 123_456_789_012


@pytest.fixture(scope="module")
def harness(host_build_directory):
    target = host_build.build(
        host_build_directory("l2", "control"),
        "control_delivery_policy",
        [
            HERE / "delivery_policy_harness.c",
            APPLICATION / "L2_application/L2_CONTROL/control_delivery_policy.c",
        ],
        [
            APPLICATION / "common",
            APPLICATION / "L2_application/L2_CONTROL",
            APPLICATION / "L2_application/L2_AUDIO",
            APPLICATION / "L2_application/L2_COMMUNICATION",
            APPLICATION / "L1_services/L1_BPM",
            APPLICATION / "L1_services/L1_FILTER",
        ],
    )

    def run(*arguments):
        completed = subprocess.run(
            [str(target.path), *[str(item) for item in arguments]],
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert completed.returncode == 0, completed.stdout + completed.stderr
        return completed.stdout.strip()

    run.executable = target
    return run


def evidence(record_property, harness, scenario, basis, expected, vt_id="VT-07"):
    harness.executable.record_identity(record_property)
    record_property("scenario", "control-delivery-" + scenario)
    record_property("vt_id", vt_id)
    record_property("basis", basis)
    record_property("expected", expected)


@pytest.mark.parametrize(
    "beats_per_minute, scaled",
    [
        pytest.param("72.3", 723, id="tenths"),
        pytest.param("72.34", 723, id="rounds-down"),
        pytest.param("72.36", 724, id="rounds-up"),
        pytest.param("30", 300, id="lowest"),
        pytest.param("200", 2000, id="highest"),
    ],
)
def test_valid_result_is_a_heart_rate_to_a_tenth(
    harness, record_property, beats_per_minute, scaled
):
    evidence(
        record_property,
        harness,
        f"valid-{beats_per_minute}",
        f"{DELIVERY}; {P07}",
        "heart rate to 0.1 BPM with one declared decimal place and the Stop time as end",
    )
    output = harness("build", VALID, beats_per_minute, END_MICROSECONDS)
    assert output == f"delivery {HEART_RATE} {scaled} 1 {END_MICROSECONDS}"


def test_invalid_result_is_an_error_report_without_a_value(harness, record_property):
    evidence(
        record_property,
        harness,
        "invalid",
        f"{DELIVERY}; Development/system/requirements/system-requirements.md (REQ-08)",
        "error report with no numeric value",
    )
    output = harness("build", INVALID, "72.3", END_MICROSECONDS)
    assert output == f"delivery {POOR_SIGNAL} 0 0 {END_MICROSECONDS}"


def test_cancelled_session_has_nothing_to_deliver(harness, record_property):
    evidence(
        record_property,
        harness,
        "cancelled",
        DELIVERY,
        "no delivery below the minimum session length",
    )
    assert harness("build", CANCELLED, "0", END_MICROSECONDS) == "none"


@pytest.mark.parametrize(
    "name, expected",
    [
        pytest.param(None, "NONE", id="admitted"),
        pytest.param("ENOENT", "NONE", id="wifi-not-configured"),
        pytest.param("ENODEV", "DELIVERY_NOT_POSSIBLE", id="prerequisites-fail"),
        pytest.param("EBUSY", "DELIVERY_NOT_POSSIBLE", id="job-slot-busy"),
        pytest.param("EINVAL", "DELIVERY_NOT_POSSIBLE", id="result-rejected"),
    ],
)
def test_refused_submission_latches_delivery_not_possible(
    harness, record_property, name, expected
):
    evidence(
        record_property,
        harness,
        f"submission-{name or 'admitted'}",
        f"{DELIVERY}; {P13}",
        "unconfigured Wi-Fi drops the result without an error; any other refusal "
        "loses it visibly with DELIVERY_NOT_POSSIBLE",
    )
    result = 0 if name is None else error_code(name)
    assert harness("submission", result) == expected


@pytest.mark.parametrize(
    "outcome, expected",
    [
        pytest.param(NONE, "NONE", id="none"),
        pytest.param(PENDING, "NONE", id="pending"),
        pytest.param(DELIVERED, "DELIVERY_RECEIVED", id="delivered"),
        pytest.param(FAILED, "DELIVERY_FAILURE", id="failed"),
        pytest.param(NO_CLOCK, "SERVER_CONNECTION_FAILURE", id="no-clock"),
    ],
)
def test_delivery_outcome_feedback(harness, record_property, outcome, expected):
    evidence(
        record_property,
        harness,
        f"outcome-{outcome}",
        f"{DELIVERY}; {P13}; Development/system/design/FEEDBACK/catalogue.md",
        "receipt flashes DELIVERY_RECEIVED; failure latches DELIVERY_FAILURE, or "
        "SERVER_CONNECTION_FAILURE without a clock; Sending continues while pending",
        vt_id="VT-09",
    )
    assert harness("outcome", outcome) == expected
