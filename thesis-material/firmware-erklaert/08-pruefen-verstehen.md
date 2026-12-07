# 8 Wie die Firmware geprüft wird

[Zur Übersicht](README.md) · zurück: [7 Netzwerk, Speicher und Server](07-netzwerk-verstehen.md) · weiter: [Übersicht](README.md)

Dieses Kapitel setzt kein Wissen über Softwaretests voraus. Es erklärt, wogegen geprüft wird
(Anforderungen), wie geprüft wird (Tests am PC, Werkzeuge, Messungen am Gerät), was dabei herauskam und was
noch offen ist. Am Ende stehen die Befunde B1–B10, die beim Durchgehen des Codes aufgefallen sind.

Zum Nachschlagen: [8 Ressourcen, Build, Verifikation](../implementierungsbericht/08-ressourcen-build-verifikation.md)
und [9 Kolloquium](../implementierungsbericht/09-kolloquium-fragen-und-befunde.md) im Implementierungsbericht.

## 8.1 Die Idee: jede Vorgabe hat ihre Prüfung

Prüfen heißt immer: ein Ergebnis gegen eine **Vorgabe** vergleichen. Ohne Vorgabe gibt es nichts zu prüfen.
Das Projekt ordnet Vorgaben und Prüfungen nach dem **V-Modell**
([Entwicklungsprozess](../../Development/system/process/README.md)): Links geht es von grob nach fein nach
unten, rechts von fein nach grob wieder hinauf, und jede Stufe rechts prüft gegen die Stufe gegenüber.

```
 Anforderungen REQ-01…15  ◄──────────────────────────►  Systemprüfung am fertigen Gerät
   "was das Gerät können muss"                          (REQ-Prüfungen, Prüffälle VT-xx)
      Architektur  ◄────────────────────────────►  Integrationstests
        "Module und ihre Schnittstellen"            (echte Module zusammen)
           Design  ◄───────────────────────►  Unit-Tests und L2-Simulation
             "Verhalten, Zahlen, Abläufe"     (einzelne Funktionen, Abläufe mit Ersatzdiensten)
                 └──────────► Code ◄──────────┘
```

Die Stufen rechts heißen im Projekt ([OPERATIONS.md](../../Development/system/testing/ci/OPERATIONS.md#test-levels)):

| Stufe | prüft gegen | was läuft |
|---|---|---|
| Unit-Test | Design und Schnittstellen | einzelne Funktionen, auch Grenzwerte und Fehlerfälle |
| L2-Simulation | Design, Schnittstellenverträge | Abläufe in `L2_…` mit gesteuerten `L1`-Antworten und simulierter Zeit |
| Integration | Architektur | mehrere echte Module zusammen |
| Systemprüfung | Anforderungen | ganze Bedienabläufe am Gerät |
| Abnahme | Nutzen und Umfang | manuelle Läufe am fertigen Gerät mit Unterschrift |

Ein wichtiger Unterschied: Eine simulierte Frist prüft die **Zeitlogik** (wird nach 10 s abgebrochen?),
nur eine Messung am Gerät prüft das **echte Zeitverhalten** (wie lange dauert es wirklich?).

## 8.2 Die Anforderungen REQ-01 bis REQ-15

Die Systemanforderungen beschreiben, was das fertige Gerät können muss, und zwar so, dass man es mit
Kopfhörer, Telefon, Laptop, Testserver und Pulsoximeter prüfen kann
([system-requirements.md](../../Development/system/requirements/system-requirements.md)). Jede Anforderung
nennt ihre Methode: **T** (Test, es wird gemessen) oder **D** (Demonstration, man zeigt, dass es geht).

| REQ | in einfachen Worten | wie geprüft | M | Stand |
|---|---|---|---|---|
| 01 | nach dem Einschalten still bis Start | Lautstärke maximal, Kopfhörer auf, einschalten | D | Gerätetest offen |
| 02 | nach Start hört man Herztöne | Bruststück auf die eigene Brust, Start; Herzschlag in 2 s | D | explorativ gehört |
| 03 | Schalter wählt Raw, Murmur, BPM | Töne 100 Hz, 400 Hz, 2 kHz abspielen, mit Raw vergleichen | D | am PC: Frequenzgang; Gerätetest offen |
| 04 | Potentiometer regelt von stumm bis laut | ganz durchdrehen, kein Knistern | D | am PC: Rampe; Gerätetest offen |
| 05 | keine merkbare Verzögerung | aufs Bruststück tippen und hinhören | D | berechnet ≈ 22 ms |
| 06 | ≥ 15 s ergeben eine Herzfrequenz | 13 Sitzungen gegen Pulsoximeter, ±5 BPM oder ±10 % | T | am PC umfassend; 2 explorative Sitzungen; 13 Sitzungen offen |
| 07 | < 15 s ergeben kein Ergebnis | nach 10 s und 14,9 s stoppen | T | am PC |
| 08 | schlechtes Signal ergibt Fehler statt Zahl | Bruststück in die Luft; an Kleidung reiben | T | am PC (Rauschen, Übersteuerung, Stille) |
| 09 | Ergebnis kommt mit Geräteverweis beim Server an | Anfragen und gespeicherte Observations prüfen, ≤ 10 s | T | am PC; 1 Messung am Gerät; Patientenverweis fehlt |
| 10 | ≤ 3 Wiederholungen in 10 s, dann Fehler, kein Nachsenden | Server stoppen, neu starten, Quittung verwerfen | T | am PC |
| 11 | offene und geschützte Netze; Serverzertifikat geprüft | falsches Passwort, fremdes Zertifikat, falscher Name, abgelaufen | T | am PC (Zertifikatsfälle) |
| 12 | Hotspot-Portal; Zugangsdaten überdauern Neustart | Portal bedienen, neu starten, Speicherfehler einspeisen | T | Prüfanleitung vorhanden, nicht ausgeführt |
| 13 | Fehler nach Katalog; WLAN-Fehler stören das Hören nicht | Fehler während des Hörens einspeisen | T | teilweise; Befund B1 |
| 14 | Fehler zeigen Farbe und roten Code; Quittung | WLAN-, Speicher-, Zustellfehler einspeisen | T | am PC |
| 15 | Registrierung überdauert Neustart | dreimal neu starten, dieselbe Device-ID | T | am PC |

„Am PC“ heißt: durch Host-Tests (Abschnitt 8.3) belegt, nicht am fertigen Gerät. Zu jeder Anforderung
gibt es Prüffälle **VT-01** bis **VT-15** (*verification test*), die festlegen, auf welcher Stufe was zu
zeigen ist ([specification-verification.md](../../Development/system/testing/specification-verification.md)).

## 8.3 Host-Tests: Firmwarecode auf dem PC ausführen

### Das Problem

Firmware läuft auf dem ESP32-S3 unter Zephyr. Auf dem Gerät zu testen ist langsam: bauen, flashen, von Hand
bedienen, Log lesen. Viele Fehlerfälle (Server antwortet 503, Flash-Schreiben scheitert, Antwort kommt nach
9,9 s) kann man am Gerät kaum gezielt herbeiführen.

### Der Trick: echte C-Dateien, Ersatz-Header

Die Host-Tests übersetzen die **unveränderten** Produktionsdateien (`communication.c`, `fhir.c`, `wifi.c` …)
mit einem PC-Compiler (GCC oder `zig cc`). Diese Dateien binden Zephyr-Header ein, etwa
`#include <zephyr/kernel.h>`. Auf dem PC gibt es kein Zephyr. Deshalb liegt im Ordner
`tests/host/include/` ein Satz **Ersatz-Header** mit denselben Namen, und dieser Ordner steht **vorne** im
Suchpfad des Compilers. Der Compiler findet zuerst den Ersatz:

```
          communication.c (unverändert)
                │  #include <zephyr/kernel.h>
                ▼
   Suchpfad:  1. tests/host/include/zephyr/kernel.h   ◄── gefunden: Ersatz
              2. (echtes Zephyr gibt es auf dem PC nicht)
                │
                ▼
   Ersatz bildet nur nach, was der Code braucht:
   k_sem_take, k_event_wait, k_uptime_ticks … mit einer simulierten Uhr
                │
                ▼
   GCC -std=c11 -Wall -Wextra -Werror  ──►  Testprogramm für den PC
                                              ▲
             Harness in C ruft die Funktionen ┘, pytest prüft die Ausgaben
```

Ersatz-Header gibt es für den Kernel, das Netzwerk, die Settings, das Flash und Espressif-Funktionen
(`esp_wifi.h`, `esp_mac.h`). Der Compiler bricht bei jeder Warnung ab (`-Werror`)
([host_build.py](../../Development/system/coding/app/tests/host/host_build.py)).

### Was ist ein Test-Harness?

Ein **Harness** (Geschirr) ist der Rahmen, der den zu prüfenden Code „anschirrt“: ein kleines C-Programm,
das die Produktionsfunktionen aufruft, Eingaben einspeist und Ergebnisse ausgibt. Für `L2_COMMUNICATION`
steuert der Harness eine **deterministische Uhr**: Wartet der Code 2 s, rückt die simulierte Zeit sofort um
2 s vor. Ein Ablauf über 10 s dauert so Millisekunden, und jedes Ereignis kommt jedes Mal zur selben Zeit.
Ersatzdienste liefern vorgegebene Ergebnisse (z. B. „erste Antwort geht verloren, zweite ist 201“). Darüber
liegt **pytest**, ein Python-Testwerkzeug: Es startet den Harness für jeden Fall in einem frischen Prozess
und prüft die Ausgabe gegen das erwartete Ergebnis aus dem Design.

*Beispiel, der Fall „Quittung verloren“ (REQ-10):* `test_lost_receipt_is_retried` in `test_delivery.py`
lässt die Verbindung nach dem Senden abreißen (`ECONNRESET`) und den zweiten Austausch mit 201 enden. Der
Test prüft, dass genau zwei Austausche stattfanden und das Ergebnis „zugestellt“ lautet. Nachbarfälle
prüfen die übrigen Regeln: Nach 503 folgt die Wiederholung nach 2 s mit derselben Anfrage; fünf geplante
503 ergeben genau vier Anfragen; 412, 501, 400, 401, 404 und 302 beenden die Zustellung nach einer Anfrage.

| Suite | Testfunktionen | prüft |
|---|---|---|
| `l1_filter` | 9 | Koeffizienten, Frequenzgang gegen doppelte Genauigkeit (≤ 0,1 dB) |
| `l1_bpm` | 23 | Herzfrequenzschätzung mit künstlichen Hüllkurven, Grenzen, Rauschen, Stille |
| `l2_audio` | 19 | Hörpfade, Überblendung, Lautstärkerampe, Begrenzer, Sitzungsregeln |
| `l2_control` | 13 + 5 | Zustände, Busy, Halten, Zustellentscheidung |
| `l1_physicalinterface` | 6 | Schalter, Entprellung, Lautstärke |
| `l1_fhir` | 34 | JSON-Erzeugung, Antwortleser, Registrierungsdatensatz |
| `l1_wifi_http` | 24 | HTTP-Antwortleser |
| `test_delivery`, `test_registration`, `test_communication` | 42, 15, 4 | Zustellung, SNTP/TLS-Vorbereitung, Registrierung, WLAN- und Portalablauf |
| `server_profile_tool` | 24 | Werkzeug für das Serverprofil, Zertifikatsregeln |
| `l1_wifi`, `l1_portal`, `l1_storage`, `integration` | 5, 3, 1, 1 | Identität, Portal, Image-Leser, Module im Verbund |

(Anzahl der Testfunktionen; mit Parametern ergeben sich mehr Durchläufe. Quelle: Implementierungsbericht 8.4.)

**Ein bekannter Fehler als Test.** Ein Test darf auch einen Fehler festhalten, den es im Code noch gibt.
pytest markiert ihn als **XFAIL** (*expected failure*). `strict=True` heißt: Wird der Fehler eines Tages
behoben und der Test besteht plötzlich, schlägt die Prüfung fehl, damit jemand die Markierung entfernt. In
`test_delivery.py` steht so ein Fall: Findet DNS zum Servernamen keinen IPv4-Eintrag, bricht die Zustellung
endgültig ab, statt nach 2 s zu wiederholen (GitHub-Issue #131, offen).

**Was Host-Tests nicht zeigen können:** echte Rechenzeit auf dem Gerät, echte Treiber (I²S, Funk, Flash),
Akustik, das Verhalten eines echten FHIR-Servers. Auch der TLS-Teil `wifi_secure_connection.c` läuft nicht
auf dem PC. Dafür gibt es die Messungen in 8.7.

## 8.4 Sanitizer und Fuzzing

### Sanitizer: Fehler sichtbar machen, die sonst still bleiben

In C kann ein Programm über das Ende eines Puffers schreiben, ohne sofort abzustürzen. Es überschreibt dann
still fremde Daten, und der Fehler zeigt sich viel später an ganz anderer Stelle. Ein **Sanitizer** ist eine
Compileroption, die zusätzliche Prüfungen in das Programm einbaut und beim ersten Verstoß mit einer genauen
Meldung abbricht. Die Host-Tests nutzen zwei
([OPERATIONS.md](../../Development/system/testing/ci/OPERATIONS.md)):

| Sanitizer | findet | Beispiel |
|---|---|---|
| **ASan** (AddressSanitizer) | Speicherfehler: Zugriff außerhalb eines Puffers, Zugriff auf freigegebenen Speicher | 600 Byte in einen 512-Byte-Puffer kopieren |
| **UBSan** (UndefinedBehaviorSanitizer) | Operationen, deren Ergebnis C nicht festlegt (undefiniertes Verhalten) | Überlauf einer vorzeichenbehafteten Ganzzahl, Verschieben um mehr Bits als vorhanden |

Die Firmware wird dafür mit `-fsanitize=address,undefined -fno-sanitize-recover=all` übersetzt: Jeder
Fund beendet den Test sofort und lässt ihn scheitern.

### Fuzzing: der Zufall als Prüfer

Ein Mensch denkt sich Testeingaben aus, die er für interessant hält. Ein **Fuzzer** erzeugt Eingaben
automatisch: Er beginnt mit einigen Beispieleingaben (dem *Korpus*), verändert sie immer wieder (Bytes
kippen, abschneiden, verdoppeln, mischen) und füttert sie tausendfach je Sekunde in eine Funktion. Mit ASan
und UBSan zusammen wird jeder Speicherfehler sofort zum Absturz mit Meldung, und der Fuzzer speichert die
auslösende Eingabe als **Reproduktionsfall**.

*Beispiel (gedacht, um das Prinzip zu zeigen):* Angenommen, ein HTTP-Antwortleser würde die Kopfzeile
`Location` ohne Längenprüfung in einen 512-Byte-Puffer kopieren. Kein Mensch schreibt im Test eine
600 Zeichen lange `Location`. Der Fuzzer verlängert aber irgendwann eine Beispielantwort so weit, ASan meldet
einen Schreibzugriff hinter dem Pufferende, und die Eingabe liegt als Datei bereit. Der echte Leser der
Firmware ist gegen genau diesen Fall gebaut: Eine zu lange `Location` wird nie abgeschnitten, sondern als
Fehler gewertet.

Die Firmware hat zwei Fuzz-Ziele mit libFuzzer, ASan und UBSan:

| Ziel | prüft | Besonderheit |
|---|---|---|
| `fhir_fuzz_target.c` | Leser der Registrierungsantwort und des Registrierungsdatensatzes | |
| `http_response_fuzz_target.c` | HTTP-Antwortleser | das erste Byte bestimmt, in wie großen Stücken der Rest ankommt, wie bei einem echten Socket |

In der CI läuft jedes Ziel 30 s (lokal standardmäßig 60 s). Die Ergebnisse sind nur informativ: Ein Fund
blockiert keinen Merge, wird aber im Bericht gezeigt.

## 8.5 Codeabdeckung und MC/DC

**Codeabdeckung** (*coverage*) misst, welcher Teil des Codes beim Testen überhaupt ausgeführt wurde. Ein
Fehler in einer Zeile, die nie läuft, kann kein Test finden.

| Maß | Frage | Werkzeug im Projekt |
|---|---|---|
| Zeilenabdeckung | Welche Zeilen liefen mindestens einmal? | GCC `--coverage`, gcov |
| Zweigabdeckung | Wurde jedes `if` sowohl wahr als auch falsch durchlaufen? | gcov |
| MC/DC | Hat jede Einzelbedingung nachweislich das Ergebnis bestimmt? | clang 18 `-fcoverage-mcdc` |

**MC/DC** (*modified condition/decision coverage*) erklärt sich am besten am Beispiel. In
`wifi_receiveTimeResponse` (Kapitel [7](07-netzwerk-verstehen.md)) steht:

```c
if((leapIndicator == 3) || (stratum < 1) || (stratum > 15))   /* verwerfen */
```

Die Entscheidung hat drei Bedingungen A, B, C. Zweigabdeckung wäre schon mit zwei Tests erfüllt (einmal
verwerfen, einmal annehmen). MC/DC verlangt mehr: Für **jede** Bedingung braucht man ein Testpaar, in dem nur
diese Bedingung sich ändert und dadurch das Ergebnis kippt. Das geht mit vier Tests:

| Test | LI | Stratum | A | B | C | Ergebnis |
|---|---|---|---|---|---|---|
| 1 | 0 | 2 | f | f | f | annehmen |
| 2 | 3 | 2 | **w** | f | f | verwerfen |
| 3 | 0 | 0 | f | **w** | f | verwerfen |
| 4 | 0 | 16 | f | f | **w** | verwerfen |

Paar 1/2 zeigt, dass A allein wirkt; 1/3 zeigt es für B, 1/4 für C. So fällt auf, wenn eine Bedingung
versehentlich nie etwas bewirkt, etwa weil sie falsch geschrieben ist. (Die Tabelle erklärt das Maß; welche
dieser Fälle die L1-Tests tatsächlich enthalten, zeigt der MC/DC-Bericht.)

Wie die Werte im Projekt verwendet werden
([OPERATIONS.md](../../Development/system/testing/ci/OPERATIONS.md#ci-selection-and-results)):

- Abdeckung wird **getrennt** von den Sanitizern gemessen, weil deren Zusatzprüfungen die Zahl der Zweige
  verfälschen würden; berichtet wird je Stufe (Unit, L2, Integration).
- Es gibt **keine Mindestprozentzahl**. Der Bericht zeigt Lücken zur Durchsicht, statt eine willkürliche
  Schwelle zu setzen.
- Ein XFAIL-Test zählt zur Abdeckung, belegt aber kein korrektes Verhalten.
- MC/DC misst clang 18 für Entscheidungen mit bis zu sechs Bedingungen. Dazu läuft **clang-tidy**
  (statische Analyse: fehleranfällige Muster, Clang Static Analyzer, Namensregel, kognitive Komplexität).
  Beides ist nur informativ.

## 8.6 Statische Prüfungen

**Statisch** heißt: Der Code wird geprüft, ohne ihn auszuführen. Diese Prüfungen laufen bei jeder Änderung
([run_ci.py](../../Development/system/testing/ci/run_ci.py), Funktion `static`):

| Prüfung | was sie findet |
|---|---|
| `git diff --check` | Leerzeichen am Zeilenende, Konfliktmarker |
| keine Build-Ausgaben im Repository, keine Datei über 5 MiB | versehentlich eingecheckte Artefakte |
| Python übersetzen, JSON und YAML einlesen | Dateien, die gar nicht lesbar sind |
| `ruff check`, `ruff format --check` | Python-Stil- und Fehlermuster |
| `clang-format --dry-run --Werror` | C-Code, der nicht dem Format entspricht |
| Filterkoeffizienten `--check` | eingecheckte Koeffizienten weichen vom Design ab |
| actionlint, ShellCheck | Fehler in CI-Workflows und Shellskripten |
| Dokumentprüfung (`validate_docs.py`) | tote Links, Diagramme, fehlende VT-Verweise, Regeln für Produktdokumente |

**Die Koeffizientenprüfung genauer.** Die Filterkoeffizienten in `filter_coefficients.c` schreibt niemand
von Hand. Das Skript `generate_filter_coefficients.py` liest die Grenzfrequenzen aus der Parametertabelle des
Audio-Designs, berechnet die Butterworth-Sektionen mit SciPy
([scipy_signal_butter_1180](../quellen.md#scipy_signal_butter_1180)) und erzeugt daraus die C-Datei. Mit
`--check` erzeugt es die Datei nur im Speicher und vergleicht sie mit der eingecheckten. Ändert jemand
eine Grenzfrequenz im Design, aber nicht den Code (oder umgekehrt), schlägt die Prüfung fehl. Design und
Code können so nicht still auseinanderlaufen.

## 8.7 Die CI-Pipeline

**CI** (*continuous integration*) heißt: Bei jeder Änderung laufen automatisch alle betroffenen Prüfungen,
bevor die Änderung in den Hauptzweig `integration` darf. Die Prüfungen laufen in Wegwerf-VMs im Homelab:
Jede Prüfung bekommt eine frische virtuelle Maschine, die danach verworfen wird
([OPERATIONS.md](../../Development/system/testing/ci/OPERATIONS.md#execution-environment)).

```
 Änderung ─► Auswahl der betroffenen Prüfungen
               │
               ├─► static   Format, Dokumente, Koeffizienten, Workflows ─┐
               ├─► unit     Werkzeug- und Merge-Gate-Tests               │  Quality / Static Checks
               ├─► host     Host-Tests mit Sanitizern, Abdeckung,        │
               │            dann MC/DC, clang-tidy, Fuzzing (informativ) ┘
               └─► build    Firmware mit der Release-Konfiguration ──────── Zephyr / Firmware Build
                                                                            │
                         agent-gate: unabhängiges Review + alle Pflichtprüfungen grün
```

Drei Prüfungen sind **Pflicht** für einen Merge: `Quality / Static Checks`, `Zephyr / Firmware Build` und
`agent-gate`. Dieselben Stufen kann man lokal mit `local_ci.py run static unit host build` starten; Stufen
ohne lokale Werkzeuge laufen dann auf einem Homelab-Rechner.

## 8.8 Messen am Gerät

### Rechenzeit mit dem Zykluszähler

Der Prozessor hat einen **Zykluszähler**: ein Register, das bei jedem Takt um eins weiterzählt. Bei 240 MHz
dauert ein Zyklus 1 / 240 000 000 s ≈ 4,17 ns
([zephyr_esp32s3_timer_clock_357467a](../quellen.md#zephyr_esp32s3_timer_clock_357467a)). Um zu messen, wie
lange ein Codestück braucht, liest man den Zähler davor und danach und bildet die Differenz.

```c
startCycle = k_cycle_get_32();
/* … Block verarbeiten … */
*processingCycles = k_cycle_get_32() - startCycle;
```

*Rechenbeispiel:* Der BPM-Worker brauchte im Median 2 073 960 Zyklen.
2 073 960 / 240 000 000 s = 8,64 ms, genau der Wert im Messprotokoll.

> **Im Gerät:** Die Blockzeit misst der Produktionscode selbst: `audio_processBlock` (L2_AUDIO) liest den
> Zähler vor und nach der Verarbeitung eines Blocks, `audio_recordProcessingTime` bildet Mittel und Maximum
> und schreibt alle 250 Blöcke (= 1 s) eine Debug-Zeile ins Log. Die Zeitmessung je Stufe des BPM-Workers
> lief dagegen nur auf einem Messzweig (`f44852ca`), der nie gemergt wurde.

**Eigene Rechenzeit gegen Wanduhrzeit.** Ein Thread kann während seiner Arbeit von einem wichtigeren Thread
unterbrochen werden (Kapitel [2](02-grundlagen-mikrocontroller-rtos.md)). Die Zeit „von Start bis Ende“
(*wall*) enthält dann fremde Arbeit. Die **eigene** Rechenzeit (*cpu*) liefert die Thread-Laufzeitstatistik
von Zephyr (`CONFIG_THREAD_RUNTIME_STATS` in `debug.conf`). Für das 4-ms-Budget zählt die eigene Rechenzeit.

### Stack-Wasserstandsmarken

Jeder Thread hat einen festen **Stack** für lokale Variablen und Rücksprungadressen (Kapitel
[2](02-grundlagen-mikrocontroller-rtos.md)). Ist er zu klein, überschreibt der Thread fremden Speicher. Wie
viel er tatsächlich braucht, zeigt eine **Wasserstandsmarke**: Der Stack wird beim Anlegen vorbelegt
(`CONFIG_INIT_STACKS` in `prj.conf`); später zählt man, bis wohin dieses Muster überschrieben wurde. Das
Shell-Kommando `kernel thread stacks` gibt diese Werte aus. Die Designregel: Jeder Stack behält mindestens
**25 %** ungenutzt.

### Die Messwerte

Alle Werte stammen vom 2026-12-01 und 2026-12-02 an einem ESP32-S3-DevKitC bei 240 MHz
([Messprotokoll](../../Development/system/testing/evidence/2026-12-01-target-bpm-timing-and-delivery.md),
Nachmessung im Kommentar zu GitHub-Issue #248). Firmwarestände: `5f53417c` (Sitzung 1),
`f44852ca` (Sitzung 2, nicht gemergter Messzweig), `35d49c3` (Nachmessung nach `-O2`, gemergt).

| Größe | Vorgabe | gemessen | Datum, Firmware | Urteil |
|---|---|---|---|---|
| Rechenzeit je Audioblock | ≤ 3 ms je 4-ms-Block | Mittel 85,8 µs, Max 398 µs; 165 591 Blöcke, 0 verloren | 2026-12-01, `f44852ca` | erfüllt |
| dasselbe, kurze Sitzung | ≤ 3 ms | Mittel ≈ 86 µs, Max 331 µs; 10 488 Blöcke | 2026-12-01, `5f53417c` | erfüllt |
| BPM-Worker, eigene Rechenzeit je Aktualisierung | ≤ 4 ms | Median 8,64 ms, Max 8,74 ms (631 Aktualisierungen, `-Os`) | 2026-12-01, `f44852ca` | nicht erfüllt |
| dasselbe nach `-O2 -ffp-contract=fast` | ≤ 4 ms | Median 4,40 ms, Max 4,42 ms (33 Aktualisierungen) | 2026-12-02, `35d49c3` | **nicht erfüllt** (#248) |
| BPM Signal bis Entscheidung | ≤ 100 ms | Max 15,29 ms; danach Max 5,42 ms | wie oben | erfüllt |
| Zustellung | ≤ 10 s ab Stopp | erster Versuch bis HTTP 201: 554 ms | 2026-12-01, `f44852ca` | erfüllt (eine Messung) |
| Hörlatenz Raw | < 30 ms | ≈ 22,3 ms **berechnet**, nicht gemessen | – | Rechnung |
| Herzfrequenz, explorativ | ±5 BPM oder ±10 % | 84,8 BPM gegen Oximeter 84–89 (42 s); 86,7 BPM gegen ≈ 80–97 (11 min) | 2026-12-01 | nur explorativ |

*Rechenbeispiel Prozessorlast:* Audio 85,8 µs / 4 ms ≈ 2,1 %; BPM-Worker 4,40 ms / 1 s = 0,44 %. Der
Prozessor ist weit von der Auslastung entfernt; das verfehlte 4-ms-Budget ist eine verfehlte Vorgabe, keine
Gefahr für das Hören.

| Thread | Stack | benutzt | frei | Urteil (2026-12-01, `f44852ca`) |
|---|---|---|---|---|
| `audio` | 2 048 B | 736 B | 64,1 % | erfüllt |
| `bpm_worker` | 2 048 B | 720 B | 64,8 % | erfüllt |
| `control` | 2 048 B | 672 B | 67,2 % | erfüllt |
| `communication` | 4 096 B | 1 632 B | 60,2 % | erfüllt |
| `wifi_secure_connection` | 8 192 B | 3 600 B | 56,1 % | erfüllt |
| `wifi_time_synchronization` | 2 048 B | 1 744 B | 14,8 % | verletzt; heute 3 072 B |
| `sysworkq` | 1 024 B | 736 B | 28,1 % | knapp; heute 1 536 B |

Die beiden Vergrößerungen stehen im aktuellen Code (`WIFI_TIME_SYNCHRONIZATION_STACK_SIZE` = 3072,
`CONFIG_SYSTEM_WORKQUEUE_STACK_SIZE=1536`); neu gemessen wurden sie noch nicht.

## 8.9 Was belegt ist und was offen ist

| belegt am PC | gemessen am Gerät | offen |
|---|---|---|
| Filter, Herzfrequenzschätzung, Hörpfade, Zustandslogik, Zustellung mit allen Fristen, SNTP-Prüfungen, Registrierung, Portal-Handler, Serverprofil | Blockzeit, Latenz des BPM-Workers, Stacks (vor den Vergrößerungen), eine Zustellung mit HTTP 201, zwei explorative Herzfrequenzsitzungen | formale Gerätetests VT-01 … VT-15, die 13 Sitzungen für REQ-06, Portal und WLAN am Gerät (VT-14), drei Neustarts mit derselben Device-ID (VT-15), TLS-Fehlerfälle am Gerät (VT-08), Hörlatenz |

Für VT-01, VT-02, VT-10 und VT-12 gibt es noch gar keine Prüfanleitung; für VT-14 gibt es Anleitungen, die
noch nicht ausgeführt wurden
([specification-verification.md](../../Development/system/testing/specification-verification.md#not-yet-covered)).

## 8.10 Befunde B1 bis B10

Diese Punkte sind beim Durchgehen des Codes für den Implementierungsbericht aufgefallen (Stand `d9cb61a3`,
[Kapitel 9.5](../implementierungsbericht/09-kolloquium-fragen-und-befunde.md#95-befunde-aus-der-codeanalyse)).

**B1 Startsperre nach einem Aufräumfehler (Fehler, ungetestet).** Scheitert das Aufräumen einer
Netzwerkaufgabe, speichert die Firmware `WIFI_CLEANUP_FAILURE`: Hören bleibt erlaubt, löschen kann den Fehler
nur ein Neustart. Kommt danach ein Fehler gleicher Priorität hinzu, der den Start sperrt (z. B.
`MEASUREMENT_INVALID`), bleibt der Aufräumfehler angezeigt, weil er zuerst da war; der neue Fehler lässt sich
daher nie quittieren, und Start bleibt bis zum Neustart gesperrt. Das widerspricht REQ-13.

**B2 Keine Stillstandsüberwachung (fehlende Funktion).** Das Modul `MONITOR` soll erkennen, wenn
Audio-Thread oder BPM-Worker hängen, ist aber leer. Die Fehlercodes `AUDIO_WORKER_STALL` und
`HEART_RATE_WORKER_STALL` werden deshalb nie ausgelöst, und es gibt keinen Watchdog (weder Hardware noch Thread).

**B3 BPM-Worker über dem Budget (Vorgabe verfehlt, funktional unkritisch).** Der Worker braucht 4,40 ms
statt höchstens 4 ms je Aktualisierung. Das ist 0,44 % Prozessorlast, und die Entscheidung kommt nach
5,4 ms statt erlaubter 100 ms; offen in Issue #248, mögliche Schritte sind ein schnellerer Logarithmus oder
eine FFT-Korrelation.

**B4 Schalter zwischen zwei Stellungen (Abweichung Design–Code).** Steht der Dreistufenschalter genau
zwischen zwei Rastpunkten, sieht das Design „kein Fehler“ vor. Der Code meldet beim Start sofort bzw. nach
1 s während des Hörens `CONTROL_INPUT_FAILURE`, einen Fehler, der einen Neustart verlangt.

**B5 Patientenverweis fehlt (fehlende Funktion).** REQ-09 sieht vor, dass eine vom Server angeforderte
Untersuchung einen mitgelieferten Patientenverweis übernimmt. `L1_FHIR` könnte ein `subject` schreiben, aber
`L2_COMMUNICATION` übergibt nie einen Verweis, und eine serverseitig angeforderte Untersuchung gibt es nicht;
REQ-09 ist damit nur teilweise erfüllt.

**B6 Gehaltene TLS-Verbindung (Abweichung Design–Code).** Das Design verlangt vor jeder Wiederverwendung,
nicht blockierend zu prüfen, ob die Verbindung noch offen ist, und Zertifikat und Uhr erneut zu prüfen. Der
Code prüft nur Leerlauffrist und 12,5-h-Anker; eine geschlossene Verbindung bemerkt er beim Gebrauch und
ersetzt sie einmal.

**B7 Nie ausgelöste Fehlercodes (fehlende Funktion).** Der Fehlerkatalog enthält `SESSION_CONTEXT_CHANGE`,
`RESET_UNEXPECTED`, `STARTUP_FAILURE`, `SETTINGS_READ_FAILURE` und `SETTINGS_SAVE_FAILURE`, aber kein Codepfad
löst sie aus. Die zugehörigen Fehlerfälle werden also nicht angezeigt.

**B8 Lücken im Nachweis.** Die Stacks wurden nach den Vergrößerungen nicht neu vermessen, und die Wirkung
von `-O2` beruht auf nur 33 Aktualisierungen. Beide Aussagen sind plausibel, aber schwächer belegt als der
Rest.

**B9 Rechenfehler im Designdokument.** Das Design nennt für einen Hochpass „4. Ordnung“ 6,0 ms
Gruppenlaufzeit bei 60 Hz. Das ist der Wert zweier hintereinander geschalteter Sektionen 2. Ordnung
(2 × 3,0 ms); ein echter Butterworth-Hochpass 4. Ordnung hat 4,6 ms. Die Aussage „4. Ordnung verzögert
stärker“ bleibt richtig.

**B10 Formale Gerätetests fehlen (Lücke im Nachweis).** Die Prüffälle VT-01 bis VT-15 und die 13
Herzfrequenzsitzungen sind am Gerät nicht formal durchgeführt; die Prüfanleitungen für VT-14 haben noch keine
Ergebnisse. Die Messungen aus 8.8 sind datierte Einzelnachweise, keine unterschriebene Abnahme.

Zusätzlich zu B1–B10 hält die Testsuite den Fehler #131 als XFAIL fest (Abschnitt 8.3).

## 8.11 Zusammenfassung

| Begriff | Bedeutung | im Projekt |
|---|---|---|
| V-Modell | jede Vorgabe hat ihre Prüfstufe | REQ ↔ Systemprüfung, Architektur ↔ Integration, Design ↔ Unit/L2 |
| REQ / VT | Systemanforderung / Prüffall | REQ-01…15, VT-01…15 |
| Host-Test | Produktionscode auf dem PC | unveränderte `.c`-Dateien, Ersatz-Header vorne im Suchpfad |
| Harness | Rahmenprogramm, das den Code treibt | C-Harness + pytest, simulierte Uhr |
| XFAIL strict | festgehaltener bekannter Fehler | #131 (DNS ohne IPv4-Eintrag) |
| ASan / UBSan | Speicherfehler / undefiniertes Verhalten finden | in allen Host-Tests |
| Fuzzing | zufällig veränderte Eingaben | 2 Ziele, 30 s je Ziel in der CI, informativ |
| Abdeckung, MC/DC | was lief, welche Bedingung wirkte | gcov je Stufe, clang 18; keine Schwelle |
| Pflichtprüfungen | ohne sie kein Merge | Static Checks, Firmware Build, agent-gate |
| Zykluszähler | Takte zählen | 240 MHz, 1 Zyklus ≈ 4,17 ns |
| Wasserstandsmarke | wie voll ein Stack je war | Regel ≥ 25 % frei |

**Prüffragen zum Selbsttest**

1. Warum kann ein Host-Test nicht zeigen, dass ein Audioblock in 3 ms fertig wird? *(Er läuft auf dem PC mit
   simulierter Uhr; echte Rechenzeit zeigt nur eine Messung am Gerät.)*
2. Wie viele Tests braucht MC/DC mindestens für `A || B || C`? *(Vier: alle falsch, dann je eine Bedingung wahr.)*
3. Wie viele Millisekunden sind 960 000 Zyklen bei 240 MHz? *(4 ms)*
4. Was prüft die Koeffizientenprüfung, und warum ist sie wichtig? *(Dass die eingecheckten Filterkoeffizienten
   exakt aus den Designparametern erzeugt sind; Design und Code laufen nicht still auseinander.)*
5. Ist das verfehlte 4-ms-Budget des BPM-Workers gefährlich für das Hören? *(Nein: 0,44 % Prozessorlast, der
   Audio-Thread hat höhere Priorität, die Entscheidung kommt nach 5,4 ms statt erlaubter 100 ms.)*
