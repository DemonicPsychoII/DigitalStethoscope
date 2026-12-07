# 1 Grundlagen: Wie aus Schall Zahlen werden

[Zur Übersicht](README.md) · weiter: [2 Grundlagen Mikrocontroller und Echtzeitbetriebssystem](02-grundlagen-mikrocontroller-rtos.md)

Dieses Kapitel setzt nichts voraus. Es erklärt die Begriffe, ohne die man die Audioverarbeitung des
Stethoskops nicht lesen kann: Schwingung, Frequenz, Abtastung, Bitbreite, Dezibel und Spektrum. Jeder
Abschnitt endet mit dem Bezug zum Gerät.

## 1.1 Schall ist eine Druckschwingung

Wenn sich die Herzklappen schließen, schwingt Gewebe kurz mit. Diese Bewegung schiebt die Luft (oder
das Gewebe) vor sich her und erzeugt kleine Druckschwankungen um den normalen Luftdruck. Ein
Stethoskop sammelt diese Schwankungen mit dem Bruststück ein.

Zwei Eigenschaften beschreiben eine einfache Schwingung:

- **Frequenz:** wie oft sie sich je Sekunde wiederholt, in Hertz (Hz). 100 Hz heißt: 100 volle
  Schwingungen je Sekunde, eine Schwingung dauert also 1/100 s = 10 ms. Allgemein gilt
  **Periodendauer T = 1 / f**.
- **Amplitude:** wie stark sie ausschlägt. Größere Amplitude hört man als lauter.

Reale Klänge sind keine einzelne Schwingung, sondern eine Mischung vieler Frequenzen. Ein Herzton
(„S1“, „S2“) ist ein kurzes Gemisch vorwiegend tiefer Frequenzen; ein Herzgeräusch („Murmur“) enthält
mehr höhere Anteile. Die Literatur, auf die sich das Design stützt, gibt für S1 und S2 einen Bereich von
etwa 50 bis 500 Hz an und für krankhafte Geräusche Anteile über 200 Hz
([roh_wearable_stethoscope_cureus_2024](../quellen.md#roh_wearable_stethoscope_cureus_2024)).

> **Im Gerät:** Fast alles, was die Firmware mit dem Signal tut, ist eine Antwort auf die Frage
> „welche Frequenzen behalte ich, welche schwäche ich ab?“ (Kapitel [4](04-filter-verstehen.md)).

## 1.2 Das Spektrum: ein Signal nach Frequenzen sortiert

Man kann jedes Signal als Summe von Sinusschwingungen verschiedener Frequenz darstellen. Trägt man auf,
wie stark jede Frequenz vertreten ist, erhält man das **Spektrum**. Ein tiefer Ton hat sein Spektrum links
(niedrige Frequenzen), ein Zischen rechts (hohe Frequenzen)
([jos_mathematics_dft_2007](../quellen.md#jos_mathematics_dft_2007)).

Das Spektrum ist das Werkzeug, mit dem man über Filter spricht: Ein Filter „formt“ das Spektrum, indem es
manche Frequenzbereiche durchlässt und andere abschwächt.

## 1.3 Abtastung: die Schwingung in Zahlen messen

Ein Mikrocontroller kann keinen stetigen Druckverlauf speichern, nur Zahlen. Deshalb misst das Mikrofon
den Druck in festen, sehr kurzen Abständen und liefert jedes Mal eine Zahl. Jede dieser Zahlen heißt
**Abtastwert** (engl. *sample*). Wie oft je Sekunde gemessen wird, ist die **Abtastrate f<sub>S</sub>**.

```
Druck  ▲      •  •                        • = ein Abtastwert
       │   •        •
       │ •            •           •  •
  ─────┼─────────────────•─────•────────►  Zeit
       │                    • •
       ◄─►  Abstand 1/f_S
```

Beim Stethoskop ist **f<sub>S</sub> = 16 000 Hz**: 16 000 Messungen je Sekunde, eine alle
1 / 16 000 s = 62,5 µs.

### Das Abtasttheorem: wie oft muss man messen?

Misst man zu selten, kann man schnelle Schwingungen nicht mehr erkennen. Das **Abtasttheorem** sagt: Ein
Signal, das nur Frequenzen unterhalb von B enthält, ist durch Abtastwerte vollständig bestimmt, wenn man
mindestens 2·B mal je Sekunde misst ([shannon_communication_noise_1949](../quellen.md#shannon_communication_noise_1949)).
Umgekehrt: Mit der Abtastrate f<sub>S</sub> lassen sich Frequenzen bis **f<sub>S</sub>/2** darstellen. Diese Grenze heißt
**Nyquist-Frequenz**.

*Rechenbeispiel:* 16 000 Hz Abtastrate → Frequenzen bis 8 000 Hz. Herztöne und Herzgeräusche liegen weit
darunter; 16 kHz reichen also mit großem Abstand.

### Was passiert, wenn man das Theorem verletzt: Aliasing

Enthält das Signal doch Anteile über f<sub>S</sub>/2, verschwinden sie nicht einfach. Sie erscheinen nach der
Abtastung als falsche, tiefere Frequenz; das nennt man **Aliasing** („Spiegelung“). Eine Schwingung mit
9 000 Hz würde bei 16 kHz Abtastrate wie eine mit 16 000 − 9 000 = 7 000 Hz aussehen
([jos_mathematics_dft_2007](../quellen.md#jos_mathematics_dft_2007), Abschnitt Aliasing).
Deshalb schwächt man vor jeder Verringerung der Abtastrate die zu hohen Frequenzen ab.

> **Im Gerät:** Das MEMS-Mikrofon enthält eigene Digitalfilter, bevor es 16 000 Werte je Sekunde
> ausgibt ([tdk_inmp441_datasheet_2014](../quellen.md#tdk_inmp441_datasheet_2014), Tabelle 1). Die Firmware selbst
> verringert die Rate einmal, bei der Herzfrequenzanalyse von 16 000 auf 100 Werte je Sekunde, und
> glättet vorher genau aus diesem Grund (Kapitel [5.3](05-herzfrequenz-verstehen.md)).

## 1.4 Bitbreite: wie fein jede Messung ist

Jeder Abtastwert ist eine ganze Zahl mit einer festen Anzahl Bits. Mit n Bits gibt es 2ⁿ mögliche Werte.
Das INMP441-Mikrofon liefert **24 Bit** je Wert, also 2²⁴ = 16 777 216 Stufen
([tdk_inmp441_datasheet_2014](../quellen.md#tdk_inmp441_datasheet_2014)).

Weil der Druck um den Ruhewert nach oben und unten schwankt, braucht man positive und negative Zahlen.
Rechner stellen sie im **Zweierkomplement** dar: Das oberste Bit ist das Vorzeichen, und der Bereich von
n Bit reicht von −2ⁿ⁻¹ bis 2ⁿ⁻¹ − 1 ([jos_mathematics_dft_2007](../quellen.md#jos_mathematics_dft_2007),
Abschnitt Two's Complement). Für 24 Bit:

| Bedeutung | Wert |
|---|---|
| größter Wert (stärkster Überdruck) | +8 388 607 = 2²³ − 1 |
| Ruhe | 0 |
| kleinster Wert (stärkster Unterdruck) | −8 388 608 = −2²³ |

Diesen größten erreichbaren Betrag nennt man **Vollaussteuerung**. Wird der Schall noch lauter, kann der
Wandler keinen größeren Wert liefern; er bleibt am Rand „kleben“. Das heißt **Übersteuerung** oder
**Clipping**: Die Spitzen der Schwingung werden abgeschnitten.

> **Im Gerät:** Die Firmware zählt Werte, die genau am Rand liegen, als übersteuert, und Werte, die genau
> 0 sind, als „still“. Zu viele davon machen eine Herzfrequenzschätzung unzuverlässig
> (Kapitel [5.6](05-herzfrequenz-verstehen.md)).

### Wie 24 Bit in ein 32-Bit-Wort passen

Prozessoren rechnen bequem mit 32-Bit-Zahlen. Der 24-Bit-Wert wird deshalb in ein 32-Bit-Wort gelegt,
**linksbündig**: Er belegt die oberen 24 Bit, die unteren 8 Bit sind 0.

```
Bit   31 ...................... 8   7 ...... 0
      [   24-Bit-Abtastwert      ] [ 00000000 ]
```

Linksbündig heißt zahlenmäßig: Der 32-Bit-Wert ist der 24-Bit-Wert mal 2⁸ = 256. Teilt man durch 256,
erhält man den 24-Bit-Wert zurück. Diese Umrechnung kommt in der Firmware oft vor.

## 1.5 Dezibel: Verhältnisse auf einer handlichen Skala

Lautstärken und Verstärkungen überspannen riesige Bereiche. Man gibt sie deshalb logarithmisch in
**Dezibel (dB)** an ([jos_mathematics_dft_2007](../quellen.md#jos_mathematics_dft_2007), Abschnitt Decibels).
Für ein Verhältnis von Amplituden (Spannungen, Abtastwerten) gilt:

$$L = 20 \cdot \log_{10}\!\left(\frac{A}{A_\text{Bezug}}\right)\ \text{dB}$$

Einige Werte, die man sich merken sollte:

| Amplitudenverhältnis | dB | Merkregel |
|---|---|---|
| 2 | +6,0 dB | doppelt so groß |
| 1/√2 ≈ 0,707 | −3,0 dB | „halbe Leistung“; so ist die Grenzfrequenz eines Filters definiert |
| 1/2 | −6,0 dB | halb so groß |
| 1/4 | −12 dB | viertel so groß |
| 1/10 | −20 dB | |
| 1/100 | −40 dB | praktisch verschwunden |
| 16 | +24,1 dB | die größte Verstärkung des Stethoskops |

Der Vorteil: Hintereinander geschaltete Verstärkungen **addieren** sich in dB, statt sich zu
multiplizieren. Zwei Stufen mit je −3 dB ergeben −6 dB.

## 1.6 Blöcke: warum man nicht jeden Wert einzeln verarbeitet

16 000 Werte je Sekunde einzeln an den Prozessor zu melden, wäre sehr aufwendig: Jede Meldung kostet
Verwaltungsaufwand. Stattdessen sammelt die Hardware eine feste Zahl von Werten in einem **Block** und
meldet erst dann. Beim Stethoskop hat ein Block **64 Werte**, das sind 64 / 16 000 Hz = **4 ms** Audio.

Der Preis dafür ist **Verzögerung (Latenz)**: Ein Wert, der am Anfang eines Blocks gemessen wurde, kann
erst verarbeitet werden, wenn der Block voll ist. Größere Blöcke sparen Rechenaufwand, kosten aber
Latenz. Kapitel [3](03-vom-schall-zur-zahl.md) rechnet diesen Kompromiss für das Gerät aus.

## 1.7 Ganzzahl oder Gleitkomma?

Ein Prozessor kann auf zwei Arten mit Zahlen rechnen:

- **Ganzzahlen (Festkomma):** exakt, aber mit festem Bereich. Wird ein Zwischenergebnis zu groß, läuft es
  über; wird es zu klein, gehen Nachkommastellen verloren.
- **Gleitkomma (`float`):** eine Zahl wird als Mantisse × 2<sup>Exponent</sup> gespeichert. Der Exponent passt sich
  der Größe an, so dass sehr große und sehr kleine Werte mit gleicher relativer Genauigkeit darstellbar
  sind. Eine `float`-Zahl (IEEE 754, 32 Bit) hat 24 Bit Genauigkeit in der Mantisse.

> **Im Gerät:** Weil `float` genau 24 Bit Mantisse hat, passt jeder 24-Bit-Abtastwert ohne
> Rundungsfehler hinein. Die Firmware rechnet alle Filter in `float`. Warum das gerade bei sehr tiefen
> Filtern wichtig ist, erklärt Kapitel [4.4](04-filter-verstehen.md).

## 1.8 Zusammenfassung

| Begriff | Bedeutung | Wert im Gerät |
|---|---|---|
| Abtastrate | Messungen je Sekunde | 16 000 Hz |
| Nyquist-Frequenz | höchste darstellbare Frequenz | 8 000 Hz |
| Bitbreite | Feinheit je Messung | 24 Bit, −8 388 608 … +8 388 607 |
| Vollaussteuerung | größter Betrag | 8 388 607 |
| Block | gemeinsam verarbeitete Werte | 64 Werte = 4 ms |
| dB | logarithmisches Maß für Verhältnisse | 20·log₁₀(Verhältnis) |
| Herztöne | Frequenzbereich nach Literatur | etwa 50–500 Hz |

**Prüffragen zum Selbsttest**

1. Wie lange dauert eine Schwingung mit 40 Hz? *(25 ms)*
2. Welche Frequenz sieht man nach Abtastung mit 16 kHz, wenn das Signal 10 kHz enthält? *(6 kHz)*
3. Um wie viel dB wird ein Signal gedämpft, wenn seine Amplitude auf 1/8 sinkt? *(≈ −18 dB)*
4. Warum braucht man ein Vorzeichen in den Abtastwerten? *(Druck schwankt um den Ruhewert nach oben und unten.)*
