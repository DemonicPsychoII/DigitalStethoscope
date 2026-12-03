# Listening filter and BPM analysis architecture

Two signal paths start at the microphone signal: the listening path plays it through the selected
listening filter, and the analysis path estimates the heart rate from it. The audio thread runs both
filters on every block and reduces the analysis signal to its envelope as the block arrives. The
BPM worker estimates the heart rate from the stored envelope on its own thread, so listening never
waits for the estimate. The audio thread also marks where a session begins and ends, so the
analysis sees the session boundaries at the exact block boundary.

## Terms

| Term | Meaning |
| --- | --- |
| Envelope | The outline of a signal's loudness over time, without its oscillation. The filtered heart sound oscillates many times per heart sound; rectifying it (turning negative values positive) and smoothing it leaves one slow rise and fall per heart sound or per heartbeat. Because it changes slowly, far fewer values per second describe it than the audio. |
| Analysis window | The most recent stretch of the envelope that one estimate looks at. |
| Update | One estimate over the current analysis window. Updates follow each other at a fixed interval of new envelope values. |
| Repeat period | The time after which the envelope pattern repeats, which is the time between two heartbeats. The heart rate in BPM is 60 divided by the repeat period in seconds. |
| Coverage | The part of a session covered by accepted window estimates. Overlapping windows count once. |

## Responsibilities

| Component | Responsible for | Not responsible for |
| --- | --- | --- |
| `L1_FILTER` | Band filters as caller-owned instances: fixed characteristics, filter state, processing a block of samples, clearing the state | Which filter a path selects; the switch position; threads; transitions between filters |
| `L1_BPM` | Heart-rate estimation as caller-owned state, in two parts. The envelope part: the envelope and the envelope store that holds the analysis window. The estimate part: the period estimate, one estimate or one rejection reason per window, and the session aggregation with its coverage | The BPM filter in front of it; threads; session boundaries; indication |
| `L2_AUDIO` audio thread | The listening path: the listening filter of the switch position, the transition between filters, the volume and the peak limiting of the listening output. The analysis input: the BPM filter on every block, the clipping and silence counts of each unfiltered block and the envelope part of `L1_BPM` for the blocks of a session. The session boundaries: the begin and end of `L2_CONTROL` at the next block boundary, and the session length in samples. Signalling the BPM worker | Session decisions; estimates; waiting for the BPM worker |
| `L2_AUDIO` BPM worker | The estimate part of `L1_BPM`: on each update, copying the analysis window and its clipping and silence counts and running the estimate; at the session end, finalizing or cancelling the session. Reporting the minimum length, the validity updates and the outcome to `L2_CONTROL` | Signal processing on audio blocks; starting or stopping a session; listening; delivery |
| `L2_CONTROL` | The switch position and the session lifecycle: sending the session begin with its identity and frozen settings and the session end on Stop to the audio thread; the indication of the minimum length and of the outcome | Signal processing; measuring the session length |
| `MONITOR` | Detecting a stalled BPM worker | Recovering the worker |

`L1_FILTER` and `L1_BPM` are pure C libraries without RTOS, heap or logging. `L1_BPM` uses
`L1_FILTER` for the smoothing inside its envelope; `L1_FILTER` uses no other module.

## Filters

`L1_FILTER` is the filter library of the firmware. It holds every filter that the firmware uses, each
with a fixed characteristic and a name. Filter coefficients are constant data, separate from the code
that applies them; no interface changes them at run time. Each caller owns the state of its instances.
Every filter is causal: it processes each value as it arrives, without looking ahead.

| Filter | Used by | Purpose |
| --- | --- | --- |
| Murmur | `L2_AUDIO` audio thread, Murmur position | keeps the band of the heart sounds and murmurs for listening and compensates the loss through the vent of the microphone adapter |
| BPM | `L2_AUDIO` audio thread, BPM position and analysis input | keeps the band of the heart sounds and removes slow pressure changes and noise; one instance feeds both the BPM listening path (before volume and peak limiting) and the analysis input |
| Envelope low-pass | `L1_BPM` | smooths the rectified signal into a loudness curve in which each heartbeat is one shape; it also removes the content that a lower envelope rate cannot represent |

## Signal paths

![Listening and analysis paths](rendered/signal_paths.svg)

*Listening and analysis paths.* Source: [puml/signal-paths.puml](puml/signal-paths.puml)

- **Listening:** Raw applies no band filter, Murmur applies the Murmur filter, and BPM plays the
  output of the BPM filter that also feeds the analysis. After the volume, one peak limiter acts on
  the listening output of every position; it never acts on the analysis input.
- **Analysis input:** the BPM filter runs on every block, whatever the switch position. Its input is
  taken before the volume, so neither the switch nor the volume changes the result.
- **Reduction on arrival:** the audio thread reduces each filtered block to envelope values as it
  arrives and writes them into the envelope store. No audio block is stored for the analysis.

## BPM estimation stages

![BPM estimation stages](rendered/bpm_estimation.svg)

*BPM estimation stages.* Source: [puml/bpm-estimation.puml](puml/bpm-estimation.puml)

`L1_BPM` estimates the heart rate from the repeat period of the whole heartbeat pattern, not from
single heart sounds. Whether the first and second heart sound appear as two shapes or merge into one
does not matter: the estimate looks for how often the pattern repeats.

| Stage | Runs on | Responsible for | Passes on |
| --- | --- | --- | --- |
| A Envelope | audio thread, every block | rectifying the filtered samples, smoothing them with the envelope low-pass and reducing the rate | envelope values at the envelope rate |
| B Window | audio thread, every block | keeping the most recent envelope values in the envelope store; the envelope is the only signal `L1_BPM` stores | the window of an update, copied by the BPM worker |
| C Period estimate | BPM worker, every update | finding the repeat period of the whole window, its strength and its rival periods | candidate period and strength |
| D Window decision | BPM worker, every update | accepting the candidate or rejecting it with a reason, using its strength, its rivals, the clipping and silence counts of the window and the previous estimates | one window estimate with its time interval, or one rejection reason |
| E Session aggregation | BPM worker, every update and at the session end | collecting the accepted window estimates and their intervals; at the session end, the coverage and one valid value or one rejection reason | the measurement result |

- A session begin clears every stage, A to E, including the previous estimates that stage D keeps.
- Clipping cuts parts out of the microphone signal, and the BPM filter hides it. The clipping and
  silence counts therefore come from the unfiltered block and reach stage D next to the window.
- Every rejection carries a reason and never a number.
- Stages C to E never run on the audio thread. Stages A and B take a fixed, small amount of work per
  block, inside the processing budget of the audio thread.

## Session lifecycle

- On Start, `L2_CONTROL` sends the session begin with the session identity and the frozen settings to
  the audio thread. At the next block boundary, the audio thread clears stages A and B and the
  clipping and silence counts, starts counting the session length in samples and signals the begin to the BPM
  worker, which clears stages C to E.
- The audio thread signals an update to the BPM worker each time the update interval of new envelope
  values is complete and the window is full. The BPM worker copies the window of that update and its
  clipping and silence counts and runs stages C to E.
- When the session length reaches the minimum, the audio thread signals it once; the BPM worker
  reports it to `L2_CONTROL`, which changes the indication.
- On Stop, `L2_CONTROL` sends the session end. At the next block boundary, the audio thread stops
  writing envelope values for the session and signals the end with the session length.
- At the session end, the BPM worker compares the session length with the minimum session length.
  A shorter session is cancelled: the aggregation is discarded without a result. A session of at
  least the minimum length is finalized into one immutable measurement result: valid with a BPM
  value, or invalid with a reason and no numeric value.
- The indication and the decision at the session end use the same sample count of the audio thread,
  so a session that shows the minimum is never cancelled for being too short.
- When several signals of a session are pending, the worker handles the begin first and the end
  last, so an update due before the end is included in the outcome. The audio thread writes no
  envelope value of the session after the end.
- The worker reports the outcome to `L2_CONTROL`: cancelled, or the measurement result.
- A previous estimate or result is never reused for a new session.

## Hand-offs

| Hand-off | From | To | Carries | Receiver falls behind |
| --- | --- | --- | --- | --- |
| Session begin and end | `L2_CONTROL` | `L2_AUDIO` audio thread | session identity, frozen settings | a full queue refuses the command; `L2_CONTROL` keeps its previous state |
| Envelope store | `L2_AUDIO` audio thread | `L2_AUDIO` BPM worker | envelope values and their running count | the audio thread never waits. The store holds more values than one window, so new values overwrite the window of an update only after a delay. The worker detects a copy that new values reached; that window is discarded without an estimate and counts as a skipped window decision |
| Analysis signals | `L2_AUDIO` audio thread | `L2_AUDIO` BPM worker | session begin; update with the count of its last envelope value and the clipping and silence counts of its window; minimum length reached; session end with the session length | an update due while the previous one is still pending replaces it, and the replaced update counts as a skipped window decision; begin, minimum length and end are never dropped: each has a place that only the worker clears by reading it |
| Validity updates | `L2_AUDIO` BPM worker | `L2_CONTROL` | values tagged with the session identity | posted without waiting; a validity update is dropped when the queue is full; `L2_CONTROL` ignores values of an earlier session |
| Minimum length reached, session outcome | `L2_AUDIO` BPM worker | `L2_CONTROL` | values tagged with the session identity | posted without waiting and never dropped: each has a place that only `L2_CONTROL` clears by reading it; `L2_CONTROL` ignores values of an earlier session |

## Threads

The BPM worker runs below the audio thread and below `L2_CONTROL`, so analysis load delays neither
the audio blocks nor the control events. No lock is shared between the audio thread and the BPM
worker; the envelope store and the analysis signals are their only connection. Start is refused
while a session is Analysing, so the begin of the next session reaches the worker only after the
outcome of the previous one.

## Faults

- A BPM worker that falls more than one update interval behind skips window decisions; the skipped
  windows reduce the coverage, and coverage decides whether the session still gives a valid result.
- A poor signal gives an invalid result with a reason instead of a number.
- A stalled BPM worker is an error that `MONITOR` detects and reports to `L2_CONTROL`. During a
  session, listening continues until the operator stops the examination. During Analysing, the
  report ends Busy: `L2_CONTROL` discards the session and shows the error, so a stalled worker never
  leaves the device Busy.

## Verification allocation

In the Trace column, REQ-nn is the requirement and VT-nn the test case of the device verification
that runs the scenario.

| Scenario | Trace | Expected outcome |
| --- | --- | --- |
| Tones through each switch position | [REQ-03](../../requirements/system-requirements.md#req-03), VT-03 | Murmur and BPM weaken the tones outside their bands relative to Raw |
| Switch change while listening | [REQ-03](../../requirements/system-requirements.md#req-03), VT-03 | The new filter takes effect without a click |
| Switch position or volume changed during a session | [REQ-03](../../requirements/system-requirements.md#req-03), VT-06 | The analysis input and the result are unchanged |
| Session of at least the minimum length on a chest | [REQ-06](../../requirements/system-requirements.md#req-06), VT-06 | One valid result within the acceptance limit of the reference |
| Stop before the minimum length | [REQ-07](../../requirements/system-requirements.md#req-07), VT-06 | Cancelled; no result |
| Stop one block before and one block after the minimum length | [REQ-07](../../requirements/system-requirements.md#req-07), VT-06 | The shorter session is cancelled; the longer one gives an outcome |
| `L2_CONTROL` event queue full when the outcome is posted | VT-06 | The outcome still reaches `L2_CONTROL`; Busy ends |
| Stop right after the minimum-length indication | [REQ-07](../../requirements/system-requirements.md#req-07), VT-06 | The session is finalized, not cancelled |
| Open air or rubbing for a whole session | [REQ-08](../../requirements/system-requirements.md#req-08), VT-06 | Invalid result with a reason; no BPM value |
| Windows with clipped stretches | [REQ-08](../../requirements/system-requirements.md#req-08), VT-06 | The window decision sees the clipped share; a window beyond its limit is rejected with the clipping reason |
| Slow heart rate with two separate heart sounds, fast heart rate with merged heart sounds | [REQ-06](../../requirements/system-requirements.md#req-06), VT-06 | The heart rate of both, neither doubled nor halved |
| BPM worker copies the window while the audio thread writes, without reaching the window | VT-06 | The copied window equals the window of the update |
| BPM worker copies the window while the audio thread overwrites its first value | VT-06 | The window is discarded without running stages C to E and counts as skipped |
| Begin, an update, minimum length reached and end all pending when the BPM worker runs | [REQ-07](../../requirements/system-requirements.md#req-07), VT-06 | The update is included before the outcome; one outcome, after the minimum-length report |
| `L2_CONTROL` event queue full when the minimum length is reached | [REQ-07](../../requirements/system-requirements.md#req-07), VT-06 | The minimum-length indication still changes |
| BPM worker delayed by more than one update interval during a session | VT-06 | Listening continues; the skipped window decisions reduce the coverage; the session end still reaches the worker |
| Audio thread with the analysis input running, longest block | VT-02 | Within the processing budget of the audio thread |
| BPM worker stalled | VT-09 | Error after the operator stops; listening uninterrupted until then |
| BPM worker stalls after Stop, before the outcome | VT-09 | Busy ends with the stall error; no result is sent |
| Same recording through `L1_BPM` on the host and on the target | VT-06 | Identical estimates and result |
