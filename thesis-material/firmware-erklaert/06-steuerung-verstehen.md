# 6 Steuerung, Bedienung und Fehler verstehen

[Zur Übersicht](README.md) · zurück: [5 Herzfrequenz verstehen](05-herzfrequenz-verstehen.md) · weiter: [7 Netzwerk, Speicher und Server](07-netzwerk-verstehen.md)

Dieses Kapitel erklärt, wie das Gerät auf Taster, Schalter und Drehregler reagiert, wie es mit zwei
Leuchten Zustände und Fehler anzeigt und wie es entscheidet, was ein Tastendruck gerade bedeutet. Es
setzt Kapitel [2](02-grundlagen-mikrocontroller-rtos.md) voraus (Thread, Message-Queue, Work-Queue,
GPIO, ADC). Zuständig sind zwei Module: `L1_PHYSICALINTERFACE` liest die Bedienelemente und steuert die
Leuchten, `L2_CONTROL` entscheidet.

## 6.1 Was ein Zustandsautomat ist

Ein **Zustandsautomat** (engl. *state machine*) beschreibt ein System durch drei Dinge:

- **Zustände:** in welcher Lage es sich gerade befindet; zu jedem Zeitpunkt genau eine.
- **Ereignisse:** was von außen passiert.
- **Übergänge:** für jede Kombination aus Zustand und Ereignis, welcher Zustand folgt und was dabei
  getan wird.

Ein Lichtschalter mit Taster ist das einfachste Beispiel:

```
          Taster gedrückt / Lampe ein
       ┌──────────────────────────────┐
       │                              ▼
   ┌───────┐                      ┌───────┐
   │  AUS  │                      │  AN   │
   └───────┘                      └───────┘
       ▲                              │
       └──────────────────────────────┘
          Taster gedrückt / Lampe aus
```

Dasselbe Ereignis „Taster gedrückt“ bewirkt je nach Zustand etwas anderes. Das ist der Kern der Idee:
**Die Bedeutung einer Eingabe hängt vom Zustand ab.** Man kann den Automaten auch als Tabelle schreiben:

| Zustand | Ereignis | neuer Zustand | Aktion |
|---|---|---|---|
| AUS | Taster gedrückt | AN | Lampe ein |
| AN | Taster gedrückt | AUS | Lampe aus |

Ein Zustandsautomat macht ein Gerät überprüfbar: Man kann jede Zeile der Tabelle einzeln testen und
sicher sein, dass kein Fall vergessen ist.

> **Im Gerät:** Den Betriebszustand des Stethoskops schreibt nur ein einziger Thread, `control`. Alle
> anderen Module melden ihm Ereignisse über seine Ereignis-Queue und führen seine Kommandos aus. So kann
> kein zweiter Thread den Zustand unbemerkt ändern.

## 6.2 Die Zustände des Stethoskops

| Zustand | Bedeutung | RGB-Anzeige |
|---|---|---|
| STARTUP | Lampentest nach dem Einschalten, mindestens 1 s | weiß dauernd, rote LED an |
| IDLE | bereit; Audio aus und stumm; Netzwerkarbeit erlaubt | grün gedimmt (20 %); bei WLAN-Aktivität violett |
| STARTING | Start an das Audio geschickt, warten auf „gestartet“ | wie in IDLE |
| LISTENING | Hören **und** Messen; jede Hörsitzung ist zugleich eine Messsitzung | cyan langsam blinkend (< 15 s), cyan dauernd (≥ 15 s) |
| STOPPING | Stopp geschickt, warten auf „gestoppt“ | cyan „atmend“ |
| ANALYSING | auf das Ergebnis der Herzfrequenzschätzung warten | cyan „atmend“ |
| SENDING | Ergebnis oder Fehlerbericht geht an den Server | blau „atmend“ |
| HALTED | ein Fehler verlangt einen Neustart; Eingaben werden verworfen | Kontextfarbe dauernd und roter Blinkcode |

```
STARTUP ──► IDLE ──kurz──► STARTING ──gestartet──► LISTENING ──kurz──► STOPPING ──gestoppt──► ANALYSING
             ▲                                                                                  │
             │                  abgebrochen (< 15 s) oder nicht sendbar                         │
             ├──────────────────────────────────────────────────────────────────────────────────┤
             │                                                                       Ergebnis   ▼
             └──────────────── Zustellergebnis ◄──────────────────────────────────── SENDING
   SENDING ──kurz (Start)──► STARTING: laufende Zustellung wird abgebrochen
   Audiofehler aus jedem Zustand ──► HALTED (stumm bis zum Neustart)
```

Die Ereignisse sind: kurzer Tastendruck, langer Tastendruck (≥ 2 s), Audio gestartet, Audio gestoppt,
Audiofehler, Rückmeldung der Netzwerkseite, Startup beendet, Fensterbericht der Herzfrequenzschätzung;
dazu die Berichte „Mindestlänge erreicht“ und „Sitzungsergebnis“ und die Abfrage des Zustellergebnisses.

### Die Ereignisschleife

Der `control`-Thread wartet mit `k_poll` gleichzeitig auf zwei Dinge: eine Nachricht in seiner
Ereignis-Queue und ein Signal des BPM-Workers. Spätestens nach 100 ms wacht er auch ohne beides auf. In
jedem Durchlauf erledigt er der Reihe nach: höchstens ein Ereignis behandeln, Eingaben prüfen, Berichte
des Workers lesen, Zustellung prüfen, laufende Kurzblitze prüfen (`control_handleWakeUp`,
[control.c](../../Development/system/coding/app/L2_application/L2_CONTROL/control.c)).

Die Ereignis-Queue hat 16 Fächer. Eingabeereignisse dürfen nur hinein, solange **mehr als 2 Fächer** frei
sind. Die letzten 2 bleiben für die Berichte des Audio-Threads reserviert: Eine Hörsitzung meldet erst
„gestartet“ und dann „gestoppt“ oder „Fehler“. Ginge einer dieser Berichte verloren, stünde der
Automat dauerhaft im falschen Zustand. Ein Tastendruck, der keinen Platz findet, wird mit „Eingabe
abgewiesen“ angezeigt.

> **Im Gerät:** Warum Prüfen und Ablegen als ein Schritt unter einem Mutex laufen, erklärt Kapitel
> [2](02-grundlagen-mikrocontroller-rtos.md) im Abschnitt über Race Conditions.

## 6.3 Eine Untersuchung von Anfang bis Ende

Der folgende Ablauf folgt dem Code. Die Uhrzeiten sind ein Beispiel; Zeitangaben aus dem Code sind
fett.

| Zeit | Was passiert | Zustand | Anzeige |
|---|---|---|---|
| 0 s | Strom ein. `main()` ruft `control_init()`: Lampentest-Ende = jetzt + **1 000 ms**; Bedienelemente einrichten; Audio prüft beide I²S-Controller und startet seine Threads; `control` startet. Danach startet `communication_init()` den Netzwerk-Thread. | STARTUP | weiß, rote LED an |
| 1,0 s | `control_completeStartup()` hat bis zum Lampentest-Ende geschlafen und meldet „Startup beendet“. Ohne gespeicherten Fehler: | IDLE | grün gedimmt |
| 1–10 s | Der Netzwerk-Thread verbindet sich mit dem WLAN. | IDLE | violett atmend, dann 3 violette Kurzblitze, dann grün |
| 20 s | Die Untersuchende wählt mit dem Schalter „BPM“ und stellt die Lautstärke ein. | IDLE | grün |
| 25,00 s | Kurzer Druck auf den Taster. Schalterstellung gültig? Ja. Sitzungsnummer + 1, Zustand STARTING, Meldung „Hören beginnt“ an den Netzwerk-Thread. `control` wartet **höchstens 5 s**, bis die Netzwerkarbeit bestätigt ruht. Dann Kommando START an den Audio-Thread. | STARTING | |
| 25,02 s | Der Audio-Thread meldet „gestartet“. | LISTENING | cyan langsam blinkend |
| 40,02 s | Nach **15 s** (240 000 Abtastwerte) meldet der BPM-Worker „Mindestlänge erreicht“. | LISTENING | cyan dauernd |
| 55,00 s | Kurzer Druck. Kommando STOP; Messende = Systemzeit in µs; Zustellfrist = Stopp + **10 s**. | STOPPING | cyan atmend |
| 55,00 s + ≤ 4 ms | Der Audio-Thread hält an der nächsten Blockgrenze an und meldet „gestoppt“. | ANALYSING | cyan atmend |
| kurz danach | Der BPM-Worker liefert das Ergebnis, z. B. gültig mit 72,35 BPM. `control_finishSession` baut die Zustellung und reicht sie beim Netzwerk-Thread ein. | SENDING | blau atmend |
| ≤ 65 s | Der Server bestätigt mit HTTP 201 oder 200. | IDLE | 3 blaue Kurzblitze (1,5 s), dann grün |

*Rechenbeispiel* zur Zustellung: Die Firmware sendet die Herzfrequenz mit einer Nachkommastelle als ganze
Zahl `heartRateScaled = (uint32_t)(BPM · 10 + 0,5)` (`control_buildDelivery`,
[control_delivery_policy.c](../../Development/system/coding/app/L2_application/L2_CONTROL/control_delivery_policy.c)).
Für 72,35 BPM: 723,5 + 0,5 = 724,0, abgeschnitten 724, also 72,4 BPM. (Ein Sitzungsergebnis ist immer ein Vielfaches von 0,05 BPM, weil es der Mittelwert von zwei 0,1-BPM-Klassen sein kann.)

Was mit dem Ergebnis passiert, hängt von zwei Fragen ab:

| Ergebnis der Sitzung | Zustellung | Anzeige |
|---|---|---|
| abgebrochen (Stopp vor 15 s) | keine | zurück nach IDLE |
| gültig | Herzfrequenz | SENDING |
| ungültig (schlechtes Signal) | Fehlerbericht ohne Zahl | Fehler `MEASUREMENT_INVALID` (cyan + 3 rot) und SENDING |

| Antwort des Netzwerk-Threads auf die Einreichung | Folge |
|---|---|
| angenommen | SENDING |
| kein WLAN eingerichtet | kein Fehler; das Ergebnis wird weder gesendet noch behalten |
| keine Registrierung, kein Serverprofil, Platz belegt, ungültig | Fehler `DELIVERY_NOT_POSSIBLE` (blau + 4 rot) |

Ein kurzer Druck in STARTING, STOPPING oder ANALYSING wird abgewiesen („beschäftigt“). Ein kurzer Druck
in SENDING startet, solange kein quittierbarer Fehler angezeigt wird, eine neue Untersuchung und bricht die
laufende Zustellung ab; das alte Ergebnis geht verloren.

Zum Nachschlagen: [Implementierungsbericht 5.1 und 5.2](../implementierungsbericht/05-steuerung-bedienung-fehler.md).

## 6.4 Kontaktprellen und Entprellung

Ein mechanischer Kontakt schließt nicht sauber. Beim Drücken federn die Kontaktflächen einige Male
zurück, bevor sie aufeinander liegen bleiben. Der Pin sieht in dieser Zeit mehrere schnelle Wechsel
zwischen high und low. Das nennt man **Kontaktprellen**. Würde die Firmware jeden Wechsel als Druck
zählen, löste ein einziger Druck Start, Stopp und wieder Start aus.

**Entprellen** heißt: Erst wenn der Pegel eine Zeit lang ruhig ist, gilt er als echt. Die Firmware nutzt
dafür **30 ms**.

### Der Taster: jede Flanke startet die Uhr neu

Der Taster liegt an GPIO16, mit Pull-up, aktiv low (Kapitel [2](02-grundlagen-mikrocontroller-rtos.md)).
Jede Flanke, steigend oder fallend, löst einen Interrupt aus. Die ISR macht nur eines: Sie verschiebt
die Entprellarbeit auf **30 ms nach dieser Flanke** (`k_work_reschedule`). Kommt vorher die nächste
Flanke, beginnt die Wartezeit von vorn. Erst 30 ms nach der **letzten** Flanke liest die Entprellarbeit
den Pegel (`physicalinterface_debounceButton`,
[physicalinterface.c](../../Development/system/coding/app/L1_services/L1_PHYSICALINTERFACE/physicalinterface.c)).

Ein Beispiel mit angenommenen Prellzeiten:

```
Zeit (ms)  0   0,4  1,1  2,0  3,5                     33,5
           │    │    │    │    │                        │
GPIO16 high┐    ┌────┐    ┌────┐
           └────┘    └────┘    └─────────────────────────────────────────  low = gedrückt
           ▲    ▲    ▲    ▲    ▲                        ▲
           Flanken: jede verschiebt die Prüfung          Prüfung: 3,5 + 30 = 33,5 ms
           auf „Flanke + 30 ms“                          Pegel low → „gedrückt“
```

*Rechenbeispiel:* Die letzte Flanke liegt bei 3,5 ms. Die Prüfung läuft bei 3,5 + 30 = **33,5 ms**, liest
„gedrückt“ und merkt sich den neuen Zustand. Die vier früheren Prüftermine (0 + 30, 0,4 + 30, …) sind
dabei jeweils verschoben worden und kamen nie zur Ausführung.

Die 30 ms stammen aus dem Designparameter P10: Der Dreistufenschalter unterbricht beim Umschalten
höchstens 21 ms lang (er öffnet erst den alten Kontakt, bevor er den neuen schließt). 30 ms überbrücken
diese Lücke sicher; der Taster nutzt dasselbe Intervall
([cross-module.md, P10](../../Development/system/design/cross-module.md)).

### Kurz oder lang?

Sobald die Entprellung „gedrückt“ erkennt, plant sie eine zweite Arbeit für **2 000 ms** später: die
Langdruckprüfung.

- Ist der Taster nach 2 s noch gedrückt, meldet sie einen **langen Druck**, sofort, noch während der
  Taster gehalten wird.
- Erkennt die Entprellung vorher „losgelassen“, bricht sie die Langdruckprüfung ab und meldet einen
  **kurzen Druck**. Ein kurzer Druck wird also beim Loslassen gemeldet.
- Nach einem langen Druck meldet das Loslassen nichts mehr.

*Rechenbeispiel:* Druck erkannt bei 33,5 ms, Langdruckprüfung geplant für 2 033,5 ms. Die Hand lässt bei
800 ms los; die letzte Prellflanke liegt bei 803 ms. Die Entprellung liest bei 833 ms „losgelassen“,
bricht die Prüfung ab und meldet „kurz“.

| Was | wann gemeldet | wirkt |
|---|---|---|
| kurzer Druck | beim Loslassen, wenn kein langer gemeldet wurde | Start, Stopp oder Quittung (Abschnitt 6.9) |
| langer Druck (≥ 2 s) | während des Haltens | nur in IDLE: WLAN-Einrichtung anfordern; in HALTED ignoriert, sonst abgewiesen |

> **Im Gerät:** Solange der Taster gedrückt ist, leuchtet die rote LED im Taster als Rückmeldung
> (`physicalinterface_renderIndication`,
> [physicalinterface_indication.c](../../Development/system/coding/app/L1_services/L1_PHYSICALINTERFACE/physicalinterface_indication.c)).
> Wird ein langer Druck angenommen, blinkt sie mit 4 Hz, solange der Taster gehalten wird. Ein Taster, der
> schon beim Einschalten gedrückt ist, gilt als Ausgangslage; sein Loslassen ist kein Druck
> (`physicalinterface_initButton`).

## 6.5 Der Dreistufenschalter: lesen durch Ziehen auf Masse

Der Schalter J8 wählt den Hörfilter: **Raw**, **Murmur** oder **BPM**. Er hat einen gemeinsamen Kontakt,
der an GPIO18 liegt, und drei Stellungen. Die Pins GPIO18, GPIO21 und GPIO38 haben je einen Pull-up auf
der Trägerplatine (R14 bis R16) und den internen Pull-up
([Overlay](../../Development/system/coding/app/boards/esp32s3_devkitc_procpu.overlay),
[cross-module.md, Pin assignment](../../Development/system/design/cross-module.md)).

```
 3,3 V ──[Pull-up]──●── GPIO18 ──────────────── C   gemeinsamer Kontakt des Schalters
 3,3 V ──[Pull-up]──●── GPIO21 ──────────────── M
 3,3 V ──[Pull-up]──●── GPIO38 ──────────────── B
                        Masse  ──────────────── R
 (Pull-ups: R14 … R16 auf der Trägerplatine und die internen Pull-ups)

 Stellung Raw:     C ── R   GPIO18 liegt an Masse
 Stellung Murmur:  C ── M   GPIO18 ist mit GPIO21 verbunden
 Stellung BPM:     C ── B   GPIO18 ist mit GPIO38 verbunden
```

Was die Pins in jeder Stellung zeigen:

| Stellung | Verbindung | GPIO18 im Ruhezustand | GPIO21 | GPIO38 |
|---|---|---|---|---|
| Raw | GPIO18 ↔ Masse | **low** | high | high |
| Murmur | GPIO18 ↔ GPIO21 | high | high | high |
| BPM | GPIO18 ↔ GPIO38 | high | high | high |

Nur Raw ist von allein erkennbar. In Murmur und BPM sind zwei Pins miteinander verbunden, die beide über
Pull-ups auf high liegen; man sieht keinen Unterschied. Deshalb erzeugt die Firmware das Prüfsignal
selbst (`physicalinterface_readSwitch`):

1. GPIO18 lesen. Ist er aktiv (low), steht der Schalter auf **Raw**. Fertig.
2. Sonst GPIO18 kurz als Ausgang auf **low** treiben.
3. **20 µs** warten, bis sich die Pegel eingeschwungen haben.
4. GPIO21 und GPIO38 lesen. Der Pin, der jetzt low ist, ist über den Schalter mit GPIO18 verbunden:
   GPIO21 low heißt **Murmur**, GPIO38 low heißt **BPM**.
5. GPIO18 wieder als Eingang schalten.

Eine Lesung ist **gültig**, wenn genau eine Stellung erkannt wird (`physicalinterface_decodeSwitch`,
[physicalinterface_input.c](../../Development/system/coding/app/L1_services/L1_PHYSICALINTERFACE/physicalinterface_input.c)).
Sind beide oder keiner von GPIO21 und GPIO38 low, ist sie ungültig; das passiert zum Beispiel, wenn der
Schalter gerade zwischen zwei Stellungen steht.

**Warum GPIO18 nur low und nie high getrieben wird:** In der Stellung Raw ist GPIO18 direkt mit Masse
verbunden. Würde die Firmware ihn high treiben, flösse ein Kurzschlussstrom vom Ausgang nach Masse. Low
gegen Masse ist dagegen harmlos.

### Abfrage und Entprellung

Ein Wechsel zwischen Murmur und BPM erzeugt keine Flanke an einem Pin (GPIO18 bleibt high), und der Schalter hat überhaupt keinen Interrupt; er wird deshalb **alle
10 ms abgefragt**. Entprellt wird zeitbasiert: Eine neue Lesung wird zur **Kandidatin**. Erst wenn alle
Lesungen **30 ms** lang dieselbe Kandidatin ergeben, gilt sie als stabil und wird gemeldet
(`physicalinterface_debounceSwitch`).

*Rechenbeispiel:* Der Schalter steht auf Raw und wird bei 103 ms auf Murmur gelegt. Die Kontaktlücke dauert
bis 125 ms.

| Abfrage bei | Lesung | Kandidatin seit | stabil? |
|---|---|---|---|
| 100 ms | Raw | (Raw ist schon stabil) | – |
| 110 ms | ungültig (Lücke) | 110 ms | nein, 0 ms |
| 120 ms | ungültig | 110 ms | nein, 10 ms |
| 130 ms | Murmur | 130 ms | nein, 0 ms |
| 140, 150 ms | Murmur | 130 ms | nein, 10 und 20 ms |
| 160 ms | Murmur | 130 ms | **ja, 30 ms → Murmur gemeldet** |

Die kurze ungültige Phase wird nie gemeldet, weil sie keine 30 ms anhält. Ohne Lücke wird ein Wechsel
nach etwa 40 ms gemeldet: bis zu 10 ms bis zur nächsten Abfrage plus 30 ms Entprellung.

> **Im Gerät:** Eine gültige Stellung geht sofort als `atomic_t` an den Audio-Thread
> (`audio_setListeningPath`). Eine ungültige Lesung ändert den Hörpfad nicht. `L2_CONTROL` meldet
> `CONTROL_INPUT_FAILURE`, wenn die Lesung beim Start ungültig ist oder während STARTING und LISTENING
> **1 s** lang ungültig bleibt (`control_startListening`, `control_checkInputs`).

## 6.6 Das Potentiometer: Spannungsteiler und ADC

Ein **Potentiometer** ist ein Widerstand mit einem verschiebbaren Abgriff, dem **Schleifer**. Liegen
seine beiden Enden an 3,3 V und an Masse, teilt der Schleifer die Spannung im Verhältnis seiner Stellung.
Das nennt man **Spannungsteiler**:

```
   3,3 V ──┐
          [ ]  R_oben
          [ ]◄──── Schleifer ──── GPIO1 (ADC1, Kanal 0)
          [ ]  R_unten
   Masse ──┘

   U_Schleifer = 3,3 V · R_unten / (R_oben + R_unten)
```

Steht der Schleifer genau in der Mitte, ist R_oben = R_unten, und am Schleifer liegen im Idealfall
3,3 V / 2 = 1,65 V. Zwischen Schleifer und GPIO1 liegen auf der Trägerplatine R13 (1 kΩ) und C8 (100 nF)
(Kommentar im Overlay).

Die Firmware liest den ADC **alle 50 ms** (12 Bit, Verstärkung 1/4, interne Referenz) und lässt Zephyr
die Rohzahl in Millivolt umrechnen. Dann rechnet sie linear in Prozent um
(`physicalinterface_volumePercentFromMillivolts`):

$$p = \frac{\min(\max(U, 0), 3083\,\text{mV}) \cdot 100}{3083\,\text{mV}}\quad\text{(ganzzahlig, Nachkommastellen abgeschnitten)}$$

**Warum 3 083 mV = 100 %:** Das ist der höchste Schleiferwert, den der ADC mit dieser Einstellung am
3,3-V-Ende des Potentiometers liest (Designparameter P10,
[cross-module.md](../../Development/system/design/cross-module.md)). Mit 3 300 mV als Bezug würde der
Regler 100 % nie erreichen.

*Rechenbeispiele:*

| Gemessen | Rechnung | Prozent |
|---|---|---|
| 0 mV | 0 · 100 / 3 083 | 0 % |
| 1 541 mV | 154 100 / 3 083 = 49,98 → abgeschnitten | **49 %** |
| 1 650 mV (Mitte, ideal) | 165 000 / 3 083 = 53,5 | 53 % |
| 3 083 mV | 308 300 / 3 083 | 100 % |
| 3 150 mV | erst auf 3 083 mV begrenzt | 100 % |

### Nicht jede Zuckung melden

Ein ADC-Wert schwankt immer etwas. Damit nicht jede Schwankung eine neue Lautstärke auslöst, meldet die
Firmware einen neuen Prozentwert nur, wenn (`physicalinterface_trackVolume`):

- er sich um **mindestens 2 Prozentpunkte** vom zuletzt gemeldeten unterscheidet, oder
- er **0 %** oder **100 %** erreicht, oder
- er die Grenze von **95 %** überschreitet oder unterschreitet, ab der die volle Verstärkung anliegt, oder
- sich der Zustand des Messwerts ändert (gültig, fehlerhaft).

*Rechenbeispiel:* Zuletzt gemeldet 49 %. Eine Lesung ergibt 50 %: Abstand 1, keine Meldung. Die nächste
ergibt 51 %: Abstand 2, Meldung. Zuletzt gemeldet 94 %, neue Lesung 95 %: Abstand nur 1, aber die
95-%-Grenze ist überschritten, also Meldung.

> **Im Gerät:** Die Prozentzahl geht als `atomic_t` an den Audio-Thread. Dort wird sie zur Verstärkung:
> bis 80 % linear p / 80, darüber in gleichen dB-Schritten bis zum Faktor 16 (+24 dB) ab 95 %. Für 53 %
> ergibt das 53 / 80 = 0,6625, also 20 · log₁₀(0,6625) ≈ −3,6 dB. Schlägt eine ADC-Lesung fehl, setzt die
> Firmware die Lautstärke auf den sicheren Wert **0 %** und meldet danach `CONTROL_INPUT_FAILURE`.
> Zum Nachschlagen: [Implementierungsbericht 3.6](../implementierungsbericht/03-hoerpfad-filter-lautstaerke-limiter.md).

## 6.7 Zwei Leuchten

### Die RGB-Status-LED

Die Statusleuchte ist eine **WS2812**, eine LED mit eingebautem Steuerchip auf dem DevKit an GPIO48. Sie
erwartet ihre Farbe als schnelle Bitfolge, in der die Länge eines High-Pulses entscheidet, ob ein Bit 0
oder 1 ist. Die Firmware erzeugt diese Pulse mit der SPI3-Datenleitung: Ein SPI-Byte bildet ein
WS2812-Bit ([Overlay](../../Development/system/coding/app/boards/esp32s3_devkitc_procpu.overlay)).

*Rechenbeispiel:* SPI-Takt 6,4 MHz → ein SPI-Bit dauert 1 / 6 400 000 s = 156,25 ns.

| WS2812-Bit | SPI-Byte | High-Zeit | Dauer gesamt |
|---|---|---|---|
| 1 | `0xF0` = 11110000 | 4 · 156,25 ns = **625 ns** | 8 · 156,25 ns = 1,25 µs |
| 0 | `0xC0` = 11000000 | 2 · 156,25 ns = **312,5 ns** | 1,25 µs |

Eine Farbe besteht aus 3 × 8 Bit in der Reihenfolge Grün, Rot, Blau; das sind 24 SPI-Bytes, also
24 · 1,25 µs = 30 µs für die Farbdaten einer Aktualisierung.

Die Helligkeit entsteht, indem die Firmware jeden Farbanteil skaliert (`physicalinterface_writeStatusLight`).
*Rechenbeispiel:* Grün mit 20 % Helligkeit in IDLE: 255 · 20 / 100 = **51** für den Grünanteil.

### Die rote LED im Taster

Die rote LED liegt an GPIO17, aktiv high, mit 330-Ω-Vorwiderstand. Sie ist der **einzige Ort für Rot**.

### Wie Farben und Muster gewählt sind

Die **Farbe** der RGB-LED zeigt den **Kontext**, die **Zahl** der roten Blinks den **Fehler**:

| Farbe | Kontext |
|---|---|
| weiß | Gerät (Start, Einstellungen) |
| grün | bereit (IDLE) |
| cyan | Audio und Messung |
| violett | WLAN |
| blau | Server und Übertragung |

Rot ist der Fehler-LED vorbehalten; die RGB-LED zeigt kein Rot, Gelb oder Orange und Grün nur für IDLE
(IEC 60601-1, Abschnitt 7.8.1, nach
[led-indication-standards.md](../../Development/system/design/FEEDBACK/led-indication-standards.md)).
Violett mischt deshalb nur wenig Rot bei (Rot 128, Blau 255).

| Muster | Zeitverlauf |
|---|---|
| dauernd | volle Helligkeit |
| gedimmt | 20 % (nur IDLE) |
| langsam blinkend | 1 s an, 1 s aus (0,5 Hz) |
| atmend | Helligkeit steigt und fällt linear, Periode 3 s |
| 3 Kurzblitze | 3 × 250 ms an, 250 ms aus (2 Hz), zusammen 1,5 s |
| roter Code N | N Blinks à 250 ms an, 250 ms aus dazwischen, nach dem letzten 2 000 ms dunkel |
| Quittung | rote LED 1 s an |
| Eingabe abgewiesen | aktuelle RGB-Helligkeit 250 ms lang halbiert |
| langer Druck angenommen | rote LED 4 Hz, solange gehalten |

0,5 Hz und 2 Hz entsprechen dem in IEC 60073 empfohlenen Paar aus langsamem und normalem Blinken im
Verhältnis 1:4 (nach led-indication-standards.md).

*Rechenbeispiel* zum Blinkcode: Eine Gruppe dauert (2N − 1) · 250 ms + 2 000 ms. Für N = 3:
5 · 250 + 2 000 = **3 250 ms**; für N = 6: 11 · 250 + 2 000 = **4 750 ms**. Mehr als 6 Blinks je Kontext
gibt es nicht (Designparameter P22, `PHYSICALINTERFACE_CODE_MAXIMUM_BLINKS`).

```
rote LED, Code 3:
█ ░ █ ░ █ ░░░░░░░░ █ ░ █ ░ █ ░░░░░░░░ …
└250┘     └─ 2000 ms dunkel ─┘
```

> **Im Gerät:** Die Leuchten rechnet eine Arbeit auf der System-Work-Queue alle **20 ms** neu, solange ein
> Muster sich bewegt, und schreibt nur, wenn sich etwas ändert. `L2_CONTROL` gibt nur einen Code vor,
> zum Beispiel `MEASUREMENT_INVALID`; Farbe, Muster und Blinkzahl stehen in einer Tabelle in
> [physicalinterface_indication.c](../../Development/system/coding/app/L1_services/L1_PHYSICALINTERFACE/physicalinterface_indication.c).

## 6.8 Der Fehlerkatalog

Alle Fehler des Geräts stehen in einem **Katalog** mit festen Codes (`feedback.h`). Jede Fehlerzeile hat
für `L2_CONTROL` drei Merkmale (`control_ErrorRows`,
[control_error_policy.c](../../Development/system/coding/app/L2_application/L2_CONTROL/control_error_policy.c)):

| Merkmal | Mögliche Werte | Bedeutung |
|---|---|---|
| **Priorität** | mittel, niedrig | entscheidet, welcher von mehreren Fehlern angezeigt wird |
| **Löschregel** | kurzer Druck, Neustart | wie der Fehler wieder verschwindet |
| **Zulassung** | sofort halten, halten, Start gesperrt, Start erlaubt | was der Fehler am Ablauf sperrt |

| Zulassung | Priorität | Löschregel | Fehler (Anzeige: Farbe + N rot) | Wirkung |
|---|---|---|---|---|
| sofort halten | mittel | Neustart | `MICROPHONE_FAILURE` (cyan 4), `AUDIO_OUTPUT_FAILURE` (cyan 5), `AUDIO_WORKER_STALL` (cyan 1) | sofort stumm, jede Eingabe gesperrt |
| halten | mittel | Neustart | `CONTROL_INPUT_FAILURE` (cyan 6) | während des Hörens zurückgestellt; nach dem Stopp gesperrt |
| halten | niedrig | Neustart | `HEART_RATE_WORKER_STALL` (cyan 2), `SETTINGS_READ_FAILURE` (weiß 1), `STARTUP_FAILURE` (weiß 2), `SETTINGS_SAVE_FAILURE` (weiß 4), `SESSION_CONTEXT_CHANGE` (weiß 5) | wie oben |
| Start gesperrt | niedrig | kurzer Druck | `MEASUREMENT_INVALID` (cyan 3), `DELIVERY_FAILURE` (blau 3), `DELIVERY_NOT_POSSIBLE` (blau 4), `RESET_UNEXPECTED` (weiß 3) | nach der Quittung wieder startbereit |
| Start erlaubt | niedrig | kurzer Druck | `SERVER_CONNECTION_FAILURE` (blau 1), `DEVICE_REGISTRATION_FAILURE` (blau 2), WLAN-Fehler (violett 1–5) | Hören weiter möglich |
| Start erlaubt | niedrig | Neustart | `WIFI_CLEANUP_FAILURE` (violett 6) | Hören möglich, Netzwerk aus bis zum Neustart |

Die WLAN-Fehler mit Löschregel „kurzer Druck“ sind `WIFI_SETTINGS_SAVE_FAILURE` (1), `SCAN_FAILURE` (2),
`JOIN_FAILURE` (3), `RECONNECT_FAILURE` (4) und `HOTSPOT_START_FAILURE` (5).

### Speichern und Anzeigen

Tritt ein Fehler auf, wird er **gespeichert** (engl. *latched*, „eingerastet“). Die gespeicherten Fehler
bilden eine Liste in der Reihenfolge ihres Auftretens; jeder Code steht höchstens einmal darin
(`control_latchError`). **Angezeigt** wird immer nur einer: der mit der höchsten Priorität, bei
Gleichstand der zuerst gespeicherte (`control_getShownError`).

## 6.9 Was ein kurzer Druck bedeutet

Bei jedem kurzen Druck entscheidet `control_decideShortPress` in dieser Reihenfolge; die erste passende
Regel gilt:

| Nr. | Bedingung | Aktion |
|---|---|---|
| 1 | ein Fehler „sofort halten“ ist gespeichert, oder ein Fehler „halten“ und die Anzeige ist nicht zurückgestellt | **ignorieren** (Gerät steht bis zum Neustart) |
| 2 | Anzeige nicht zurückgestellt und der **angezeigte** Fehler ist per kurzem Druck löschbar | **quittieren:** diesen Fehler aus der Liste entfernen, rote LED 1 s an |
| 3 | Anzeige nicht zurückgestellt und irgendein Fehler „Start gesperrt“ ist gespeichert | **abweisen** (Helligkeit kurz halbiert) |
| 4 | sonst | **normaler Ablauf:** Start oder Stopp je nach Zustand |

Eine Quittung startet nie zugleich eine Messung. Wer quittiert und dann messen will, drückt ein weiteres
Mal.

### Rechenbeispiel mit zwei gespeicherten Fehlern

Eine Untersuchung endet mit schlechtem Signal, und der Server ist nicht erreichbar.

1. Das Ergebnis ist ungültig. `control_finishSession` reicht den Fehlerbericht ein (angenommen → SENDING)
   und speichert `MEASUREMENT_INVALID`.
   Liste: [`MEASUREMENT_INVALID`]. Angezeigt: cyan + 3 rot.
2. Die Zustellung scheitert. `control_checkDelivery` geht nach IDLE und speichert `DELIVERY_FAILURE`.
   Liste: [`MEASUREMENT_INVALID`, `DELIVERY_FAILURE`]. Beide niedrig, Gleichstand → der erste wird
   angezeigt: weiterhin **cyan + 3 rot**.
3. **Druck 1:** Regel 1 greift nicht. Regel 2: angezeigt ist `MEASUREMENT_INVALID`, löschbar per Druck →
   quittieren. Liste: [`DELIVERY_FAILURE`]. Die rote LED leuchtet 1 s; danach erscheint **blau + 3 rot**.
4. **Druck innerhalb dieser 1 s:** Der nächste Fehler ist noch nicht sichtbar; die Firmware verwirft den
   Druck, damit niemand einen Fehler quittiert, den er nicht gesehen hat
   (`control_AcknowledgementFlashEnd` in `control_handleShortPress`).
5. **Druck 2** (nach der Sekunde): quittiert `DELIVERY_FAILURE`. Liste leer, Anzeige grün gedimmt.
6. **Druck 3:** Regel 4 → Start einer neuen Untersuchung.

Anders sähe es aus, wenn einer der Fehler mittlere Priorität hätte: `CONTROL_INPUT_FAILURE` (mittel)
würde vor jedem niedrigen Fehler angezeigt, auch wenn er später kam. Weil er „halten“ ist, würde Regel 1
jeden weiteren Druck ignorieren, bis das Gerät neu startet.

## 6.10 Zurückgestellte Anzeige: Fehler warten, bis das Hören vorbei ist

Während jemand hört, soll ein Fehler, der das Hören nicht betrifft, weder die Anzeige umschalten noch den
Taster umdeuten. Die Firmware **stellt** deshalb die Anzeige in den Zuständen STARTUP, STARTING,
LISTENING, STOPPING und ANALYSING **zurück** (`control_isIndicationDeferred`):

- Nur Fehler „sofort halten“, also Audiofehler, wirken sofort: stumm, HALTED, Anzeige.
- Alle anderen Fehler werden still gespeichert. Die Anzeige zeigt weiter den Messzustand, und ein kurzer
  Druck bleibt ein Stopp (Regeln 1 bis 3 gelten nur bei nicht zurückgestellter Anzeige; ein sofort haltender Fehler sperrt den Druck immer).
- Nach dem Stopp, sobald der Automat wieder in IDLE, SENDING oder HALTED ist, erscheint der Fehler.

Ein Beispiel: Während des Hörens bleibt der Schalter 1 s lang zwischen zwei Stellungen stehen.

1. `control_checkInputs` speichert `CONTROL_INPUT_FAILURE`. Die Anzeige bleibt cyan; der Hörpfad behält die
   letzte gültige Stellung; das Hören läuft weiter.
2. Die Untersuchende drückt kurz. Weil die Anzeige zurückgestellt ist, ist das ein normaler Stopp.
3. Audio meldet „gestoppt“. `control_enterAnalysing` sieht einen haltenden Fehler, **verwirft die Sitzung**
   und geht direkt von STOPPING nach HALTED.
4. Anzeige: **cyan + 6 rot**. Jeder weitere Druck wird ignoriert, bis zum Neustart.

Ein haltender Fehler, der erst in ANALYSING eintrifft, verwirft das Ergebnis ebenso
(`control_applyErrorEffects`).

## 6.11 Die Netzwerk-Lease: kein Netzwerkverkehr während des Hörens

Netzwerk und Audio teilen sich Funk, Prozessor und Speicherbus. Damit das Hören nie unter einem
TLS-Handshake (dem verschlüsselten Verbindungsaufbau) oder einem Scan nach WLAN-Netzen leidet, gilt eine einfache Abmachung zwischen `L2_CONTROL` und `L2_COMMUNICATION`, die **Lease** (Leihgabe): Das
Netzwerk darf nur arbeiten, solange `L2_CONTROL` es ihm überlässt.

```
IDLE              │ STARTING │        LISTENING        │ STOPPING/ANALYSING │ SENDING        │ IDLE
Netzwerk arbeitet │ stoppt   │ ruht (blockiert)        │ ruht               │ Zustellung     │ arbeitet
                  ▲ ≤ 5 s    ▲ Audio-Start                                  ▲ Lease mit der Einreichung zurück
```

1. **Vor jedem Audio-Start** meldet `control` „Hören beginnt“. Der Netzwerk-Thread stoppt alles in fester
   Reihenfolge: Zeitabgleich → sichere Verbindung → Scan → Verbindungsauftrag → Einrichtungsseite →
   DHCP-Server → Hotspot. Jede Stufe darf höchstens 1 s dauern. `control` wartet höchstens **5 s** auf die
   Bestätigung; kommt sie nicht, bleibt das Audio aus, und der Druck wird als abgewiesen angezeigt.
2. **Damit ein Start schnell bemerkt wird,** zerlegt der Netzwerk-Thread jedes Warten in Scheiben von
   höchstens **200 ms**; seine Helfer prüfen spätestens alle 100 ms.
3. **Während des Hörens** wartet der Netzwerk-Thread blockierend ohne Zeitgrenze. Es laufen kein
   Zeitabgleich, kein TLS, kein HTTP, keine Registrierung, kein Wiederverbinden. Die WLAN-Verbindung und
   eine gehaltene TLS-Verbindung bleiben bestehen, aber ruhen.
4. **Nach dem Stopp** reicht `control` das Ergebnis ein und gibt die Lease damit zurück. Erst jetzt
   beginnt die Zustellung.
5. **Scheitert ein Stopp,** meldet der Netzwerk-Thread `WIFI_CLEANUP_FAILURE`. Das Netzwerk bleibt bis zum
   Neustart aus, **das Audio startet trotzdem**: Ein WLAN-Fehler darf das Hören nicht verhindern.

> **Im Gerät:** Die Zahlen stehen in `CONTROL_WIFI_STOP_WAIT_MILLISECONDS` (5 000) in
> [control.c](../../Development/system/coding/app/L2_application/L2_CONTROL/control.c) und
> `COMMUNICATION_EVENT_CHECK_INTERVAL_MS` (200) in
> [communication.c](../../Development/system/coding/app/L2_application/L2_COMMUNICATION/communication.c); die
> Stoppreihenfolge ist die Tabelle `communication_WorkList`. Das Netzwerk selbst erklärt Kapitel
> [7](07-netzwerk-verstehen.md).
> Zum Nachschlagen: [Implementierungsbericht 5.3](../implementierungsbericht/05-steuerung-bedienung-fehler.md).

## 6.12 Befund: Startsperre nach einem Aufräumfehler

Die Regeln aus 6.8 und 6.9 sind einzeln sinnvoll. Zusammen ergeben sie einen Fall, den kein Test
abdeckt und der sich nur aus dem Code ableiten lässt. Er wird hier als Geschichte erzählt.

**1. Der Aufräumfehler.** Das Gerät ist in IDLE und mit dem WLAN verbunden. Die Untersuchende drückt
Start. Der Netzwerk-Thread soll seine Arbeit stoppen, aber ein Stopp scheitert. Er meldet
`WIFI_CLEANUP_FAILURE`: niedrige Priorität, Löschregel **Neustart**, Zulassung **Start erlaubt**. Das
Audio startet trotzdem, genau wie vorgesehen. Liste: [`WIFI_CLEANUP_FAILURE`].

**2. Die Messung.** Sie hört 30 s lang und drückt Stopp. Das Ergebnis ist gültig. Die Einreichung wird
angenommen, denn Registrierung und Serverprofil sind vorhanden; der Automat geht nach SENDING.

**3. Die Zustellung scheitert sofort.** Der Netzwerk-Thread behandelt jeden Versuch nach einem
Aufräumfehler als endgültig gescheitert (`communication_attemptDelivery`,
[communication.c](../../Development/system/coding/app/L2_application/L2_COMMUNICATION/communication.c)).
War die Uhrzeit des Messendes bekannt, weil vorher ein Zeitabgleich gelang, lautet das Zustellergebnis
„fehlgeschlagen“ (`communication_runDelivery`), und `control` speichert `DELIVERY_FAILURE`: niedrige Priorität, Löschregel **kurzer Druck**, Zulassung
**Start gesperrt**. Liste: [`WIFI_CLEANUP_FAILURE`, `DELIVERY_FAILURE`].

**4. Welcher Fehler wird angezeigt?** Beide haben niedrige Priorität. Bei Gleichstand gewinnt der zuerst
gespeicherte: `WIFI_CLEANUP_FAILURE`, **violett + 6 rot**.

**5. Die Untersuchende drückt, um zu quittieren.** `control_decideShortPress` prüft:

| Regel | Prüfung | Ergebnis |
|---|---|---|
| 1 | haltender Fehler gespeichert? | nein |
| 2 | angezeigter Fehler per Druck löschbar? | **nein**: `WIFI_CLEANUP_FAILURE` löscht nur ein Neustart |
| 3 | Fehler „Start gesperrt“ gespeichert? | **ja**: `DELIVERY_FAILURE` |
| → | | **abweisen** |

**6. Und jeder weitere Druck auch.** Der angezeigte Fehler ändert sich nie, also greift Regel 2 nie, und
`DELIVERY_FAILURE` kann nie quittiert werden. **Der Start bleibt bis zum Neustart gesperrt.**

Dasselbe passiert, wenn statt `DELIVERY_FAILURE` ein `MEASUREMENT_INVALID` nach einer schlechten Messung
gespeichert wird. Das widerspricht der Systemanforderung REQ-13, nach der das Hören nach WLAN-Fehlern
offline weiter möglich bleibt.

**Warum der Fall entsteht:** Regel 2 betrachtet nur den **angezeigten** Fehler, Regel 3 dagegen **alle**
gespeicherten. Ein angezeigter Fehler, den kein Druck löscht, verdeckt so einen löschbaren Fehler, der
den Start sperrt.

**Mögliche Korrekturen** aus dem Implementierungsbericht: Bei der Quittung den höchstpriorisierten
**löschbaren** Fehler wählen, oder `WIFI_CLEANUP_FAILURE` nie vor löschbaren Fehlern anzeigen.

Zum Nachschlagen: [Implementierungsbericht 5.6 und Befund B1 in 9.5](../implementierungsbericht/05-steuerung-bedienung-fehler.md).

## 6.13 Zusammenfassung

| Begriff | Bedeutung | Wert im Gerät |
|---|---|---|
| Zustandsautomat | Zustände, Ereignisse, Übergänge | 8 Zustände; nur `control` schreibt ihn |
| Ereignis-Queue | Eingang des Automaten | 16 Fächer, 2 für Audioberichte reserviert |
| Entprellung | Pegel erst nach Ruhezeit übernehmen | 30 ms nach der letzten Flanke bzw. 30 ms stabile Lesung |
| kurz / lang | beim Loslassen / nach Haltezeit | lang ≥ 2 000 ms |
| Schalterabfrage | GPIO18 lesen, sonst low treiben und GPIO21/GPIO38 lesen | alle 10 ms, Wechsel nach ≈ 40 ms |
| Potentiometer | Spannungsteiler → ADC → Prozent | 3 083 mV = 100 %, alle 50 ms, Meldung ab 2 Punkten |
| RGB-LED | Kontextfarbe | WS2812 über SPI3, 6,4 MHz, 1 Byte je Bit |
| rote LED | Fehlerzahl, Quittung | Code N: (2N − 1) · 250 ms + 2 000 ms |
| Fehlerkatalog | Priorität, Löschregel, Zulassung | angezeigt: höchste Priorität, sonst der erste |
| zurückgestellte Anzeige | Fehler erst nach dem Hören zeigen | STARTUP bis ANALYSING; Audiofehler ausgenommen |
| Netzwerk-Lease | Netzwerk ruht während des Hörens | Stopp ≤ 5 s, Scheiben ≤ 200 ms |
| Befund Startsperre | Aufräumfehler verdeckt löschbaren Fehler | Start bis Neustart gesperrt |

**Prüffragen zum Selbsttest**

1. Der Taster prellt mit Flanken bei 0, 1 und 2,5 ms und bleibt dann gedrückt. Wann erkennt die Firmware den Druck? *(Bei 2,5 + 30 = 32,5 ms.)*
2. Der Schalter steht auf Murmur. Warum muss die Firmware GPIO18 dafür aktiv auf low treiben? *(GPIO18 und GPIO21 sind verbunden und liegen beide über Pull-ups auf high; erst das Ziehen von GPIO18 auf Masse macht GPIO21 low und damit die Stellung sichtbar.)*
3. Das ADC liefert 2 000 mV. Welche Lautstärke in Prozent ergibt das? *(200 000 / 3 083 = 64,9 → 64 %.)*
4. Gespeichert sind `JOIN_FAILURE` und danach `CONTROL_INPUT_FAILURE`. Welcher wird angezeigt (das Gerät steht in HALTED), und was tut ein kurzer Druck? *(`CONTROL_INPUT_FAILURE`, weil mittlere Priorität; der Druck wird ignoriert, weil ein haltender Fehler gespeichert ist.)*
5. Warum macht das Gerät während des Hörens keinen Netzwerkverkehr? *(Damit TLS, Scans und Zustellungen dem Audio weder Rechenzeit noch Funk noch Speicherbus nehmen; das Netzwerk ruht, bis `L2_CONTROL` die Lease nach dem Stopp zurückgibt.)*
