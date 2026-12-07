# 3 Vom Schall zur Zahl und zurück: der Audiopfad

[Zur Übersicht](README.md) · zurück: [2 Grundlagen Mikrocontroller und Echtzeitbetriebssystem](02-grundlagen-mikrocontroller-rtos.md) · weiter: [4 Filter, Lautstärke und Begrenzer verstehen](04-filter-verstehen.md)

Dieses Kapitel verfolgt einen Herzton auf seinem ganzen Weg: vom Bruststück über das Mikrofon als Zahl in
den Speicher des Prozessors, durch die Verarbeitung und als Spannung wieder hinaus zum Kopfhörer. Es
erklärt, wie die Bauteile Daten austauschen (I²S), wie die Firmware alle 4 ms einen Block verarbeitet und
woher die rund 22 ms Verzögerung kommen. Begriffe aus Kapitel [1](01-grundlagen-digitales-audio.md)
(Abtastrate, 24 Bit, Zweierkomplement, linksbündiges 32-Bit-Wort, Block) und aus Kapitel
[2](02-grundlagen-mikrocontroller-rtos.md) (Thread, Priorität, DMA, Warteschlange) setzt es voraus.

Zum Nachschlagen: [Implementierungsbericht, Kapitel 2](../implementierungsbericht/02-audiopfad-i2s.md).

## 3.1 Die Kette: fünf Glieder

Ein Herzton durchläuft fünf Glieder:

```
 Bruststück ──► INMP441 ──────► ESP32-S3 ──────► PCM5102A ──► Line-Ausgang ──► Kopfhörer
 (Schall)       Mikrofon        Prozessor        Wandler
                Schall → Zahl   rechnet          Zahl → Spannung
                      └── I²S-Link i2s0 ──┘└── I²S-Link i2s1 ──┘
```

| Glied | Aufgabe | Was man wissen muss |
|---|---|---|
| Bruststück | sammelt die Druckschwankungen auf der Haut ein | rein mechanisch |
| INMP441 | MEMS-Mikrofon: wandelt Druck in Zahlen | liefert fertige 24-Bit-Abtastwerte über I²S ([tdk_inmp441_datasheet_2014](../quellen.md#tdk_inmp441_datasheet_2014)) |
| ESP32-S3 | Mikrocontroller: verarbeitet die Zahlen | erzeugt die Takte für beide Links |
| PCM5102A | Digital-Analog-Wandler (DAC): wandelt Zahlen in Spannung | Stereo-DAC mit eigener PLL ([ti_pcm510xa_datasheet_2015](../quellen.md#ti_pcm510xa_datasheet_2015)) |
| Kopfhörer | macht die Spannung wieder hörbar | wird am Line-Ausgang angeschlossen; ein Kopfhörerverstärker gehört nicht zum Gerät |

**MEMS** heißt *micro-electro-mechanical system*: Die Membran des Mikrofons ist ein winziges, auf einem
Chip gefertigtes Bauteil. Wichtig für die Firmware ist etwas anderes: Das INMP441 enthält bereits den
Analog-Digital-Wandler und seine Digitalfilter. Es gibt keine Spannung aus, sondern direkt Zahlen über I²S
(der Datenblatttitel lautet „Omnidirectional Microphone with Bottom Port and I²S Digital Output“,
[tdk_inmp441_datasheet_2014](../quellen.md#tdk_inmp441_datasheet_2014)).

**DAC** heißt *digital-to-analog converter*, das Gegenstück zum Mikrofon. **PLL** (*phase-locked loop*)
ist eine Schaltung, die aus einem vorhandenen Takt einen anderen, schnelleren erzeugt. Der PCM5102A braucht
intern einen schnellen Takt; auf der Trägerplatine liegt sein Anschluss SCK auf Masse, und die PLL gewinnt
diesen Takt aus dem Bittakt der I²S-Leitung ([ti_pcm510xa_datasheet_2015](../quellen.md#ti_pcm510xa_datasheet_2015),
Abschnitt 9.3.5.3). Dass das nur bei bestimmten Abtastraten geht, wird in Abschnitt [3.6](#36-warum-16-khz)
wichtig.

> **Im Gerät:** Das Mikrofon hängt am I²S-Controller `i2s0` (Empfang, RX), der DAC an `i2s1` (Senden,
> TX). Die Anschlüsse legt die Gerätebaum-Datei
> [esp32s3_devkitc_procpu.overlay](../../Development/system/coding/app/boards/esp32s3_devkitc_procpu.overlay)
> fest: RX mit Bittakt GPIO4, Worttakt GPIO5, Daten GPIO6; TX mit Bittakt GPIO40, Worttakt GPIO41,
> Daten GPIO42. **RX** (*receive*) und **TX** (*transmit*) sind die üblichen Kürzel für Empfangen und Senden.

## 3.2 I²S: drei Leitungen, ein Rahmen, zwei Slots

**I²S** (*Inter-IC Sound*, gesprochen „I-Quadrat-S“) ist eine einfache serielle Verbindung für Audiodaten
zwischen zwei Chips. „Seriell“ heißt: Die Bits einer Zahl wandern nacheinander über eine einzige
Datenleitung. Dazu kommen zwei Taktleitungen, damit der Empfänger weiß, wann ein Bit gilt und zu welchem
Kanal es gehört ([tdk_inmp441_datasheet_2014](../quellen.md#tdk_inmp441_datasheet_2014), Abschnitt „I²S Data
Interface“):

| Leitung | Name im Mikrofon-Datenblatt | Name im DAC-Datenblatt | Bedeutung |
|---|---|---|---|
| Bittakt | SCK | BCK | ein Takt je übertragenem Bit |
| Worttakt | WS (*word select*) | LRCK | sagt, ob gerade der linke oder der rechte Kanal läuft |
| Daten | SD | DATA | die Bits selbst, höchstwertiges Bit (MSB) zuerst |

Der Worttakt wechselt genau einmal pro Abtastwert und Kanal. Ein vollständiger Durchlauf, linker Kanal
und rechter Kanal, heißt **Rahmen** (*frame*). Die Hälfte eines Rahmens, die einem Kanal gehört, heißt
**Slot**. Ein Rahmen enthält damit je Kanal genau einen Abtastwert, und es gibt so viele Rahmen je Sekunde,
wie die Abtastrate angibt.

Das INMP441 verwendet 64 Bittakte je Stereorahmen, also 32 Bittakte je Slot
([tdk_inmp441_datasheet_2014](../quellen.md#tdk_inmp441_datasheet_2014)). Sein Wert hat aber nur 24 Bit. Nach
dem letzten Bit (LSB, niedrigstwertiges Bit) hört es auf, die Datenleitung zu treiben; sie ist dann
hochohmig („Tri-State“) und kann beliebige Pegel zeigen.

### Ein Rahmen, Bit für Bit

Im Standard-I²S-Format beginnt das MSB einen Bittakt nach dem Wechsel von WS. So sieht ein Rahmen aus, wie
das Mikrofon ihn sendet (B23 = MSB mit dem Vorzeichen, B0 = LSB, z = Leitung nicht getrieben):

```
Bittakt     │ 1 │ 2 │ 3 │ 4 │...│25 │26 │...│32 ║33 │34 │...│64 ║ 1 │ 2 │
            │   │   │   │   │   │   │   │   │   ║   │   │   │   ║   │   │
WS        ‾‾\___________________________________/‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾\_______
SD (Mikro)  │ z │B23│B22│B21│...│B0 │ z │...│ z ║ z │ z │...│ z ║ z │B23│
            └── 1 Takt Verzögerung
            └────────── linker Slot, WS = low ──┘└─ rechter Slot ─┘
                        32 Bittakte                 WS = high, 32 Bittakte
                                                    Mikrofon schweigt
```

Gelesen von links nach rechts: WS fällt, ein Takt später kommt das MSB B23, dann 23 weitere Bits bis B0
im 25. Takt. Die restlichen 7 Takte des linken Slots und der ganze rechte Slot bleiben leer.

Der Empfänger liest pro Slot ein **32-Bit-Wort**: die 32 Bits ab dem MSB. Darin liegen oben die 24 echten
Bits und unten 8 Bits, die aus der nicht getriebenen Leitung stammen. Das ist genau das linksbündige
Format aus Kapitel [1.4](01-grundlagen-digitales-audio.md), nur dass die unteren 8 Bit nicht verlässlich 0
sind:

```
Bit   31 30 ................................ 8 │ 7 ................ 0
      B23 B22 ............................. B0 │ undefiniert (Leitung offen)
```

*Rechenbeispiel:* Wie schnell läuft der Bittakt? 2 Slots × 32 Bit × 16 000 Rahmen/s = **1 024 000 Bit/s**,
also 1,024 MHz. Ein Bit dauert 1 / 1,024 MHz ≈ 0,977 µs, ein Rahmen 64 × 0,977 µs = 62,5 µs, genau ein
Abtastintervall. Das Mikrofon erlaubt einen Bittakt von 0,5 bis 3,2 MHz
([tdk_inmp441_datasheet_2014](../quellen.md#tdk_inmp441_datasheet_2014), Tabelle 3); 1,024 MHz liegt darin.

> **Im Gerät:** `I2S_SLOTS_PER_FRAME 2` und `I2S_WORD_SIZE_BITS 32` stehen in
> [i2s.h](../../Development/system/coding/app/L1_services/L1_I2S/i2s.h) und
> [i2s.c](../../Development/system/coding/app/L1_services/L1_I2S/i2s.c). Zwei Slots sind Pflicht, weil der
> Zephyr-Treiber nur zwei Kanäle annimmt ([zephyr_esp32_i2s_driver_357467a](../quellen.md#zephyr_esp32_i2s_driver_357467a)).
> Der ESP32-S3 erzeugt Bit- und Worttakt auf beiden Links selbst (`I2S_OPT_FRAME_CLK_CONTROLLER |
> I2S_OPT_BIT_CLK_CONTROLLER`); Mikrofon und DAC folgen ihm.

## 3.3 Warum nur der linke Slot

Das INMP441 hat einen Anschluss L/R. Er bestimmt, in welchem Slot das Mikrofon sendet. Auf der
Trägerplatine liegt L/R auf Masse; dann sendet das Mikrofon nur im linken Slot, also solange WS low ist
([tdk_inmp441_datasheet_2014](../quellen.md#tdk_inmp441_datasheet_2014), Abbildung 9 „Mono-Output I²S Format
Left Channel (L/R = 0)“). Im rechten Slot bleibt die Leitung offen.

Das Gerät hat nur ein Mikrofon, das Signal ist also **mono**. Der I²S-Link muss trotzdem zwei Slots
übertragen (der Treiber kennt nur Stereo). Die Firmware liest deshalb aus jedem Rahmen nur das erste
32-Bit-Wort und wirft das zweite weg.

Auf der Ausgabeseite ist es umgekehrt: Der DAC hat zwei Kanäle, links und rechts. Die Firmware schreibt
denselben Monowert in beide Slots, damit man auf beiden Kopfhörerseiten dasselbe hört.

```
RX-Block (512 Byte):  [L0][R0][L1][R1][L2][R2] ... [L63][R63]
                        │       │       │             │
                        ▼       ▼       ▼             ▼
Monopuffer (256 Byte): [ m0 ] [ m1 ] [ m2 ]   ...   [ m63 ]        R-Werte werden ignoriert
                        │
                  (Verarbeitung)
                        ▼
TX-Block (512 Byte):  [m0'][m0'][m1'][m1'] ...      [m63'][m63']  derselbe Wert links und rechts
```

> **Im Gerät:** `audio_processBlock` in
> [audio.c](../../Development/system/coding/app/L2_application/L2_AUDIO/audio.c) liest
> `receivedFrames[frame * I2S_SLOTS_PER_FRAME]`, also jedes zweite Wort ab Index 0, und schreibt am Ende
> `transmitFrames[frame * 2]` und `transmitFrames[frame * 2 + 1]` mit demselben Wert. Der PCM5102A nimmt
> 32-Bit-Worte an ([ti_pcm510xa_datasheet_2015](../quellen.md#ti_pcm510xa_datasheet_2015), Tabelle 2).

## 3.4 Das verschobene Bit: eine Geschichte

Auf dem Papier ist alles klar: Das Mikrofon sendet Standard-I²S, also konfiguriert man den Empfänger auf
Standard-I²S. Zephyr bietet dafür das Format `I2S_FMT_DATA_FORMAT_I2S`. Das ist die naheliegende Wahl, und
auf diesem Link ist sie falsch: Mit ihr landet das Wort **um ein Bit zu weit links**. Der Empfänger nahm als erstes Bit nicht B23, sondern B22. Das echte
Vorzeichenbit fiel oben heraus
([interfaces-and-behavior.md, Receive format](../../Development/system/design/AUDIO/interfaces-and-behavior.md#receive-format)).

```
gesendet:        B23 B22 B21 ... B1  B0  z z z z z z z      (24 Bit + 8 offen)
erwartet:  Bit   31  30  29  ... 9   8   7 . . . . . 0
erhalten:  Bit   --  31  30  ... 10  9   8 7 . . . . 0      B23 geht verloren, B22 wird zum Vorzeichen
```

Was das bedeutet, zeigen zwei Rechnungen. Ein Bit nach links heißt zahlenmäßig: mal 2, aber nur, solange
nichts Wichtiges oben herausfällt.

*Rechenbeispiel:* Das Mikrofon sendet den kleinen Wert **+1 000**. Richtig gelesen steht im 32-Bit-Wort
1 000 · 256 = 256 000; geteilt durch 256 ergibt das 1 000. Um ein Bit verschoben steht dort 512 000, die
Firmware liest **2 000**. Der Wert ist doppelt so groß (+6 dB), aber die Form der Schwingung stimmt.

*Rechenbeispiel:* Das Mikrofon sendet den lauten Wert **+5 000 000**. Er ist größer als 2²² = 4 194 304,
also ist sein Bit B22 gesetzt. Richtig gelesen: 5 000 000 · 256 = 1 280 000 000, ein gültiger positiver
32-Bit-Wert. Um ein Bit verschoben: 5 000 000 · 512 = 2 560 000 000. Das ist größer als der größte positive
32-Bit-Wert 2 147 483 647. Im Zweierkomplement bedeutet dieses Bitmuster
2 560 000 000 − 2³² = −1 734 967 296; geteilt durch 256 ergibt das **−6 777 216**. Aus einem starken
Überdruck wird ein starker Unterdruck. Diesen Umschlag nennt man **Überlauf** (*wrap*).

Die Lösung kommt aus zwei Einstellungen, die man kombinieren muss:

1. **`I2S_FMT_DATA_FORMAT_LEFT_JUSTIFIED`** (linksbündiges Format): Hier beginnt das MSB direkt mit dem
   WS-Wechsel, ohne den Verzögerungstakt des Standardformats. Der Empfänger tastet also **einen Bittakt
   früher** ab. Damit landet B23 wieder in Bit 31.
2. **`I2S_FMT_FRAME_CLK_INV`** (invertierter Worttakt): Ohne sie läge der linke Slot im linksbündigen
   Format auf der anderen WS-Hälfte. Die Invertierung hält ihn bei WS = low, wo das Mikrofon sendet.

Beides zusammen tastet denselben Slot ab wie vorher, nur einen Takt früher
([zephyr_esp32_i2s_driver_357467a](../quellen.md#zephyr_esp32_i2s_driver_357467a);
[interfaces-and-behavior.md, Receive format](../../Development/system/design/AUDIO/interfaces-and-behavior.md#receive-format)).
Die Sendeseite zum DAC behält das Standardformat.

> **Im Gerät:** `i2s_ReceiveConfiguration` in
> [i2s.c](../../Development/system/coding/app/L1_services/L1_I2S/i2s.c) setzt
> `.format = I2S_FMT_DATA_FORMAT_LEFT_JUSTIFIED | I2S_FMT_FRAME_CLK_INV`, `i2s_TransmitConfiguration`
> setzt `.format = I2S_FMT_DATA_FORMAT_I2S`. Der Kommentar darüber beschreibt genau diesen Versatz. Woher
> der zusätzliche Bittakt auf dem Empfangslink stammt, beantworten die Quellen nicht; die Konfiguration
> gleicht ihn aus.

Die Lehre aus den beiden Rechnungen: Bei leisen Werten verdoppelt der Versatz nur, die Form der Schwingung
bleibt erhalten. Erst Werte über 2²² verraten ihn durch den Vorzeichensprung. Ein Test mit großen Werten
deckt ihn auf, ein Test mit leisen nicht.

## 3.5 Maskieren: die unteren 8 Bit löschen

Nach dem Empfang sitzen die 24 echten Bits oben im Wort. Die unteren 8 Bit stammen aus der offenen Leitung
und sind zufällig. Die Firmware löscht sie mit einer **Maske**: einer bitweisen UND-Verknüpfung mit
`0xFFFFFF00`. UND lässt ein Bit nur stehen, wenn es auch in der Maske 1 ist. Die Maske hat oben 24 Einsen
und unten 8 Nullen.

*Rechenbeispiel:* Das Mikrofon sendet **−3**. In 24 Bit Zweierkomplement ist das `0xFFFFFD`
(2²⁴ − 3 = 16 777 213). Die Leitung zeigt in den 8 offenen Takten zufällig das Muster `0101 1010` (`0x5A`).

```
empfangen   1111 1111 1111 1111 1111 1101 │ 0101 1010   = 0xFFFFFD5A
Maske       1111 1111 1111 1111 1111 1111 │ 0000 0000   = 0xFFFFFF00
──────────────────────────────────────────┼─────────── UND
Ergebnis    1111 1111 1111 1111 1111 1101 │ 0000 0000   = 0xFFFFFD00
```

| | 32-Bit-Wert (Zweierkomplement) | geteilt durch 256 |
|---|---|---|
| ohne Maske | −678 | −2,648… (kein ganzer 24-Bit-Wert) |
| mit Maske | −768 | **−3**, exakt der gesendete Wert |

Für einen positiven Wert, etwa **+1 000** mit Störmuster `0xC3`, ergäbe sich ohne Maske 1 000,76, mit Maske
genau 1 000. Nach dem Maskieren ist jeder Wert ein exaktes Vielfaches von 256. Die Division durch 256 geht
daher immer auf, behält das Vorzeichen und liefert den 24-Bit-Wert, den das Mikrofon gemeint hat.

> **Im Gerät:** `audio_MonoSamples[frame] = (int32_t)(leftSlot & AUDIO_SAMPLE_MASK)` in
> `audio_processBlock` ([audio.c](../../Development/system/coding/app/L2_application/L2_AUDIO/audio.c)),
> mit `AUDIO_SAMPLE_MASK (0xFFFFFF00U)` aus
> [audio_processing.h](../../Development/system/coding/app/L2_application/L2_AUDIO/audio_processing.h).
> Der Kommentar in `audio_processChunk` hält fest, warum die spätere Division durch 256 exakt ist: Die
> unteren 8 Bit sind gelöscht. Auch die Zählung übersteuerter Werte (`audio_countClippedAndSilentSamples`)
> braucht saubere Werte: Sie prüft auf genau +8 388 607 oder −8 388 608.

## 3.6 Warum 16 kHz

Drei Bauteile müssen dieselbe Abtastrate können. Jede Rate, die die Firmware wählt, muss im Bereich aller
drei liegen:

| Teil | Was es kann | Quelle |
|---|---|---|
| INMP441 | Worttakt 7,8 bis 50 kHz | [tdk_inmp441_datasheet_2014](../quellen.md#tdk_inmp441_datasheet_2014), Tabelle 3 |
| PCM5102A | allgemein 8 bis 384 kHz; im PLL-Betrieb (SCK auf Masse) führt Tabelle 11 Bittakte für 16, 32, 44,1, 48, 96, 192 und 384 kHz auf, für 8 kHz keinen | [ti_pcm510xa_datasheet_2015](../quellen.md#ti_pcm510xa_datasheet_2015), S. 7 und Tabelle 11, S. 25 |
| ESP32-S3 | Takt = 160 MHz ÷ (N + b/a), N = 2 … 256 | [espressif_esp32s3_trm_v18](../quellen.md#espressif_esp32s3_trm_v18), Abschnitt 28.6; [zephyr_hal_espressif_i2s_clock_3d4d922](../quellen.md#zephyr_hal_espressif_i2s_clock_3d4d922) |

Als Zahlenstrahl:

```
kHz               2,4    7,8   16    32  44,1 48  50          96 ... 384
ESP32-S3           ├──────────────────────────────────────────────────►  (bis 312,5)
INMP441                   ├──────────────────────────┤
PCM5102A (PLL-Betrieb)          ●     ●    ●   ●              ●   ...    nur einzelne Raten
                                ▲
                                16 kHz: kleinste Rate, die alle drei können
```

Gemeinsam sind 16, 32, 44,1 und 48 kHz. Die Firmware nimmt die **kleinste**: 16 kHz. Weniger Werte je
Sekunde heißen weniger Daten und weniger Rechenarbeit. Und nach dem Abtasttheorem reichen 16 kHz für
Inhalte bis 8 kHz ([shannon_communication_noise_1949](../quellen.md#shannon_communication_noise_1949)), weit
über den Herztönen (Kapitel [1.3](01-grundlagen-digitales-audio.md)).

### Der Taktteiler: 39,0625

Der ESP32-S3 gewinnt seine I²S-Takte aus einer internen 160-MHz-Quelle, die er durch einen Teiler
herunterteilt ([espressif_esp32s3_trm_v18](../quellen.md#espressif_esp32s3_trm_v18), Abschnitt 28.6;
[zephyr_hal_espressif_i2s_clock_3d4d922](../quellen.md#zephyr_hal_espressif_i2s_clock_3d4d922)). Zuerst entsteht
ein **Mastertakt** (MCLK), bei 32-Bit-Worten das 256-Fache der Abtastrate
([interfaces-and-behavior.md, Sample-rate and block-size rationale](../../Development/system/design/AUDIO/interfaces-and-behavior.md#sample-rate-and-block-size-rationale)).

*Rechenbeispiel:*

| Schritt | Rechnung | Ergebnis |
|---|---|---|
| Mastertakt | 256 × 16 000 Hz | 4,096 MHz |
| Teiler | 160 MHz ÷ 4,096 MHz | **39,0625** |
| zerlegt | 39 + 0,0625 = 39 + 1/16 | N = 39, Bruchteil b/a = 1/16 |
| Bittakt | 4,096 MHz ÷ 4 (= 256 / 64) | 1,024 MHz |

Der Teiler ist keine ganze Zahl. Der ESP32-S3 hat dafür einen Bruchteiler (N + b/a), der laut Handbuch
zusätzliches Taktzittern (*Jitter*) verursachen kann
([espressif_esp32s3_trm_v18](../quellen.md#espressif_esp32s3_trm_v18)). Mit einem ganzzahligen Teiler N = 2 … 256
ließen sich bei diesem Mastertakt 160 MHz ÷ (256 · N) einstellen, von 2,44 kHz (N = 256) bis 312,5 kHz
(N = 2); 16 kHz liegt darin, verlangt aber den Nachkommaanteil.

> **Im Gerät:** `I2S_SAMPLE_RATE_HZ 16000` in
> [i2s.h](../../Development/system/coding/app/L1_services/L1_I2S/i2s.h). Beide Links verwenden dieselbe
> Wortbreite, Kanalzahl und Rate; der Kommentar in `i2s.c` begründet das: So berechnen beide Controller
> dieselben Teiler. Weil beide aus derselben Quelle getaktet werden
> ([zephyr_esp32_i2s_driver_357467a](../quellen.md#zephyr_esp32_i2s_driver_357467a)), laufen Mikrofon und DAC
> exakt im Gleichschritt. Das ist die Voraussetzung dafür, dass die Verzögerung in Abschnitt
> [3.10](#310-latenz-wie-lange-braucht-ein-herzton) konstant bleibt.

## 3.7 Puffer, Pools und wem ein Block gehört

Ein Block hat 64 Rahmen (Kapitel [1.6](01-grundlagen-digitales-audio.md)). Im Speicher sind das
64 Rahmen × 2 Slots × 4 Byte = **512 Byte**. Die Daten kommen per **DMA** in den Speicher: Eine
Hardwareeinheit kopiert die Bits von der I²S-Leitung in einen Block, ohne dass der Prozessor jedes Wort
anfassen muss (Kapitel [2](02-grundlagen-mikrocontroller-rtos.md)). Ein Block von 512 Byte passt in einen
einzigen DMA-Deskriptor, dessen Grenze 4 092 Byte beträgt
([zephyr_esp32_i2s_driver_357467a](../quellen.md#zephyr_esp32_i2s_driver_357467a)).

Die Firmware legt Blöcke nicht während des Betriebs neu an. Sie hat zwei feste **Pools**: Vorräte von je
fünf gleich großen Blöcken, einen für den Empfang (RX), einen für das Senden (TX). Zephyr nennt so einen
Vorrat *memory slab*. Ein Block ist zu jedem Zeitpunkt genau einem Besitzer zugeordnet: dem Pool (frei),
der DMA-Hardware, der Warteschlange des Treibers oder dem Audio-Thread.

### Der Empfangspool

```
 RX-Pool, 5 Blöcke à 512 Byte
 ┌──────────┐   füllt sich   ┌──────────┬──────────┬──────────┐   leiht aus   ┌──────────┐
 │ im DMA   │ ─────────────► │ fertig   │ fertig   │ fertig   │ ────────────► │ Audio-   │
 │ (1)      │                │ Treiber-Warteschlange (3)      │               │ Thread(1)│
 └──────────┘                └──────────┴──────────┴──────────┘               └────┬─────┘
       ▲                                                                           │
       └──────────────────────── zurückgeben (sofort nach dem Kopieren) ◄──────────┘
```

| Platz | Blöcke | Bedeutung |
|---|---|---|
| im DMA | 1 | wird gerade vom Mikrofon gefüllt |
| Treiber-Warteschlange | bis 3 | fertig, warten auf den Audio-Thread |
| beim Audio-Thread | 1 | wird gerade gelesen |
| **Summe** | **5** | 2 560 Byte |

### Der Sendepool

```
 TX-Pool, 5 Blöcke à 512 Byte
 ┌──────────┐  holen   ┌──────────┐  einreihen  ┌──────────┬──────────┬──────────┐        ┌──────────┐
 │ frei     │ ───────► │ Audio-   │ ──────────► │ wartet   │ wartet   │ wartet   │ ─────► │ im DMA   │
 │ (Pool)   │          │ Thread(1)│             │ Treiber-Warteschlange (3)      │        │ spielt(1)│
 └──────────┘          └──────────┘             └──────────┴──────────┴──────────┘        └────┬─────┘
       ▲                                                                                       │
       └──────────────────────── gespielt: zurück in den Pool ◄────────────────────────────────┘
```

| Platz | Blöcke | Bedeutung |
|---|---|---|
| im DMA | 1 | wird gerade zum DAC geschickt |
| Treiber-Warteschlange | 3 | fertig berechnet, warten aufs Abspielen |
| beim Audio-Thread | 1 | wird gerade gefüllt |
| **Summe** | **5** | 2 560 Byte |

Eine Regel hält die Rechnung einfach: Der Audio-Thread gibt den RX-Block zurück, **bevor** er einen
TX-Block anfordert. Er hält also nie mehr als einen Block je Pool. Zwischen beiden arbeitet er in einem
eigenen **Monopuffer** von 64 × 4 Byte = 256 Byte.

> **Im Gerät:** `K_MEM_SLAB_DEFINE_STATIC(i2s_ReceivePool, …, I2S_POOL_BLOCKS, …)` und dasselbe für
> `i2s_TransmitPool` in [i2s.c](../../Development/system/coding/app/L1_services/L1_I2S/i2s.c), mit
> `I2S_POOL_BLOCKS 5`. Die Warteschlangentiefen stehen in `prj.conf`
> (`CONFIG_I2S_ESP32_RX_BLOCK_COUNT=3`, `CONFIG_I2S_ESP32_TX_BLOCK_COUNT=4`; im TX-Fall zählt der Platz für
> die vier vorgefüllten Blöcke vor dem Start, Abschnitt [3.9](#39-vorfüllen-vier-stille-blöcke)). Ein
> `BUILD_ASSERT` prüft beim Übersetzen, dass RX-Warteschlange = Pool − 2 ist: ein Block für den DMA, einer
> für den Thread. Die Pools liegen im internen, DMA-fähigen RAM, nicht im externen PSRAM.

## 3.8 Die Blockschleife des Audio-Threads

Der **Audio-Thread** ist der Programmteil, der den Audiostrom bewegt. Er hat Priorität 1, die höchste
aller Anwendungsthreads (Kapitel [2](02-grundlagen-mikrocontroller-rtos.md)). Solange niemand hört, schläft
er und wartet auf ein Start-Kommando in seiner Kommandowarteschlange. Nach Start läuft er in einer
Schleife, die alle 4 ms einen Block bewegt.

```
             ┌───────────────────────────────────────────┐
             │ warten auf Start (Kommandowarteschlange)  │◄─────────────────────┐
             └──────────────────┬────────────────────────┘                      │
                                ▼                                               │
             i2s_start: konfigurieren, 4 stille TX-Blöcke, RX starten, TX starten
                                ▼                                               │
      ┌──► 1 RX-Block empfangen (warten ≤ 20 ms) ──── Fehler ──┐                  │
      │         ▼                                             │                  │
      │    2 linken Slot maskieren → Monopuffer, RX-Block zurück                  │
      │         ▼                                             │                  │
      │    3 verarbeiten: Hörpfade (Kapitel 4), BPM-Stufe A (Kapitel 5)           │
      │         ▼                                             │                  │
      │    4 TX-Block holen (warten ≤ 20 ms), füllen, einreihen ─ Fehler ─┤       │
      │         ▼                                             │                  │
      │    5 Stop angefordert? (ohne Warten nachsehen)        ▼                  │
      └─── nein ◄┘ ja ──► i2s_stop ──► „gestoppt“    i2s_abort ──► „Fehler“      │
                              └──────────────────────────────────────────────────┘
```

Schritt für Schritt:

1. **Empfangen.** `i2s_receiveBlock` wartet auf den nächsten fertigen RX-Block, höchstens 20 ms
   (5 Blockperioden, `I2S_BLOCK_WAIT_MS`). Normalerweise kommt er nach höchstens 4 ms. Bleibt er aus,
   ist das ein Mikrofonfehler. Ab hier startet die Zeitmessung mit dem Zykluszähler des Prozessors
   (`k_cycle_get_32`).
2. **Maskieren.** Aus jedem der 64 Rahmen den linken Slot nehmen, mit `0xFFFFFF00` maskieren, in den
   Monopuffer legen (Abschnitt [3.5](#35-maskieren-die-unteren-8-bit-löschen)). Den RX-Block sofort
   zurückgeben.
3. **Verarbeiten.** Lautstärke und Schalterstellung einmal lesen (Kapitel [4](04-filter-verstehen.md)),
   übersteuerte und stille Werte zählen, alle Hörpfade rechnen und dabei das BPM-gefilterte Signal für die
   Herzfrequenz erzeugen; dessen erste Stufe läuft gleich mit (Kapitel [5](05-herzfrequenz-verstehen.md)).
4. **Senden.** `i2s_allocateTransmitBlock` holt einen freien TX-Block (höchstens 20 ms Wartezeit), die
   Schleife schreibt jeden Monowert in beide Slots, `i2s_transmitBlock` reiht den Block beim Treiber ein.
   Ab jetzt gehört er dem Treiber. Die Zeitmessung endet.
5. **Stop prüfen.** `audio_isStopRequested` sieht ohne Warten in der Kommandowarteschlange nach. Liegt
   dort ein Stop, verlässt die Schleife den Strom; andere Kommandos (etwa ein zweites Start) liest sie
   und verwirft sie. Ein Stop wirkt also an der nächsten Blockgrenze, spätestens nach einem Block.

Lautstärke und Schalterstellung schreibt die Steuerung (`L2_CONTROL`) als **atomare** Werte: Werte, die
sich in einem Schritt lesen und schreiben lassen, so dass keiner der beiden Threads auf den anderen warten
muss ([zephyr_kernel_services_docs](../quellen.md#zephyr_kernel_services_docs), Atomic Services). Der
Audio-Thread wartet also im ganzen Block nur an zwei Stellen: auf den RX-Block und auf einen freien
TX-Block.

> **Im Gerät:** `audio_thread` → `audio_runStream` → `audio_processBlock` in
> [audio.c](../../Development/system/coding/app/L2_application/L2_AUDIO/audio.c). Jeder Start ist dort auch der
> Beginn einer Herzfrequenzmessung: `audio_runStream` ruft `audio_beginBpmSession` (Kapitel
> [5](05-herzfrequenz-verstehen.md)). Die gemessene Rechenzeit fasst `audio_recordProcessingTime` alle
> 250 Blöcke (1 s) im Debug-Log zusammen: längster und mittlerer Block. Das Budget für Schritt 2 bis 4
> beträgt 3 ms, drei Viertel der Blockperiode (Parameter P02 in
> [parameters.md](../../Development/system/design/AUDIO/parameters.md)).

## 3.9 Vorfüllen: vier stille Blöcke

Beim Start gibt es ein Henne-Ei-Problem. Der DAC soll sofort nach dem TX-Start Daten bekommen. Der erste
echte Block existiert aber erst, wenn das Mikrofon 4 ms lang gemessen und der Thread ihn verarbeitet hat.
Außerdem verlangt der Zephyr-Treiber, dass vor dem TX-Start schon etwas in der Warteschlange liegt, und er
bricht ab, wenn die Warteschlange nach einem gespielten Block leer ist
([zephyr_esp32_i2s_driver_357467a](../quellen.md#zephyr_esp32_i2s_driver_357467a)).

Die Lösung: Vor dem Start reiht `i2s_primeTransmitQueue` **vier stille Blöcke** (nur Nullen) in die
TX-Warteschlange ein. Während sie spielen, füllt sich der erste RX-Block und wird verarbeitet.

```
Zeit (ms)     0       4       8       12      16      20      24
              │       │       │       │       │       │       │
RX (Mikrofon) [  R1   ][  R2   ][  R3   ][  R4   ][  R5   ][  R6   ]
                      │▲      │▲      │▲      │▲      │▲
Audio-Thread          R1→T1   R2→T2   R3→T3   R4→T4   R5→T5        (verarbeiten ≤ 3 ms)
TX (DAC)      [still1][still2][still3][still4][  T1   ][  T2   ]
                      │                       ▲
                      └── R1 ist fertig        └── spätestens hier muss T1 eingereiht sein
                          ◄───────── 12 ms Reserve ──────►
```

Gelesen: R1 wird von 0 bis 4 ms aufgenommen. Bei 4 ms ist er fertig, der Thread rechnet daraus T1 und
reiht ihn ein. T1 spielt aber erst ab 16 ms, nach den vier stillen Blöcken. Mit R2 und T2 wiederholt sich
dasselbe, um 4 ms versetzt, und so weiter für jeden Block.

> **Im Gerät:** `I2S_PRIMED_BLOCKS 4` und `i2s_primeTransmitQueue` in
> [i2s.c](../../Development/system/coding/app/L1_services/L1_I2S/i2s.c). `i2s_start` ruft der Reihe nach:
> beide Links konfigurieren, vier stille Blöcke einreihen, RX starten, TX starten. Ein `BUILD_ASSERT`
> stellt sicher, dass die TX-Warteschlange mindestens vier Blöcke fasst.

## 3.10 Latenz: wie lange braucht ein Herzton?

**Latenz** ist die Zeit zwischen dem Schall am Bruststück und dem Ton im Kopfhörer. Wer abhört, will sie
klein haben; das Gerät soll unter 30 ms bleiben (Parameter P03 aus Anforderung REQ-05, in
[parameters.md](../../Development/system/design/AUDIO/parameters.md)). Wir bauen sie in drei Schritten auf.

### Schritt 1: Transportverzögerung 16 ms

Nimm einen Abtastwert, der zum Zeitpunkt t im Block R1 gemessen wird. Der Block R1 spielt als T1, und T1
beginnt genau vier Blöcke nach R1 (Diagramm oben). Jeder Wert in R1 kommt also genau 4 × 4 ms nach seiner
Messung beim DAC an:

$$t_\text{Transport} = n_p \cdot T_B = 4 \cdot 4\ \text{ms} = 16\ \text{ms}.$$

Dabei ist n<sub>p</sub> = 4 die Zahl der vorgefüllten Blöcke und T<sub>B</sub> = 4 ms die Blockperiode. Weil RX und TX
aus demselben Takt laufen (Abschnitt [3.6](#36-warum-16-khz)), bleibt der Abstand über die ganze
Untersuchung gleich. Die Verzögerung ist **konstant**, nicht nur im Mittel.

### Schritt 2: Reserve 12 ms und erlaubte Verspätung 9 ms

Wie viel Zeit hat der Thread für einen Block? R1 ist bei 4 ms fertig. T1 muss bei 16 ms in der
Warteschlange liegen, sonst läuft TX leer. Dazwischen liegen

$$t_\text{Reserve} = (n_p - 1) \cdot T_B = 3 \cdot 4\ \text{ms} = 12\ \text{ms}.$$

Diese Reserve teilt sich in zwei Anteile: die Zeit, bis der Thread überhaupt anfängt (**Verspätung**), und
die Zeit, die das Rechnen braucht. Das Rechenbudget ist 3 ms. Also darf der Thread einen Block

$$t_\text{Verspätung} = 12\ \text{ms} - 3\ \text{ms} = 9\ \text{ms}$$

zu spät beginnen und schafft ihn trotzdem. Im Normalfall beginnt er sofort; die 9 ms sind der Puffer für
den Fall, dass der Prozessor einmal kurz anderweitig beschäftigt ist.

*Rechenbeispiel:* R5 ist bei 20 ms fertig. Der Thread kommt erst bei 27 ms dazu (7 ms Verspätung) und
rechnet 2,5 ms. T5 liegt bei 29,5 ms in der Warteschlange und muss ab 32 ms spielen: rechtzeitig. Käme er
erst bei 30 ms dazu (10 ms Verspätung), wäre T5 frühestens bei 32,5 ms fertig: zu spät.

### Schritt 3: die ganze Kette

Zur Transportverzögerung kommen drei weitere Anteile:

| Anteil | Herkunft | Rechnung | Wert |
|---|---|---|---|
| Transport | vier vorgefüllte Blöcke | 4 × 4 ms | 16 ms |
| Mikrofon-Digitalfilter | Gruppenlaufzeit im INMP441 | 17,2 / 16 000 Hz ([tdk_inmp441_datasheet_2014](../quellen.md#tdk_inmp441_datasheet_2014), Tabelle 1) | 1,075 ms |
| DAC-Interpolationsfilter | Verzögerung im PCM5102A, Filter „normal“ | 20 / 16 000 Hz ([ti_pcm510xa_datasheet_2015](../quellen.md#ti_pcm510xa_datasheet_2015)) | 1,25 ms |
| Begrenzer-Vorausschau | der Begrenzer gibt jeden Block einen Block später aus (Kapitel [4](04-filter-verstehen.md)) | 1 × 4 ms | 4 ms |
| **Summe** | | 16 + 1,075 + 1,25 + 4 | **≈ 22,3 ms** |

22,3 ms liegt unter dem Ziel von 30 ms. Die Summe gilt für die Stellung Raw; die Bandfilter der anderen
Stellungen verzögern zusätzlich, je nach Frequenz verschieden (Kapitel [4](04-filter-verstehen.md)).

Wegen der Begrenzer-Vorausschau ist T1 in Wahrheit still, und R1 erklingt in T2. Im Diagramm oben spielt
der erste echte Ton also ab 20 ms; mit den beiden Wandlerfiltern kommt man auf die 22,3 ms der Tabelle.

## 3.11 Übung: warum gerade 64 Werte je Block?

Kapitel [1.6](01-grundlagen-digitales-audio.md) hat gesagt: Größere Blöcke sparen Aufwand, kosten aber
Latenz. Jetzt lässt sich das ausrechnen. Die Spielregel: Jede Blockgröße soll **dieselbe Verspätung von
9 ms** aushalten, und das Rechenbudget ist immer 75 % der Blockperiode. Gesucht ist die kleinste Zahl
n<sub>p</sub> vorgefüllter Blöcke mit

$$(n_p - 1) \cdot T_B - \text{Budget} \geq 9\ \text{ms}.$$

*Rechenbeispiel für 32 Werte:* T<sub>B</sub> = 32 / 16 000 Hz = 2 ms, Budget 1,5 ms.
(n<sub>p</sub> − 1) · 2 ms ≥ 10,5 ms → n<sub>p</sub> − 1 ≥ 5,25 → n<sub>p</sub> = 7. Transport 7 × 2 ms = 14 ms.
Dazu Vorausschau (1 Block = 2 ms) und Wandler (2,325 ms): ≈ 18,3 ms.

Die anderen beiden Größen genauso:

| Block | T<sub>B</sub> | Budget | n<sub>p</sub> | Transport | + Vorausschau + Wandler | Bewertung |
|---|---|---|---|---|---|---|
| 32 Werte | 2 ms | 1,5 ms | 7 | 14 ms | ≈ 18 ms | gut, aber doppelt so viele Thread-Wechsel |
| **64 Werte** | 4 ms | 3 ms | 4 | 16 ms | **≈ 22 ms** | unter 30 ms |
| 128 Werte | 8 ms | 6 ms | 3 | 24 ms | ≈ 34 ms | über 30 ms |

Was man daran sieht: Halbiert man den Block, spart man nur 4 ms, weil man fast doppelt so viele Blöcke
vorfüllen muss, um dieselbe Verspätung abzufangen. Verdoppelt man ihn, reißt man das Ziel. 64 Werte sind
der größte Block, der unter 30 ms bleibt, und brauchen nur halb so viele Thread-Durchläufe wie 32 Werte
([interfaces-and-behavior.md, Sample-rate and block-size rationale](../../Development/system/design/AUDIO/interfaces-and-behavior.md#sample-rate-and-block-size-rationale)).

## 3.12 Anhalten: STOP, warten, DROP

Anhalten klingt einfach, hat aber eine Falle. Der Zephyr-Treiber kennt zwei Befehle:

| Befehl | Wirkung |
|---|---|
| `STOP` | lässt den Block, der gerade im DMA liegt, zu Ende laufen; danach liegt er beim RX in der Warteschlange bzw. ist beim TX zurück im Pool. Wartende TX-Blöcke werden nicht mehr gespielt. |
| `DROP` | gibt alle Blöcke in der Warteschlange frei, sofort. Den Block im DMA aber **nicht**: Der Treiber vergisst ihn, ohne ihn freizugeben. |

([zephyr_esp32_i2s_driver_357467a](../quellen.md#zephyr_esp32_i2s_driver_357467a);
[interfaces-and-behavior.md, Stop sequence](../../Development/system/design/AUDIO/interfaces-and-behavior.md#stop-sequence).)

### Warum DROP allein Blöcke verliert

Stellen wir uns vor, die Firmware hielte nur mit `DROP` an. Bei jedem Stop bliebe auf jedem Link der
Block im DMA als „belegt“ stehen, obwohl niemand ihn mehr benutzt. Man nennt das ein **Leck**.

| Untersuchung | RX-Blöcke frei | TX-Blöcke frei |
|---|---|---|
| vor der ersten | 5 | 5 |
| nach 1 Stop mit nur DROP | 4 | 4 |
| nach 2 Stops | 3 | 3 |
| … | … | … |

Nach dem ersten leckenden Stop arbeitet jeder Pool mit einem Block weniger als geplant. Nach dem zweiten
bleiben im TX-Pool drei freie Blöcke; vor dem TX-Start gibt niemand einen Block zurück, also kann die
Firmware die vier stillen Blöcke nicht mehr vorfüllen, und der dritte Start endet mit einem Ausgabefehler
(gefolgert aus `i2s_primeTransmitQueue`). Ein Fehler, der erst bei der dritten Untersuchung auftritt, ist
schwer zu finden.

### Die Reihenfolge in der Firmware

`i2s_stop` macht deshalb vier Schritte:

```
  beide Links: STOP ─► 8 ms warten ─► beide Links: DROP ─► prüfen: beide Pools leer?
                       (2 Blockperioden;                    ja  → „gestoppt“
                        der DMA-Block ist                   nein → Fehler
                        nach höchstens 4 ms fertig)
```

1. `STOP` auf beiden Links: Der Block im DMA läuft zu Ende.
2. 8 ms warten (`I2S_STOP_WAIT_MS`, 2 Blockperioden). Ein Block dauert 4 ms, also ist er danach sicher
   fertig.
3. `DROP` auf beiden Links: Jetzt liegen alle Blöcke in Warteschlangen und werden freigegeben.
4. Mit `k_mem_slab_num_used_get` prüfen, dass in beiden Pools **0** Blöcke belegt sind. Sonst ist das ein
   Fehler.

Der Audio-Thread hält zu diesem Zeitpunkt selbst keinen Block: Den RX-Block hat er schon zurückgegeben,
den TX-Block beim Treiber eingereiht. Vor `i2s_stop` beendet `audio_runStream` noch die
Herzfrequenzmessung und weckt ihren Worker (Kapitel [5](05-herzfrequenz-verstehen.md)).

> **Im Gerät:** `i2s_stop` in [i2s.c](../../Development/system/coding/app/L1_services/L1_I2S/i2s.c). Der
> Kommentar dort nennt genau die Falle: „DROP alone would lose the block in DMA“. Lehnt ein Link `STOP`
> ab, etwa weil er schon im Fehlerzustand ist, endet die Folge sofort, ohne die 8 ms Wartezeit.

## 3.13 Wenn etwas schiefgeht

Jede Funktion des I²S-Moduls (`L1_I2S`) liefert eines von drei Ergebnissen: OK, Mikrofonfehler oder
Ausgabefehler. Der Fehlerwert nennt den Link, der versagt hat.

| Ergebnis | typische Ursachen | Fehlercode für die Anzeige |
|---|---|---|
| `I2S_RESULT_MICROPHONE_FAILURE` | RX-Konfiguration oder -Start abgelehnt, kein RX-Block in 20 ms, falsche Blockgröße, STOP/DROP auf RX abgelehnt, RX-Blöcke nach dem Stop noch belegt | `MICROPHONE_FAILURE` |
| `I2S_RESULT_OUTPUT_FAILURE` | TX-Konfiguration oder -Start abgelehnt, kein freier TX-Block in 20 ms, Schreibfehler, STOP/DROP auf TX abgelehnt, TX-Blöcke noch belegt | `AUDIO_OUTPUT_FAILURE` |

Was dann passiert:

1. Die Blockschleife endet beim ersten Ergebnis, das nicht OK ist.
2. `i2s_abort` löst `DROP` auf beiden Links aus, sofort, ohne `STOP` und ohne Wartezeit. Dabei können
   Blöcke belegt bleiben. Das ist hier in Ordnung, weil ohnehin ein Neustart folgt.
3. Der Audio-Thread meldet der Steuerung das Ereignis „Fehler“ mit dem Code des Links.
4. Er merkt sich den Fehler (`audio_HasFault`) und ignoriert danach jedes Start-Kommando. Das Gerät ist
   stumm, die Steuerung zeigt den Fehler an und sperrt die Eingaben; nur ein Neustart hilft (Kapitel
   [6](06-steuerung-verstehen.md)).

### Verpasste Frist

Was passiert, wenn der Thread mehr als 12 ms zurückfällt? Dann ist die TX-Warteschlange leer, wenn der DAC
den nächsten Block braucht, bzw. auf der RX-Seite gibt es keinen freien Block mehr für den DMA. Der Treiber
geht in seinen Fehlerzustand und stoppt den Strom
([zephyr_esp32_i2s_driver_357467a](../quellen.md#zephyr_esp32_i2s_driver_357467a)). Die nächste Lese- oder
Schreiboperation schlägt fehl, und die Firmware meldet einen Audiofehler mit Stummschaltung. Ein Aussetzer
wird also nie still übergangen.

### Was die Firmware nicht erkennt

Der ESP32-S3 erzeugt Bit- und Worttakt selbst. Ohne Mikrofon liefert RX deshalb trotzdem Blöcke, ohne DAC
gelingen die TX-Schreibvorgänge trotzdem. Ein fehlendes Bauteil ist für die Firmware kein Audiofehler. Ein
fehlendes Mikrofon kann Rauschen statt Nullen liefern, weil die Datenleitung GPIO6 keinen Pull-Widerstand
hat, und fällt höchstens indirekt über die Qualitätsprüfungen der Herzfrequenzmessung auf; ein fehlender
DAC fällt gar nicht auf. Der Implementierungsbericht leitet das aus der Konfiguration ab; an der Hardware
geprüft ist es nicht
([Implementierungsbericht, Abschnitt 2.7](../implementierungsbericht/02-audiopfad-i2s.md#27-fehlerabbildung)).

> **Im Gerät:** `audio_runStream` und `audio_getFaultCode` in
> [audio.c](../../Development/system/coding/app/L2_application/L2_AUDIO/audio.c); `i2s_abort` und
> `i2s_getFailedLink` in [i2s.c](../../Development/system/coding/app/L1_services/L1_I2S/i2s.c). Versagen beide
> Links gleichzeitig, meldet `i2s_getFailedLink` das Mikrofon.

## 3.14 Zusammenfassung

| Begriff | Bedeutung | Wert im Gerät |
|---|---|---|
| I²S | serielle Audioverbindung mit Bittakt, Worttakt, Daten | `i2s0` RX vom Mikrofon, `i2s1` TX zum DAC |
| Rahmen / Slot | ein Abtastwert je Kanal / Hälfte eines Rahmens | 64 Bittakte / 32 Bittakte |
| Bittakt | Takt je Bit | 1,024 MHz |
| linker Slot | einziger Slot, in dem das Mikrofon sendet (L/R auf Masse) | Monowert, an den DAC in beide Slots |
| Empfangsformat | gleicht einen Bittakt Versatz aus | `LEFT_JUSTIFIED | FRAME_CLK_INV` |
| Maske | löscht die 8 undefinierten Bits | `0xFFFFFF00` |
| Abtastrate | kleinste gemeinsame Rate der drei Bauteile | 16 kHz, Teiler 39,0625 |
| Block / Pool | 64 Rahmen / Vorrat fester Blöcke | 512 Byte / je 5 Blöcke für RX und TX |
| Vorfüllen | stille Blöcke vor dem TX-Start | 4 Blöcke |
| Transportverzögerung | n<sub>p</sub> · T<sub>B</sub> | 16 ms, konstant |
| Reserve / Verspätung | (n<sub>p</sub> − 1) · T<sub>B</sub> / Reserve − Budget | 12 ms / 9 ms |
| Gesamtlatenz Raw | Transport + Wandler + Vorausschau | ≈ 22,3 ms (Ziel < 30 ms) |
| Stop | STOP, 8 ms warten, DROP, Pools prüfen | verhindert verlorene Blöcke |
| Fehler | DROP, Ereignis „Fehler“, Neustart nötig | `MICROPHONE_FAILURE`, `AUDIO_OUTPUT_FAILURE` |

**Prüffragen zum Selbsttest**

1. Warum liest die Firmware aus jedem Rahmen nur das erste Wort? *(Der L/R-Anschluss des Mikrofons liegt
   auf Masse, es sendet nur im linken Slot; der rechte bleibt leer.)*
2. Welchen Wert liest die Firmware, wenn das Mikrofon −3 sendet und die offene Leitung `0x5A` zeigt, mit
   und ohne Maske? *(Mit Maske −768 / 256 = −3, ohne Maske −678 / 256 ≈ −2,65.)*
3. Ein Block ist bei 40 ms fertig. Bis wann muss sein TX-Block eingereiht sein, und wie spät darf der
   Thread bei 3 ms Rechenzeit anfangen? *(Bis 52 ms; Beginn spätestens bei 49 ms, also 9 ms Verspätung.)*
4. Wie viele Blöcke müsste man bei 128 Werten je Block vorfüllen, und warum scheidet diese Größe aus?
   *(3; Transport 24 ms plus Vorausschau 8 ms und Wandler ≈ 2,3 ms ergeben ≈ 34 ms, über 30 ms.)*
5. Was passiert, wenn man nur mit DROP anhält? *(Der Block im DMA bleibt auf jedem Link belegt; die Pools
   verlieren je Stop einen Block, und ein späterer Start scheitert.)*
