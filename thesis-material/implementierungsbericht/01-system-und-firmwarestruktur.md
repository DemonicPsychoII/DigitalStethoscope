# 1 System und Firmwarestruktur

[Zur Übersicht](README.md) · weiter: [2 Audiopfad](02-audiopfad-i2s.md)

## 1.1 Was das Gerät tut

Das digitale Stethoskop nimmt Herztöne mit einem MEMS-Mikrofon im Bruststück auf, gibt sie gefiltert und
verstärkt über einen DAC auf Kopfhörer aus und schätzt aus jeder Untersuchung von mindestens 15 s die
Herzfrequenz. Das Ergebnis, ein BPM-Wert oder ein begründeter Fehler, geht als HL7-FHIR-R4-`Observation`
über TLS 1.3 an einen konfigurierten Server. Ein offener Hotspot mit Einrichtungsseite verbindet das Gerät
mit einem WLAN. Bedienung: ein Start/Stopp-Taster, ein Dreistufenschalter (Raw/Murmur/BPM), ein
Lautstärkepotentiometer, eine RGB-Status-LED und eine rote Fehler-LED im Taster.

Die 15 Systemanforderungen REQ-01 … REQ-15 und ihre Prüfungen stehen in
[system-requirements.md](../../Development/system/requirements/system-requirements.md); Kapitel
[8](08-ressourcen-build-verifikation.md) ordnet sie den Prüffällen zu.

## 1.2 Plattform

| Element | Wahl | Beleg |
|---|---|---|
| SoC / Modul | ESP32-S3 N16R8 auf ESP32-S3-DevKitC-1: Xtensa LX7, 240 MHz, 16 MB Flash, 8 MB Octal-PSRAM | [espressif_esp32s3_wroom1_datasheet_v18](../quellen.md#espressif_esp32s3_wroom1_datasheet_v18), [espressif_devkitc_v11](../quellen.md#espressif_devkitc_v11) |
| RTOS | Zephyr, Revision `357467a011cd` (gepinnt), Board `esp32s3_devkitc/esp32s3/procpu`, **ein Kern** (APP-CPU ungenutzt) | [toolchain.json](../../Development/system/coding/tools/toolchain/toolchain.json), [zephyr_s3_board](../quellen.md#zephyr_s3_board) |
| Toolchain | Zephyr SDK 1.0.1 (`xtensa-espressif_esp32s3_zephyr-elf`), west 1.5.0, CMake 4.4.3, Ninja 1.13.2, esptool 5.0.2 | toolchain.json |
| Programmiersprache | C11; Host-Werkzeuge in Python | – |

Zephyr bietet präemptives Prioritäts-Scheduling, Message-Queues, Semaphore, Work-Queues, einen
Netzwerkstack mit Wi-Fi-Management, HTTP-Server, SNTP, DNS und mbedTLS sowie das Settings-Subsystem auf
ZMS. Die Firmware nutzt diese Bausteine direkt; es gibt keine eigene HAL-Schicht.

## 1.3 Schichten und Module

| Schicht | Modul | Verantwortung |
|---|---|---|
| L0 | Zephyr selbst | Treiber, Kernel, Netzwerk; der Ordner `L0_platform/` enthält keinen Code ([README](../../Development/system/coding/app/L0_platform/README.md)) |
| L1 Adapter | `L1_I2S` | Mikrofon-RX und DAC-TX, Blockpools (Kapitel [2](02-audiopfad-i2s.md)) |
| | `L1_WIFI` | Station, Scan, Hotspot, DHCP-Server, SNTP, DNS, TLS/HTTP-Verbindung (Kapitel [6](06-wlan-portal-speicher.md), [7](07-serverkommunikation-fhir-tls.md)) |
| | `L1_PORTAL` | HTTP-Server der Einrichtungsseite |
| | `L1_STORAGE` | Settings-Datensätze und Serverprofil im Flash |
| | `L1_PHYSICALINTERFACE` | Taster, Schalter, Potentiometer, beide LEDs (Kapitel [5](05-steuerung-bedienung-fehler.md)) |
| L1 Bibliotheken (reines C, ohne RTOS, Heap, Logging, globalen Zustand) | `L1_FILTER` | Biquad-Bandfilter, Hüllkurven-Tiefpass (Kapitel [3](03-hoerpfad-filter-lautstaerke-limiter.md)) |
| | `L1_BPM` | Herzfrequenzschätzung, Stufen A–E (Kapitel [4](04-bpm-erkennung.md)) |
| | `L1_FHIR` | FHIR-JSON erzeugen und prüfen, HTTP-Status klassifizieren, Registrierungsdatensatz kodieren |
| L2 Anwendung | `L2_CONTROL` | einziger Schreiber des Betriebszustands; Zustandsautomat, Fehlerpolitik, Anzeige |
| | `L2_AUDIO` | Audio-Thread (Hörpfad, Stufe A/B) und BPM-Worker (Stufe C–E) |
| | `L2_COMMUNICATION` | WLAN-Ablauf, Einrichtung, Zeit, TLS-Vorbereitung, Registrierung, Zustellung |
| | `L2_SHELL` | leere Vorlage |
| querschnittlich | `MONITOR` | leere Vorlage; die im Design vorgesehene Stillstandsüberwachung fehlt ([README](../../Development/system/coding/app/MONITOR/README.md)) |
| | `common/` | `feedback.h` (Fehler- und Statuskatalog, 37 Codes), `volume.h`, `main.c` |

**Abhängigkeitsregel:** Aufrufe gehen nur nach unten; Rückmeldungen laufen als Ereignisse zu
`L2_CONTROL` ([firmware-structure.md](../../Development/system/architecture/system/firmware-structure.md);
erlaubte Abhängigkeiten je Ordner in [app/README.md](../../Development/system/coding/app/README.md)). Die
Bibliotheken `L1_FILTER`, `L1_BPM` und `L1_FHIR` lassen sich deshalb unverändert auf dem PC übersetzen und
testen (Kapitel [8.4](08-ressourcen-build-verifikation.md#84-host-tests-und-fuzzing)).

**Namensschema:** Funktionen tragen das Modulpräfix (`bpm_decideWindow`, `audio_processBlock`),
modulglobale Variablen das Präfix mit Großbuchstaben (`audio_BpmWorker`), Konstanten das Präfix in
Großbuchstaben (`BPM_WINDOW_SIZE`). Jede Datei folgt derselben Abschnittsvorlage (INCLUDES, DEFINES,
TYPES, … LOCAL FUNCTIONS).

## 1.4 Threads und Prioritäten

In Zephyr bedeutet eine **kleinere Zahl eine höhere Priorität**; präemptive Threads haben Zahlen ≥ 0.

| Thread / Work-Queue | Priorität | Stack | Aufgabe |
|---|---|---|---|
| `audio` | 1 | 2 048 B | Blockschleife, 4-ms-Takt |
| `control` | 5 | 2 048 B | Zustandsautomat, Anzeige |
| `bpm_worker` | 7 | 2 048 B | Stufen C–E, 1 × je s |
| `communication` | 10 | 4 096 B | WLAN, Zeit, TLS, FHIR |
| Work-Queue `wifi_secure_connection` | 10 | 8 192 B | mbedTLS-Handshake |
| Work-Queue `wifi_time_synchronization` | 10 | 3 072 B | SNTP |
| Work-Queue `wifi_service_stop` | 10 | 4 096 B | blockierende Stopps von DHCP-Server und AP |
| System-Work-Queue | Zephyr-Standard | 1 536 B | gesamte `L1_PHYSICALINTERFACE` (Entprellung, Abfrage, LED) |

(Quellen: die `#define`s in [audio.c](../../Development/system/coding/app/L2_application/L2_AUDIO/audio.c),
[control.c](../../Development/system/coding/app/L2_application/L2_CONTROL/control.c),
[communication.c](../../Development/system/coding/app/L2_application/L2_COMMUNICATION/communication.c),
[wifi.c](../../Development/system/coding/app/L1_services/L1_WIFI/wifi.c),
[wifi_secure_connection.c](../../Development/system/coding/app/L1_services/L1_WIFI/wifi_secure_connection.c),
[prj.conf](../../Development/system/coding/app/prj.conf).)

**Begründung der Reihenfolge:** Das Hören ist hart echtzeitkritisch (ein verspäteter Block ist hörbar und
führt nach 12 ms zum Streamabbruch), also die höchste Priorität unter den Anwendungsthreads (Zephyrs System-Work-Queue, `main` und Netzwerkthreads können darüber liegen). Bedienung muss sich auch unter Analyselast
sofort anfühlen, daher `control` vor dem BPM-Worker. Die BPM-Schätzung darf sich um Millisekunden
verzögern (Grenze 100 ms), die Netzwerkarbeit um Sekunden. Zusätzlich ruht die Netzwerkarbeit während des
Hörens ganz (Kapitel [5.3](05-steuerung-bedienung-fehler.md#53-netzwerk-lease-kein-netzwerkverkehr-während-des-hörens)).

**Kommunikation zwischen Threads**; der Audio-Thread wartet dabei nie auf einen anderen Thread (Eingabe-Handler, `communication`, der BPM-Worker ohne Warten und beim Start `main` teilen sich allerdings eine kurze Sperre für Eingabeereignisse von `L2_CONTROL`):

| Weg | Mechanismus |
|---|---|
| `control` → `audio` Start/Stopp | `k_msgq`, 4 Einträge, ohne Warten |
| `control` → `audio` Lautstärke, Filter | `atomic_t` |
| `audio` → `bpm_worker` | Ringspeicher + Seqlock + Pending-Bits + Semaphor (Kapitel [4.9](04-bpm-erkennung.md#49-sitzungsablauf-und-worker-protokoll)) |
| `audio`, `bpm_worker`, Eingaben → `control` | `k_msgq`, 16 Einträge (2 reserviert für Audioberichte); Ergebnis-Slots unter Spinlock + `k_poll`-Signal |
| `control` ↔ `communication` | Ereignisse, ein Zustellungs-Slot (kein Puffer), Spinlock-geschützte veröffentlichte Werte |

## 1.5 Speicherorte

| Bereich | Inhalt | Grund |
|---|---|---|
| internes SRAM | alle Thread-Stacks, I²S-DMA-Pools, Audio- und BPM-Puffer | DMA verlangt DMA-fähiges RAM; Flash-Schreiben schaltet den PSRAM-Cache ab, ein Stack im PSRAM wäre dann unzugänglich |
| PSRAM (8 MB) | Wi-Fi-Puffer und -Heap, mbedTLS-Heap (40 000 B), TLS-Kontext und Zertifikat, Serverprofilkopie, HTTP-Antwort | groß, nicht zeitkritisch; hält internes RAM für Audio frei |
| Flash 0x000000 | Anwendung (Simple Boot, kein MCUboot, kein OTA), 14 848 KiB | |
| Flash 0xE80000 | Settings (ZMS), 192 KiB | WLAN-Zugang, Geräteregistrierung |
| Flash 0xF00000 | Serverprofil, 192 KiB, schreibgeschützt aus Sicht der Firmware | separat geflasht |

(Speicherbegründung: [cross-module.md](../../Development/system/design/cross-module.md) und Kommentare in
[prj.conf](../../Development/system/coding/app/prj.conf); Partitionen:
[flash-layout.dtsi](../../Development/system/coding/app/boards/flash-layout.dtsi).)

Die Anwendung nutzt kein `malloc`; alle Puffer haben feste, zur Übersetzungszeit bekannte Größen.

## 1.6 Startablauf

`main()` ([main.c](../../Development/system/coding/app/common/main.c), Z. 61–70):

1. `control_init()`:
   1. Lampentest-Ende = jetzt + 1 000 ms festlegen (P22).
   2. `physicalinterface_init()` mit Handlern für Taster, Schalter, Lautstärke.
   3. Anzeige `STARTUP_RUNNING`: RGB weiß und rote LED an (Lampentest beider Leuchten).
   4. Wi-Fi-Rückmeldehandler bei `L2_COMMUNICATION` registrieren.
   5. `audio_init()`: `i2s_initialize()` prüft und konfiguriert beide I²S-Controller; Threads `bpm_worker` und `audio` starten (Audio wartet auf Start, kein Stream).
   6. Thread `control` starten.
2. `communication_init()`: Thread `communication` starten (Settings, Wi-Fi, Serverprofil, Registrierung, Verbindungsaufbau; Kapitel [6](06-wlan-portal-speicher.md)).
3. `control_completeStartup()`: bis zum Lampentest-Ende schlafen, dann Ereignis `STARTUP_COMPLETED`.
4. `main` kehrt zurück.

`L2_CONTROL` übernimmt bei `STARTUP_COMPLETED` einen etwaigen I²S-Initialisierungsfehler und geht nach
Idle (stumm, Verstärkung 0; REQ-01) oder, bei einem gespeicherten Fehler mit Neustartpflicht (z. B. einem I²S-Initialisierungsfehler), nach HALTED.
