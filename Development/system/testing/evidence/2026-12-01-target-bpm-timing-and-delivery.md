# 2026-12-01 Target Measurement and Exploratory Verification Record — Audio, BPM Worker, Stacks and FHIR Delivery

**Record type:** Dated on-target measurement and exploratory verification evidence (not a formal signed JSON manual-test run under `manual/runs/`).
**Related basis:** [system requirements](../../requirements/system-requirements.md) (REQ-03, REQ-05, REQ-06, REQ-07, REQ-08);
[AUDIO parameters](../../design/AUDIO/parameters.md) (P02, P06, P08, P09, P29-ENVELOPE, P29-WORKER) and [audio processing](../../design/AUDIO/audio-processing.md);
[specification verification](../../testing/specification-verification.md) (VT-06);
PR #245 (`f22eb038ecca26a7cd7b37afb07198125c1336a0`) and PR #247 (`7e61295b5765fd335462d791b88ded93dd0fc2e1`).

## Test setup and firmware provenance

- **Date:** 2026-12-01 (Session 1: 20:15–20:16 CET; Boot micro-benchmark: 20:30 CET; Session 2: 22:05–22:16 CET).
- **Operator:** Nico (device operation, pulse-oximeter reference reading, and listening check; serial capture, shell stack readback, and HAPI verification on the workstation).
- **Signal source:** De-identified live cardiac auscultation with simultaneous pulse-oximeter reference; no patient or personal health identifiers are stored.
- **Device:** Stetho-D838 (ESP32-S3 DevKitC, chip revision v0.2, 240 MHz, 16 MB DIO flash, 8 MB PSRAM, CH343 on COM4; registered FHIR resource `Device/7505`).
- **Server:** Local HAPI FHIR TLS container (`fhir_tls`, `https://192.168.2.40:8443/fhir`).
- **Firmware builds:**
  - **Session 1 (42 s exploratory baseline):** commit `5f53417c7f42020bf899c2c0e22bdf284eeb6d65` (`7e61295b` + worker timing log; release + `measurement.conf`, `-Os`, picolibc).
    - Reported build hashes from the session 1 build log (binaries no longer on disk for re-hashing): `zephyr.bin` `37a421144bb6b53972bc64fb2e4e229a89e1b79b90300334dfe6fca7a08f5ea7`, `zephyr.elf` `9cc1229f83656a27c8731ac6f8da94a0339665d7c66ad675ece9fd1f92666e94`.
  - **Session 2 (11 min 2.4 s timing & delivery run) and boot micro-benchmark:** branch `measurement/bpm-worker-timing`, commit `f44852ca3ebf0c645fb77257f76307a23264f906` (Zephyr OS boot build `357467a011cd`, on-demand thread stats, 16 KB log buffer, per-stage cycle logging; measurement-only branch, never merged).
    - Verified via `Get-FileHash -Algorithm SHA256` against `build-measure/zephyr/`:
      - `zephyr.bin` SHA-256: `c94caa1c6d712add624d858ccec68d3e679b7f9c2e921a7944f9b2cc6a71b68b`
      - `zephyr.elf` SHA-256: `4e6b357a1793f3386e3b70daf7a293f58128673fb656b59e94f31c49ba5f8fe5`
- **Traceable issue records:** GitHub issues #248 (`P29-WORKER` processor-time exceedance and disassembly) and #249 (pre-existing stack headroom). Raw serial captures (`session2_raw.log`, `session2_stacks.txt`, `observation_7603.json`) are archived on the measurement workstation outside the repository.

## Observed results and budget outcomes

| Check / Budget | Target / Reference | Observed Result | Status |
| --- | --- | --- | --- |
| P02 Audio block processing | ≤ 3,000 µs per 4 ms block | Session 1: max 331 µs, mean ~86 µs (10,488 blocks). Session 2: max **398 µs**, mean **85.8 µs**, median 250-block window max 194 µs (165,591 blocks, 0 drops) | **Pass** |
| P29-WORKER Processor time per update | ≤ 4.0 ms (4,000 µs) | Session 2 (631 updates): own CPU min 8.62 ms, median **8.64 ms**, max **8.74 ms** (631/631 > 4 ms); wall median 8.94 ms, max 15.20 ms. Tracked in #248 | **Fail** |
| P29-WORKER Signal-to-decision latency | ≤ 100 ms | Session 1: max 14.92 ms. Session 2: median **9.01 ms**, p95 11.28 ms, p99 13.14 ms, max **15.29 ms** (6.5× headroom) | **Pass** |
| FHIR delivery (PR #247 / #211) | HTTP 201 to HAPI TLS, blue receipt | Session 1: `Observation/7601` (201, after 1 retry on exchange -128). Session 2: `Observation/7603` (201 on first attempt in 554 ms, LOINC `8867-4`, `86.7 /min`, `Device/7505`) | **Pass** |
| Stack headroom — PR #245 / #247 threads | ≥ 25 % free stack | `audio` 64.1 % free (736/2,048 B), `bpm_worker` 64.8 % free (720/2,048 B), `control` 67.2 % free (672/2,048 B), `communication` 60.2 % free (1,632/4,096 B) | **Pass** |
| Stack headroom — pre-existing threads | ≥ 25 % free stack | `wifi_time_synchronization` **14.8 % free** (1,744/2,048 B, Fail); `sysworkq` 28.1 % free (736/1,024 B, 32 B above 75 % mark). Tracked in #249 | **Fail (pre-existing)** |
| REQ-06 / VT-06 Heart rate accuracy | ±5 BPM or ±10 % across formal 13-session suite | Exploratory single-session checks: Session 1 (42 s) **84.8 BPM** (671,232 samples, 656,000 covered) vs oximeter 84–89 BPM; Session 2 (11 min 2.4 s) **86.7 BPM** (10,597,824 samples, 99.95 % covered) vs oximeter ~80–97 BPM (typical 85–92) | **Exploratory only (formal VT-06 blocked/not run)** |
| REQ-03 / REQ-05 Listening & filters | Prescribed tone comparisons (REQ-03) and tap-delay / <30 ms latency (REQ-05) | Exploratory check by ear: heart sounds clear across `Raw`, `Murmur`, and `BPM` filters; volume adjustable; solid blue LED during listening | **Exploratory only (formal REQ-03/REQ-05 not run)** |

## Session 2 per-stage BPM worker timing (`f44852ca`, 631 updates, 240 MHz)

All 631 consecutive 1-second `RAW` updates logged at `INF` with 0 dropped log messages (`01:35:16.276` to `01:45:46.272` device uptime):

| Stage / Metric | Min (µs) | Median (µs) | Mean (µs) | P95 (µs) | P99 (µs) | Max (µs) | Median (cycles) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `copy` | 87.7 | 87.7 | 94.5 | 92.3 | 135.9 | 1,845.3 | 21,037 |
| `log` (800 `logf` + 800 div) | 1,036.7 | 1,045.9 | 1,088.7 | 1,118.9 | 2,129.9 | 6,448.5 | 251,016 |
| `correlate` (126,270 MAC + 183 `sqrtf`) | 7,393.9 | 7,471.9 | 7,696.8 | 8,750.2 | 11,259.5 | 12,860.9 | 1,793,262 |
| `decide` | 256.1 | 270.0 | 275.6 | 300.7 | 414.9 | 802.0 | 64,794 |
| `collect` | 7.5 | 17.9 | 17.9 | 17.9 | 17.9 | 57.9 | 4,293 |
| `stage_ovh` (`wall - sum(stages)`) | 38.7 | 38.8 | 41.2 | 43.1 | 48.1 | 627.1 | 9,303 |
| **`wall`** | **8,844.4** | **8,937.4** | **9,214.8** | **11,016.0** | **13,014.8** | **15,200.2** | **2,144,964** |
| **`cpu` (worker own execution)** | **8,622.1** | **8,641.5** | **8,646.2** | **8,680.7** | **8,719.8** | **8,740.2** | **2,073,960** |
| `preempt` (`wall - cpu`) | 220.0 | 295.8 | 568.6 | 2,320.1 | 4,301.0 | 6,468.2 | 70,992 |
| `wakeup` (`latency - wall`) | 66.6 | 71.3 | 88.4 | 104.5 | 616.0 | 1,656.2 | 17,104 |
| **`latency` (signal to decision)** | **8,915.7** | **9,008.2** | **9,303.2** | **11,277.8** | **13,144.5** | **15,290.5** | **2,161,956** |

## Boot micro-benchmark and root-cause evidence (`f44852ca`)

Measured at boot with interrupts locked using the 240 MHz cycle counter:

| Operation | Count | Measured Cycles | Cycles / Op | Time @ 240 MHz |
| --- | ---: | ---: | ---: | ---: |
| Autocorrelation multiply-adds | 126,270 | 1,645,514 | 13.03 | 6.86 ms |
| `logf` (picolibc) | 800 | 191,364 | 239.2 | 0.80 ms |
| Float division | 800 | 65,196 | 81.5 | 0.27 ms |
| `sqrtf` | 183 | 53,803 | 294.0 | 0.22 ms |

Disassembly of `bpm_decideWindow` in `zephyr.elf` (`4e6b357a1793f3386e3b70daf7a293f58128673fb656b59e94f31c49ba5f8fe5`, compiled with `-Os` / `CONFIG_SIZE_OPTIMIZATIONS`) confirmed that the inner autocorrelation loop (`0x4200c6a9`–`0x4200c6bf`) spills the accumulator to the stack (`lsi f3, a1, 4` / `add.s` / `ssi f2, a1, 4`) on every iteration and does not fuse `mul.s`/`add.s` into `madd.s`, explaining the gap from the 2.6 ms (~4 cycles/MAC) design estimate.

## Thread stack watermarks (post Session 2 + FHIR delivery, `f44852ca`)

Captured via `kernel thread stacks` immediately after `Observation/7603` delivery:

| Thread | Used (B) | Total (B) | Unused (B) | Used % | Free % | Scope |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `wifi_time_synchronization` | 1,744 | 2,048 | 304 | 85.2 % | 14.8 % | Pre-existing (#249) |
| `sysworkq` | 736 | 1,024 | 288 | 71.9 % | 28.1 % | Pre-existing (#249) |
| `rx_q[0]` | 1,216 | 2,048 | 832 | 59.4 % | 40.6 % | Zephyr net |
| `wifi` | 2,016 | 3,584 | 1,568 | 56.3 % | 43.8 % | ESP32 Wi-Fi |
| `logging` | 496 | 1,024 | 528 | 48.4 % | 51.6 % | Zephyr logging |
| `shell_uart` | 1,824 | 4,096 | 2,272 | 44.5 % | 55.5 % | Measurement shell |
| `wifi_secure_connection` | 3,600 | 8,192 | 4,592 | 43.9 % | 56.1 % | L1_WIFI / TLS |
| `esp_timer` | 672 | 1,536 | 864 | 43.8 % | 56.3 % | ESP32 timer |
| `esp32_wifi_event_tid` | 880 | 2,048 | 1,168 | 43.0 % | 57.0 % | ESP32 Wi-Fi event |
| `communication` | 1,632 | 4,096 | 2,464 | 39.8 % | 60.2 % | L2_COMMUNICATION (#247) |
| `tcp_work` | 784 | 2,048 | 1,264 | 38.3 % | 61.7 % | Zephyr TCP |
| `net_socket_service` | 864 | 2,400 | 1,536 | 36.0 % | 64.0 % | Zephyr socket svc |
| `audio` | 736 | 2,048 | 1,312 | 35.9 % | 64.1 % | L2_AUDIO (#245) |
| `bpm_worker` | 720 | 2,048 | 1,328 | 35.2 % | 64.8 % | L2_AUDIO (#245) |
| `control` | 672 | 2,048 | 1,376 | 32.8 % | 67.2 % | L2_CONTROL (#245/#247) |
| `idle` | 288 | 1,024 | 736 | 28.1 % | 71.9 % | Zephyr idle |
| `net_mgmt` | 544 | 2,048 | 1,504 | 26.6 % | 73.4 % | Zephyr net_mgmt |
| `IRQ 00` | 544 | 2,048 | 1,504 | 26.6 % | 73.4 % | Interrupt stack |
| `http_server_tid` | 416 | 3,072 | 2,656 | 13.5 % | 86.5 % | Provisioning HTTP |
| `wifi_service_stop` | 384 | 4,096 | 3,712 | 9.4 % | 90.6 % | L1_WIFI stop |

## Status note

- **Measured engineering budgets:** Audio block time (P02), signal-to-decision latency (P29-WORKER 100 ms), FHIR delivery, and PR #245/#247 thread stack headroom passed; `P29-WORKER` 4 ms processor-time budget failed (#248) and pre-existing `wifi_time_synchronization` stack headroom failed (#249).
- **Formal manual-test sign-off:** This file is preliminary dated target evidence under `Development/system/testing/evidence/`, not a validated signed JSON run under `manual/runs/`. Formal REQ-03, REQ-05, and 13-session VT-06 / REQ-06 acceptance runs remain separate.

Recorded by Gemini-4-Neon on behalf of Nico running in T3 Code through Antigravity.
