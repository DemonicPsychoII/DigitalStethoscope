# 2 Audiopfad: vom Mikrofon zum DAC

[Zur Übersicht](README.md) · weiter: [3 Hörpfad](03-hoerpfad-filter-lautstaerke-limiter.md)

Dieses Kapitel beschreibt, wie ein Schallereignis am Bruststück als Zahl in den Speicher gelangt,
wie die Firmware es blockweise verarbeitet und wie es wieder als Spannung am Line-Ausgang erscheint.
Alle Codeangaben beziehen sich auf den Firmwarestand `d9cb61a3` (Branch `integration`).

## 2.1 Hardwarekette

| Glied | Bauteil | Anschluss am ESP32-S3 | Beleg |
|---|---|---|---|
| Wandler Schall → digital | INMP441, MEMS-Mikrofon mit I²S-Ausgang | `i2s0` (RX): BCK GPIO4, WS GPIO5, SD GPIO6 | [cross-module.md, Pin assignment](../../Development/system/design/cross-module.md) |
| Rechner | ESP32-S3 N16R8 (Xtensa LX7, 240 MHz, 16 MB Flash, 8 MB PSRAM) | – | [espressif_esp32s3_wroom1_datasheet_v18](../quellen.md#espressif_esp32s3_wroom1_datasheet_v18), [zephyr_esp32s3_timer_clock_357467a](../quellen.md#zephyr_esp32s3_timer_clock_357467a) |
| Wandler digital → analog | PCM5102A, Stereo-DAC mit PLL | `i2s1` (TX): BCK GPIO40, WS GPIO41, DATA GPIO42 | [cross-module.md](../../Development/system/design/cross-module.md) |

Das Gerät endet am Line-Ausgang des DAC; ein Kopfhörerverstärker gehört nicht zum Gerät.

## 2.2 Abtastrate 16 kHz

Die Abtastrate muss im Bereich aller drei Beteiligten liegen:

| Teil | Bereich | Quelle |
|---|---|---|
| INMP441 | WS-Frequenz 7,8–50 kHz, 64 SCK je Stereorahmen | [tdk_inmp441_datasheet_2014](../quellen.md#tdk_inmp441_datasheet_2014), Tabelle 3, S. 5 |
| PCM5102A | 8–384 kHz allgemein; im PLL-Betrieb (SCK auf Masse) listet Tabelle 11 BCK-Raten erst ab 16 kHz | [ti_pcm510xa_datasheet_2015](../quellen.md#ti_pcm510xa_datasheet_2015), S. 7 und S. 25 |
| ESP32-S3 I²S | Takt = Quelle ÷ (N + b/a), N = 2…256, Quelle 160 MHz | [espressif_esp32s3_trm_v18](../quellen.md#espressif_esp32s3_trm_v18), Abschnitt 28.6 |

**Herleitung der Taktteiler** (bei 32-Bit-Worten, 2 Kanälen):

- Bittakt: BCK = 2 Kanäle × 32 Bit × f<sub>S</sub> = 64 · 16 000 Hz = **1,024 MHz**.
- Master-Takt: MCLK = 256 · f<sub>S</sub> = **4,096 MHz**; Teiler 160 MHz ÷ 4,096 MHz = **39,0625**. Der
  Nachkommaanteil 0,0625 = 1/16 verlangt den Bruchteiler, der laut TRM Taktjitter hinzufügen kann
  ([espressif_esp32s3_trm_v18](../quellen.md#espressif_esp32s3_trm_v18)).

**Warum 16 kHz:** Es ist die niedrigste Rate, die Mikrofon und DAC (im PLL-Betrieb der Trägerplatine)
gemeinsam unterstützen. Nach dem Abtasttheorem stellt sie Inhalte bis f<sub>S</sub>/2 = 8 kHz dar
([shannon_communication_noise_1949](../quellen.md#shannon_communication_noise_1949)); Herztöne und
Geräusche liegen deutlich darunter (Abschnitt [3.3](03-hoerpfad-filter-lautstaerke-limiter.md#33-filterkennlinien-und-ihre-begründung)).
Eine niedrigere Rate senkt Datenmenge und Rechenlast je Sekunde.

Code: `I2S_SAMPLE_RATE_HZ 16000`, `I2S_FRAMES_PER_BLOCK 64`, `I2S_SLOTS_PER_FRAME 2` in
[i2s.h](../../Development/system/coding/app/L1_services/L1_I2S/i2s.h) (Z. 30–32).

## 2.3 Bitformat: wo die Abtastwerte im Wort liegen

Das INMP441 sendet jeden Wert als 24-Bit-Zweierkomplement, MSB zuerst, in einem Wort aus 32 Bittakten;
nach dem LSB treibt es die Datenleitung nicht mehr (Tri-State). Mit L/R auf Masse sendet es nur im
linken Slot ([tdk_inmp441_datasheet_2014](../quellen.md#tdk_inmp441_datasheet_2014), S. 11–12).

```
Bit:   31 ............................ 8 | 7 ...... 0
       [ 24-Bit-Wert, Vorzeichen in 31  ] | [ undefiniert ]
```

**Empfangsformat, eine nicht offensichtliche Stelle der Implementierung:** Mit dem Standardformat
`I2S_FMT_DATA_FORMAT_I2S` landete das Wort auf diesem Link um ein Bit zu weit links: das
Vorzeichenbit fiel heraus, laute Werte liefen über („wrap“). Die Firmware konfiguriert RX deshalb als
`I2S_FMT_DATA_FORMAT_LEFT_JUSTIFIED | I2S_FMT_FRAME_CLK_INV`. Die Invertierung hält den linken Slot
auf WS = low, und das linksbündige Format entfernt die Ein-Bit-Verzögerung nach der WS-Flanke, so dass
ein Bittakt früher abgetastet wird
([i2s.c](../../Development/system/coding/app/L1_services/L1_I2S/i2s.c), Z. 81–97; Begründung in
[interfaces-and-behavior.md, Receive format](../../Development/system/design/AUDIO/interfaces-and-behavior.md)).
TX bleibt im Standard-I²S-Format.

**Maskieren:** Die Firmware übernimmt nur den linken Slot und löscht die unteren 8 Bit:
`mono[n] = (int32_t)(leftSlot & 0xFFFFFF00)` (`AUDIO_SAMPLE_MASK` in
[audio_processing.h](../../Development/system/coding/app/L2_application/L2_AUDIO/audio_processing.h), Z. 31;
Anwendung in `audio_processBlock`, [audio.c](../../Development/system/coding/app/L2_application/L2_AUDIO/audio.c), Z. 383 ff.).
Das Ergebnis ist ein linksbündiger 24-Bit-Wert in `int32_t`. Für die Ausgabe schreibt die Firmware denselben
Wert in beide 32-Bit-Slots des DAC; der PCM5102A nimmt 32-Bit-Worte an
([ti_pcm510xa_datasheet_2015](../quellen.md#ti_pcm510xa_datasheet_2015), Tabelle 2). Das Monosignal liegt so auf beiden
Kopfhörerseiten.

**Wertebereich:** −8 388 608 … +8 388 607 (= −2<sup>23</sup> … 2<sup>23</sup>−1) in 24-Bit-Einheiten.

## 2.4 Blockgröße 64 Frames und Puffer

| Größe | Herleitung | Wert |
|---|---|---|
| Blockperiode T<sub>B</sub> | 64 / 16 000 Hz | 4 ms |
| Blockgröße | 64 Frames × 2 Slots × 4 Byte | 512 Byte |
| RX-Pool | 3 wartende + 1 im DMA + 1 beim Audio-Thread | 5 Blöcke, 2 560 Byte |
| TX-Pool | 4 vorgefüllte (davon 1 im DMA) + 1 in Füllung | 5 Blöcke, 2 560 Byte |
| Mono-Arbeitspuffer | 64 × 4 Byte | 256 Byte |

512 Byte liegen unter der Grenze von 4 092 Byte je DMA-Deskriptor, so dass ein Block genau einen
Deskriptor braucht ([zephyr_esp32_i2s_driver_357467a](../quellen.md#zephyr_esp32_i2s_driver_357467a)).
Beide Pools sind statische `K_MEM_SLAB` im internen, DMA-fähigen RAM (`K_MEM_SLAB_DEFINE_STATIC`,
[i2s.c](../../Development/system/coding/app/L1_services/L1_I2S/i2s.c), Z. 78–79), nicht im PSRAM.

### Latenz und Reserve: die zentralen Formeln

Vor dem TX-Start füllt `i2s_primeTransmitQueue` n<sub>p</sub> = 4 stille Blöcke in die TX-Warteschlange
(`I2S_PRIMED_BLOCKS 4`, [i2s.c](../../Development/system/coding/app/L1_services/L1_I2S/i2s.c), Z. 40 und Z. 375 ff.). Der
Zephyr-Treiber verlangt eine nicht leere TX-Warteschlange vor `START`
([zephyr_esp32_i2s_driver_357467a](../quellen.md#zephyr_esp32_i2s_driver_357467a)). Daraus folgt:

- **Transportverzögerung** = n<sub>p</sub> · T<sub>B</sub> = 4 · 4 ms = **16 ms**, konstant. Der erste RX-Block füllt sich
  und wird verarbeitet, während die stillen Blöcke spielen.
- **Reserve** = (n<sub>p</sub> − 1) · T<sub>B</sub> = 3 · 4 ms = **12 ms**: so lange darf der Audio-Thread insgesamt
  (Verspätung + Rechenzeit) hinterherhängen, bevor TX leerläuft. Bei einem Rechenbudget von 3 ms darf
  ein Block also bis zu 9 ms zu spät beginnen.
- **Rechenbudget** P02: ≤ 3 ms je Block = 75 % von T<sub>B</sub>
  ([parameters.md, P02](../../Development/system/design/AUDIO/parameters.md)).

**Gesamtlatenz im Raw-Pfad** (Schall → Line-Ausgang):

| Anteil | Herleitung | Wert |
|---|---|---|
| Transport | 4 Blöcke × 4 ms | 16 ms |
| Mikrofon-Digitalfilter | 17,2 / f<sub>S</sub> ([tdk_inmp441_datasheet_2014](../quellen.md#tdk_inmp441_datasheet_2014), Tabelle 1) | 1,075 ms |
| DAC-Interpolationsfilter „normal latency“ | 20 / f<sub>S</sub> ([ti_pcm510xa_datasheet_2015](../quellen.md#ti_pcm510xa_datasheet_2015)) | 1,25 ms |
| Limiter-Lookahead | 1 Block, siehe [3.7](03-hoerpfad-filter-lautstaerke-limiter.md#37-spitzenbegrenzer-mit-vorausschau) | 4 ms |
| **Summe** | | **≈ 22,3 ms**, unter dem Ziel < 30 ms (P03, REQ-05) |

Die Bandfilter fügen frequenzabhängige Gruppenlaufzeit hinzu (Abschnitt
[3.4](03-hoerpfad-filter-lautstaerke-limiter.md#34-koeffizienten-pole-und-frequenzgang)), die Summe gilt für Raw.

**Warum 64 Frames:** Dieselbe Herleitung mit gleicher erlaubter Verspätung von 9 ms ergibt

| Block | Periode | Budget (75 %) | nötige Vorfüllung n<sub>p</sub> aus (n<sub>p</sub>−1)·T<sub>B</sub> − Budget ≥ 9 ms | Transport | Raw-Latenz |
|---|---|---|---|---|---|
| 32 | 2 ms | 1,5 ms | 7 | 14 ms | ≈ 18 ms, doppelt so viele Thread-Wechsel |
| **64** | 4 ms | 3 ms | 4 | 16 ms | **≈ 22 ms** |
| 128 | 8 ms | 6 ms | 3 | 24 ms | ≈ 34 ms, über 30 ms |

([interfaces-and-behavior.md, Sample-rate and block-size rationale](../../Development/system/design/AUDIO/interfaces-and-behavior.md)).
64 Frames sind damit der größte Block, der das Latenzziel hält, und halbieren gegenüber 32 Frames die
Zahl der Kontextwechsel.

## 2.5 Der Audio-Thread und seine Blockschleife

| Eigenschaft | Wert | Code |
|---|---|---|
| Priorität | 1, höchste Anwendungspriorität (präemptiv) | `AUDIO_THREAD_PRIORITY`, [audio.c](../../Development/system/coding/app/L2_application/L2_AUDIO/audio.c), Z. 34 |
| Stack | 2 048 Byte, internes RAM | Z. 33, Z. 89 |
| Kommandoqueue | `k_msgq` mit 4 Einträgen (Start/Stop + Sitzungsidentität) | Z. 39, Z. 91 |
| Lautstärke, Filterstellung | `atomic_t`, ohne Sperre gelesen | Z. 100–103 |

Ablauf (`audio_thread` → `audio_runStream` → `audio_processBlock`,
[audio.c](../../Development/system/coding/app/L2_application/L2_AUDIO/audio.c), Z. 299–449):

1. **Warten auf Start:** `k_msgq_get(..., K_FOREVER)`. Nach einem Audiofehler (`audio_HasFault`) wird
   jeder Start ignoriert; nur ein Neustart hilft.
2. **Start:** `i2s_start()` konfiguriert beide Links neu, füllt 4 stille TX-Blöcke vor, startet RX, dann TX
   ([i2s.c](../../Development/system/coding/app/L1_services/L1_I2S/i2s.c), Z. 176). Danach: Hörpfade initialisieren
   (Filterzustände löschen), BPM-Sitzung beginnen, Worker wecken, `AUDIO_EVENT_STARTED` an `L2_CONTROL`.
3. **Je Block:**
   1. `i2s_receiveBlock`: wartet höchstens 20 ms (5 Blockperioden, `I2S_BLOCK_WAIT_MS`) auf einen RX-Block.
      Zeitüberschreitung, Treiberfehler oder falsche Blockgröße → `I2S_RESULT_MICROPHONE_FAILURE`.
   2. Ab hier läuft die Zeitmessung (`k_cycle_get_32()`, CPU-Zyklen bei 240 MHz).
   3. Linken Slot maskieren → `audio_MonoSamples[64]`; RX-Block sofort zurückgeben (der Thread hält nie
      mehr als einen Block je Pool).
   4. Lautstärke und Filterstellung atomar lesen.
   5. Übersteuerte und stumme Werte zählen (für die BPM-Qualitätsprüfung, Abschnitt
      [4.6](04-bpm-erkennung.md#46-qualitätsprüfungen-übersteuerung-und-stille)).
   6. Hörpfade rechnen (Kapitel [3](03-hoerpfad-filter-lautstaerke-limiter.md)); dabei entsteht auch das
      BPM-gefilterte Signal für die Analyse.
   7. Stufe A der BPM-Analyse (Hüllkurve) und ggf. Signal an den Worker (`k_sem_give`).
   8. `i2s_allocateTransmitBlock` (max. 20 ms Wartezeit), Monowert in beide Slots, `i2s_transmitBlock`.
   9. Rechenzeit festhalten; alle 250 Blöcke (1 s) Debug-Log mit Maximum und Mittel.
   10. **Stop prüfen** ohne Warten (`k_msgq_get(..., K_NO_WAIT)`); ein Stop wirkt also an der nächsten
       Blockgrenze.
4. **Stop:** BPM-Sitzung beenden und Worker wecken, dann `i2s_stop()`; Ereignis `STOPPED`.
5. **Fehler:** jeder nicht-OK-Wert verlässt die Schleife, `i2s_abort()`, Ereignis `FAULT` mit
   `MICROPHONE_FAILURE` oder `AUDIO_OUTPUT_FAILURE`.

Wichtig für das Verständnis: **Jeder Start ist zugleich eine Messsitzung.** `audio_runStream` beginnt bei
jedem Start eine BPM-Sitzung; ob sie ein Ergebnis liefert, entscheidet allein die Länge bis zum Stop
(Abschnitt [4.9](04-bpm-erkennung.md#49-sitzungsablauf-und-worker-protokoll)).

## 2.6 Stop- und Fehlersequenz des I²S-Treibers

Eine Eigenheit des Zephyr-ESP32-Treibers bestimmt die Stop-Reihenfolge: `DROP` gibt die Blöcke in der
Warteschlange frei, aber nicht den Block, der gerade im DMA liegt. Ein Stop nur mit `DROP` verlöre je
Sitzung einen RX- und einen TX-Block, bis die Pools leer sind
([zephyr_esp32_i2s_driver_357467a](../quellen.md#zephyr_esp32_i2s_driver_357467a);
[interfaces-and-behavior.md, Stop sequence](../../Development/system/design/AUDIO/interfaces-and-behavior.md)).
`i2s_stop` ([i2s.c](../../Development/system/coding/app/L1_services/L1_I2S/i2s.c), Z. 215) macht deshalb:

1. `STOP` auf beiden Links: der DMA-Block läuft zu Ende.
2. 8 ms warten (2 Blockperioden, `I2S_STOP_WAIT_MS`).
3. `DROP` auf beiden Links: Warteschlangen frei.
4. Prüfen, dass `k_mem_slab_num_used_get` beider Pools 0 ist; sonst Fehler.

`i2s_abort` nach einem Fehler löst nur `DROP` aus, ohne Warten; dabei können Blöcke belegt bleiben, was
der vorgeschriebene Neustart behebt.

**Deadline-Verletzung:** Fällt der Thread mehr als 3 Blöcke (12 ms) zurück, läuft TX leer bzw. RX über;
der Treiber geht in seinen Fehlerzustand und stoppt den Stream
([zephyr_esp32_i2s_driver_357467a](../quellen.md#zephyr_esp32_i2s_driver_357467a)). Die nächste Lese- oder
Schreiboperation schlägt fehl, und die Firmware meldet einen Audiofehler mit Stummschaltung.

## 2.7 Fehlerabbildung

| `i2s_result` | Ursache | Katalogcode | Folge |
|---|---|---|---|
| `I2S_RESULT_MICROPHONE_FAILURE` | RX-Gerät nicht bereit, RX-Konfiguration oder -Start abgelehnt, Lese-Timeout, falsche Blockgröße, STOP/DROP auf RX abgelehnt, RX-Blöcke belegt (bei Fehlern auf beiden Links wird das Mikrofon gemeldet) | `MICROPHONE_FAILURE` | stumm, alle Eingaben gesperrt, Neustart nötig |
| `I2S_RESULT_OUTPUT_FAILURE` | TX-Gerät nicht bereit, TX-Konfiguration oder -Start abgelehnt, kein freier TX-Block in 20 ms, Schreibfehler, STOP/DROP auf TX abgelehnt, TX-Blöcke belegt | `AUDIO_OUTPUT_FAILURE` | wie oben |

(`audio_getFaultCode`, [audio.c](../../Development/system/coding/app/L2_application/L2_AUDIO/audio.c), Z. 497.)
`i2s_initialize` kann nicht erkennen, ob Mikrofon oder DAC angeschlossen sind: Beide antworten auf ihrem
Link nicht. Auch danach erkennt die Firmware ein fehlendes Bauteil nicht als Audiofehler: Der ESP32-S3
erzeugt Bit- und Worttakt selbst, RX liefert also auch ohne Mikrofon Blöcke, und TX-Schreibvorgänge
gelingen auch ohne DAC. Die Datenleitung GPIO6 hat keinen Pull-Widerstand; ein fehlendes Mikrofon kann
Rauschen statt Nullen liefern und fällt höchstens indirekt über die BPM-Prüfungen auf
([4.6](04-bpm-erkennung.md#46-qualitätsprüfungen-übersteuerung-und-stille)), ein fehlender DAC gar nicht.
(Folgerung aus der Konfiguration, nicht an der Hardware geprüft.)

## 2.8 Speicherbedarf des Audiopfads

| Posten | Byte |
|---|---|
| RX- und TX-Pool | 2 × 2 560 |
| Mono-Arbeitspuffer (`int32_t[64]`) | 256 |
| BPM-gefilterte Werte (`float[64]`) | 256 |
| Audio-Thread-Stack | 2 048 |
| Hörpfadzustand (Filterzustände, 64-Wert-Verzögerung des Limiters, Raw- und Murmur-Puffer) | rund 800 |

Alles liegt statisch im internen RAM, ohne Heap. Der Grund für „internes RAM“ ist zweifach: DMA-Puffer
müssen DMA-fähig sein, und Thread-Stacks dürfen nicht im PSRAM liegen, weil Flash-Schreibvorgänge den
PSRAM-Cache abschalten ([cross-module.md, Queues and memory](../../Development/system/design/cross-module.md)).
