#!/usr/bin/env python3
"""Generate the L1_FILTER coefficient source from the audio parameters P08 and P29-ENVELOPE.

The band edges are 2nd-order Butterworth sections computed with
scipy.signal.butter(..., output="sos"). The Murmur filter adds peaking
sections from the W3C Audio EQ Cookbook and a make-up gain. The envelope low-pass coefficient is
1 - exp(-2 pi f / fs). Without arguments the script writes filter_coefficients.c;
with --check it fails when the committed file differs from the generated one.
"""

from __future__ import annotations

import argparse
import difflib
import math
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy
from scipy import signal

ROOT = Path(__file__).resolve().parents[4]
PARAMETERS = ROOT / "Development/system/design/AUDIO/parameters.md"
OUTPUT = (
    ROOT / "Development/system/coding/app/L1_services/L1_FILTER/filter_coefficients.c"
)
PARAMETER_SOURCE = "design/AUDIO/parameters.md"
BAND_FILTER_KINDS = ("Murmur", "BPM")
ENVELOPE_COEFFICIENT_DECIMALS = 6


@dataclass(frozen=True)
class Edge:
    order: int
    filter_type: str
    frequency_hz: float


@dataclass(frozen=True)
class Peak:
    frequency_hz: float
    gain_decibels: float
    quality_factor: float


@dataclass(frozen=True)
class FilterParameters:
    sample_rate_hz: float
    band_filters: dict[str, tuple[Edge, ...]]
    murmur_gain_decibels: float
    murmur_peaks: tuple[Peak, ...]
    envelope_edge_hz: float
    envelope_stated_coefficient: str


def parameter_row(text: str, identifier: str) -> str:
    match = re.search(
        rf"^\| (?:<a id=\"[^\"]*\"></a>)?{re.escape(identifier)} \|(.*)$",
        text,
        re.MULTILINE,
    )
    if match is None:
        raise SystemExit(f"{PARAMETER_SOURCE}: row {identifier} not found")
    return match.group(1)


def frequency_hz(value: str, unit: str) -> float:
    scale = {"Hz": 1.0, "kHz": 1000.0}[unit]
    return float(value) * scale


def read_parameters(text: str) -> FilterParameters:
    filter_row = parameter_row(text, "P08")
    envelope_row = parameter_row(text, "P29-ENVELOPE")
    band_filters = {}
    for kind in BAND_FILTER_KINDS:
        match = re.search(
            rf"{kind}: (\d+)(?:st|nd|rd|th)-order Butterworth high-pass "
            r"([\d.]+) (k?Hz) and low-pass ([\d.]+) (k?Hz)\.",
            filter_row,
        )
        if match is None:
            raise SystemExit(
                f"{PARAMETER_SOURCE}: P08 does not define the {kind} filter"
            )
        order = int(match.group(1))
        band_filters[kind] = (
            Edge(order, "highpass", frequency_hz(match.group(2), match.group(3))),
            Edge(order, "lowpass", frequency_hz(match.group(4), match.group(5))),
        )
    murmur_description = filter_row.split(" BPM:", 1)[0]
    murmur_gain = re.search(r"Make-up gain ([\d.]+) dB\.", murmur_description)
    murmur_peaks = re.findall(
        r"Peak ([\d.]+) Hz, gain ([\d.]+) dB, Q ([\d.]+)\.",
        murmur_description,
    )
    if murmur_gain is None or len(murmur_peaks) != 2:
        raise SystemExit(
            f"{PARAMETER_SOURCE}: P08 needs a Murmur make-up gain and two peaks"
        )

    rate = re.search(r"Single-precision floating point at ([\d.]+) (k?Hz)", filter_row)
    if rate is None:
        raise SystemExit(f"{PARAMETER_SOURCE}: P08 does not define the sample rate")
    envelope = re.search(
        r"two one-pole low-passes at ([\d.]+) Hz \(coefficient ([\d.]+) at",
        envelope_row,
    )
    if envelope is None:
        raise SystemExit(
            f"{PARAMETER_SOURCE}: P29-ENVELOPE does not define the low-pass"
        )
    return FilterParameters(
        sample_rate_hz=frequency_hz(rate.group(1), rate.group(2)),
        band_filters=band_filters,
        murmur_gain_decibels=float(murmur_gain.group(1)),
        murmur_peaks=tuple(
            Peak(float(frequency), float(gain), float(quality))
            for frequency, gain, quality in murmur_peaks
        ),
        envelope_edge_hz=float(envelope.group(1)),
        envelope_stated_coefficient=envelope.group(2),
    )


def second_order_sections(
    edges: tuple[Edge, ...], sample_rate_hz: float
) -> numpy.ndarray:
    sections = []
    for edge in edges:
        if edge.order != 2:
            raise SystemExit(
                f"{PARAMETER_SOURCE}: L1_FILTER runs one second-order section per edge; "
                f"order {edge.order} needs a new section count"
            )
        sections.append(
            signal.butter(
                edge.order,
                edge.frequency_hz,
                btype=edge.filter_type,
                fs=sample_rate_hz,
                output="sos",
            )
        )
    return numpy.concatenate(sections)


def envelope_coefficient(parameters: FilterParameters) -> float:
    coefficient = 1.0 - math.exp(
        -2.0 * math.pi * parameters.envelope_edge_hz / parameters.sample_rate_hz
    )
    stated = f"{coefficient:.{ENVELOPE_COEFFICIENT_DECIMALS}f}"
    if stated != parameters.envelope_stated_coefficient:
        raise SystemExit(
            f"{PARAMETER_SOURCE}: P29-ENVELOPE states {parameters.envelope_stated_coefficient}, "
            f"the edge gives {stated}"
        )
    return coefficient


def single_precision_literal(value: float) -> str:
    text = numpy.format_float_scientific(
        numpy.float32(value), unique=True, trim="0", exp_digits=2
    )
    mantissa, exponent = text.split("e")
    if "." not in mantissa:
        mantissa += ".0"
    return f"{mantissa}e{exponent}f"


def edge_label(edge: Edge) -> str:
    name = "high-pass" if edge.filter_type == "highpass" else "low-pass"
    return f"{name} {edge.frequency_hz:g} Hz"


def peaking_section(peak: Peak, sample_rate_hz: float) -> numpy.ndarray:
    frequency_radians = 2.0 * math.pi * peak.frequency_hz / sample_rate_hz
    amplitude = 10.0 ** (peak.gain_decibels / 40.0)
    alpha = math.sin(frequency_radians) / (2.0 * peak.quality_factor)
    first_order = -2.0 * math.cos(frequency_radians)
    denominator = 1.0 + alpha / amplitude
    return (
        numpy.array(
            [
                1.0 + alpha * amplitude,
                first_order,
                1.0 - alpha * amplitude,
                denominator,
                first_order,
                1.0 - alpha / amplitude,
            ]
        )
        / denominator
    )


def section_table(kind: str, parameters: FilterParameters) -> list[str]:
    edges = parameters.band_filters[kind]
    sections = list(second_order_sections(edges, parameters.sample_rate_hz))
    labels = [edge_label(edge) for edge in edges]
    if kind == "Murmur":
        sections[0][:3] *= 10.0 ** (parameters.murmur_gain_decibels / 20.0)
        labels[0] += f", make-up gain {parameters.murmur_gain_decibels:g} dB"
        for peak in parameters.murmur_peaks:
            sections.append(peaking_section(peak, parameters.sample_rate_hz))
            labels.append(f"peak {peak.frequency_hz:g} Hz, {peak.gain_decibels:g} dB")

    initializers = []
    for section in sections:
        # scipy returns b0, b1, b2, a0, a1, a2 with a0 normalised to 1.
        values = (section[0], section[1], section[2], section[4], section[5])
        fields = ", ".join(
            f".{name} = {single_precision_literal(value)}"
            for name, value in zip(("b0", "b1", "b2", "a1", "a2"), values)
        )
        initializers.append(f"    {{{fields}}},")

    width = max(map(len, initializers))
    return [
        f"const struct filter_section_coefficients filter_{kind}Sections[] = {{",
        *(
            f"{initializer:<{width}} /* {label} */"
            for initializer, label in zip(initializers, labels)
        ),
        "};",
        "",
        f"_Static_assert((sizeof(filter_{kind}Sections) / "
        f"sizeof(filter_{kind}Sections[0])) == FILTER_{kind.upper()}_SECTION_COUNT, "
        f'"P08 defines the {kind} section count");',
    ]


SECTION_RULE = "/" + "*" * 71 + "/"
SECTIONS_AFTER_GLOBAL_CONSTANTS = (
    "LOCAL CONSTANTS",
    "GLOBAL VARIABLES",
    "LOCAL VARIABLES",
    "LOCAL FUNCTION PROTOTYPES",
    "GLOBAL FUNCTIONS",
    "LOCAL FUNCTIONS",
)


def section_banner(section_name: str) -> list[str]:
    return [SECTION_RULE, f"/* {section_name:<68}*/", SECTION_RULE, ""]


def generated_source(parameters: FilterParameters) -> str:
    coefficient = envelope_coefficient(parameters)
    lines = [
        "/***********************************************************************",
        " * Copyright DemonicPsychoII",
        " * Project: DigitalStethoscope",
        " ***********************************************************************/",
        "",
        "/** @addtogroup L1_FILTER",
        " * @{",
        " * @file",
        " * Coefficients of the L1_FILTER filters at "
        f"{parameters.sample_rate_hz:g} Hz, from P08 and P29-ENVELOPE in {PARAMETER_SOURCE}.",
        " * Generated by Development/system/coding/tools/generate_filter_coefficients.py; "
        "do not edit.",
        " */",
        "",
        *section_banner("INCLUDES"),
        '#include "filter_coefficients.h"',
        "",
        *section_banner("DEFINES"),
        *section_banner("TYPES"),
        *section_banner("GLOBAL CONSTANTS"),
    ]
    for kind in BAND_FILTER_KINDS:
        lines += section_table(kind, parameters)
        lines.append("")
    lines += [
        f"const float filter_EnvelopeCoefficient = {single_precision_literal(coefficient)}; "
        f"/* one-pole low-pass {parameters.envelope_edge_hz:g} Hz */",
        "",
    ]
    for section_name in SECTIONS_AFTER_GLOBAL_CONSTANTS:
        lines += section_banner(section_name)
    lines += [
        "/** @} */",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--check",
        action="store_true",
        help="fail when the committed coefficient source differs from the generated one",
    )
    parser.add_argument(
        "--parameters", type=Path, default=PARAMETERS, help="audio parameter table"
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=OUTPUT,
        help="coefficient source to write or check",
    )
    arguments = parser.parse_args()
    parameters_text = arguments.parameters.read_text(encoding="utf-8")
    expected = generated_source(read_parameters(parameters_text))
    output = arguments.output
    if not arguments.check:
        output.write_text(expected, encoding="utf-8", newline="\n")
        return 0
    committed = output.read_text(encoding="utf-8") if output.is_file() else ""
    if committed == expected:
        return 0
    difference = difflib.unified_diff(
        committed.splitlines(keepends=True),
        expected.splitlines(keepends=True),
        f"committed/{output.name}",
        f"generated/{output.name}",
    )
    sys.stderr.write("".join(difference))
    sys.stderr.write(
        f"{output} differs from P08 in {PARAMETER_SOURCE}; "
        "run Development/system/coding/tools/generate_filter_coefficients.py\n"
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
