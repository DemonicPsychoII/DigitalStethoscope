# 8 Ressourcen, Build und Verifikation

[Zur Übersicht](README.md) · zurück: [7 Serverkommunikation](07-serverkommunikation-fhir-tls.md) · weiter: [9 Kolloquium](09-kolloquium-fragen-und-befunde.md)

## 8.1 Zeitbudgets und ihre Messung

| Budget | Vorgabe | Gemessen | Stand |
|---|---|---|---|
| Audio-Block (P02) | ≤ 3 ms je 4-ms-Block | Mittel 85,8 µs, Max 398 µs, 165 591 Blöcke, 0 verloren | erfüllt (2026-12-01, `f44852ca`) |
| BPM-Worker CPU je Aktualisierung (P29) | ≤ 4 ms | 8,64 ms (`-Os`); 4,40 ms nach `-O2 -ffp-contract=fast` | **nicht erfüllt**, Issue #248 offen |
| BPM Signal → Entscheidung | ≤ 100 ms | 15,3 ms Max (`-Os`); 5,42 ms Max danach | erfüllt |
| Raw-Hörlatenz (P03) | < 30 ms | berechnet ≈ 22,3 ms (Kapitel [2.4](02-audiopfad-i2s.md#24-blockgröße-64-frames-und-puffer)); nicht gemessen | Rechnung |
| Zustellung (P13) | ≤ 10 s ab Stopp | erster Versuch bis HTTP 201: 554 ms (Gesamtzeit ab Stopp nicht protokolliert) | erfüllt (eine Messung) |

Messverfahren: Zykluszähler `k_cycle_get_32()` (240 MHz) je Block bzw. je Stufe; Thread-Laufzeitstatistik
für die Eigen-CPU-Zeit des Workers; `kernel thread stacks` für Watermarks. Quellen:
[Messprotokoll 2026-12-01](../../Development/system/testing/evidence/2026-12-01-target-bpm-timing-and-delivery.md);
Nachmessung 2026-12-02 im Kommentar zu GitHub-Issue #248 (Commit `35d49c3`, 33 Aktualisierungen).

**CPU-Last-Abschätzung** aus den Messungen: Audio 85,8 µs / 4 ms ≈ 2,1 %; BPM-Worker 4,40 ms / 1 s ≈ 0,44 %.
Der Prozessor ist also weit von der Sättigung entfernt. Das 4-ms-Budget leitet das Design aus der
100-ms-Grenze ab: Der Audio-Thread darf 3 von 4 ms belegen, dem Worker bleibt mindestens ein Viertel, und
4 ms Arbeit enden so innerhalb 16 ms ([audio-processing.md (Design)](../../Development/system/design/AUDIO/audio-processing.md), BPM worker).

## 8.2 Stacks

Regel: jeder Thread- und Work-Queue-Stack behält ≥ 25 % ungenutzt
([cross-module.md](../../Development/system/design/cross-module.md), Monitoring).

| Thread | Größe | benutzt | frei | Bewertung |
|---|---|---|---|---|
| `audio` | 2 048 B | 736 B | 64,1 % | ok |
| `bpm_worker` | 2 048 B | 720 B | 64,8 % | ok |
| `control` | 2 048 B | 672 B | 67,2 % | ok |
| `communication` | 4 096 B | 1 632 B | 60,2 % | ok |
| `wifi_secure_connection` | 8 192 B | 3 600 B | 56,1 % | ok |
| `wifi_time_synchronization` | 2 048 B (damals) | 1 744 B | 14,8 % | verletzt; danach auf 3 072 B vergrößert (Issue #249 geschlossen) |
| `sysworkq` | 1 024 B (damals) | 736 B | 28,1 % | knapp; danach auf 1 536 B vergrößert |

(Messung 2026-12-01, `f44852ca`. Die Vergrößerungen sind im aktuellen Code enthalten, eine neue Messung
der Watermarks liegt nicht vor.)

## 8.3 Build

- **Toolchain gepinnt** in [toolchain.json](../../Development/system/coding/tools/toolchain/toolchain.json): Zephyr
  `357467a011cd…`, SDK 1.0.1, CMake, Ninja, esptool. Skripte unter `coding/tools/` bauen, flashen, das
  Serverprofil schreiben, Crashes dekodieren und eine SBOM erzeugen.
- **CMake** ([CMakeLists.txt](../../Development/system/coding/app/CMakeLists.txt)): Standard-Zephyr-Anwendung;
  erzeugt `portal.html.inc`; Linkerabschnitt fürs Portal; `bpm.c` mit `-O2 -ffp-contract=fast`, der Rest
  mit Zephyrs Standardoptimierung auf Größe (`-Os`, wie im Messprotokoll vermerkt).
- **Konfiguration** [prj.conf](../../Development/system/coding/app/prj.conf) (Release), [debug.conf](../../Development/system/coding/app/debug.conf)
  (Debug-Log, Assertions, Stack-Sentinel, Laufzeitstatistik). Wichtige Optionen: Wi-Fi STA+AP, IPv4,
  DHCP-Client und -Server, ZMS-Settings, HTTP-Server, SNTP mit Unsicherheit, mbedTLS TLS 1.3 + PSA,
  I²S-Queue RX 3 / TX 4, FPU-Sharing, `CONFIG_POLL`.
- **Generierter Code:** Filterkoeffizienten aus dem Designdokument (Kapitel
  [3.4](03-hoerpfad-filter-lautstaerke-limiter.md#34-koeffizienten-pole-und-frequenzgang)); die statische
  CI-Stufe prüft, dass die eingecheckte Datei dem Generat entspricht.

## 8.4 Host-Tests und Fuzzing

**Prinzip:** Die Produktions-`.c`-Dateien werden **unverändert** mit GCC oder `zig cc` auf dem PC übersetzt.
Ersatz-Header unter `tests/host/include/` (`zephyr/kernel.h`, `zephyr/net/…`, `esp_wifi.h` …) stehen vorne
im Include-Pfad und bilden die genutzten Zephyr-Schnittstellen nach; Harnesses in C treiben die Module,
Python/pytest prüft die Ergebnisse. Flags `-std=c11 -Wall -Wextra -Werror`, wahlweise Coverage oder
AddressSanitizer/UndefinedBehaviorSanitizer
([host_build.py](../../Development/system/coding/app/tests/host/host_build.py)).

| Suite | Tests | prüft |
|---|---|---|
| `l1_filter` | 9 | Koeffizienten, Frequenzgang gegen Doppelgenauigkeit (≤ 0,1 dB), Hüllkurve |
| `l1_bpm` | 23 | Stufen A–E mit synthetischen Hüllkurven (35/60/120/190 BPM, Grenzen 30/200, 202–300 BPM abgelehnt, S1/S2-Fälle, Rauschen, Übersteuerung, Stille, Halteregel, Median, Abdeckung) |
| `l2_audio` | 19 | Hörpfade (Raw bei Verstärkung 1 nach einem Block unverändert, Überblendung, Lautstärkerampe, Begrenzer), BPM-Signale und Sitzungspolitik, Nebenläufigkeitsfälle |
| `l2_control` | 13 + 5 | Analysing/Ergebnisreihenfolge, Busy, Queue-Reserve, Halten in Analysing, veraltete Sitzungen, Start in Sending; Zustellentscheidung |
| `l1_physicalinterface` | 6 | Schalterdekodierung, Entprellung, Lautstärke |
| `l1_fhir` | 34 | Serialisierung, Parser, Datensatz |
| `l1_wifi_http` | 24 | HTTP-Antwortleser |
| `test_delivery`, `test_registration`, `test_communication` | 42, 15, 4 | Zustellung P13, SNTP/TLS-Vorbereitung, Registrierung, WLAN/Portal-Ablauf |
| `server_profile_tool` | 24 | Deployment-Datei → Image, Zertifikatsregeln (16 Testzertifikate) |
| `l1_wifi`, `l1_portal`, `l1_storage`, `integration` | 5, 3, 1, 1 | Identität, Portal-Handler, Image-Leser, Modulverbund |

(Anzahl Testfunktionen; parametrisierte Fälle ergeben mehr Durchläufe. Übersicht in
[tests/host/README.md](../../Development/system/coding/app/tests/host/README.md).)

**Fuzzing:** zwei libFuzzer-Ziele mit ASan/UBSan: `fhir_fuzz_target.c` (Registrierungsantwort und
Registrierungsdatensatz) und `http_response_fuzz_target.c` (HTTP-Leser mit zufälliger Stückelung). In der
CI 30 s je Ziel, nur informativ.

**CI-Stufen** (lokal mit `local_ci.py`, in der CI in Wegwerf-VMs): `static` (Dokumente, Format, Links,
Koeffizientenprüfung), `unit` (Werkzeuge), `host` (Sanitizer, Coverage, MC/DC mit clang 18, clang-tidy,
Fuzz), `build` (Firmware). Pflichtprüfungen: Static Checks, Firmware Build, `agent-gate`
([OPERATIONS.md](../../Development/system/testing/ci/OPERATIONS.md)).

**Was Host-Tests nicht zeigen:** Timing auf dem Ziel, echte Treiber (I²S, Wi-Fi, Flash), Akustik,
Interoperabilität mit einem realen FHIR-Server. Dafür gibt es die Zielmessungen in 8.1 und die
Geräteprüffälle VT-xx.

## 8.5 Anforderungen und Prüffälle

| REQ | Kern | Prüffall | Stand |
|---|---|---|---|
| 01 | stumm bis Start | VT-01 | Gerätetest offen |
| 02 | Herztöne < 2 s nach Start | VT-02/03 | explorativ gehört |
| 03 | Schalter Raw/Murmur/BPM (Töne 100 Hz, 400 Hz, 2 kHz) | VT-03, VT-10 | Host: Frequenzgang; Gerätetest offen |
| 04 | Lautstärke stumm → maximal, ohne Knistern | VT-03, VT-10 | Host: Rampe; Gerätetest offen |
| 05 | keine merkbare Verzögerung | VT-02/03 | berechnet ≈ 22 ms |
| 06 | ≥ 15 s → Herzfrequenz ±5 BPM bzw. ±10 % | VT-06 | Host umfassend; 2 explorative Sitzungen; formale 13 Sitzungen offen |
| 07 | < 15 s → kein Ergebnis | VT-06/07 | Host |
| 08 | schlechtes Signal → Fehler statt Zahl | VT-07/09 | Host (Rauschen, Übersteuerung, Stille) |
| 09 | Ergebnis am Server mit Device-Verweis ≤ 10 s | VT-07 | Host; 1 Zielmessung (554 ms); Patientenverweis nicht implementiert |
| 10 | ≤ 3 Wiederholungen in 10 s, dann Fehler, kein Nachsenden | VT-07 | Host |
| 11 | offene/geschützte Netze; Zertifikat geprüft | VT-08, VT-14 | Host (Zertifikatsfälle) |
| 12 | Hotspot-Portal, Zugangsdaten überdauern Neustart | VT-14 | Prüfanleitung vorhanden, nicht abgehakt |
| 13 | Fehler nach Katalog, WLAN-Fehler erhalten Audio | VT-09 | teilweise; siehe Befund Startsperre (Kapitel [5.6](05-steuerung-bedienung-fehler.md#56-fehlerpolitik)) |
| 14 | Kontextfarbe + roter Code, Quittung | VT-09 | Host |
| 15 | Registrierung überdauert Neustart | VT-15 | Host |

(Quellen: [system-requirements.md](../../Development/system/requirements/system-requirements.md),
[specification-verification.md](../../Development/system/testing/specification-verification.md),
[verification-allocation.md](../../Development/system/testing/verification-allocation.md).)
