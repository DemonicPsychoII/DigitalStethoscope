# 4 Filter, Lautstärke und Begrenzer verstehen

[Zur Übersicht](README.md) · zurück: [3 Vom Schall zur Zahl und zurück](03-vom-schall-zur-zahl.md) · weiter: [5 Herzfrequenz verstehen](05-herzfrequenz-verstehen.md)

Dieses Kapitel erklärt, was zwischen „Block empfangen“ und „Block senden“ mit dem Signal geschieht. Drei
Schalterstellungen wählen ein Filter, ein Potentiometer stellt die Lautstärke, und ein Begrenzer fängt
laute Spitzen ab. Das Kapitel baut die Filter von Grund auf: vom einfachsten Mittelwert bis zu den
Koeffizienten, die im Gerät stehen, und rechnet die ersten Ausgabewerte eines echten Gerätefilters von
Hand nach. Vorausgesetzt werden Spektrum, Dezibel und `float` aus Kapitel
[1](01-grundlagen-digitales-audio.md) und die Blockschleife aus Kapitel [3](03-vom-schall-zur-zahl.md).

Zum Nachschlagen: [Implementierungsbericht, Kapitel 3](../implementierungsbericht/03-hoerpfad-filter-lautstaerke-limiter.md)
und [Anhang A](../implementierungsbericht/10-anhang-nachrechnungen.md) mit den Nachrechnungsskripten.

## 4.1 Was ein Filter tut

Kapitel [1.2](01-grundlagen-digitales-audio.md) hat das **Spektrum** eingeführt: ein Signal, nach
Frequenzen sortiert. Ein **Filter** ist eine Rechenvorschrift, die jede Frequenz des Spektrums mit einem
eigenen Faktor multipliziert. Diesen Faktor über der Frequenz aufgetragen nennt man den
**Frequenzgang** (Betrag, meist in dB). 0 dB heißt „unverändert durchgelassen“, −20 dB heißt „auf ein
Zehntel abgeschwächt“.

Drei Grundformen kommen im Gerät vor:

```
 Betrag                    Betrag                     Betrag
 0 dB ──────┐              0 dB        ┌──────        0 dB      ┌──────┐
            │╲                        ╱│                       ╱│      │╲
            │ ╲                      ╱ │                      ╱ │      │ ╲
            │  ╲                    ╱  │                     ╱  │      │  ╲
      ──────┼───────► f       ─────────┼──────► f     ──────────┼──────┼────────► f
           f_g                        f_g                     f_u     f_o
   Tiefpass: lässt Tiefes       Hochpass: lässt Hohes       Bandpass: lässt das Band
   durch, schwächt Hohes        durch, schwächt Tiefes      dazwischen durch
```

| Form | lässt durch | schwächt ab | im Gerät |
|---|---|---|---|
| Tiefpass | Frequenzen unter der Grenzfrequenz | Frequenzen darüber | 1 kHz und 150 Hz |
| Hochpass | Frequenzen über der Grenzfrequenz | Frequenzen darunter | 40 Hz |
| Bandpass | ein Band zwischen zwei Grenzen | beide Seiten | Hochpass und Tiefpass hintereinander |

Zwei Zahlen beschreiben eine Kante:

- **Grenzfrequenz f<sub>g</sub>:** die Frequenz, bei der das Filter um **3 dB** abschwächt, also auf
  1/√2 ≈ 0,707 der Amplitude (Kapitel [1.5](01-grundlagen-digitales-audio.md)). Die Grenze ist kein
  harter Schnitt: Kurz davor wird schon etwas abgeschwächt, kurz danach noch etwas durchgelassen.
- **Steilheit:** wie schnell die Abschwächung jenseits der Grenze zunimmt. Man gibt sie in dB je
  **Oktave** an; eine Oktave ist eine Verdopplung der Frequenz. Die Filter des Geräts sind
  **2. Ordnung** (was das heißt, zeigt Abschnitt [4.3](#43-der-biquad-das-arbeitspferd)); weit jenseits
  der Grenze fallen sie mit **12 dB je Oktave**.

*Rechenbeispiel:* Der 40-Hz-Hochpass des Geräts schwächt bei 40 Hz um 3,0 dB ab, eine Oktave tiefer
(20 Hz) um 12,3 dB, zwei Oktaven tiefer (10 Hz) um 24,1 dB. Von 20 auf 10 Hz kommen also 11,8 dB hinzu,
nahe an den 12 dB je Oktave. Der 150-Hz-Tiefpass verhält sich spiegelbildlich: −3,0 dB bei 150 Hz,
−12,3 dB bei 300 Hz, −24,2 dB bei 600 Hz (nachgerechnet mit SciPy wie in
[Anhang A](../implementierungsbericht/10-anhang-nachrechnungen.md)).

> **Im Gerät:** Jede Schalterstellung außer Raw ist ein Bandpass aus einem Hochpass und einem Tiefpass,
> je 2. Ordnung. Die Tabellen mit den genauen Werten folgen in Abschnitt
> [4.6](#46-die-drei-stellungen-und-ihre-grenzen).

## 4.2 Erste Filter zum Anfassen

Bevor die Formeln kommen, zwei Filter, die man im Kopf rechnen kann.

### Der Mittelwert aus zwei Werten

Die einfachste Glättung: Jeder Ausgabewert ist der Mittelwert aus dem aktuellen und dem vorigen
Eingabewert ([jos_introduction_digital_filters_2007](../quellen.md#jos_introduction_digital_filters_2007),
Abschnitt „The Simplest Lowpass Filter“):

$$y[n] = \tfrac{1}{2}\,x[n] + \tfrac{1}{2}\,x[n-1].$$

Hier ist x[n] der n-te Eingabewert, y[n] der n-te Ausgabewert und x[n−1] der Wert davor.

*Rechenbeispiel:* Zwei Eingaben, je ab n = 0:

| n | 0 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|
| langsam: x | 1 | 1 | 1 | 1 | 1 |
| y | 0,5 | 1 | 1 | 1 | 1 |
| schnellstmöglich: x | 1 | −1 | 1 | −1 | 1 |
| y | 0,5 | 0 | 0 | 0 | 0 |

Das konstante Signal kommt (nach dem ersten Wert) unverändert durch. Das Signal, das bei jedem Wert das
Vorzeichen wechselt, ist die schnellste darstellbare Schwingung, die Nyquist-Frequenz f<sub>S</sub>/2
= 8 kHz; es verschwindet ganz. Dazwischen gilt für eine Sinusschwingung der Frequenz f der Faktor
|cos(π f / f<sub>S</sub>)|:

| f | 100 Hz | 1 kHz | 4 kHz | 8 kHz |
|---|---|---|---|---|
| Faktor | 0,9998 | 0,981 | 0,707 | 0 |
| in dB | 0,0 | −0,17 | −3,0 | −∞ |

Das ist ein Tiefpass mit der Grenzfrequenz 4 kHz. Er ist nett zum Verstehen, aber für das Stethoskop viel
zu flach: Seine Grenze lässt sich nicht verschieben, und er schwächt nur sanft ab.

### Der Einpol-Tiefpass: ein Filter mit Gedächtnis

Der zweite Baustein verwendet nicht den vorigen Eingabewert, sondern den **vorigen Ausgabewert**:

$$y[n] = y[n-1] + k\,\bigl(x[n] - y[n-1]\bigr).$$

In Worten: Der Ausgang rückt bei jedem Wert um den Bruchteil k näher an den Eingang heran
([jos_introduction_digital_filters_2007](../quellen.md#jos_introduction_digital_filters_2007), Abschnitte
„One-Pole“ und „Time Constant of One Pole“).

*Rechenbeispiel:* Der Eingang springt bei n = 0 von 0 auf 1. Mit k = 0,5 und mit k = 0,1, beginnend bei
y[−1] = 0:

| n | 0 | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|---|
| k = 0,5 | 0,5 | 0,75 | 0,875 | 0,9375 | 0,969 | 0,984 |
| k = 0,1 | 0,1 | 0,19 | 0,271 | 0,344 | 0,410 | 0,469 |

Der Ausgang nähert sich der 1 immer weiter, erreicht sie aber nie ganz; je kleiner k, desto langsamer und
desto stärker wird geglättet. Die Zeit, nach der er 1 − 1/e ≈ 63 % des Wegs geschafft hat, heißt
**Zeitkonstante**.

> **Im Gerät:** Genau dieses Filter, zweimal hintereinander, formt in der Herzfrequenzanalyse die
> Lautheitskurve, mit k = 1 − e<sup>−2π·5/16 000</sup> = 0,0019616 (`filter_EnvelopeCoefficient` in
> [filter_coefficients.c](../../Development/system/coding/app/L1_services/L1_FILTER/filter_coefficients.c),
> gerechnet in `filter_smoothEnvelope` in [filter.c](../../Development/system/coding/app/L1_services/L1_FILTER/filter.c)).
> Seine Zeitkonstante ist 1 / (2π · 5 Hz) = 31,8 ms. Kapitel [5](05-herzfrequenz-verstehen.md) erklärt,
> wozu.

### Vorwärts oder mit Rückkopplung: FIR und IIR

Die beiden Beispiele stehen für zwei Familien:

| | Mittelwert | Einpol-Tiefpass |
|---|---|---|
| verwendet | nur Eingabewerte | auch frühere Ausgabewerte (**Rückkopplung**) |
| Antwort auf einen einzelnen Impuls 1, 0, 0, … | 0,5, 0,5, dann 0: nach 2 Werten vorbei | k, k(1−k), k(1−k)², …: wird kleiner, endet aber nie |
| Name | **FIR** (*finite impulse response*, endliche Impulsantwort) | **IIR** (*infinite impulse response*, unendliche Impulsantwort) |

Ein IIR-Filter kommt mit wenigen Rechenschritten aus, weil die Rückkopplung die Vergangenheit
„mitschleppt“: Der Einpol-Tiefpass mit k = 0,0019616 reagiert noch nach Tausenden von Werten auf einen
Impuls, braucht dafür aber nur eine Multiplikation je Wert. Der Preis der Rückkopplung: Ist sie zu stark, schaukelt sich das Filter auf.
Darum geht es in Abschnitt [4.4](#44-pole-stabilität-und-warum-float).

> **Im Gerät:** Alle Filter des Geräts sind IIR-Filter.

## 4.3 Der Biquad: das Arbeitspferd

Ein **Biquad** (eine *Sektion 2. Ordnung*) verbindet beides: Er verwendet die letzten zwei Eingabewerte
und die letzten zwei Ausgabewerte. „2. Ordnung“ heißt genau das: Die Rückkopplung reicht zwei Werte
zurück. Die **Differenzengleichung** lautet
([jos_introduction_digital_filters_2007](../quellen.md#jos_introduction_digital_filters_2007), Abschnitt
„The BiQuad Section“):

$$y[n] = b_0\,x[n] + b_1\,x[n-1] + b_2\,x[n-2] - a_1\,y[n-1] - a_2\,y[n-2].$$

Die fünf Zahlen b<sub>0</sub>, b<sub>1</sub>, b<sub>2</sub>, a<sub>1</sub>, a<sub>2</sub> heißen **Koeffizienten**. Sie allein entscheiden, ob
der Biquad ein Tiefpass oder ein Hochpass ist und wo seine Grenze liegt. Die b-Werte gewichten die
Eingabe (vorwärts), die a-Werte die Rückkopplung.

### Transponierte Direktform II: dasselbe mit zwei Speicherzellen

Die Gleichung oben bräuchte vier gespeicherte Werte (zwei alte x, zwei alte y). Man kann sie umstellen, so
dass nur **zwei Zustandswerte** s<sub>0</sub>, s<sub>1</sub> nötig sind. Diese Form heißt **transponierte Direktform II**
(TDF-II) ([jos_introduction_digital_filters_2007](../quellen.md#jos_introduction_digital_filters_2007),
Abschnitt „Transposed Direct-Forms“):

```
y[n]  = b0·x[n] + s0                    (Ausgabe: neuer Eingang plus Vorrat)
s0    = b1·x[n] − a1·y[n] + s1          (Vorrat für den nächsten Wert)
s1    = b2·x[n] − a2·y[n]               (Vorrat für den übernächsten Wert)
```

Man kann sich s<sub>0</sub> und s<sub>1</sub> als vorbereitete Teilsummen vorstellen: Jeder Eingabewert und jeder
Ausgabewert hinterlässt seinen Beitrag für die nächsten beiden Schritte schon jetzt. Setzt man die drei
Zeilen ineinander ein, erhält man wieder die Differenzengleichung.

> **Im Gerät:** `filter_processBlock` in
> [filter.c](../../Development/system/coding/app/L1_services/L1_FILTER/filter.c) ist genau diese Form:
> `sectionOutput = b0 * value + state[0]`, dann `state[0] = b1 * value − a1 * sectionOutput + state[1]`,
> `state[1] = b2 * value − a2 * sectionOutput`. Jedes Filter hat zwei Sektionen
> (`FILTER_SECTION_COUNT 2`): Der Ausgang des Hochpasses ist der Eingang des Tiefpasses.
> `filter_clear` setzt alle Zustände auf 0; das geschieht bei jedem Start des Audiostroms.

### Von Hand gerechnet: der 150-Hz-Tiefpass

Die Koeffizienten des 150-Hz-Tiefpasses stehen in
[filter_coefficients.c](../../Development/system/coding/app/L1_services/L1_FILTER/filter_coefficients.c):

| b<sub>0</sub> | b<sub>1</sub> | b<sub>2</sub> | a<sub>1</sub> | a<sub>2</sub> |
|---|---|---|---|---|
| 0,00083253806 | 0,0016650761 | 0,00083253806 | −1,9167413 | 0,92007136 |

Als Eingang nehmen wir einen **Sprung**: x[n] = 1 für alle n ≥ 0, vorher 0. Die Zustände beginnen bei 0.

*Rechenbeispiel:*

**n = 0:**
- y[0] = b<sub>0</sub> · 1 + s<sub>0</sub> = 0,00083254 + 0 = **0,00083254**
- s<sub>0</sub> = b<sub>1</sub> − a<sub>1</sub> · y[0] + s<sub>1</sub> = 0,00166508 + 1,9167413 · 0,00083254 + 0 = 0,00166508 + 0,00159576 = 0,00326084
- s<sub>1</sub> = b<sub>2</sub> − a<sub>2</sub> · y[0] = 0,00083254 − 0,00076599 = 0,00006654

**n = 1:**
- y[1] = 0,00083254 + 0,00326084 = **0,00409337**
- s<sub>0</sub> = 0,00166508 + 1,9167413 · 0,00409337 + 0,00006654 = 0,00166508 + 0,00784594 + 0,00006654 = 0,00957756
- s<sub>1</sub> = 0,00083254 − 0,92007136 · 0,00409337 = 0,00083254 − 0,00376620 = −0,00293366

**n = 2:**
- y[2] = 0,00083254 + 0,00957756 = **0,01041010**
- s<sub>0</sub> = 0,00166508 + 1,9167413 · 0,01041010 − 0,00293366 = 0,00166508 + 0,01995346 − 0,00293366 = 0,01868488
- s<sub>1</sub> = 0,00083254 − 0,92007136 · 0,01041010 = 0,00083254 − 0,00957803 = −0,00874549

**n = 3:**
- y[3] = 0,00083254 + 0,01868488 = **0,01951742**

| n | 0 | 1 | 2 | 3 | 24 | 75 | 400 |
|---|---|---|---|---|---|---|---|
| Zeit | 0 | 62,5 µs | 125 µs | 187,5 µs | 1,5 ms | 4,7 ms | 25 ms |
| y[n] | 0,00083 | 0,00409 | 0,01041 | 0,01952 | ≥ 0,5 | 1,0433 (Maximum) | 1,0000 |

Was man daran sieht:

- **Der Ausgang folgt dem Sprung langsam.** Ein Tiefpass glättet; eine plötzliche Änderung enthält viele
  hohe Frequenzen, und die dämpft er. Erst nach 25 Werten (1,5 ms) ist die Hälfte erreicht.
- **Er schießt leicht über:** Das Maximum liegt nach 75 Werten (4,7 ms) bei 1,0433, also 4,3 % über dem
  Endwert. Das ist die Folge der Rückkopplung.
- **Er endet bei 1.** Konstante Signale (0 Hz) laufen unverändert durch. Das lässt sich direkt prüfen: Bei
  konstantem Eingang ist der Verstärkungsfaktor (b<sub>0</sub>+b<sub>1</sub>+b<sub>2</sub>) / (1+a<sub>1</sub>+a<sub>2</sub>) = 0,0033301 / 0,0033301 = 1.

Die Spalten ab n = 24 sind mit einem Python-Skript weitergerechnet, das dieselben drei Zeilen ausführt; die
ersten vier Werte stimmen mit der Rechnung in `float` (wie im Gerät) auf mindestens sechs Stellen überein.

## 4.4 Pole, Stabilität und warum float

### Pole: wie lange ein Filter nachschwingt

Beim Einpol-Tiefpass sieht man direkt, wie die Rückkopplung wirkt: Ohne neuen Eingang wird der Ausgang bei
jedem Schritt mit (1 − k) multipliziert. Diese Zahl heißt **Pol**. Allgemein gilt
([jos_introduction_digital_filters_2007](../quellen.md#jos_introduction_digital_filters_2007), Abschnitt
„Filter Stability“):

| Betrag des Pols | Verhalten ohne Eingang | Bezeichnung |
|---|---|---|
| kleiner als 1 | klingt ab | **stabil** |
| genau 1 | bleibt ewig gleich groß | Grenzfall |
| größer als 1 | wächst ohne Grenze | **instabil** |

Ein Biquad hat zwei Pole. Bei den Filtern des Geräts sind sie ein konjugiert komplexes Paar: Das Filter
schwingt nach einem Anstoß mit einer bestimmten Frequenz nach, und die Schwingung klingt bei jedem Wert um
den Faktor r ab. Dieser **Polradius** ist r = √a<sub>2</sub>. Den Winkel des Pols kann man in eine
Frequenz umrechnen; sie sagt, wie schnell das Filter nachschwingt.

| Sektion | a<sub>2</sub> | Polradius r = √a<sub>2</sub> | Abstand zu 1 | Abklingen auf 1/e | Schwingfrequenz |
|---|---|---|---|---|---|
| Hochpass 40 Hz | 0,9780305 | **0,98895** | 0,011 | 90 Werte = 5,6 ms | 28,3 Hz |
| Tiefpass 150 Hz | 0,92007136 | 0,95920 | 0,041 | 24 Werte = 1,5 ms | 106 Hz |
| Tiefpass 1 kHz | 0,57406193 | 0,75767 | 0,242 | 3,6 Werte = 0,23 ms | 726 Hz |

(Aus den Koeffizienten berechnet: Abklingzahl −1 / ln r, Frequenz aus dem Polwinkel arccos(−a<sub>1</sub> / 2r) · f<sub>S</sub> / 2π.)

Alle drei Radien sind kleiner als 1: Alle Sektionen sind **stabil**. Je tiefer die Grenzfrequenz, desto
näher liegt der Pol an 1, weil das Filter lange „zurückdenken“ muss, um eine langsame 40-Hz-Schwingung
von noch langsameren Bewegungen zu unterscheiden.

### Warum 0,989 „nah an 1“ ist

Der Hochpass hat r = 0,98895. Nach 63 Werten (knapp 4 ms) ist ein Nachschwingen erst auf die Hälfte
abgeklungen (0,98895<sup>63</sup> = 0,497). Bis 1 fehlen nur 0,011. Das hat eine Folge, die man an einem
Rechenbeispiel sieht.

*Rechenbeispiel:* Am Eingang des Hochpasses liegt ein konstanter Wert in voller Aussteuerung,
x = 8 388 607. Ein Hochpass muss daraus 0 machen. Nach dem Einschwingen gilt in der TDF-II:

| Größe | Wert |
|---|---|
| b<sub>0</sub> · x | +8 295 948,5 |
| s<sub>0</sub> | −8 295 948,5 |
| y = b<sub>0</sub> · x + s<sub>0</sub> | ≈ 0 |
| s<sub>1</sub> | +8 295 948,5 |

Der Ausgang entsteht als **kleine Differenz zweier großer Zahlen**. Die Zustände müssen Werte bis über
8 Millionen fassen und zugleich so fein rechnen, dass die Differenz, das eigentliche Nutzsignal, stimmt.
In ganzen Zahlen (Festkomma) bräuchte man dafür zusätzliche Nachkommabits im Zustand und eine Skalierung
je Sektion, damit nichts überläuft.

> **Im Gerät:** Die Firmware rechnet alle Filter in `float`. Der Exponent passt sich der Größe an; der
> Abstand zweier benachbarter `float`-Zahlen beträgt bei 8,3 Millionen nur 0,5, also einen halben Schritt
> des Mikrofons. Weil `float` 24 Bit Mantisse hat (Kapitel [1.7](01-grundlagen-digitales-audio.md)),
> passt zudem jeder Eingabewert exakt hinein: `audio_processChunk` in
> [audio_processing.c](../../Development/system/coding/app/L2_application/L2_AUDIO/audio_processing.c) teilt
> den linksbündigen Wert durch 256 (`AUDIO_SAMPLE_STEP`) und wandelt ihn in `float`; alle Filter,
> Lautstärke und Begrenzer rechnen danach in 24-Bit-Einheiten. Der 40-Hz-Hochpass ist die kritischste
> Sektion, weil sein Pol am nächsten an 1 liegt.

## 4.5 Butterworth und woher die Koeffizienten kommen

### Butterworth: maximal flach

Es gibt viele Biquads mit derselben Grenzfrequenz. Sie unterscheiden sich darin, wie der Übergang
aussieht: mit einem kleinen Buckel vor der Grenze, oder ohne. Ein **Butterworth-Filter** hat keinen
Buckel. Sein Frequenzgang ist im Durchlassbereich **maximal flach**: so flach, wie es bei dieser Ordnung
überhaupt geht, und fällt dann gleichmäßig ab
([scipy_signal_butter_1180](../quellen.md#scipy_signal_butter_1180);
[jos_introduction_digital_filters_2007](../quellen.md#jos_introduction_digital_filters_2007), Abschnitt
„Butterworth Lowpass Design“). Für das analoge Vorbild n-ter Ordnung gilt (ebd., Abschnitt „Butterworth
Lowpass Poles and Zeros“, dort mit f<sub>g</sub> auf 1 normiert)

$$|H(f)|^2 = \frac{1}{1 + (f/f_g)^{2n}}.$$

*Rechenbeispiel* für n = 2 (Tiefpass):

| f / f<sub>g</sub> | 0,5 | 1 | 2 | 4 |
|---|---|---|---|---|
| 1 + (f/f<sub>g</sub>)<sup>4</sup> | 1,0625 | 2 | 17 | 257 |
| Dämpfung 10 · log<sub>10</sub>(…) | −0,26 dB | −3,0 dB | −12,3 dB | −24,1 dB |

Bei der Grenze ist die Leistung halbiert (−3 dB), eine Oktave darüber sind es −12,3 dB; weiter außen
fällt die Kurve mit den 12 dB je Oktave aus Abschnitt [4.1](#41-was-ein-filter-tut). Für einen Hochpass vertauscht man f und f<sub>g</sub>.
Butterworth ist eine gute Wahl, wenn man keinen Bereich bevorzugt anheben will: Kein Band wird lauter als
0 dB.

### Vom analogen Vorbild zur Rechenvorschrift: die bilineare Transformation

Butterworth-Filter sind ursprünglich als analoge Schaltungen beschrieben. Die **bilineare
Transformation** übersetzt ein analoges Filter in einen digitalen Biquad
([jos_introduction_digital_filters_2007](../quellen.md#jos_introduction_digital_filters_2007), Abschnitt
„Bilinear Transformation“). Intuitiv: Sie bildet die unendlich lange analoge Frequenzachse auf den
endlichen Bereich 0 bis f<sub>S</sub>/2 ab. Tiefe Frequenzen bleiben fast, wo sie sind; hohe werden immer
stärker zusammengedrückt. Dieses Zusammendrücken heißt **Frequenzverzerrung** (*frequency warping*,
ebd., Abschnitt „Frequency Warping“).

*Rechenbeispiel:* Ohne Gegenmaßnahme landet eine analoge Kante bei f<sub>a</sub> digital bei
f<sub>d</sub> = (f<sub>S</sub>/π) · arctan(π f<sub>a</sub> / f<sub>S</sub>). Eine 150-Hz-Kante landet bei 149,96 Hz, kaum
verschoben; eine 1-kHz-Kante bei 987,4 Hz, schon 1,3 % daneben. Deshalb verschiebt man die analoge Kante
vorher passend (**Vorverzerrung**, *prewarping*), so dass sie nach der Transformation genau bei der
gewünschten Frequenz liegt ([w3c_audio_eq_cookbook_2021](../quellen.md#w3c_audio_eq_cookbook_2021)).

### Die Kochbuchformeln

Für Biquads 2. Ordnung ist das Ergebnis dieser Schritte in geschlossenen Formeln zusammengefasst, dem
*Audio EQ Cookbook* ([w3c_audio_eq_cookbook_2021](../quellen.md#w3c_audio_eq_cookbook_2021)). Die
**Güte Q** steuert, wie ausgeprägt der Übergang ist; Q = 1/√2 ≈ 0,7071 ergibt genau den Butterworth-Fall.

$$\omega_0 = 2\pi \frac{f_0}{f_S}, \qquad \alpha = \frac{\sin \omega_0}{2Q}$$

| | Tiefpass | Hochpass |
|---|---|---|
| b<sub>0</sub> | (1 − cos ω<sub>0</sub>) / 2 | (1 + cos ω<sub>0</sub>) / 2 |
| b<sub>1</sub> | 1 − cos ω<sub>0</sub> | −(1 + cos ω<sub>0</sub>) |
| b<sub>2</sub> | (1 − cos ω<sub>0</sub>) / 2 | (1 + cos ω<sub>0</sub>) / 2 |
| a<sub>0</sub>, a<sub>1</sub>, a<sub>2</sub> | 1 + α, −2 cos ω<sub>0</sub>, 1 − α | wie Tiefpass |

Am Ende teilt man alle Werte durch a<sub>0</sub>, damit vor y[n] eine 1 steht.

*Rechenbeispiel:* der 150-Hz-Tiefpass bei f<sub>S</sub> = 16 000 Hz.

| Schritt | Rechnung | Ergebnis |
|---|---|---|
| ω<sub>0</sub> | 2π · 150 / 16 000 | 0,0589049 |
| cos ω<sub>0</sub> | | 0,9982656 |
| sin ω<sub>0</sub> | | 0,0588708 |
| α | 0,0588708 / (2 · 0,7071068) | 0,0416279 |
| a<sub>0</sub> | 1 + 0,0416279 | 1,0416279 |
| b<sub>0</sub> | (1 − 0,9982656) / 2 / 1,0416279 = 0,0008672 / 1,0416279 | **0,00083254** |
| b<sub>1</sub> | 2 · b<sub>0</sub> | **0,0016651** |
| b<sub>2</sub> | = b<sub>0</sub> | **0,00083254** |
| a<sub>1</sub> | −2 · 0,9982656 / 1,0416279 | **−1,9167412** |
| a<sub>2</sub> | (1 − 0,0416279) / 1,0416279 | **0,9200714** |

Das sind die Werte aus [filter_coefficients.c](../../Development/system/coding/app/L1_services/L1_FILTER/filter_coefficients.c)
(dort a<sub>1</sub> = −1,9167413, a<sub>2</sub> = 0,92007136 als gerundete `float`-Literale). Auffällig ist, wie klein
b<sub>0</sub> ist: Der Tiefpass lässt einen neuen Wert nur zu 0,08 % direkt durch; den Rest liefert die
Rückkopplung aus der Vergangenheit. Das passt zur langsamen Sprungantwort in Abschnitt
[4.3](#43-der-biquad-das-arbeitspferd).

### Generator statt Handarbeit

Niemand tippt diese Zahlen ab. Ein Python-Skript erzeugt die C-Datei:

```
parameters.md (Designdokument)                generate_filter_coefficients.py                filter_coefficients.c
 P08: "Murmur: 2nd-order Butterworth   ──►    liest P08 per regulärem Ausdruck,   ──►        5 float-Literale je Sektion,
       high-pass 40 Hz and low-pass 1 kHz"    rechnet scipy.signal.butter(2, …)              "do not edit"
                                              prüft: Ordnung = 2, Hüllkurvenkoeffizient
```

[generate_filter_coefficients.py](../../Development/system/coding/tools/generate_filter_coefficients.py) ruft
`scipy.signal.butter(2, f, btype, fs=16000, output="sos")`
([scipy_signal_butter_1180](../quellen.md#scipy_signal_butter_1180)) und schreibt jede Zahl in der kürzesten
Dezimaldarstellung, die denselben `float` ergibt. Es bricht ab, wenn eine Kante nicht 2. Ordnung ist, und
prüft, dass der im Designdokument genannte Hüllkurvenkoeffizient zum berechneten passt. Mit `--check`
vergleicht es die erzeugte Datei mit der eingecheckten; die statische CI-Stufe scheitert bei einem
Unterschied. Für 2. Ordnung liefern SciPy und die Kochbuchformeln mit Q = 1/√2 dieselben Koeffizienten
([Anhang A](../implementierungsbericht/10-anhang-nachrechnungen.md)).

## 4.6 Die drei Stellungen und ihre Grenzen

Der Dreistufenschalter wählt, was man hört:

| Stellung | Filter | gedacht für |
|---|---|---|
| **Raw** | kein Bandfilter | alles, was das Mikrofon liefert |
| **Murmur** | Hochpass 40 Hz, dann Tiefpass 1 kHz | Herztöne und Herzgeräusche (*murmur*, engl. Herzgeräusch) |
| **BPM** | Hochpass 40 Hz, dann Tiefpass 150 Hz | nur die tiefen Herztöne; zugleich Eingang der Herzfrequenzanalyse |

Woher kommen die drei Grenzen? Das Muster ist immer dasselbe: Die Grenze liegt so, dass der gewünschte
Inhalt kaum etwas verliert, und der unerwünschte möglichst viel.

**40 Hz Hochpass.** Die Herztöne S1 und S2 liegen zwischen etwa 50 und 500 Hz
([roh_wearable_stethoscope_cureus_2024](../quellen.md#roh_wearable_stethoscope_cureus_2024), Tabelle 1). Bei
50 Hz nimmt die 40-Hz-Kante nur 1,5 dB weg; darunter fällt das Signal mit 12 dB je Oktave, bei 10 Hz um
24 dB. Was dort liegt, ist kein Herzton: Körperbewegung, Druck beim Atmen und Gleichanteil.

**1 kHz Tiefpass (Murmur).** Krankhafte Herzgeräusche reichen über 200 Hz hinaus
([roh_wearable_stethoscope_cureus_2024](../quellen.md#roh_wearable_stethoscope_cureus_2024), Tabelle 2); das
Geräusch eines offenen Ductus arteriosus hat sein Spektralmaximum bei 786 Hz
([noponen_murmur_bmcpediatrics_2007](../quellen.md#noponen_murmur_bmcpediatrics_2007), Abbildung 6). Eine
Kante 2. Ordnung beginnt schon unterhalb der Grenze zu dämpfen. Deshalb sitzt die Grenze oberhalb des
Nutzbands: Bei 786 Hz nimmt die 1-kHz-Kante 1,4 dB weg, eine 800-Hz-Kante nähme 2,9 dB. Rauschen darüber
fällt bei 2 kHz um 13 dB, bei 4 kHz um 28 dB.

**150 Hz Tiefpass (BPM).** Er behält den lautesten, tiefen Anteil von S1 und S2 und dämpft Geräusche über
200 Hz, bei 300 Hz um 12 dB. Herzgeräusche füllen oft die Zeit zwischen den Herztönen. Ohne sie bleibt die
Lautheitskurve zwischen den Schlägen niedrig, und die Analyse findet den Schlagabstand leichter (Kapitel
[5](05-herzfrequenz-verstehen.md)).

### Der Frequenzgang beider Bandfilter

(Betrag in dB, nachgerechnet mit SciPy aus denselben Koeffizienten,
[Anhang A](../implementierungsbericht/10-anhang-nachrechnungen.md).)

| f / Hz | 10 | 20 | 40 | 50 | 100 | 150 | 200 | 300 | 400 | 786 | 1 000 | 2 000 | 4 000 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Murmur | −24,1 | −12,3 | −3,0 | −1,5 | −0,1 | 0,0 | 0,0 | 0,0 | −0,1 | −1,4 | −3,0 | −13,0 | −28,1 |
| BPM | −24,1 | −12,3 | −3,0 | −1,5 | −0,9 | −3,0 | −6,2 | −12,3 | −17,2 | −28,9 | −33,2 | −45,9 | −61,2 |

Zwei Beobachtungen:

- **Keine Zelle ist größer als 0 dB.** Kein Filter hebt ein Band an. Ein Bandfilter lässt also in keinem
  Band mehr Rauschen durch als Raw, und die Lautstärke allein bestimmt, wie laut es wird.
- **Beim BPM-Filter überlappen sich die Kanten.** 40 Hz und 150 Hz liegen nur knapp zwei Oktaven
  auseinander; deshalb ist auch in der Mitte (100 Hz) schon 0,9 dB weg. Beim Murmur-Filter liegen die
  Kanten gut vier Oktaven auseinander (40 Hz · 2⁴ = 640 Hz), und die Mitte ist flach.

> **Im Gerät:** Die Abnahmeprüfung REQ-03 spielt Töne von 100 Hz, 400 Hz und 2 kHz ein
> ([system-requirements.md](../../Development/system/requirements/system-requirements.md#req-03)). Laut
> Tabelle behält Murmur 100 und 400 Hz und dämpft 2 kHz um 13 dB; BPM behält 100 Hz und dämpft 400 Hz um
> 17 dB und 2 kHz um 46 dB.

## 4.7 Warum 2. Ordnung und nicht 4.?

Eine Kante 4. Ordnung fällt mit 24 statt 12 dB je Oktave, trennt also schärfer. Warum dann nicht? Weil
eine steilere Kante länger nachschwingt und tiefe Anteile stärker verzögert. Zwei Begriffe dazu:

- **Überschwingen:** um wie viel die Sprungantwort über ihren Endwert hinausschießt (Abschnitt
  [4.3](#43-der-biquad-das-arbeitspferd): 4,3 % beim 150-Hz-Tiefpass).
- **Gruppenlaufzeit:** wie lange ein Anteil einer bestimmten Frequenz durch das Filter braucht.

| Größe | 2. Ordnung | 4. Ordnung |
|---|---|---|
| Überschwingen der Sprungantwort, Tiefpass 150 Hz | 4,3 % | 10,8 % |
| Gruppenlaufzeit bei 60 Hz, Hochpass 40 Hz | 3,0 ms | 6,0 ms |

(Nachgerechnet mit `scipy.signal.butter`, f<sub>S</sub> = 16 kHz,
[Anhang A](../implementierungsbericht/10-anhang-nachrechnungen.md).)

Herztöne sind kurze Schallereignisse. Flache Kanten halten ihre Einsätze für das Ohr scharf und ihre Lage
in der Lautheitskurve genau. Dazu kommt ein Vorteil im Code: Bei genau einer Sektion je Kante verarbeitet
eine einzige Routine jeden Filter, und der Generator kann jede Kante gleich behandeln.

## 4.8 Alle Pfade laufen immer, und die Überblendung

### Warum alle Filter immer rechnen

Man könnte meinen, es reiche, nur das gewählte Filter zu rechnen. Die Firmware rechnet aber in jedem Block
**alle Pfade**: Raw, Murmur und BPM. Der Grund liegt in Abschnitt
[4.4](#44-pole-stabilität-und-warum-float): Ein Filter mit Polradius 0,989 braucht einige Millisekunden, um
einzuschwingen. Würde man es erst beim Umschalten mit Zustand 0 starten, begänne es mit einem
Einschwingvorgang, hörbar als Knacks. Weil alle Filter ständig mitlaufen, ist der neue Pfad beim
Umschalten schon eingeschwungen.

Ein zweiter Grund: Das BPM-Filter liefert immer das Eingangssignal der Herzfrequenzanalyse, egal welche
Stellung man hört. Die Analyse greift dieses Signal **vor** der Lautstärke ab; Schalter und Lautstärke
haben keinen Einfluss auf die Messung.

```
                        ┌─────────────── Raw ──────────────────────────┐
 24-Bit-Wert ─► float ──┼── Murmur-Filter (HP 40 Hz, TP 1 kHz) ────────┼─► Wahl/Überblendung ─► × Lautstärke ─► Begrenzer ─► runden ─► DAC
                        └── BPM-Filter  (HP 40 Hz, TP 150 Hz) ─┬───────┘
                                                               └──► Herzfrequenzanalyse (Kapitel 5)
```

### Überblendung über 320 Werte

Auch wenn beide Pfade eingeschwungen sind, unterscheiden sich ihre Werte. Ein harter Wechsel von einem
Wert zum anderen wäre ein Sprung und damit ein Knacks. Die Firmware blendet deshalb **linear** über
N = 320 Werte über, das sind 320 / 16 000 Hz = 20 ms oder 5 Blöcke:

$$y[k] = g_k \cdot x_\text{neu}[k] + (1 - g_k) \cdot x_\text{alt}[k], \qquad g_k = \frac{k}{320},\quad k = 1 \ldots 320.$$

*Rechenbeispiel:* Umschalten von Raw auf Murmur. Für die Rechnung nehmen wir an, Raw liefert gerade
konstant 1 000 und Murmur konstant 800 (in 24-Bit-Einheiten):

| k | Zeit seit Umschalten | g<sub>k</sub> | y = g · 800 + (1 − g) · 1 000 |
|---|---|---|---|
| 1 | 0,0625 ms | 0,003125 | 999,4 |
| 80 | 5 ms | 0,25 | 950 |
| 160 | 10 ms | 0,5 | 900 |
| 240 | 15 ms | 0,75 | 850 |
| 320 | 20 ms | 1 | 800 |

Statt eines Sprungs um 200 gibt es eine Rampe von 0,625 je Wert.

Eine lineare Blende hält den Pegel, wenn beide Signale fast gleich sind. Das ist hier der Fall: Beide Pfade
filtern dasselbe Mikrofonsignal und liefern im gemeinsamen Band fast dasselbe.

Was passiert, wenn man während einer Blende wieder umschaltet? Die laufende Blende endet sofort, und die
neue beginnt bei dem Pfad, der gerade eingeblendet wurde. Neue Stellungen kommen frühestens 30 ms nach der
vorigen an, weil die Schaltereingänge entprellt werden (Kapitel [6](06-steuerung-verstehen.md)); eine
Blende von 20 ms ist dann normalerweise schon vorbei.

> **Im Gerät:** `audio_processListeningBlock` und `audio_processChunk` in
> [audio_processing.c](../../Development/system/coding/app/L2_application/L2_AUDIO/audio_processing.c), mit
> `AUDIO_CROSSFADE_SAMPLES (320U)` aus `audio_processing.h`. Eine neue Stellung setzt
> `fadingOutPath = selectedPath`, `selectedPath = requestedPath` und den Blendenzähler auf 0; der Zähler wird
> vor der Rechnung erhöht, so dass der erste Wert schon g = 1/320 bekommt.

## 4.9 Lautstärke

### Die Kennlinie

Das Potentiometer liefert eine Stellung p von 0 bis 100 %. Daraus macht die Firmware einen
Verstärkungsfaktor g in drei Bereichen:

| Bereich | Faktor g(p) | in dB |
|---|---|---|
| 0 ≤ p ≤ 80 % | p / 80 | −∞ (stumm) bis 0 dB |
| 80 % < p < 95 % | 16<sup>(p − 80) / 15</sup>, als Tabelle `audio_BoostGains` | 0 bis +24 dB, 1,61 dB je Prozentpunkt |
| 95 ≤ p ≤ 100 % | 16 | +24,08 dB |

*Rechenbeispiel:*

| p | Rechnung | g | in dB |
|---|---|---|---|
| 40 % | 40 / 80 | 0,5 | −6,0 dB |
| 80 % | 80 / 80 | 1,0 | 0 dB |
| 90 % | 16<sup>10/15</sup> = 16<sup>2/3</sup> | 6,35 | +16,05 dB |
| 95 % | 16<sup>15/15</sup> | 16 | +24,08 dB |

Warum so? Der untere Bereich ist linear: Bei 0 % ist g = 0, echt stumm. Bis 80 % wird das Signal nur
abgeschwächt; bei 80 % kommt es unverändert durch. Der obere Bereich ist für leise Herztöne reserviert und
steigt in **gleichen Dezibelschritten**: Jeder Prozentpunkt bringt 20 · log<sub>10</sub>(16) / 15 = 1,61 dB mehr,
also jedes Mal denselben Faktor 16<sup>1/15</sup> ≈ 1,203. Das Maximum liegt schon
bei 95 %, weil das Potentiometer die 100 % nicht immer erreicht.

> **Im Gerät:** `audio_getListeningGain` in
> [audio_processing.c](../../Development/system/coding/app/L2_application/L2_AUDIO/audio_processing.c), mit
> `AUDIO_UNITY_GAIN_PERCENT (80U)` aus derselben Datei und `VOLUME_MAXIMUM_GAIN_PERCENT (95U)` aus `common/volume.h`. Die
> Tabelle `audio_BoostGains` enthält die 15 Werte für 81 bis 95 %, zum Beispiel 6,349604208 für 90 %.
> Bevor die Steuerung den ersten Wert liefert, gilt 0 % (`AUDIO_SAFE_VOLUME_PERCENT` in `audio.c`).

### Die Rampe über einen Block

Die Steuerung meldet eine neue Lautstärke, und der Audio-Thread liest sie einmal je Block. Würde er den
neuen Faktor sofort auf den ganzen Block anwenden, entstünde an der Blockgrenze ein Amplitudensprung. Dreht
man am Potentiometer, folgen solche Sprünge alle 4 ms aufeinander; man hört sie als Knistern oder
„Reißverschluss“-Geräusch (engl. *zipper noise*). Die Anforderung REQ-04 verlangt ausdrücklich „no
crackling“ über den ganzen Drehbereich
([system-requirements.md](../../Development/system/requirements/system-requirements.md#req-04)).

Die Firmware verteilt die Änderung deshalb linear über die 64 Werte des Blocks:

$$g_i = g_\text{alt} + (g_\text{neu} - g_\text{alt}) \cdot \frac{i+1}{64}, \qquad i = 0 \ldots 63.$$

*Rechenbeispiel:* Sprung von 80 % (g = 1) auf 90 % (g = 6,3496) zwischen zwei Blöcken.

| i | 0 | 1 | 31 | 63 |
|---|---|---|---|---|
| g<sub>i</sub> | 1,0836 | 1,1672 | 3,6748 | 6,3496 |

Je Wert steigt der Faktor um 0,0836. Statt eines Sprungs auf das 6,3-Fache gibt es 64 kleine Schritte von
je rund 8 % der Ausgangsverstärkung. Der letzte Wert des Blocks hat genau den neuen Faktor, der nächste Block
beginnt dort. Ausnahme: Der allererste Block nach dem Start beginnt direkt mit dem angeforderten Faktor
(`hasAppliedListeningGain`).

## 4.10 Der Begrenzer mit Vorausschau

### Die Geschichte: ein Klopfen auf das Bruststück

Die Untersuchende hört einen leisen Herzton und dreht die Lautstärke auf 95 %, also das 16-Fache. Die
folgenden Pegel sind zur Veranschaulichung angenommen, nicht gemessen: Der Herzton
hat im Mikrofon eine Spitze von 12 500 Einheiten, nach der Verstärkung 200 000, gut hörbar und weit unter
der Vollaussteuerung von 8 388 607. Dann stößt sie mit dem Finger gegen das Bruststück. Das Mikrofon misst
kurz 1 000 000 Einheiten; mal 16 sind das **16 000 000**, fast doppelt so viel, wie der DAC darstellen
kann.

Ohne Gegenmaßnahme würden diese Werte am Rand abgeschnitten (Clipping, Kapitel
[1.4](01-grundlagen-digitales-audio.md)): ein harter, verzerrter Knall direkt im Ohr. Der **Begrenzer**
(*Limiter*) verhindert das. Er senkt die Verstärkung so weit, dass die Spitze genau an eine Decke passt,
und er tut das **schon bevor** die Spitze gespielt wird.

### Wie man in die Zukunft sieht

Der Trick ist eine Verzögerung um einen Block. Der Begrenzer berechnet den aktuellen Block, gibt aber den
**vorigen** aus. Er kennt also beim Ausgeben eines Blocks schon den nächsten.

**Parameter (P09):**

| Größe | Wert |
|---|---|
| Decke C | 85 % der Vollaussteuerung: 0,85 · 2²³ = 7 130 316,8 |
| Vorausschau | 1 Block = 64 Werte = 4 ms |
| Release-Faktor je Block r | e<sup>−4 ms / 150 ms</sup> = 0,973686 |

**Ablauf je Block b:**

1. Den aktuellen Block mit Filter, Blende und Lautstärke berechnen und seine Spitze P<sub>b</sub> = max |x| bestimmen.
2. **Hüllkurve:** E<sub>b</sub> = max(P<sub>b</sub>, P<sub>b−1</sub>, r · E<sub>b−1</sub>). Sie enthält die kommende Spitze, die
   Spitze des Blocks, der gleich spielt, und den langsam abklingenden alten Wert.
3. **Zielverstärkung:** G<sub>b</sub> = C / E<sub>b</sub>, falls E<sub>b</sub> > C, sonst 1.
4. **Den vorigen Block ausgeben**, mit einer Verstärkung, die linear von G<sub>b−1</sub> nach G<sub>b</sub> läuft
   (wie die Lautstärkerampe).
5. Den aktuellen Block in die Verzögerung legen.

### Rechenbeispiel über drei Blöcke

*Rechenbeispiel:* Vorher spielen ruhige Blöcke mit Spitze 200 000; E = 200 000, G = 1.

| Block | P<sub>b</sub> (berechnet) | P<sub>b−1</sub> (spielt jetzt) | E<sub>b</sub> | G<sub>b</sub> = C/E<sub>b</sub> | Verstärkung beim Ausgeben | größter Ausgabewert |
|---|---|---|---|---|---|---|
| 1: Klopfen kommt herein | 16 000 000 | 200 000 (Herzton) | 16 000 000 | 0,44564 | 1 → 0,44564 | 200 000 |
| 2: Klopfen spielt | 4 000 000 (Ausklingen) | 16 000 000 | max(4 000 000; 16 000 000; 0,973686 · 16 000 000) = 16 000 000 | 0,44564 | 0,44564 → 0,44564 | 16 000 000 · 0,44564 = **7 130 316,8** |
| 3: Ausklingen spielt | 200 000 | 4 000 000 | max(200 000; 4 000 000; 15 578 976) = 15 578 976 | 0,45769 | 0,44564 → 0,45769 | höchstens 4 000 000 · 0,45769 = 1 830 754 |

Gelesen:

- In **Block 1** weiß der Begrenzer schon vom Klopfen, das erst im nächsten Block spielt. Er fährt die
  Verstärkung während des Herztons von 1 auf 0,446 herunter. Der Herzton wird an seinem Ende leiser; das
  ist der Preis der Vorausschau.
- In **Block 2** spielt das Klopfen mit der vollen Absenkung. Seine Spitze landet **genau auf der Decke**,
  nicht darüber. Statt eines Knalls hört man ein lautes, aber unverzerrtes Klopfen.
- In **Block 3** steigt die Verstärkung wieder leicht. Die Hüllkurve fällt um den Faktor 0,973686 je Block.

Danach erholt sich die Verstärkung langsam. Die Hüllkurve fällt mit der Zeitkonstante 150 ms, die
Verstärkung C/E verdoppelt sich also etwa alle 150 ms · ln 2 ≈ 104 ms. Von 0,446 auf 1 braucht sie
ln(16 000 000 / C) / (4/150) ≈ 30 Blöcke, rund 120 ms. Diese langsame Erholung heißt **Release**: Die
Verstärkung kehrt nach dem lauten Ereignis allmählich zurück statt auf einen Schlag.

### Warum die Ausgabe nie über der Decke liegt

Das lässt sich in drei Zeilen zeigen. Betrachte den Block b−1, der gerade ausgegeben wird, mit Spitze
P<sub>b−1</sub>.

1. Er war im vorigen Schritt der aktuelle Block, also gilt E<sub>b−1</sub> ≥ P<sub>b−1</sub> und damit
   G<sub>b−1</sub> ≤ C / P<sub>b−1</sub>.
2. Er ist jetzt der verzögerte Block, dessen Spitze in E<sub>b</sub> eingeht, also gilt E<sub>b</sub> ≥ P<sub>b−1</sub> und damit
   G<sub>b</sub> ≤ C / P<sub>b−1</sub>.
3. Die Rampe läuft linear zwischen G<sub>b−1</sub> und G<sub>b</sub>, jeder Zwischenwert liegt also ebenfalls
   unter C / P<sub>b−1</sub>.

Jeder Wert des Blocks ist höchstens P<sub>b−1</sub> groß, mal einer Verstärkung von höchstens C / P<sub>b−1</sub>:
Das Produkt ist höchstens C. Diese Begründung hängt nicht davon ab, wie groß die Spitze ist.

> **Im Gerät:** `audio_processChunk` in
> [audio_processing.c](../../Development/system/coding/app/L2_application/L2_AUDIO/audio_processing.c), mit
> `AUDIO_LIMITER_CEILING (7130316.8f)` und `AUDIO_LIMITER_RELEASE_FACTOR (0.973686f)`. Die Hüllkurve ist
> `limiterEnvelope`, die verzögerte Spitze `limiterDelayPeak`, die Verzögerung `limiterDelaySamples`.
> Beim Start beginnen Verzögerung und Hüllkurve bei 0 und die Verstärkung bei 1
> (`audio_beginListeningPaths`); der erste ausgegebene Block ist deshalb still. Das ist der Block
> Vorausschau in der Latenzrechnung von Kapitel [3.10](03-vom-schall-zur-zahl.md). Der Begrenzer wirkt nur
> auf das Hören, nie auf die Herzfrequenzanalyse.

## 4.11 Zurück in das Ausgabeformat

Am Ende steht ein `float` in 24-Bit-Einheiten. Für den DAC wandelt `audio_convertToOutputSample` ihn in
drei Schritten zurück:

1. **Runden** auf die nächste ganze Zahl (`roundf`).
2. **Klemmen** auf ±7 130 316, die größte ganze Zahl unter der Decke.
3. **Mal 256**, zurück in den linksbündigen 32-Bit-Slot (Kapitel [1.4](01-grundlagen-digitales-audio.md)).

Wozu Schritt 2, wenn der Begrenzer die Decke doch schon garantiert? Für Rundungsreste. `float` kann
7 130 316,8 nicht genau darstellen; der nächste `float`-Wert ist 7 130 317. Ein Ausgabewert genau auf der
Decke kann also auf 7 130 317 gerundet werden, eins über der ganzzahligen Decke. Die Klemme fängt das ab.

*Rechenbeispiel:* Der größte mögliche Ausgabewert ist 7 130 316 · 256 = 1 825 360 896 (`0x6CCCCC00`). Das sind
7 130 316 / 8 388 608 ≈ 85,0 % der Vollaussteuerung, und die unteren 8 Bit sind 0, wie es der DAC im
linksbündigen 32-Bit-Wort erwartet.

> **Im Gerät:** `audio_convertToOutputSample` mit `AUDIO_OUTPUT_CEILING (7130316)`. Bei 80 % Lautstärke,
> Stellung Raw und Werten unter der Decke gibt die Kette jeden Wert einen Block später **unverändert**
> weiter. Das prüft der Host-Test `test_raw_at_unity_gain_passes_every_sample_unchanged` in
> [test_audio.py](../../Development/system/coding/app/tests/host/l2_audio/test_audio.py) (Kapitel
> [8](08-pruefen-verstehen.md)).

## 4.12 Zusammenfassung

| Begriff | Bedeutung | Wert im Gerät |
|---|---|---|
| Grenzfrequenz | Frequenz mit −3 dB Abschwächung | 40 Hz, 150 Hz, 1 kHz |
| Steilheit 2. Ordnung | Abfall weit jenseits der Grenze | 12 dB je Oktave |
| FIR / IIR | ohne / mit Rückkopplung | alle Filter IIR |
| Biquad | Sektion 2. Ordnung mit 5 Koeffizienten | 2 Sektionen je Filter, TDF-II |
| Polradius | Abklingfaktor je Wert, √a<sub>2</sub>; < 1 heißt stabil | 0,989 (HP 40 Hz), 0,959, 0,758 |
| Butterworth | maximal flacher Durchlass | Q = 1/√2, Koeffizienten per SciPy-Generator |
| Murmur / BPM | Bandfilter | 40 Hz–1 kHz / 40–150 Hz |
| Überblendung | linearer Wechsel zwischen Pfaden | 320 Werte = 20 ms |
| Lautstärke | linear bis 80 %, dann gleiche dB-Schritte | 0 … 16-fach (+24 dB ab 95 %) |
| Lautstärkerampe | lineare Änderung über einen Block | 64 Werte = 4 ms |
| Begrenzer | senkt die Verstärkung vor Spitzen | Decke 7 130 316,8, Vorausschau 4 ms, Release 150 ms |
| Ausgabe | runden, klemmen, × 256 | höchstens ±7 130 316 · 256 |

**Prüffragen zum Selbsttest**

1. Wie stark dämpft der 40-Hz-Hochpass bei 10 Hz, und warum ungefähr so viel? *(Um 24 dB; zwei Oktaven unter
   der Grenze, je Oktave etwa 12 dB.)*
2. Was zeigt der Polradius 0,989, und warum macht er den 40-Hz-Hochpass zur kritischsten Sektion? *(Ein
   Nachschwingen klingt je Wert nur um 1,1 % ab; der Ausgang entsteht als kleine Differenz großer
   Zustandswerte, deshalb rechnet die Firmware in `float`.)*
3. Welchen Faktor hat die Lautstärke bei 90 %? *(16<sup>10/15</sup> ≈ 6,35, also +16 dB.)*
4. Eine Spitze von 10 000 000 kommt herein, vorher war alles leise. Welche Zielverstärkung berechnet der
   Begrenzer, und wie groß wird die Spitze beim Ausgeben? *(7 130 316,8 / 10 000 000 ≈ 0,713; sie spielt
   einen Block später genau mit 7 130 316,8, der Decke.)*
5. Warum rechnet die Firmware auch die Filter, die man gerade nicht hört? *(Damit der neue Pfad beim
   Umschalten schon eingeschwungen ist und das BPM-Filter immer die Herzfrequenzanalyse speist.)*
