# 2 Grundlagen: Mikrocontroller und Echtzeitbetriebssystem

[Zur Übersicht](README.md) · zurück: [1 Grundlagen: Wie aus Schall Zahlen werden](01-grundlagen-digitales-audio.md) · weiter: [3 Vom Schall zur Zahl und zurück](03-vom-schall-zur-zahl.md)

Dieses Kapitel setzt nichts voraus. Es erklärt, woraus der Rechner des Stethoskops besteht (Prozessor,
Speicher, Peripherie) und wie ein Echtzeitbetriebssystem mehrere Aufgaben scheinbar gleichzeitig
ausführt, ohne dass das Hören je stockt. Am Ende steht eine Tabelle aller Threads der Firmware. Jeder
Abschnitt endet mit dem Bezug zum Gerät.

## 2.1 Was ein Mikrocontroller ist

Ein **Mikrocontroller** ist ein kompletter kleiner Rechner auf einem Chip: Prozessor, Arbeitsspeicher
und eine Reihe von Hardwarebausteinen, die mit der Außenwelt sprechen. Anders als ein PC hat er keinen
Bildschirm und keine Festplatte; er führt ein einziges Programm aus, die **Firmware**, und das ab dem
Einschalten bis zum Ausschalten.

Das Stethoskop nutzt einen **ESP32-S3** von Espressif, genauer das Modul ESP32-S3-WROOM-1 in der
Ausführung N16R8 auf der Entwicklungsplatine ESP32-S3-DevKitC-1
([espressif_esp32s3_wroom1_datasheet_v18](../quellen.md#espressif_esp32s3_wroom1_datasheet_v18),
[espressif_devkitc_v11](../quellen.md#espressif_devkitc_v11)). „N16R8“ steht für 16 MB Flash und 8 MB
PSRAM; was diese beiden Speicher sind, erklärt Abschnitt 2.3.

```
┌──────────────────── Modul ESP32-S3-WROOM-1 N16R8 ────────────────────┐
│  ┌─────────────────────────── ESP32-S3 ───────────────────────────┐  │
│  │ Prozessorkern (240 MHz)   internes SRAM   Peripherie:          │  │
│  │        │                       │          GPIO, ADC, I²S ×2,   │  │
│  │        └──────── Busse ────────┘          SPI, DMA, Wi-Fi      │  │
│  └──────────────┬─────────────────────────────────┬───────────────┘  │
│           Flash 16 MB                       PSRAM 8 MB (Cache)       │
└──────────────────────────────────────────────────────────────────────┘
```

## 2.2 Prozessor und Takt

Der **Prozessor** (engl. *CPU*, Central Processing Unit) arbeitet Befehle nacheinander ab. Den Schritt
gibt ein **Takt** vor: ein elektrisches Rechtecksignal, bei dessen jedem Schlag der Prozessor einen
kleinen Arbeitsschritt erledigt. Ein Schlag heißt **Taktzyklus**.

Beim Stethoskop läuft der Prozessor mit **240 MHz**, also 240 Millionen Zyklen je Sekunde. Den Takt
erzeugt eine Vervielfacherschaltung (PLL) aus einem 40-MHz-Quarz auf dem Modul
([zephyr_esp32s3_timer_clock_357467a](../quellen.md#zephyr_esp32s3_timer_clock_357467a)).

*Rechenbeispiel:* Ein Zyklus dauert 1 / 240 000 000 s ≈ 4,17 ns. Ein Audioblock von 4 ms
(Kapitel [1.6](01-grundlagen-digitales-audio.md)) entspricht 0,004 s · 240 000 000 /s = **960 000 Zyklen**.
Das Rechenbudget von 3 ms je Block sind 720 000 Zyklen.

Der ESP32-S3 hat zwei Prozessorkerne. Die Firmware nutzt **nur einen**: Zephyr läuft für das Board-Ziel
`esp32s3_devkitc/esp32s3/procpu` auf dem ersten Kern, der zweite (APP-CPU) bleibt ungenutzt
([zephyr_s3_board](../quellen.md#zephyr_s3_board)). Daraus folgt eine wichtige Tatsache für den Rest des
Kapitels: **Zu jedem Zeitpunkt läuft genau ein Stück Programm.** „Gleichzeitigkeit“ entsteht nur dadurch,
dass schnell zwischen Aufgaben gewechselt wird (Abschnitt 2.10).

> **Im Gerät:** Die Firmware misst ihre eigene Rechenzeit mit dem Zykluszähler des Prozessors
> (`k_cycle_get_32()`, 240 MHz). Gemessen wurden im Mittel 85,8 µs je Block, höchstens 398 µs
> (Messung vom 2026-12-01, Firmwarestand `f44852ca`). *Rechenbeispiel:* 85,8 µs · 240 MHz ≈ 20 600 Zyklen
> von 960 000, also rund 2,1 % der Blockzeit.
> Zum Nachschlagen: [Implementierungsbericht 8.1](../implementierungsbericht/08-ressourcen-build-verifikation.md).

## 2.3 Speicherarten: SRAM, PSRAM, Flash

Ein Mikrocontroller hat mehrere Speicher mit unterschiedlichen Eigenschaften. Drei sind hier wichtig.

| Speicher | Was er ist | Behält Inhalt ohne Strom? | Im Stethoskop |
|---|---|---|---|
| **internes SRAM** | schneller Arbeitsspeicher auf dem Chip selbst; klein | nein | Thread-Stacks, I²S-Blockpuffer, Audio- und BPM-Puffer |
| **PSRAM** | zusätzlicher Arbeitsspeicher außerhalb des internen SRAM; groß, über einen Zwischenspeicher (Cache) angebunden | nein | 8 MB: Wi-Fi-Puffer, TLS-Speicher, HTTP-Antwort |
| **Flash** | nichtflüchtiger Speicher wie ein USB-Stick; Lesen schnell, Schreiben langsam und blockweise | ja | 16 MB: das Programm, die Einstellungen, das Serverprofil |

**SRAM** heißt „statisches RAM“ (Random Access Memory, Speicher mit wahlfreiem Zugriff). **PSRAM** heißt
„pseudostatisches RAM“: ein größerer Speicher, den der Prozessor über einen Cache wie Arbeitsspeicher
benutzt; beim N16R8 ist es ein Octal-PSRAM mit 8 MB. Der **Flash** enthält das Programm; die Firmware kann einzelne Bereiche
darin beschreiben, um Einstellungen dauerhaft zu speichern.

Der Flash des Geräts ist in Bereiche (**Partitionen**) aufgeteilt:

| Adresse | Größe | Inhalt |
|---|---|---|
| 0x000000 | 14 848 KiB | Anwendung |
| 0xE80000 | 192 KiB | Einstellungen (WLAN-Zugang, Geräteregistrierung) |
| 0xF00000 | 192 KiB | Serverprofil, wird separat geschrieben und von der Firmware nur gelesen |

### Warum Stacks und DMA-Puffer im internen SRAM liegen

Zwei Gründe legen fest, was ins interne SRAM muss
([Implementierungsbericht 1.5](../implementierungsbericht/01-system-und-firmwarestruktur.md)):

1. **DMA-Puffer** (Abschnitt 2.7) muss die Hardware direkt erreichen können. Die Firmware legt deshalb
   die I²S-Blockpuffer als statische Speicherpools in das interne, DMA-fähige RAM.
2. **Stacks** (Abschnitt 2.9) dürfen nie unerreichbar werden. Während die Firmware in den Flash schreibt,
   etwa beim Speichern der WLAN-Einstellungen, ist der Cache des PSRAM abgeschaltet. Läge der Stack eines
   Threads im PSRAM, könnte dieser Thread in dieser Zeit nicht weiterlaufen. Der Kommentar in
   [prj.conf](../../Development/system/coding/app/prj.conf) nennt genau diesen Grund.

Alles Große, aber nicht Zeitkritische kommt ins PSRAM. So bleibt das knappe interne SRAM für das Audio
frei.

> **Im Gerät:** Die Anwendung benutzt keinen dynamischen Speicher (`malloc`). Jeder Puffer hat eine feste,
> beim Übersetzen bekannte Größe. Für diese Puffer ist ein Speichermangel zur Laufzeit ausgeschlossen; was
> nicht passt, scheitert schon beim Bauen. Der mbedTLS-Heap (40 000 B) und der Wi-Fi-Heap im PSRAM
> belegen dagegen zur Laufzeit Speicher und können erschöpft werden. Die Pins GPIO33 bis GPIO37 sind für das Octal-PSRAM reserviert und
> dürfen nicht anders belegt werden (Kommentar im
> [Board-Overlay](../../Development/system/coding/app/boards/esp32s3_devkitc_procpu.overlay)).

## 2.4 Peripherie: die Hardwarehelfer

**Peripherie** nennt man die Hardwareblöcke auf dem Chip, die eine Aufgabe ohne den Prozessor
erledigen: Pegel an Pins setzen und lesen, Spannungen messen, Daten seriell takten, Speicher kopieren.
Der Prozessor stellt sie über **Register** ein, das sind Speicherstellen mit Sonderbedeutung, und erhält
von ihnen Meldungen.

Welche Peripherie wo angeschlossen ist, beschreibt in Zephyr der **Devicetree**: eine Textdatei, die die
Hardware beschreibt (welcher Pin, welcher Takt, welche Einstellung). Die Firmware passt die
Standardbeschreibung der Platine mit einer **Overlay**-Datei an.

| Peripherie | Aufgabe im Stethoskop |
|---|---|
| GPIO | Taster, Dreistufenschalter, rote LED |
| ADC | Lautstärkepotentiometer |
| I²S (zwei Controller) | `i2s0` empfängt vom Mikrofon, `i2s1` sendet zum DAC |
| GDMA | kopiert die I²S-Blöcke zwischen Peripherie und Speicher |
| SPI3 | erzeugt das Signal für die RGB-Status-LED |
| Wi-Fi | Funkverbindung zum Netzwerk |

> **Im Gerät:** Die RGB-LED hängt an einer SPI-Leitung und nicht, wie im Zephyr-Treiber auch möglich, an
> einem I²S-Controller, weil beide I²S-Controller dem Audio gehören (Kommentar im Overlay). Kapitel
> [6](06-steuerung-verstehen.md) erklärt, wie die SPI-Bytes die LED-Farbe kodieren.

## 2.5 GPIO: Pins lesen und setzen

**GPIO** heißt *General Purpose Input/Output*: ein Pin, den die Firmware als Eingang (Pegel lesen) oder
als Ausgang (Pegel setzen) benutzt. Ein digitaler Pegel ist entweder **high** (nahe der
Versorgungsspannung, hier 3,3 V) oder **low** (nahe 0 V, Masse).

### Pull-up: ein definierter Ruhepegel

Ein Eingang, an dem nichts angeschlossen ist, hat keinen festen Pegel; er „schwebt“ und kann zufällig
high oder low lesen. Ein **Pull-up-Widerstand** verbindet den Pin schwach mit der Versorgungsspannung.
Solange nichts anderes am Pin zieht, liest er high. Schließt ein Taster den Pin nach Masse, gewinnt die
direkte Verbindung, und der Pin liest low.

```
     3,3 V
       │
      [R]  Pull-up
       │
GPIO16 ●────────┐
                │
              ─┴─  Taster (offen: GPIO16 = high; gedrückt: GPIO16 = low)
                │
              Masse
```

### Aktiv low

Bei dieser Schaltung bedeutet low „gedrückt“. Man nennt den Eingang deshalb **aktiv low**: Der aktive
Zustand ist der niedrige Pegel. Im Devicetree steht dafür das Flag `GPIO_ACTIVE_LOW`. Die Firmware fragt
den Pin über `gpio_pin_get_dt` ab und erhält damit den logischen Zustand: 1 heißt „aktiv“, also gedrückt.

> **Im Gerät:** Der Start/Stopp-Taster liegt an GPIO16 mit Pull-up, aktiv low; die Trägerplatine hat
> zusätzlich einen eigenen Pull-up (Overlay, `start-stop-button-gpios`). Der Code wertet `level == 1`
> als „gedrückt“ (`physicalinterface_debounceButton`,
> [physicalinterface.c](../../Development/system/coding/app/L1_services/L1_PHYSICALINTERFACE/physicalinterface.c)).
> Die rote LED an GPIO17 ist dagegen **aktiv high**: high schaltet sie ein.

## 2.6 ADC: Spannungen in Zahlen umwandeln

Ein **ADC** (*Analog-Digital-Converter*, Analog-Digital-Wandler) misst eine Spannung und liefert eine ganze
Zahl. Mit n Bit Auflösung gibt es 2ⁿ Stufen. Der ADC des Potentiometers arbeitet mit **12 Bit**, also
2¹² = 4 096 Stufen (0 bis 4 095).

Damit der Messbereich passt, kann der ADC die Eingangsspannung vorher abschwächen. Die Firmware stellt
eine **Verstärkung von 1/4** und die **interne Referenzspannung** ein (Overlay, Knoten `channel@0`). Die
Umrechnung von der Rohzahl in Millivolt übernimmt die Zephyr-Funktion `adc_raw_to_millivolts_dt`.

> **Im Gerät:** Der Schleifer des Lautstärkepotentiometers liegt an GPIO1, ADC1 Kanal 0. Die Firmware liest
> ihn alle 50 ms und rechnet die Millivolt in Prozent um. Wie aus 3 083 mV genau 100 % werden, steht mit
> Rechenbeispiel in Kapitel [6](06-steuerung-verstehen.md).

## 2.7 I²S: ein serieller Audiobus

**I²S** (*Inter-IC Sound*) ist ein Bus, über den Audiobausteine Abtastwerte austauschen. „Seriell“ heißt:
Die Bits eines Werts laufen nacheinander über eine einzige Datenleitung. Drei Leitungen gehören dazu:

| Leitung | Name | Aufgabe |
|---|---|---|
| Bittakt | BCK (auch SCK) | ein Takt je übertragenem Bit |
| Worttakt | WS (*word select*, auch LRCLK) | zeigt an, ob gerade der linke oder der rechte Kanal läuft; ein voller Wechsel ist ein Abtastrahmen |
| Daten | SD bzw. DATA | die Bits selbst, höchstwertiges Bit zuerst |

```
WS    ‾‾‾‾‾‾‾‾‾\________________________________/‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾\____
BCK   _/‾\_/‾\_/‾\_/‾\_/‾\_ … _/‾\_/‾\_/‾\_/‾\_/‾\_/‾\_ … _/‾\_/‾\_
SD     ... │ B31 │ B30 │ ... │ B0 │ B31 │ B30 │ ... │ B0 │
             ◄──── 32 Bit linker Kanal ────► ◄──── 32 Bit rechter Kanal ───►
             ◄──────────────── ein Abtastrahmen = 64 Bittakte ─────────────────►
```

Das Mikrofon INMP441 erwartet 64 Bittakte je Stereorahmen
([tdk_inmp441_datasheet_2014](../quellen.md#tdk_inmp441_datasheet_2014)).

*Rechenbeispiel:* 16 000 Rahmen je Sekunde × 64 Bit = **1 024 000 Bittakte je Sekunde (1,024 MHz)**. Ein
Bit dauert damit 1 / 1 024 000 s ≈ 0,98 µs, ein Rahmen 64 · 0,98 µs = 62,5 µs = 1 / 16 000 s.

### Wer die Takte erzeugt

Auf einem I²S-Bus erzeugt genau ein Teilnehmer die Takte, die anderen richten sich danach. Beim Stethoskop
erzeugt der **ESP32-S3 Bit- und Worttakt auf beiden Verbindungen** (Kommentar im Overlay). Das Mikrofon
schiebt seine Bits im Takt des ESP32-S3 heraus; der DAC PCM5102A leitet im PLL-Betrieb seinen internen
Takt aus dem Bittakt ab ([ti_pcm510xa_datasheet_2015](../quellen.md#ti_pcm510xa_datasheet_2015)). Der
I²S-Controller des ESP32-S3 teilt seinen Takt aus einer 160-MHz-Quelle herunter
([espressif_esp32s3_trm_v18](../quellen.md#espressif_esp32s3_trm_v18), Abschnitt 28.6).

> **Im Gerät:** `i2s0` empfängt vom Mikrofon (BCK GPIO4, WS GPIO5, SD GPIO6), `i2s1` sendet zum DAC (BCK
> GPIO40, WS GPIO41, DATA GPIO42). Weil der ESP32-S3 die Takte selbst erzeugt, liefert der Empfang auch
> dann Blöcke, wenn kein Mikrofon angeschlossen ist. Ein fehlendes Bauteil erkennt die Firmware deshalb
> nicht als Audiofehler.
> Zum Nachschlagen: [Implementierungsbericht 2.1–2.3 und 2.7](../implementierungsbericht/02-audiopfad-i2s.md).

## 2.8 DMA: Kopieren ohne den Prozessor

**DMA** (*Direct Memory Access*, direkter Speicherzugriff) ist ein Hardwareblock, der Daten zwischen
Peripherie und Speicher kopiert, während der Prozessor etwas anderes tut. Der Prozessor sagt ihm einmal:
„Kopiere die nächsten 512 Byte vom I²S-Empfänger nach Adresse X“, und wird erst gemeldet, wenn das erledigt
ist.

Ohne DMA müsste der Prozessor jeden einzelnen Wert abholen.

*Rechenbeispiel:* Je Richtung laufen 16 000 Rahmen × 2 Kanäle = 32 000 Worte je Sekunde, für Empfang und
Senden zusammen 64 000. Jedes Wort einzeln abzuholen, hieße alle ≈ 16 µs eine Unterbrechung der Arbeit.
Mit Blöcken von 64 Rahmen gibt es nur 16 000 / 64 = **250 Blöcke je Sekunde und Richtung**, einen alle 4 ms.

Ein Block ist 64 Rahmen × 2 Kanäle × 4 Byte = **512 Byte** groß. Er passt in einen einzigen
DMA-Beschreibungsblock, dessen Grenze im Zephyr-Treiber bei 4 092 Byte liegt
([zephyr_esp32_i2s_driver_357467a](../quellen.md#zephyr_esp32_i2s_driver_357467a)).

```
 Mikrofon ─I²S─► I²S-Empfänger ─DMA─► [Block 1][Block 2][Block 3] … ─► Audio-Thread
                                        RX-Pool im internen SRAM
 Audio-Thread ─► [Block][Block][Block][Block] ─DMA─► I²S-Sender ─I²S─► DAC
                  TX-Pool im internen SRAM
```

> **Im Gerät:** Jeder Pool fasst 5 Blöcke à 512 Byte = 2 560 Byte. Der ESP32-S3-I²S-Treiber braucht dafür
> den GDMA-Block, der im Overlay eingeschaltet ist. Der Audio-Thread rechnet nur auf vollen Blöcken und
> kopiert keinen Wert einzeln von der Peripherie.

## 2.9 Interrupts und ISRs

Ein **Interrupt** ist eine Meldung der Hardware an den Prozessor: „Hier ist gerade etwas passiert.“ Der
Prozessor unterbricht dann sofort, was er gerade tut, und springt in eine kleine Funktion, die
**Interrupt-Service-Routine (ISR)**. Danach macht er an der unterbrochenen Stelle weiter.

Eine ISR unterbricht jeden Thread, auch den wichtigsten. Deshalb gilt in dieser Firmware: Eine ISR tut
fast nichts. Sie stößt nur eine Arbeit an, die später in einem normalen Ausführungsfaden läuft
(Abschnitt 2.14).

> **Im Gerät:** Die Firmware richtet genau einen eigenen Interrupt ein: Jede Flanke am Taster (GPIO16,
> steigend und fallend) ruft `physicalinterface_onButtonEdge` auf. Diese Funktion enthält eine einzige
> Anweisung: Sie verschiebt die Entprellarbeit auf 30 ms später (`k_work_reschedule`). Alles andere,
> Pegel lesen, kurz oder lang entscheiden, melden, läuft danach auf der System-Work-Queue. Was die
> I²S- und DMA-Hardware meldet, verarbeitet der Zephyr-Treiber; die Anwendung sieht davon nur fertige
> Blöcke.

## 2.10 Das Echtzeitbetriebssystem und seine Threads

Ein Programm, das gleichzeitig Audio rechnen, Tasten lesen, LEDs blinken lassen und mit einem Server
sprechen soll, wird als eine einzige Schleife schnell unübersichtlich. Ein **Betriebssystem** teilt die
Arbeit stattdessen in unabhängige Ausführungsfäden auf, die **Threads**. Jeder Thread ist ein eigenes
kleines Programm mit einer Endlosschleife.

Ein **Echtzeitbetriebssystem** (engl. *RTOS*, Real-Time Operating System) ist auf vorhersagbares
Zeitverhalten ausgelegt. „Echtzeit“ heißt nicht „schnell“, sondern „rechtzeitig, vorhersagbar“. Die
Firmware nutzt das freie Echtzeitbetriebssystem **Zephyr**. Dessen Scheduler gibt den Prozessor immer dem
bereiten Thread mit der höchsten Priorität
([zephyr_kernel_services_docs](../quellen.md#zephyr_kernel_services_docs), Scheduling).

Der Teil von Zephyr, der entscheidet, welcher Thread als Nächstes läuft, heißt **Scheduler**. Ein Thread
ist zu jedem Zeitpunkt in einem von wenigen Zuständen:

| Zustand | Bedeutung |
|---|---|
| läuft | hat gerade den Prozessor (auf einem Kern: immer genau einer) |
| bereit | könnte laufen, wartet aber, weil ein wichtigerer Thread läuft |
| wartet | kann nicht laufen, bis ein Ereignis eintritt: Daten, Zeitablauf, Freigabe |

### Jeder Thread hat seinen eigenen Stack

Ein **Stack** (Stapelspeicher) ist der Speicherbereich, in dem ein Thread seine lokalen Variablen und die
Rücksprungadressen seiner Funktionsaufrufe ablegt. Weil der Scheduler einen Thread mitten in einer
Funktion anhalten und später fortsetzen kann, braucht **jeder Thread einen eigenen Stack**
([zephyr_kernel_services_docs](../quellen.md#zephyr_kernel_services_docs), Threads). Die Größe legt die
Firmware fest; ist sie zu klein, kann der Thread über das Ende hinaus in fremden Speicher schreiben.

> **Im Gerät:** Das Design verlangt, dass jeder Stack mindestens 25 % ungenutzt behält. *Rechenbeispiel:*
> Der Audio-Thread hat 2 048 Byte Stack und benutzte in der Messung vom 2026-12-01 (Stand `f44852ca`)
> höchstens 736 Byte. Frei sind (2 048 − 736) / 2 048 = 64,1 %.
> Zum Nachschlagen: [Implementierungsbericht 8.2](../implementierungsbericht/08-ressourcen-build-verifikation.md).

## 2.11 Prioritäten in Zephyr

Jeder Thread hat eine **Priorität**, eine ganze Zahl. In Zephyr gilt
([zephyr_kernel_services_docs](../quellen.md#zephyr_kernel_services_docs), Threads und Scheduling):

- **Die kleinere Zahl gewinnt.** Priorität 1 ist wichtiger als Priorität 10.
- **Negative Zahlen** bezeichnen **kooperative** Threads: Sie behalten den Prozessor, bis sie selbst warten
  oder abgeben. Kein anderer Thread verdrängt sie.
- **Zahlen ab 0** bezeichnen **präemptive** (verdrängbare) Threads: Wird ein wichtigerer Thread bereit,
  nimmt der Scheduler ihnen den Prozessor sofort weg.

```
      wichtiger ◄──────────────────────────────────────────► unwichtiger
   … −2  −1 │ 0   1   2   3   4   5   6   7   8   9   10  …
 kooperativ │ präemptiv
                ▲               ▲       ▲           ▲
              audio          control  bpm_worker  communication
```

> **Im Gerät:** Alle Threads der Anwendung sind präemptiv. Der Audio-Thread hat Priorität 1, die höchste
> unter den Anwendungsthreads. Zephyrs eigene System-Work-Queue, `main` und die Netzwerkthreads können
> darüber liegen ([Implementierungsbericht 1.4](../implementierungsbericht/01-system-und-firmwarestruktur.md)).

## 2.12 Präemption an einem Zeitstrahl

**Präemption** heißt: Der Scheduler unterbricht einen laufenden Thread, sobald ein wichtigerer bereit
wird. Der unterbrochene Thread merkt davon nichts; er läuft später genau an derselben Stelle weiter.

Ein Gedankenexperiment mit angenommenen, gerundeten Zeiten: Der Netzwerk-Thread (Priorität 10) rechnet
gerade an einem langen Verbindungsaufbau. Alle 4 ms ist ein Audioblock voll, und der Audio-Thread
(Priorität 1) wird bereit.

```
Zeit (ms)     0         1         2         3         4         5         6         7         8
              ├─────────┼─────────┼─────────┼─────────┼─────────┼─────────┼─────────┼─────────┤
Block voll    ▲                                       ▲                                       ▲
audio  (1)    █                                       █                                       █
netz   (10)    ████████████████████████████████████████ ███████████████████████████████████████ █…
               └ läuft, bis der nächste Block voll ist ┘
█ = läuft      Bei 4 ms: Netzwerk-Thread wird mitten im Befehl angehalten, Audio läuft ≈ 0,1 ms,
               danach läuft der Netzwerk-Thread an derselben Stelle weiter.
```

Im Idealfall verzögert das Netzwerk das Audio also nur um die Zeit, die der Wechsel zwischen den Threads
braucht. Umgekehrt wird das Netzwerk alle 4 ms kurz angehalten; das stört es nicht, weil es keine harte
Zeitgrenze hat.

> **Im Gerät:** Während des Hörens ruht die Netzwerkarbeit zusätzlich ganz (Netzwerk-Lease, Kapitel
> [6](06-steuerung-verstehen.md)). Der reale Fall ist der BPM-Worker (Priorität 7): Er braucht je
> Aktualisierung 4,40 ms Rechenzeit (Median, Messung vom 2026-12-02, Commit `35d49c3`), also mehr als eine
> Blockperiode. Der Audio-Thread verdrängt ihn deshalb mindestens einmal je Aktualisierung, und der Worker
> rechnet danach weiter.

## 2.13 Deadline: die Zeitgrenze

Eine **Deadline** ist der späteste Zeitpunkt, zu dem eine Arbeit fertig sein muss. Wird sie verpasst,
ist das Ergebnis wertlos oder schädlich.

Beim Audio ist die Deadline hart: Spielt der DAC einen Block ab, muss der nächste schon bereitliegen. Die
Firmware füllt vor dem Start 4 stille Blöcke in die Sendewarteschlange. Daraus folgt eine **Reserve**:

*Rechenbeispiel:* Reserve = (4 − 1) Blöcke × 4 ms = **12 ms**. So lange darf der Audio-Thread insgesamt
(Verspätung plus Rechenzeit) hinterherhängen. Bei einem Rechenbudget von 3 ms darf ein Block also bis zu
12 − 3 = 9 ms zu spät beginnen. Wird die Reserve überschritten, läuft die Sendeseite leer, der Treiber
stoppt den Stream, und die Firmware meldet einen Audiofehler mit Stummschaltung
([zephyr_esp32_i2s_driver_357467a](../quellen.md#zephyr_esp32_i2s_driver_357467a)).

| Arbeit | Zeitgrenze | Art |
|---|---|---|
| Audioblock | 3 ms Rechenbudget je 4-ms-Block, 12 ms Reserve | hart: Verpassen ist hörbar und bricht den Stream ab |
| BPM-Entscheidung | 100 ms ab Signal | weich: das Ergebnis kommt etwas später |
| Netzwerk | Sekunden | weich |

Zum Nachschlagen: [Implementierungsbericht 2.4](../implementierungsbericht/02-audiopfad-i2s.md).

## 2.14 Warten: blockierend oder nicht blockierend

Threads tauschen ständig Daten aus. Dabei gibt es zwei Arten zu warten:

- **Blockierend:** „Gib mir das nächste Element, ich warte, bis eines da ist.“ Der Thread geht in den
  Zustand *wartet* und verbraucht keine Rechenzeit. In Zephyr schreibt man das mit `K_FOREVER` (ewig) oder
  mit einer Zeitgrenze wie `K_MSEC(20)`.
- **Nicht blockierend:** „Gib mir ein Element, falls eines da ist; sonst sofort zurück.“ In Zephyr:
  `K_NO_WAIT`. Der Thread erhält dann einen Fehlercode und macht weiter.

Blockierendes Warten ist richtig, wenn ein Thread sonst nichts zu tun hat. Nicht blockierendes Warten ist
Pflicht, wenn ein Thread eine Zeitgrenze hat und nicht von einem anderen abhängen darf.

> **Im Gerät:** Der Audio-Thread wartet **ohne** Stream blockierend auf ein Kommando
> (`k_msgq_get(..., K_FOREVER)`). **Mit** laufendem Stream wartet er nur noch auf die Hardware (höchstens
> 20 ms auf einen Empfangsblock) und fragt nach jedem Block ohne Warten, ob ein Stopp vorliegt
> (`k_msgq_get(..., K_NO_WAIT)` in `audio_isStopRequested`,
> [audio.c](../../Development/system/coding/app/L2_application/L2_AUDIO/audio.c)). Ein Stopp wirkt deshalb an
> der nächsten Blockgrenze.

## 2.15 Werkzeuge zur Zusammenarbeit von Threads

Zephyr bietet mehrere Bausteine, mit denen Threads sich Daten geben und aufeinander warten
([zephyr_kernel_services_docs](../quellen.md#zephyr_kernel_services_docs)).

### Message-Queue: ein Briefkasten mit fester Fachzahl

Eine **Message-Queue** (`k_msgq`) ist eine Warteschlange mit einer festen Zahl gleich großer Fächer. Ein
Thread oder eine ISR legt eine Nachricht hinein, ein anderer Thread nimmt sie in derselben Reihenfolge
heraus. Ist die Queue voll, kann der Sender warten oder (mit `K_NO_WAIT`) einen Fehler bekommen.

```
 Sender ──put──► [ Nachricht 1 | Nachricht 2 | Nachricht 3 |  frei  ] ──get──► Empfänger
                   ältest                                    4 Fächer
```

> **Im Gerät:** `L2_CONTROL` schickt Start und Stopp über eine Queue mit 4 Fächern an den Audio-Thread
> (`audio_Commands`), ohne zu warten (`audio_postCommand`). Die Ereignis-Queue von `L2_CONTROL` hat
> 16 Fächer; Eingabeereignisse dürfen die letzten 2 nicht belegen, damit Audioberichte immer Platz finden
> (Kapitel [6](06-steuerung-verstehen.md)).

### Semaphor: ein Zähler mit Obergrenze

Ein **Semaphor** (`k_sem`) ist ein Zähler mit **Anfangswert** und **Obergrenze**. `give` erhöht den Zähler
(höchstens bis zur Grenze), `take` verringert ihn; ist er 0, wartet `take`, bis jemand `give` aufruft
([zephyr_kernel_services_docs](../quellen.md#zephyr_kernel_services_docs), Semaphores). `give` wartet nie.

*Rechenbeispiel* mit Anfangswert 0 und Obergrenze 1: Der Audio-Thread ruft dreimal `give` auf, bevor der
Worker wieder zum Zug kommt. Der Zähler steigt auf 1 und bleibt dort (0 → 1 → 1 → 1). Der Worker kehrt
einmal aus `take` zurück, der Zähler fällt auf 0, und der Worker arbeitet **alle** offenen Signale in einem
Durchgang ab. Die Signale selbst liegen an anderer Stelle (Bits und ein Datensatz, Kapitel
[5](05-herzfrequenz-verstehen.md)); das Semaphor ist nur der Wecker.

> **Im Gerät:** `K_SEM_DEFINE(audio_BpmWorkerWakeUp, 0, 1)` ist genau dieser Wecker
> ([audio.c](../../Development/system/coding/app/L2_application/L2_AUDIO/audio.c)). Die Obergrenze 1 sorgt
> dafür, dass der Audio-Thread beim Wecken nie wartet. Ein Semaphor mit größerer Grenze nutzt das Portal:
> `K_SEM_DEFINE(portal_RequestAvailable, 0, 4)` zählt bis zu 4 noch nicht abgeholte Anfragen der
> Einrichtungsseite.

### Work-Queue: Arbeitsaufträge für einen gemeinsamen Thread

Nicht jede kleine Aufgabe braucht einen eigenen Thread mit eigenem Stack. Eine **Work-Queue** ist ein
Thread, der Arbeitsaufträge (*work items*) der Reihe nach abarbeitet
([zephyr_kernel_services_docs](../quellen.md#zephyr_kernel_services_docs), Workqueue Threads). Ein Auftrag
kann auch **verzögert** sein: „Führe diese Funktion in 30 ms aus.“ Zephyr bringt eine fertige Work-Queue
mit, die **System-Work-Queue**.

> **Im Gerät:** Das gesamte Modul `L1_PHYSICALINTERFACE` läuft auf der System-Work-Queue (Stack
> 1 536 Byte, `CONFIG_SYSTEM_WORKQUEUE_STACK_SIZE` in prj.conf): Taster entprellen, Langdruck erkennen,
> Schalter alle 10 ms abfragen, Potentiometer alle 50 ms lesen, LEDs alle 20 ms neu berechnen. Das Modul
> `L1_WIFI` hat drei eigene Work-Queues für lange, blockierende Aufgaben (TLS-Handshake, Zeitabgleich,
> Stopps von Netzwerkdiensten), damit diese keine andere Arbeit aufhalten.

### Atomare Variablen: unteilbare Zugriffe

Eine **atomare Variable** (`atomic_t`) ist eine Zahl, deren Lesen, Schreiben und
Lesen-Ändern-Schreiben **unteilbar** ist: Kein anderer Thread kann sich mitten in den Zugriff drängen
([zephyr_kernel_services_docs](../quellen.md#zephyr_kernel_services_docs), Atomic Services). Niemand muss
dafür warten.

> **Im Gerät:** Lautstärke und Filterstellung gibt `L2_CONTROL` als `atomic_t` an den Audio-Thread
> (`audio_VolumePercent`, `audio_RequestedPath`). Der Audio-Thread liest beide einmal je Block mit
> `atomic_get`, ohne Sperre und ohne Warten.

## 2.16 Race Condition: wenn zwei Threads sich in die Quere kommen

Eine **Race Condition** (Wettlaufsituation) entsteht, wenn das Ergebnis davon abhängt, in welcher
Reihenfolge zwei Threads auf gemeinsame Daten zugreifen.

Ein Mini-Beispiel: Zwei Threads erhöhen denselben Zähler `zaehler = zaehler + 1`. Für den Prozessor sind
das drei Schritte: lesen, addieren, schreiben.

| Schritt | Thread A | Thread B | Zähler im Speicher |
|---|---|---|---|
| 1 | liest 41 | | 41 |
| 2 | *wird verdrängt* | liest 41 | 41 |
| 3 | | rechnet 42, schreibt 42 | 42 |
| 4 | rechnet 42, schreibt 42 | | **42** statt 43 |

Eine Erhöhung ist verloren. Der Fehler tritt nur auf, wenn die Verdrängung genau zwischen Schritt 1 und
4 fällt; er ist deshalb selten und schwer zu finden. Eine atomare Erhöhung (`atomic_inc`) schließt ihn
aus.

Dieselbe Falle gibt es auch bei „erst prüfen, dann handeln“:

> **Im Gerät:** Ein Eingabeereignis darf nur in die Ereignis-Queue von `L2_CONTROL`, solange vor dem Ablegen
> mehr als 2 Fächer frei sind. Prüfen zwei Absender gleichzeitig „3 Fächer frei?“ und legen dann beide ab,
> wäre die Reserve verletzt. Deshalb macht ein Mutex (`control_InputEventLock`) Prüfen und Ablegen zu
> einem Schritt (`control_postInputEvent`,
> [control.c](../../Development/system/coding/app/L2_application/L2_CONTROL/control.c)).

## 2.17 Sperren: Spinlock und Mutex

Wenn mehrere Werte zusammengehören, reicht eine atomare Variable nicht. Dann schützt man den Abschnitt,
der sie liest oder schreibt, mit einer **Sperre**. Nur wer die Sperre hält, darf in den Abschnitt; der
geschützte Abschnitt heißt **kritischer Abschnitt**.

| Sperre | Verhalten | Wofür die Firmware sie nutzt |
|---|---|---|
| **Spinlock** (`k_spinlock`) | Sperre für wenige Anweisungen; im geschützten Abschnitt wird nie gewartet | wenige Zuweisungen, z. B. die Kopie einer Schalterlesung oder eines Ergebnis-Slots |
| **Mutex** (`k_mutex`, von *mutual exclusion*) | Sperre, auf die ein Thread blockierend warten kann | Prüfen und Ablegen in der Ereignis-Queue als ein Schritt |

> **Im Gerät:** `control_InputLock` ist ein Spinlock. Er schützt die letzte Schalterlesung, eine Struktur aus
> drei Feldern (Stellung, Gültigkeit, Zeitstempel). Die System-Work-Queue schreibt sie, der
> `control`-Thread liest sie. Ohne Sperre könnte der Leser eine halb geschriebene Lesung sehen, etwa die
> neue Stellung mit dem alten Zeitstempel.

## 2.18 Warum ein wichtiger Thread nie auf einen unwichtigen warten darf

Angenommen, ein Thread H (hohe Priorität) braucht eine Sperre, die gerade Thread N (niedrige Priorität)
hält. H muss warten, bis N die Sperre freigibt. Das ist an sich kurz. Nun wird aber ein dritter Thread M
(mittlere Priorität) bereit. M ist wichtiger als N und verdrängt ihn. N kommt nicht dazu, die Sperre
freizugeben, und H wartet damit indirekt auf M, obwohl M unwichtiger ist als H.

```
Zeit ──────────────────────────────────────────────────────────────────►
N (niedrig)  ██[Sperre genommen]██                 ░░░░░░░░░░░░░░░█[frei]
H (hoch)                       wartet auf Sperre ……………………………………………… █████
M (mittel)                        ████████████████████████████
                                  ▲ verdrängt N; H steht, solange M rechnet
```

Diese Lage heißt **Prioritätsumkehr**: Die Prioritäten wirken plötzlich verkehrt herum. Wie lange H
wartet, hängt dann nicht mehr von H und N ab, sondern von allem, was zwischen ihnen liegt. Für einen
Thread mit harter Deadline ist das nicht vorhersagbar und damit nicht akzeptabel.

Die sicherste Abhilfe ist eine Bauregel: Der zeitkritische Thread nimmt keine Sperre, auf die er warten
müsste, und wartet nie auf einen unwichtigeren Thread.

> **Im Gerät:** Der Audio-Thread hält diese Regel ein
> ([Implementierungsbericht 1.4](../implementierungsbericht/01-system-und-firmwarestruktur.md)):
>
> | Richtung | Mittel | Wartet der Audio-Thread? |
> |---|---|---|
> | `control` → Audio: Start/Stopp | Message-Queue, Audio liest mit `K_NO_WAIT` | nein |
> | `control` → Audio: Lautstärke, Filter | `atomic_t` | nein |
> | Audio → `bpm_worker` | Ringspeicher, Sequenzsperre (Schreiber blockiert nie), Semaphor `give` | nein |
> | Audio → `control`: gestartet, gestoppt, Fehler | Message-Queue, `K_NO_WAIT`, 2 reservierte Fächer | nein |
>
> Eine kurze Sperre teilen sich die Eingabe-Handler (System-Work-Queue), der `communication`-Thread,
> der BPM-Worker (nur ohne Warten) und beim Start `main` beim Ablegen von Ereignissen für `L2_CONTROL`. Ihr Abschnitt enthält kein Warten:
> Er zählt die freien Fächer und legt ohne Warten ab. Der Audio-Thread ist daran nicht beteiligt.

## 2.19 Alle Threads der Firmware

| Thread / Work-Queue | Priorität | Stack | Aufgabe |
|---|---|---|---|
| `audio` | 1 | 2 048 B | Blockschleife im 4-ms-Takt: Empfangen, Hörpfad rechnen, Senden, Hüllkurve für die BPM-Analyse |
| `control` | 5 | 2 048 B | Zustandsautomat, Fehlerkatalog, Anzeige |
| `bpm_worker` | 7 | 2 048 B | Herzfrequenzschätzung, einmal je Sekunde |
| `communication` | 10 | 4 096 B | WLAN, Zeit, TLS-Vorbereitung, Registrierung, Zustellung |
| Work-Queue `wifi_secure_connection` | 10 | 8 192 B | TLS-Handshake mit mbedTLS |
| Work-Queue `wifi_time_synchronization` | 10 | 3 072 B | Zeitabgleich per SNTP |
| Work-Queue `wifi_service_stop` | 10 | 4 096 B | blockierende Stopps von DHCP-Server und Hotspot |
| System-Work-Queue | Zephyr-Standard | 1 536 B | gesamte `L1_PHYSICALINTERFACE`: Entprellung, Abfrage, LEDs |

(Quellen: die `#define`s in [audio.c](../../Development/system/coding/app/L2_application/L2_AUDIO/audio.c),
[control.c](../../Development/system/coding/app/L2_application/L2_CONTROL/control.c),
[communication.c](../../Development/system/coding/app/L2_application/L2_COMMUNICATION/communication.c),
[wifi.c](../../Development/system/coding/app/L1_services/L1_WIFI/wifi.c),
[wifi_secure_connection.c](../../Development/system/coding/app/L1_services/L1_WIFI/wifi_secure_connection.c),
[prj.conf](../../Development/system/coding/app/prj.conf).)

Daneben laufen Threads, die Zephyr selbst mitbringt: `main` (führt die Initialisierung aus und endet
dann), die serielle Shell (Stack 4 096 B laut prj.conf) und die Threads des Netzwerkstapels und des
Wi-Fi-Treibers.

**Warum diese Reihenfolge:** Das Hören hat eine harte Deadline, also die höchste Priorität. Die Bedienung
soll sich auch unter Analyselast sofort anfühlen, daher `control` vor dem BPM-Worker. Die BPM-Schätzung
darf sich um Millisekunden verzögern, die Netzwerkarbeit um Sekunden.

> **Im Gerät:** Beim Einschalten ruft `main()` nacheinander `control_init()` (startet `bpm_worker`,
> `audio` und `control`), `communication_init()` (startet `communication`) und
> `control_completeStartup()` auf und kehrt dann zurück
> ([main.c](../../Development/system/coding/app/common/main.c)). Ab da arbeiten nur noch die Threads der
> Tabelle. Den Ablauf einer ganzen Untersuchung erzählt Kapitel [6](06-steuerung-verstehen.md).

## 2.20 Zusammenfassung

| Begriff | Bedeutung | Wert im Gerät |
|---|---|---|
| Prozessortakt | Arbeitsschritte je Sekunde | 240 MHz, ein Kern |
| internes SRAM | schneller Arbeitsspeicher auf dem Chip | Stacks, DMA-Pools, Audiopuffer |
| PSRAM | großer externer Arbeitsspeicher | 8 MB: Wi-Fi, TLS |
| Flash | nichtflüchtiger Speicher | 16 MB: Programm, Einstellungen, Serverprofil |
| Pull-up, aktiv low | Ruhepegel high, Taster zieht nach Masse | Taster GPIO16 |
| ADC | Spannung → Zahl | 12 Bit, 4 096 Stufen |
| I²S | serieller Audiobus mit BCK, WS, Daten | BCK 1,024 MHz, Takte vom ESP32-S3 |
| DMA | Kopieren ohne Prozessor | 512-Byte-Blöcke, 250 je Sekunde und Richtung |
| ISR | kurze Reaktion auf einen Interrupt | nur `k_work_reschedule` beim Taster |
| Priorität | kleinere Zahl gewinnt; ab 0 präemptiv | audio 1, control 5, bpm_worker 7, communication 10 |
| Deadline | späteste Fertigstellung | 3 ms Budget je 4-ms-Block, 12 ms Reserve |
| Message-Queue | Briefkasten mit fester Fachzahl | 4 Fächer zum Audio, 16 zu `control` |
| Semaphor | Zähler mit Obergrenze | Weckruf des Workers, Grenze 1 |
| Work-Queue | Thread für kleine Aufträge | System-Work-Queue für Taster, Schalter, LEDs |
| atomare Variable | unteilbarer Zugriff ohne Warten | Lautstärke, Filterstellung |
| Prioritätsumkehr | Wichtiger wartet indirekt auf Mittleren | Audio-Thread wartet nie auf einen anderen Thread |

**Prüffragen zum Selbsttest**

1. Wie viele Prozessorzyklen umfasst ein Audioblock von 4 ms bei 240 MHz? *(960 000)*
2. Warum liegt kein Thread-Stack im PSRAM? *(Während eines Flash-Schreibvorgangs ist der PSRAM-Cache abgeschaltet; ein Thread mit Stack im PSRAM könnte dann nicht weiterlaufen.)*
3. Thread X hat Priorität 3, Thread Y Priorität 8. Beide sind bereit. Wer läuft? *(X, denn die kleinere Zahl gewinnt.)*
4. Ein Semaphor mit Anfangswert 0 und Obergrenze 1 erhält fünfmal `give`, bevor jemand `take` aufruft. Welchen Wert hat es? *(1)*
5. Warum darf der Audio-Thread keine Sperre nehmen, die der Kommunikations-Thread halten könnte? *(Sonst könnte er auf einen unwichtigeren Thread warten; ein dritter, mittlerer Thread könnte diesen verdrängen, und die 12-ms-Reserve wäre nicht mehr gesichert: Prioritätsumkehr.)*
