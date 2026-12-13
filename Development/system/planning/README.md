# Planning and decisions

## Current baseline

This table is the single place that names the decision in force for each topic.
Thesis and planning documents link here instead of naming the latest decision date. Requirements,
architecture, design and code do not link here: this folder is not transferred to GitLab.
The [decision trace](decision-trace.md) maps each statement in those documents to the decision,
measurement or review behind it.

| Topic | Current decision | Applied in |
|---|---|---|
| MVP scope and session behaviour | [11 October](mvp-decisions-2026-10-11.md), scope reduced on [14 October](mvp-decisions-2026-10-14.md); [13 November](mvp-decisions-2026-11-13-delivery-and-filters.md): Start during sending cancels the delivery, filter roles | [Product scope](../spec/product-scope.md), [detailed design](../design/cross-module.md#session-handling) |
| System requirements | [14 October](mvp-decisions-2026-10-14.md), changed on [15 October](mvp-decisions-2026-10-15.md), [16 October](mvp-decisions-2026-10-16.md) and [13 November](mvp-decisions-2026-11-13-delivery-and-filters.md) (REQ-13) | [System requirements](../requirements/system-requirements.md) |
| Firmware layer structure | [13 October](mvp-decisions-2026-10-13.md) | [Application README](../coding/app/README.md), [detailed design](../architecture/system/firmware-structure.md#firmware-layer-structure) |
| FHIR delivery, Device and patient link | [12 October](mvp-decisions-2026-10-12.md) write contract, [15 October](mvp-decisions-2026-10-15.md) Device registration without readback, [16 October record with 27 October clarification](mvp-decisions-2026-10-16.md): reuse only the patient reference supplied with a server-requested examination, otherwise omit it; [2 November](mvp-decisions-2026-11-02.md): one server from the server profile, newest pending examination request wins | Applied in [detailed design](../design/COMMUNICATION/interfaces-and-behavior.md#delivery-clock-and-configuration), [server communication](../design/COMMUNICATION/server-communication.md), [parameters](../design/COMMUNICATION/parameters.md) and [REQ-09](../requirements/system-requirements.md). The external request adapter remains an open integration design input |
| Time synchronization and secure transport | [2 November](mvp-decisions-2026-11-02.md): SNTP inside every TLS setup, computed 12.5 h mapping limit, separate image for URL and certificate; [5 November](mvp-decisions-2026-11-05.md): named server profile; [13 November](mvp-decisions-2026-11-13-delivery-and-filters.md): delivery setup at job submission, result freeze points, seven cleanup services | [SNTP design](../design/COMMUNICATION/time-synchronization.md), [TLS design](../design/COMMUNICATION/secure-transport.md), [flash layout](../design/STORAGE/interfaces-and-behavior.md#flash-layout), [server profile](../design/STORAGE/server-profile.md) |
| Wi-Fi setup, portal and recovery | [19 October](mvp-decisions-2026-10-19.md); [18 October](mvp-decisions-2026-10-18.md) is the discussion record; hotspot name [2 November](mvp-decisions-2026-11-02.md) | [Detailed design](../design/COMMUNICATION/interfaces-and-behavior.md#wi-fi-setup-and-recovery), [Wi-Fi views](../architecture/README.md) |
| LED and error feedback | [19 October](mvp-decisions-2026-10-19.md) catalogue; [2 November](mvp-decisions-2026-11-02.md) removes the time-synchronization error; [10 November](mvp-decisions-2026-11-10.md): status light on GPIO48, fixed volume until the potentiometer is fitted (no longer applies: J7 fitted, Nico, 13 November 2026), rows grouped by subject with unchanged blink codes | [Detailed design](../design/FEEDBACK/catalogue.md), [LED standards](../design/FEEDBACK/led-indication-standards.md) |
| BPM aggregation and listening equalizer | [30 November](mvp-decisions-2026-11-30.md): session BPM is the median of the window estimates; equalizer for damped bands is a filter-study input; [3 December](mvp-decisions-2026-12-03.md): Murmur plays a plain 40 Hz–1 kHz band without equalization; REQ-06 tolerance is the greater of ±5 BPM and ±10 % | [AUDIO design](../design/AUDIO/interfaces-and-behavior.md#dsp-and-measurement-design), [REQ-06](../requirements/system-requirements.md#req-06), [P06](../design/AUDIO/parameters.md#p06) |
| First audio path | [10 November](mvp-decisions-2026-11-10.md#first-audio-path): internal RAM and a copy step, no PSRAM; 16 kHz with 64-frame blocks; five RX and five TX blocks; microphone on the left slot, copied to both DAC channels; silence-primed Start, Stop discards both queues; [11 November](mvp-decisions-2026-11-11.md): one deterministic audio thread, 3 ms processing budget, left-aligned samples, restart-required stream faults, 20 ms block waits; [13 November](mvp-decisions-2026-11-13.md): 64-frame blocks and five plus five blocks confirmed | [AUDIO architecture](../architecture/AUDIO/README.md), [AUDIO design](../design/AUDIO/interfaces-and-behavior.md), [parameters](../design/AUDIO/parameters.md) |
| Listening volume | [2 December](mvp-decisions-2026-12-02.md): unity at 80 %, boost to 16× at 95 %, peak limiting above unity, and BPM analysis independent of volume | [Listening volume](../design/AUDIO/audio-processing.md#listening-volume), [parameters](../design/AUDIO/parameters.md#p09) |
| Main board revision B | [3 December, second board round](mvp-decisions-2026-12-03-main-board-round-2.md): T5848 on a 1.8 V island, expander for non-core signals only, display wire pads, TPS3420 forced switch-off, charge protection on VSYS/VBUS, R40 2.55 kΩ, cell thermal pad, H4/H5 copper keep-out, In2 split planes, through-hole J3, encoders 1 mm out, 470 µF polymer coupling | [Design notes](../../../Product/hardware/design-notes.md) |
| Schedule | [14 October](mvp-decisions-2026-10-14.md); Jira holds current dates | [Implementation timeline](mvp-implementation-timeline.md) |

## Decision log

| Date | Record | Content |
|---|---|---|
| 11 October | [mvp-decisions-2026-10-11.md](mvp-decisions-2026-10-11.md) | MVP scope, session behaviour, BPM acceptance and latency proposals |
| 12 October | [mvp-decisions-2026-10-12.md](mvp-decisions-2026-10-12.md) | Hotspot portal, patient assignment, FHIR write contract |
| 13 October | [mvp-decisions-2026-10-13.md](mvp-decisions-2026-10-13.md) | Firmware layer structure |
| 14 October | [mvp-decisions-2026-10-14.md](mvp-decisions-2026-10-14.md) | 14 device-testable requirements from REQ-01, scope, schedule |
| 15 October | [mvp-decisions-2026-10-15.md](mvp-decisions-2026-10-15.md) | No patient selection on the device, Device registration, no readback; REQ-09/REQ-12 changed, REQ-15 added |
| 16 October | [mvp-decisions-2026-10-16.md](mvp-decisions-2026-10-16.md) | LED indication, single error type, patient pass-through; REQ-09/REQ-13 changed |
| 18 October | [mvp-decisions-2026-10-18.md](mvp-decisions-2026-10-18.md) | Wi-Fi and portal discussion record |
| 19 October | [mvp-decisions-2026-10-19.md](mvp-decisions-2026-10-19.md) | Wi-Fi, portal and feedback resolutions |
| 2 November | [mvp-decisions-2026-11-02.md](mvp-decisions-2026-11-02.md) | Review of time, TLS and FHIR design: SNTP in TLS setup, drift calculation, provisioning image, flash layout, hotspot name, newest request wins |
| 5 November | [mvp-decisions-2026-11-05.md](mvp-decisions-2026-11-05.md) | Provisioning image renamed to server profile, apart from Wi-Fi provisioning; on-flash format unchanged |
| 10 November | [mvp-decisions-2026-11-10.md](mvp-decisions-2026-11-10.md) | First fitted evaluation carrier: RGB status light on GPIO48, fixed 100 % volume until J7 is fitted; catalogue rows grouped by subject, blink codes unchanged; first audio path: 16 kHz, 64-frame blocks, five RX and five TX blocks in internal RAM |
| 11 November | [mvp-decisions-2026-11-11.md](mvp-decisions-2026-11-11.md) | Audio thread: one deterministic read-process-send path, 3 ms budget, four primed TX blocks, left-aligned samples, restart-required stream faults, 20 ms block waits, monitoring |
| 13 November | [mvp-decisions-2026-11-13.md](mvp-decisions-2026-11-13.md) | Audio path confirmed with 64-frame blocks (4 ms) and five RX plus five TX blocks; 128-frame, ≤4 ms and four plus four statements superseded |
| 13 November | [mvp-decisions-2026-11-13-delivery-and-filters.md](mvp-decisions-2026-11-13-delivery-and-filters.md) | Start during sending cancels the delivery; delivery connection setup at job submission; seven cleanup services; result freeze points; filter roles; first short press acknowledges, errors during listening shown after Stop, audio errors halt all input; REQ-13 changed |
| 30 November | [mvp-decisions-2026-11-30.md](mvp-decisions-2026-11-30.md) | Supervisor meeting: equalizer for the damped 80–150 Hz band as filter-study input, vent-hole optimization deferred, session BPM as median of window estimates, deadline extension decided next week; after the meeting: REQ-06 tolerance is the greater of ±5 BPM and ±10 % |
| 2 December | [mvp-decisions-2026-12-02.md](mvp-decisions-2026-12-02.md) | Listening volume gain and peak limiting |
| 3 December | [mvp-decisions-2026-12-03.md](mvp-decisions-2026-12-03.md) | Murmur listening filter without make-up gain and peaks, 40 Hz–1 kHz |
| 3 December | [mvp-decisions-2026-12-03-main-board-round-2.md](mvp-decisions-2026-12-03-main-board-round-2.md) | Main board revision B, second round: microphone, expander, display, forced switch-off, charge protection supply, R40, cell sensors, insulation keep-out, planes, J3, encoders, headphone coupling |

## Recording a new decision

1. Add a dated `mvp-decisions-<date>.md` and a row in the decision log.
2. Update the current-baseline row for each affected topic.
3. Change the content of the documents in "Applied in". Do not add change notes,
   decision dates in headings or "current decision" banners there; the log and
   Git history keep that record.
4. Leave earlier decision records unchanged; their banner points here.

Other planning records: [implementation readiness](implementation-readiness.md),
[implementation timeline](mvp-implementation-timeline.md) and
[framework and transport evaluation](framework-and-transport-evaluation.md).


[MVP security risk acceptance and known limitation](security-risk-acceptance.md) records the owner decision and post-MVP TICKET-198/199 follow-up.
