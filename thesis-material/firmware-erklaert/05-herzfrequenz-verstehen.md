# 5 Herzfrequenz verstehen: von Herztönen zu einer Zahl

[Zur Übersicht](README.md) · zurück: [4 Filter verstehen](04-filter-verstehen.md) · weiter: [6 Steuerung verstehen](06-steuerung-verstehen.md)

Dieses Kapitel erklärt, wie das Stethoskop aus 16 000 Abtastwerten je Sekunde eine Herzfrequenz macht
oder begründet sagt, warum es keine angeben kann. Es baut zuerst die Anschauung auf und erst dann die
Formeln. Vorausgesetzt werden nur Kapitel [1](01-grundlagen-digitales-audio.md) (Abtastung, Aliasing,
Dezibel) und für die Filter Kapitel [4](04-filter-verstehen.md). Für Threads und Prioritäten hilft
Kapitel [2](02-grundlagen-mikrocontroller-rtos.md).

Der Code steht in `L1_BPM` ([bpm.c](../../Development/system/coding/app/L1_services/L1_BPM/bpm.c),
[bpm.h](../../Development/system/coding/app/L1_services/L1_BPM/bpm.h)) und in der Sitzungslogik von
`L2_AUDIO` ([audio_bpm.c](../../Development/system/coding/app/L2_application/L2_AUDIO/audio_bpm.c)).
Zum Nachschlagen aller Konstanten und Zeilennummern: [Implementierungsbericht, Kapitel 4](../implementierungsbericht/04-bpm-erkennung.md).

## 5.1 Was die Herzfrequenz ist

Die **Herzfrequenz** gibt an, wie viele Herzschläge in einer Minute stattfinden. Die Einheit heißt
**BPM** (engl. *beats per minute*, Schläge je Minute). Statt der Schläge je Minute kann man genauso gut
angeben, wie lange ein Schlag dauert, bis der nächste beginnt. Diese Zeit heißt **Periode** (Kapitel
[1.1](01-grundlagen-digitales-audio.md#11-schall-ist-eine-druckschwingung): Periodendauer T = 1/f):

$$T = \frac{60\ \text{s}}{\text{BPM}}$$

| Herzfrequenz | Periode |
|---|---|
| 30 BPM | 2,0 s |
| 60 BPM | 1,0 s |
| 75 BPM | 0,8 s |
| 100 BPM | 0,6 s |
| 200 BPM | 0,3 s |

Das Gerät arbeitet im Bereich **30 bis 200 BPM**. Was außerhalb liegt, gibt es nicht als Zahl aus,
sondern lehnt es mit einem Grund ab (Abschnitt [5.6](#56-qualitätsprüfungen-übersteuerung-stille-stärke)).

### Wie ein Herzschlag klingt

Jeder Herzschlag erzeugt zwei kurze Töne, die man **S1** und **S2** nennt (Kapitel
[1.1](01-grundlagen-digitales-audio.md#11-schall-ist-eine-druckschwingung)). Über der Zeit aufgetragen sieht
das Signal so aus (schematisch, nicht maßstäblich):

```
Druck ▲   S1     S2                   S1     S2                   S1     S2
      │   ║║     ║                    ║║     ║                    ║║     ║
 ─────┼───╫╫─────╫────────────────────╫╫─────╫────────────────────╫╫─────╫──────► Zeit
      │   ║║     ║                    ║║     ║                    ║║     ║
          ◄───────── eine Periode ────►◄───────── eine Periode ────►
```

Zwei Dinge fallen auf: Pro Schlag gibt es **zwei** Ereignisse, nicht eines. Und zwischen S1 und S2 ist
der Abstand kürzer als zwischen S2 und dem nächsten S1. Gesucht ist die Länge des ganzen Musters
„S1, S2, Pause“, also die Periode.

## 5.2 Warum Spitzenzählen nicht reicht

Die naheliegende Idee: jede laute Stelle als Spitze erkennen, die Spitzen zählen und durch die Zeit
teilen. Das scheitert an drei Stellen:

```
a) S1 und S2 getrennt:   ^  ^          ^  ^          ^  ^       6 Spitzen  → doppelte Rate
b) S2 zu leise:          ^             ^             ^          3 Spitzen  → richtig, aber nur zufällig
c) Klopfen am Bruststück:^  ^    ^!    ^  ^          ^  ^       7 Spitzen  → falsche Rate
d) ein Schlag zu leise:  ^  ^                        ^  ^       4 Spitzen  → ein Schlag fehlt
```

- **Verdopplung (a):** Erscheinen S1 und S2 als zwei getrennte Spitzen, zählt man doppelt so viele
  Schläge. Ob sie getrennt erscheinen, hängt nach der Designbegründung von Herzfrequenz,
  Auskultationsort und Filter ab.
- **Halbierung oder Lücke (b, d):** Ist ein Ton zu leise, fehlt eine Spitze.
- **Störungen (c):** Reiben oder Klopfen am Bruststück erzeugt zusätzliche Spitzen.

Ein Spitzenzähler müsste also für jede einzelne Spitze entscheiden, ob sie echt ist. Die Firmware stellt
deshalb eine andere Frage: **Nach welcher Zeit wiederholt sich das ganze Lautheitsmuster?** Eine einzelne
fehlende oder zusätzliche Spitze ändert an der Wiederholung des Musters über acht Sekunden wenig.

Diese Idee ist etabliert. Schmidt et al. schätzen die Dauer des Herzzyklus als die Verschiebung, bei der
die Autokorrelation der Hüllkurve zwischen 500 und 2 000 ms am höchsten ist
([schmidt_pcg_dhmm_2010](../quellen.md#schmidt_pcg_dhmm_2010), zitiert nach der frei verfügbaren
Implementierung [springer_hss_physionet_2019](../quellen.md#springer_hss_physionet_2019)). Diese
Implementierung bildet ebenfalls zuerst eine Hüllkurve, entfernt deren Mittelwert und berechnet daraus
eine normierte Autokorrelation. Sie ist Teil eines Programms, das S1 und S2 segmentiert, also im Signal
markiert, wo welcher Herzton liegt (Verfahren:
[springer_hsmm_segmentation_2016](../quellen.md#springer_hsmm_segmentation_2016)). In der
Sprachverarbeitung ist die Autokorrelation das klassische Verfahren, die Grundperiode eines Signals zu
schätzen ([rabiner_autocorrelation_pitch_1977](../quellen.md#rabiner_autocorrelation_pitch_1977)).

Die beiden Begriffe **Hüllkurve** und **Autokorrelation** erklären die nächsten zwei Abschnitte.

### Der Weg im Überblick

| Stufe | Was passiert | Wer rechnet | Wie oft | Abschnitt |
|---|---|---|---|---|
| A Hüllkurve | Gleichrichten, zweimal glätten, jeden 160. Wert behalten | Audio-Thread | jeder Block (4 ms) | [5.3](#53-die-hüllkurve-lautheit-statt-schwingung) |
| B Fenster | Werte in einen Ringspeicher, jede Sekunde ein neues Fenster melden | Audio-Thread | jeder Block | [5.8](#58-zwei-threads-ohne-sperre) |
| C Periodenschätzung | Logarithmus, Autokorrelation, Gewichtung, Spitzen | BPM-Worker | 1 × je Sekunde | [5.4](#54-autokorrelation-wann-wiederholt-sich-das-muster) |
| D Fensterentscheidung | richtige Spitze wählen, verfeinern, prüfen | BPM-Worker | 1 × je Sekunde | [5.5](#55-die-richtige-spitze-finden), [5.6](#56-qualitätsprüfungen-übersteuerung-stille-stärke) |
| E Sitzungsergebnis | alle Fenster einer Sitzung zu einem Wert oder Grund verdichten | BPM-Worker | je Fenster und am Ende | [5.7](#57-vom-fenster-zur-sitzung) |

Ein **Thread** ist ein eigenständig ablaufender Programmteil (Kapitel [2](02-grundlagen-mikrocontroller-rtos.md)).
Der **Audio-Thread** verarbeitet jeden Block des Mikrofons, der **BPM-Worker** ist ein eigener Thread nur
für die Herzfrequenz.

## 5.3 Die Hüllkurve: Lautheit statt Schwingung

### Was eine Hüllkurve ist

Das Signal aus dem BPM-Filter (40–150 Hz, Kapitel [4](04-filter-verstehen.md)) schwingt schnell um
null: 40- bis 150-mal je Sekunde hin und her. Für die Herzfrequenz interessiert diese schnelle Schwingung
nicht, sondern nur, **wann es laut ist und wann leise**. Diese Kurve der Lautheit über der Zeit heißt
**Hüllkurve**: Sie umhüllt das Signal von oben.

```
Signal     │     ||||||          |||                     ||||||          |||
(40–150 Hz)┼─────||||||──────────|||─────────────────────||||||──────────|||────► Zeit
           │     ||||||          |||                     ||||||          |||

Hüllkurve  │      /‾‾\           /\                       /‾‾\           /\
(100 Werte/s)    /    \         /  \                     /    \         /  \
           ┼────/      \───────/    \───────────────────/      \───────/    \──► Zeit
                  S1             S2                       S1             S2
```

### Drei Schritte zur Hüllkurve

1. **Gleichrichten:** Jeder Wert wird durch seinen Betrag ersetzt, u[n] = |x[n]|. Aus der Schwingung um
   null wird eine Folge positiver Werte; negative Halbwellen werden nach oben geklappt.
2. **Glätten:** Zwei einpolige Tiefpässe hintereinander, jeder mit 5 Hz Grenzfrequenz. Ein einpoliger
   Tiefpass bildet einen gleitenden Mittelwert, in dem ältere Werte immer weniger zählen; er folgt
   langsamen Änderungen und dämpft schnelle (Kapitel
   [4](04-filter-verstehen.md); [jos_introduction_digital_filters_2007](../quellen.md#jos_introduction_digital_filters_2007),
   Abschnitt One-Pole). Jeder Tiefpass rechnet

   $$s[n] = s[n-1] + k\,\bigl(u[n] - s[n-1]\bigr),\qquad k = 1 - e^{-2\pi\cdot 5/16000} = 0{,}001962$$

   Die Zeitkonstante beträgt τ = 1/(2π · 5 Hz) = 31,8 ms: So schnell folgt die Kurve einer Änderung.
3. **Dezimieren (ausdünnen):** Nur jeder 160. Wert wird behalten. Aus 16 000 Werten je Sekunde werden
   16 000 / 160 = **100 Hüllkurvenwerte je Sekunde**, ein Wert alle 10 ms.

> **Im Gerät:** `bpm_addFilteredBlock` in bpm.c richtet jeden Block gleich, ruft `filter_smoothEnvelope`
> (filter.c) für die zwei Tiefpässe auf und behält jeden 160. Wert. Der Zähler läuft über Blockgrenzen
> weiter: Ein Block hat 64 Werte, 160 Werte sind 2,5 Blöcke, also liefert ein Block 0 oder 1
> Hüllkurvenwert.

*Rechenbeispiel (Speicher):* Ein Fenster von 8 s hat 8 × 100 = 800 Hüllkurvenwerte zu je 4 Byte, das
sind 3 200 Byte = 3,2 KB. Die 8 s Audio selbst wären 8 × 16 000 = 128 000 Werte, also 512 KB.

### Warum zuerst glätten und dann ausdünnen

Nach dem Ausdünnen gibt es nur noch 100 Werte je Sekunde. Nach dem Abtasttheorem lassen sich damit nur
Frequenzen bis **100 / 2 = 50 Hz** darstellen (Kapitel
[1.3](01-grundlagen-digitales-audio.md#13-abtastung-die-schwingung-in-zahlen-messen);
[shannon_communication_noise_1949](../quellen.md#shannon_communication_noise_1949)). Alles, was die
gleichgerichtete Kurve oberhalb von 50 Hz enthält, verschwindet nicht, sondern erscheint als falsche,
tiefere Frequenz: **Aliasing** ([jos_mathematics_dft_2007](../quellen.md#jos_mathematics_dft_2007),
Abschnitt Aliasing).

Solche Anteile gibt es reichlich: Richtet man einen 40-Hz-Ton gleich, wiederholt sich der Betrag nach
jeder Halbwelle, also mit 80 Hz. Ohne Glättung würde diese Welligkeit nach dem Ausdünnen auf 100 Werte/s
als 100 − 80 = 20 Hz erscheinen, eine Schwankung, die es im Herzmuster nicht gibt. Deshalb glättet die
Firmware **vor** dem Ausdünnen so stark, dass oberhalb von 50 Hz fast nichts übrig bleibt.

### Wie stark die Glättung dämpft

Ein einpoliger Tiefpass mit Grenzfrequenz f<sub>c</sub> lässt bei der Frequenz f den Bruchteil

$$|H_1(f)| = \frac{1}{\sqrt{1 + (f/f_c)^2}}$$

der Amplitude durch. Zwei hintereinander multiplizieren sich, also gilt für die Kette:

$$|H_2(f)| = \frac{1}{1 + (f/f_c)^2}$$

*Rechenbeispiel 1 (200 BPM):* 200 Schläge je Minute wiederholen sich mit 200/60 = 3,33 Hz. Mit
f<sub>c</sub> = 5 Hz: (3,33/5)² = 0,444, also |H₂| = 1/1,444 = 0,692. In dB: 20 · log₁₀(0,692) = **−3,2 dB**.
Die schnellste Wiederholrate des Bereichs bleibt damit gut erhalten.

*Rechenbeispiel 2 (50 Hz):* (50/5)² = 100, also |H₂| = 1/101 = 0,0099. In dB: **−40,1 dB**, also weniger
als ein Hundertstel (Kapitel [1.5](01-grundlagen-digitales-audio.md#15-dezibel-verhältnisse-auf-einer-handlichen-skala):
1/100 = −40 dB, „praktisch verschwunden“). Die 80-Hz-Welligkeit aus dem Beispiel oben liegt bei −48,2 dB.

| Frequenz | 1 Hz | 2 Hz | 3,33 Hz (= 200 BPM) | 5 Hz | 10 Hz | 50 Hz (Grenze bei 100 Werten/s) |
|---|---|---|---|---|---|---|
| Dämpfung der Kette | −0,3 dB | −1,3 dB | −3,2 dB | −6,0 dB | −14,0 dB | −40,1 dB |

Die Formel gilt streng für den analogen Tiefpass. Für den digitalen mit dem k oben ergibt die genaue
Rechnung bei diesen Frequenzen dieselben Werte auf 0,01 dB, weil 5 Hz winzig gegen 16 000 Hz ist.

### Wie fein 100 Werte je Sekunde die Herzfrequenz auflösen

Die Periodensuche (Abschnitt 5.4) arbeitet mit ganzen Hüllkurvenwerten, also in Schritten von 10 ms. Eine
Herzfrequenz R (in BPM) hat die Periode

$$P = \frac{60\ \text{s}}{R} \cdot 100\ \tfrac{\text{Werte}}{\text{s}} = \frac{6000}{R}\ \text{Werte},\qquad\text{umgekehrt}\qquad R = \frac{6000}{P}.$$

Wie stark ändert sich R, wenn P um einen Wert springt? Die Ableitung von R = 6000/P nach P ist

$$\frac{dR}{dP} = -\frac{6000}{P^2} = -\frac{6000}{(6000/R)^2} = -\frac{R^2}{6000}.$$

Ein Schritt von 10 ms ändert das Ergebnis also um ungefähr **R²/6000 BPM**: Je schneller das Herz, desto
gröber die Stufen.

*Rechenbeispiel:* Bei 60 BPM: 60²/6000 = 0,6 BPM je Schritt. Bei 200 BPM: 200²/6000 = 6,7 BPM; genau
gerechnet liegen die Nachbarstufen 6000/30 = 200 BPM und 6000/31 = 193,5 BPM um 6,5 BPM auseinander.
Der nächstgelegene Schritt ist höchstens einen halben Schritt entfernt.

| Herzfrequenz | Periode | Werte je Periode | Änderung je Schritt | größter Fehler des nächsten Schritts |
|---|---|---|---|---|
| 30 BPM | 2,0 s | 200 | 0,15 BPM | 0,075 BPM |
| 60 BPM | 1,0 s | 100 | 0,6 BPM | 0,3 BPM |
| 100 BPM | 0,6 s | 60 | 1,7 BPM | 0,8 BPM |
| 200 BPM | 0,3 s | 30 | 6,5 BPM | 3,2 BPM |

Selbst ohne Verfeinerung bleibt dieser Fehler im ganzen Bereich unter der Abnahmegrenze von ±5 BPM bzw.
±10 % (der größere Wert gilt). Mit nur 50 Werten je Sekunde lägen die Stufen bei 200 BPM 12,5 BPM
auseinander, der größte Rundungsfehler bei ≈ 6,3 BPM (über ±5 BPM, wenn auch unter ±10 %); 200 Werte je Sekunde würden den Rechenaufwand vervierfachen, für Feinheiten, die die Glättung
ohnehin entfernt hat. Abschnitt [5.5](#55-die-richtige-spitze-finden) zeigt, wie eine Parabel die Periode
zusätzlich zwischen die Schritte legt.

Zum Nachschlagen: [Stufe A im Implementierungsbericht](../implementierungsbericht/04-bpm-erkennung.md#43-stufe-a-hüllkurve).

## 5.4 Autokorrelation: Wann wiederholt sich das Muster?

### Die Anschauung: eine Kopie über das Original schieben

Man stelle sich die Hüllkurve auf einem Streifen Transparentpapier vor. Eine Kopie legt man genau auf
das Original und schiebt sie dann Schritt für Schritt nach rechts. Bei jeder Verschiebung fragt man:
**Wie gut passen Kopie und Original übereinander?**

```
Original:   _/\__/\_______/\__/\_______/\__/\_______
Kopie um 1 Periode verschoben:
                       _/\__/\_______/\__/\_______/\__/\_______
                       ↑ passt: Schlag liegt auf Schlag
Kopie um ½ Periode verschoben:
                 _/\__/\_______/\__/\_______/\__/\_______
                 ↑ passt schlecht: Schlag liegt auf Pause
```

Liegt bei einer Verschiebung jeder Schlag auf dem nächsten Schlag, passen die Kurven sehr gut. Genau
diese Verschiebung ist die Periode. Das Maß für „wie gut passt es“ heißt **Korrelation**; die
Korrelation eines Signals mit einer verschobenen Kopie von sich selbst heißt **Autokorrelation**
([jos_mathematics_dft_2007](../quellen.md#jos_mathematics_dft_2007), Abschnitt Correlation). Die
Verschiebung nennt man auch **Lag** oder kurz s.

### Wie man „passt gut“ als Zahl misst

Man multipliziert an jeder Stelle den Wert des Originals mit dem Wert der Kopie darüber und addiert alle
Produkte:

$$\text{Summe}(s) = \sum_{n} x[n]\cdot x[n+s]$$

Wenn beide groß sind, ist das Produkt groß; wenn einer klein ist, ist es klein. Damit das funktioniert,
muss man vorher den **Mittelwert abziehen**: Dann ist ein lauter Wert positiv, ein leiser negativ, und
„laut auf leise“ ergibt ein negatives Produkt, also eine Strafe.

### Rechenbeispiel von Hand: Periode 4, Länge 12

Eine kurze Hüllkurve wiederhole das Muster „3, 1, 0, 0“ dreimal (ein lauter Schlag, ein Nachklang,
zwei Werte Pause):

```
n:     0  1  2  3 |  4  5  6  7 |  8  9 10 11
roh:   3  1  0  0 |  3  1  0  0 |  3  1  0  0
```

**Schritt 1, Mittelwert abziehen:** Der Mittelwert ist (3+1+0+0)/4 = 1. Es bleibt

```
x:     2  0 -1 -1 |  2  0 -1 -1 |  2  0 -1 -1
```

**Schritt 2, für jede Verschiebung die Produkte addieren.** Bei Verschiebung s überlappen nur noch
12 − s Werte (der Rest der Kopie ragt über das Ende hinaus).

- *s = 4 (eine Periode):* 8 überlappende Paare; jedes Paar besteht aus zwei gleichen Werten. Produkte:
  4, 0, 1, 1, 4, 0, 1, 1 → **Summe 12**.
- *s = 2 (halbe Periode):* 10 Paare; der Schlag (2) liegt auf der Pause (−1). Produkte: −2, 0, −2, 0, −2,
  0, −2, 0, −2, 0 → **Summe −10**.

| Verschiebung s | 1 | 2 | 3 | **4** | 5 | 6 | 7 | **8** |
|---|---|---|---|---|---|---|---|---|
| Summe der Produkte | −1 | −10 | −4 | **12** | 0 | −6 | −3 | **6** |
| ohne Mittelwertabzug | 9 | 0 | 6 | 20 | 6 | 0 | 3 | 10 |

Die Summe ist bei s = 4 am größten: Die Periode ist 4. Die untere Zeile zeigt, warum der Mittelwert weg
muss: Ohne Abzug sind alle Produkte ≥ 0, und auch „falsche“ Verschiebungen sammeln positive Beiträge.

### Normierung: eine Zahl zwischen −1 und 1

Die rohe Summe hat zwei Schwächen. Sie hängt von der Lautstärke ab (doppelt so lautes Signal, vierfache
Summe). Und bei großer Verschiebung überlappen weniger Werte, die Summe wird kleiner, obwohl das Muster
genauso gut passt: Bei s = 8 ist sie nur 6, obwohl acht Werte später das Muster exakt wieder beginnt.

Die Firmware teilt deshalb durch die Wurzel aus den **Energien beider überlappender Teile**. Die
**Energie** eines Abschnitts ist die Summe seiner quadrierten Werte:

$$r(s) = \frac{\displaystyle\sum_{n=0}^{N-s-1} x[n]\,x[n+s]}{\sqrt{\displaystyle\sum_{n=0}^{N-s-1} x[n]^2 \cdot \sum_{n=s}^{N-1} x[n]^2}}$$

Der erste Energieterm gehört zum Teil des Originals, der überlappt (Anfang bis N−s−1), der zweite zum
Teil, auf dem die Kopie liegt (s bis Ende). Dieses Maß liegt immer zwischen −1 und 1
(Cauchy-Schwarz-Ungleichung), und **r = 1 heißt: die überlappenden Teile sind bis auf einen positiven
Faktor gleich**, also perfekte Wiederholung. Es entspricht dem Pearson-Korrelationskoeffizienten zwischen
Fenster und verschobenem Fenster, mit dem Unterschied, dass der Mittelwert einmal für das ganze Fenster
abgezogen wird und nicht für jeden Teil neu.

*Rechenbeispiel (Fortsetzung):* Bei s = 4 haben beide Teile (x[0..7] und x[4..11]) die Energie
4+0+1+1+4+0+1+1 = 12. Also r(4) = 12/√(12 · 12) = **1,0**. Bei s = 8 haben beide Teile die Energie 6,
also r(8) = 6/√(6 · 6) = **1,0** ebenfalls. Bei s = 2: Energien 16 und 14, r(2) = −10/√224 = **−0,67**.

Warum **beide** Energien und nicht nur eine oder die Gesamtenergie? Teilte man durch die Gesamtenergie
aller 12 Werte (18), ergäbe sich bei s = 4 nur 12/18 = 0,67 und bei s = 8 nur 6/18 = 0,33: Die Zahl hinge
dann davon ab, wie viel überlappt, und nicht mehr nur davon, wie gut es passt. Mit beiden
Überlappungsenergien misst r rein die Ähnlichkeit. Wie stark kurze Verschiebungen bevorzugt werden, legt
die Firmware danach getrennt und bewusst fest (Gewichtung, Abschnitt 5.5).

> **Im Gerät:** `bpm_correlateWindow` in bpm.c berechnet r(s) für alle Verschiebungen. Die beiden
> Energien summiert es nicht für jede Verschiebung neu: Es beginnt bei der größten Verschiebung 201 mit
> 599 Werten je Teil und addiert bei jeder kleineren Verschiebung genau einen Wert je Teil. So wachsen die
> Teilsummen nur und bleiben in `float` nicht negativ. Ist eine Energie 0, setzt es r(s) = 0.

### Der Logarithmus-Schritt: ein lauter Schlag soll nicht alles bestimmen

Vor der Korrelation formt die Firmware jeden Hüllkurvenwert v[n] um:

$$v'[n] = \ln\!\left(1 + \frac{v[n]}{\bar v}\right),\qquad x[n] = v'[n] - \overline{v'}$$

Dabei ist $\bar v$ der Mittelwert des Fensters und $\overline{v'}$ der Mittelwert nach dem Logarithmus.
Das bewirkt zweierlei:

- **Teilen durch den Mittelwert** macht das Verfahren unabhängig vom absoluten Pegel: Ob das Bruststück
  fest oder locker aufliegt, ändert die Hüllkurve um einen Faktor, aber nicht v/$\bar v$.
- **Der Logarithmus** staucht große Werte stärker als kleine. Ein einzelnes sehr lautes Ereignis (ein
  Klopfen, ein besonders lauter S1) beherrscht dann nicht die ganze Summe; das Muster jedes Schlags zählt.
  Das ist vergleichbar mit der nichtlinearen Vorverarbeitung vor der Autokorrelation, die Rabiner für die
  Grundperiodenschätzung bei Sprache beschreibt ([rabiner_autocorrelation_pitch_1977](../quellen.md#rabiner_autocorrelation_pitch_1977)).

*Rechenbeispiel (ein künstliches Fenster):* 8 s bei 60 BPM. Jeder Schlag hat einen S1-Höcker der Höhe 1
(0,10 s nach Schlagbeginn) und einen S2-Höcker der Höhe 0,6 (0,45 s nach Schlagbeginn), beide als
Glockenkurven mit 30 ms Standardabweichung, auf einer Grundlinie von 0,05. Bei 3,72 s kommt ein
einmaliges Klopfen der Höhe 10 hinzu (Glockenkurve mit 20 ms). Der Fenstermittelwert ist dann 0,233.

| Wert | v | v / $\bar v$ | ln(1 + v/$\bar v$) |
|---|---|---|---|
| Grundlinie | 0,05 | 0,21 | 0,19 |
| Gipfel eines S1 | 1,05 | 4,5 | 1,71 |
| Gipfel des Klopfens | 10,05 | 43,1 | 3,79 |

Vor dem Logarithmus ist das Klopfen fast zehnmal so hoch wie ein Schlag, danach nur noch 3,79/1,71 =
2,2-mal. Was das für die Korrelation bedeutet, zeigt die Rechnung über das ganze Fenster:

| | ohne Logarithmus | mit Logarithmus |
|---|---|---|
| Anteil des Klopfens an der Energie des Fensters | 87 % | 30 % |
| r(100), die Korrelation bei der wahren Periode | 0,07 | 0,59 |

Ohne Logarithmus würde ein einziges Klopfen die Wiederholung praktisch unsichtbar machen (0,07 liegt
weit unter der Stärkegrenze 0,4 aus Abschnitt 5.6). Mit Logarithmus bleibt sie deutlich erkennbar.

> **Im Gerät:** `bpm_applyLogStep` in bpm.c. Ist der Mittelwert nicht größer als 0 oder sind nach dem
> Logarithmus alle Werte gleich, gibt es kein Muster; das Fenster wird mit dem Grund „kein
> Wiederholmuster“ (`BPM_REASON_NO_REPEAT`) abgelehnt, bevor die Korrelation überhaupt rechnet.

### Welche Verschiebungen geprüft werden: 19 bis 201

Mit R = 6000/P gehört zu 200 BPM die Verschiebung 30 und zu 30 BPM die Verschiebung 200. Die Firmware
rechnet trotzdem von 19 bis 201, also 183 Verschiebungen. Jeder Teil hat seinen Grund:

| Verschiebungen | entspricht | wozu |
|---|---|---|
| 30 bis 200 | 200 bis 30 BPM | jedes mögliche Ergebnis im Bereich |
| 20 bis 29 | 300 bis 207 BPM | nur als Kandidaten der Schnellere-Rate-Prüfung (5.5): Ein Herzschlag über 200 BPM hat auch bei **zwei** Perioden eine Spitze, und die liegt im Bereich 30…200. Ohne diese Verschiebungen würde die Firmware diese Spitze als halbe Frequenz annehmen. Mit ihnen findet sie die wahre Periode, und die Bereichsprüfung lehnt sie ab. |
| 19 und 201 | – | nur Nachbarn: Eine Spitze erkennt man am Vergleich mit beiden Nachbarn, und die Parabel braucht sie |

Längere Verschiebungen sind unnötig: Ein Herzmuster hat auch Spitzen bei 2, 3, … Perioden, aber die
wahre Periode ist immer die kürzeste, und die Firmware sucht unterhalb der höchsten Spitze nur nach
kürzeren Perioden.

*Rechenbeispiel (Aufwand):* Bei Verschiebung s überlappen 800 − s Werte, also kostet sie 800 − s
Multiplikationen mit Addition (engl. *multiply-accumulate*, MAC). Über alle Verschiebungen:

$$\sum_{s=19}^{201} (800 - s) = 183 \cdot 800 - \sum_{s=19}^{201} s = 146\,400 - 20\,130 = 126\,270\ \text{MAC}.$$

Dazu kommen 800 Logarithmen, 800 Divisionen und 183 Quadratwurzeln je Fenster.

### Wie das Ergebnis aussieht

Für ein Herz mit 60 BPM sieht die Korrelation über der Verschiebung typischerweise so aus (schematisch):

```
r(s) ▲
     │                            ●  100: eine Periode, Schlag auf Schlag
     │                          ●   ●                                   ●  200: zwei Perioden
     │         ●               ●     ●                                ●   ●
     │       ●   ●  ≈30–70:   ●       ●                              ●     ●
     │      ●     ● S1 auf S2●         ●                            ●       ●
  ───┼─────────────────────────────────────────────────────────────────────────► s
       19  30                   100                                  200 201
```

| Verschiebung | Ursache | Höhe |
|---|---|---|
| 100 | die Periode: jeder Schlag passt auf den nächsten | am höchsten |
| 200 | zwei Perioden: jeder Schlag passt auf den übernächsten | niedriger (nach Gewichtung, 5.5) |
| etwa 30 bis 70 | S1 passt auf S2 desselben Schlags, wenn beide getrennt sind | deutlich niedriger; die Lage hängt vom Abstand S1–S2 ab |

Die Firmware muss also aus mehreren Spitzen die richtige wählen. Darum geht es im nächsten Abschnitt.

Zum Nachschlagen: [Stufe C im Implementierungsbericht](../implementierungsbericht/04-bpm-erkennung.md#45-stufe-c-periodenschätzung).

## 5.5 Die richtige Spitze finden

### Oktavfehler: Vielfache der Periode passen auch

Wiederholt sich ein Muster nach P Werten, dann auch nach 2P, 3P und so weiter: Wer zwei Schläge weit
schiebt, legt ebenfalls Schlag auf Schlag. Im Handbeispiel oben war deshalb r(8) = r(4) = 1. Wählt man die
Spitze bei 2P, halbiert sich die Herzfrequenz. Umgekehrt kann eine Spitze bei P/2 (etwa S1 auf S2) die
Frequenz verdoppeln. Solche Fehler um den Faktor 2 nennt man in Anlehnung an die Musik **Oktavfehler**.

Die Firmware hat zwei Gegenmittel: die Gewichtung (gegen Halbierung durch 2P) und die
Schnellere-Rate-Prüfung (gegen Halbierung, aber mit Schutz vor Verdopplung).

### Gegenmittel 1: die Gewichtung

Jede Korrelation wird mit dem Anteil des Fensters multipliziert, der bei dieser Verschiebung überlappt:

$$w(s) = r(s)\cdot\frac{800 - s}{800}$$

*Rechenbeispiel:* Bei s = 100 ist der Faktor 700/800 = **0,875**, bei s = 200 nur 600/800 = **0,75**.
Angenommen r(100) = 0,90 und r(200) = 0,95 (zwei Schläge zusammen passen zufällig etwas besser). Dann ist
w(100) = 0,90 · 0,875 = **0,79** und w(200) = 0,95 · 0,75 = **0,71**. Ohne Gewichtung hätte 200 gewonnen
(30 BPM statt 60 BPM), mit Gewichtung gewinnt 100.

Im Handbeispiel aus 5.4 ergibt die Gewichtung w(4) = 1 · 8/12 = 0,67 und w(8) = 1 · 4/12 = 0,33; die
kürzere Periode gewinnt eindeutig. In diesem Beispiel ist w(s) übrigens gerade der Wert, den man bei
Normierung auf die Gesamtenergie erhielte (0,67 und 0,33 oben). Die Firmware trennt aber die
reine Ähnlichkeit r von der Bevorzugung kurzer Verschiebungen, weil sie später beide Größen braucht: w zur
Auswahl der Spitze, r als Stärke für die Prüfungen.

**Spitzen** sind die Verschiebungen, deren gewichtete Korrelation höher ist als beim linken Nachbarn und
mindestens so hoch wie beim rechten: w(s) > w(s−1) und w(s) ≥ w(s+1). Die Asymmetrie sorgt dafür, dass bei
einem flachen Plateau die erste Verschiebung als Spitze zählt.

> **Im Gerät:** `bpm_getWeightedCorrelation` und `bpm_isPeak` in bpm.c. `bpm_decidePeriod` sucht die
> höchste gewichtete Spitze zwischen 30 und 200. Gibt es keine, wird das Fenster mit „kein
> Wiederholmuster“ abgelehnt.

### Gegenmittel 2: die Schnellere-Rate-Prüfung

Die Gewichtung hilft nur, wenn r(2P) nicht viel höher ist als r(P). Ist es doch, liegt die höchste Spitze
bei der doppelten Periode. Die Schnellere-Rate-Prüfung fragt deshalb: **Gibt es unterhalb der höchsten
Spitze eine fast so hohe bei einem Bruchteil ihrer Verschiebung?**

Für die Teiler d = 4, 3, 2, in dieser Reihenfolge:

1. **Kandidat** ist die höchste Spitze s<sub>c</sub> im Bereich 20…200, deren d-faches höchstens 10 % von
   der höchsten Spitze s<sub>max</sub> abweicht: |s<sub>c</sub> · d − s<sub>max</sub>| ≤ 0,1 · s<sub>max</sub>.
2. Erreicht ihre gewichtete Höhe mindestens den Bruchteil f der höchsten, **ersetzt** sie die höchste
   Spitze, und die Prüfung endet.
3. Der Bruchteil ist f = **0,6**. Liegt die höchste Spitze aber schon bei 70 BPM oder schneller, gilt der
   strenge Wert f = **0,95**.

Der Teiler 4 kommt zuerst, damit bei mehreren passenden Teilern die schnellste plausible Rate gewinnt.
Die Bedingung „70 BPM oder schneller“ prüft der Code ganzzahlig als s<sub>max</sub> · 70 ≤ 6000, also
s<sub>max</sub> ≤ 85 (das sind 70,6 BPM; s = 86 entspricht 69,8 BPM).

*Rechenbeispiel A (30 BPM statt 60 BPM, die Prüfung greift):* Ein Herz schlägt mit 60 BPM, aber je zwei
Schläge bilden zusammen ein besonders ähnliches Muster: r(100) = 0,70, r(200) = 0,95.

- Gewichtet: w(100) = 0,70 · 0,875 = 0,61; w(200) = 0,95 · 0,75 = 0,71. Die höchste Spitze liegt bei
  **200 (30 BPM)**.
- Streng? 200 · 70 = 14 000 > 6 000, also nein: f = 0,6, Schwelle 0,6 · 0,71 = 0,43.
- Teiler 4: gesucht s mit |4s − 200| ≤ 20, also s = 45…55. Dort gebe es keine Spitze.
- Teiler 3: |3s − 200| ≤ 20, also s = 60…73. Keine Spitze.
- Teiler 2: |2s − 200| ≤ 20, also s = 90…110. Die Spitze bei 100 mit w = 0,61 ≥ 0,43: **ersetzt**.
- Ergebnis: **60 BPM**.

*Rechenbeispiel B (75 BPM, S1-auf-S2-Spitze, die Prüfung hält still):* Ein Herz schlägt mit 75 BPM,
Periode 6000/75 = 80 Werte. S1 und S2 seien so getrennt, dass S1 auf S2 genau bei der halben Periode
passt, Verschiebung 40. Angenommen r(80) = 0,92 und r(40) = 0,75.

- Gewichtet: w(80) = 0,92 · 720/800 = 0,83; w(40) = 0,75 · 760/800 = 0,71. Höchste Spitze: **80**.
- Streng? 80 · 70 = 5 600 ≤ 6 000, also ja: f = 0,95, Schwelle 0,95 · 0,83 = 0,79.
- Teiler 4 (s = 20…22) und 3 (s = 24…29): keine Spitze.
- Teiler 2: |2s − 80| ≤ 8, also s = 36…44. Kandidat 40 mit w = 0,71 < 0,79: **nicht ersetzt**.
- Ergebnis: **75 BPM**. Mit dem milden Wert 0,6 (Schwelle 0,50) hätte die S1-S2-Spitze gewonnen, und das
  Gerät hätte **150 BPM** gemeldet.

Die Begründung für die strenge Schwelle stammt aus dem Design: Ab 70 BPM ist eine Spitze bei der halben
Periode meist S1 auf S2, und 0,95 verhindert, dass sie die Rate verdoppelt. Eine S1-S2-Spitze, die nicht
innerhalb von ±10 % der halben Periode liegt, ist gar kein Kandidat.

> **Im Gerät:** `bpm_checkFasterRate` in bpm.c mit den Teilern aus `bpm_FasterRateDivisors` = {4, 3, 2}.
> Den Kandidaten sucht `bpm_findHighestPeakNear`; die 10 % prüft es ganzzahlig als
> |s · d − s<sub>max</sub>| · 100 ≤ 10 · s<sub>max</sub>.

Zum Nachschlagen: [D2 im Implementierungsbericht](../implementierungsbericht/04-bpm-erkennung.md#d2-schnellere-rate-prüfung-gegen-halbierung).

### Die Halteregel als Geschichte

Ein Fenster umfasst 8 s und rückt jede Sekunde weiter. Ein einzelnes gestörtes Fenster, etwa durch ein
Atemgeräusch, kann eine fremde Periode an die Spitze bringen. Die **Halteregel** merkt sich deshalb die
zuletzt gute Periode, die **gehaltene Verschiebung** h, und weicht nur zögernd davon ab. Sie führt zwei
Zähler: **Uneinigkeit** c<sub>d</sub> und **schwach** c<sub>w</sub>.

Die Regel in drei Sätzen:

1. Weicht die neue Verschiebung um mehr als 15 % von h ab und gibt es nahe h (±15 %, nur im Bereich
   30…200) eine Spitze, die mindestens 0,2 der höchsten gewichteten Spitze erreicht, **nimmt die Firmware
   die Spitze nahe h**. Hat die neue Spitze dabei eine Stärke r ≥ 0,4, zählt c<sub>d</sub> um eins hoch.
2. Erreicht c<sub>d</sub> den Wert 10, wird doch die neue Verschiebung genommen und c<sub>d</sub> = 0.
   Ein Fenster ohne Uneinigkeit setzt c<sub>d</sub> = 0.
3. Hat die gewählte Spitze eine Stärke ≥ 0,4, wird sie zur neuen gehaltenen Verschiebung und
   c<sub>w</sub> = 0. Sonst zählt c<sub>w</sub> hoch; nach 10 schwachen Fenstern in Folge wird h gelöscht.

**Kapitel 1: Ruhe.** Ein Herz schlägt stabil mit 70 BPM. Die Periode ist 6000/70 = 85,7 Werte, die
höchste ganzzahlige Spitze liegt bei 86, Stärke etwa 0,9. Die Firmware hält **h = 86**.

**Kapitel 2: drei Rivalen.** Drei Fenster lang gewinnt eine fremde Periode von 105 BPM die höchste
Spitze, Verschiebung 6000/105 ≈ 57. Angenommen r(57) = 0,70 und r(86) = 0,60:

- Gewichtet: w(57) = 0,70 · 743/800 = 0,65; w(86) = 0,60 · 714/800 = 0,54. Die höchste Spitze ist 57.
- Weicht 57 um mehr als 15 % von 86 ab? |57 − 86| = 29, und 15 % von 86 sind 12,9: ja.
- Gibt es nahe 86 (also 74…98) eine Spitze mit mindestens 0,2 · 0,65 = 0,13? Ja, 86 mit 0,54.
- Also gewinnt **86**. Weil die Rivalin mit r = 0,70 stark ist, zählt c<sub>d</sub> auf 1.
- Die gewählte Spitze 86 hat r = 0,60 ≥ 0,4: h bleibt 86.

Nach drei solchen Fenstern steht c<sub>d</sub> = 3, und alle drei melden 70 BPM. Das vierte Fenster ist
wieder sauber: Die neue Spitze liegt bei 86, keine Uneinigkeit, c<sub>d</sub> = 0. Die Störung ist
spurlos vorbei. Genau dieses Szenario prüft der Host-Test `test_held_rate_survives_three_rival_windows`.

**Kapitel 3: echter Sprung.** Jetzt steigt die Herzfrequenz wirklich auf 110 BPM, Periode 6000/110 =
54,5 Werte. Was geschieht?

- **Updates 1 bis 8 nach dem Sprung:** Das 8-s-Fenster enthält noch alte Schläge mit 70 BPM. Die Spitze
  nahe 86 ist noch da und meist hoch genug; die Firmware hält 70 BPM. Ist die neue Spitze schon stark,
  zählt c<sub>d</sub> bereits mit.
- **Spätestens ab Update 8** enthält das Fenster nur noch 110-BPM-Schläge. Verschwindet die Spitze nahe
  86 ganz, wechselt die Firmware sofort.
- **Ungünstigster Fall:** Eine Spitze nahe 86 erreicht weiterhin 0,2 der höchsten. Dann zählt jedes
  Fenster mit starker neuer Spitze eine Uneinigkeit; bei der zehnten wird 110 BPM übernommen.

Zusammen: höchstens 8 Updates, bis das Fenster nur die neue Rate enthält, plus 10 für die Halteregel,
also **spätestens nach 18 Updates (18 s)** meldet das Gerät 110 BPM. So verlangt es die Testspezifikation
im Design, und der Host-Test `test_rate_jump_is_followed_within_18_updates` prüft es.

Wichtig für das Verständnis: Ein Fenster, das schon vor der Spitzensuche scheitert (Übersteuerung,
Stille, kein Muster) oder zu spät analysiert wird, ändert den Haltezustand nicht. Ein Fenster mit Spitze
ändert ihn auch dann, wenn es danach an Bereich oder Stärke scheitert.

> **Im Gerät:** `bpm_applyHoldRule` in bpm.c, Zustand in `struct bpm_hold_rule` (bpm.h) mit `heldShift`,
> `disagreementCount` und `weakUpdateCount`. Konstanten: 15 % (`BPM_HOLD_TOLERANCE_PERCENT`), 0,2
> (`BPM_HOLD_RIVAL_FRACTION`), 10 (`BPM_HOLD_UPDATE_LIMIT`).

Zum Nachschlagen: [D3 im Implementierungsbericht](../implementierungsbericht/04-bpm-erkennung.md#d3-halteregel-gegen-springen).

### Feinbestimmung mit einer Parabel

Die gewählte Spitze ist eine ganze Zahl, die wahre Periode meist nicht: 70 BPM hätten 85,7 Werte. Die
Firmware legt deshalb eine **Parabel** durch die drei ungewichteten Korrelationswerte an der Spitze und
ihren Nachbarn und nimmt deren Scheitel.

**Herleitung Schritt für Schritt.** Man verschiebt die Achse so, dass die Spitze bei t = 0 liegt. Die
drei Punkte heißen (−1, r₋), (0, r₀) und (+1, r₊). Gesucht ist die Parabel p(t) = a t² + b t + c durch alle
drei.

1. Bei t = 0: p(0) = c = r₀.
2. Bei t = −1: a − b + c = r₋.
3. Bei t = +1: a + b + c = r₊.
4. (2) + (3): 2a + 2c = r₋ + r₊, also $a = \tfrac12\,(r_- - 2r_0 + r_+)$.
5. (3) − (2): 2b = r₊ − r₋, also $b = \tfrac12\,(r_+ - r_-)$.
6. Der Scheitel liegt dort, wo die Steigung null ist: p′(t) = 2at + b = 0, also t* = −b/(2a).
7. Einsetzen:

$$\delta = t^* = -\frac{\tfrac12(r_+ - r_-)}{r_- - 2r_0 + r_+} = \frac{\tfrac12\,(r_- - r_+)}{r_- - 2r_0 + r_+}$$

Die verfeinerte Periode ist P = s + δ. Ein Scheitel ist nur dann ein Maximum, wenn die Parabel nach unten
offen ist, also der Nenner (die **Krümmung**) kleiner als 0. Sonst bleibt P = s.

*Rechenbeispiel:* Die Spitze liege bei s = 86 mit r₋ = r(85) = 0,89, r₀ = r(86) = 0,90 und
r₊ = r(87) = 0,85.

- Krümmung: 0,89 − 2 · 0,90 + 0,85 = −0,06 < 0, also wird verfeinert.
- Zähler: ½ · (0,89 − 0,85) = 0,02.
- δ = 0,02 / (−0,06) = **−0,333**, also P = 86 − 0,333 = **85,667** Werte.
- BPM = 6000 / 85,667 = 70,04, gerundet auf 0,1: **70,0 BPM**. Ohne Verfeinerung wären es
  6000/86 = 69,8 BPM gewesen.

**Warum δ auf ±0,5 begrenzt ist.** Die Spitze wurde auf der *gewichteten* Kurve gewählt, die Parabel
liegt aber auf der *ungewichteten*. Weil die Gewichtung nach rechts abfällt, kann die ungewichtete Kurve
an einer gewichteten Spitze noch leicht nach rechts ansteigen. Ein Beispiel: r(85) = 0,880, r(86) = 0,900,
r(87) = 0,901. Gewichtet ist 86 eine Spitze (0,900 · 714 = 642,6 ≥ 0,901 · 713 = 642,4, beide geteilt
durch 800). Die Parabel ergibt aber δ = ½ · (0,880 − 0,901) / (−0,019) = **+0,55**, also einen Scheitel
außerhalb des Intervalls zwischen den Nachbarn. Je flacher die Krümmung, desto weiter liefe er weg. Die
Begrenzung setzt δ hier auf **+0,5**: P = 86,5.

**Von der Periode zur Zahl:**

$$\text{BPM} = \frac{60 \cdot 100}{P} = \frac{6000}{P},\ \text{gerundet auf } 0{,}1\ \text{BPM}$$

Die Rundung auf 0,1 BPM passt zur Auflösung, mit der die Sitzungsauswertung (5.7) die Werte sammelt.

> **Im Gerät:** `bpm_refinePeriod` in bpm.c (`BPM_REFINEMENT_OFFSET_LIMIT` = 0,5); die Umrechnung und
> Rundung steht in `bpm_decidePeriod`: `roundf(6000 / P · 10) / 10`.

## 5.6 Qualitätsprüfungen: Übersteuerung, Stille, Stärke

Eine Zahl ist nur dann nützlich, wenn sie stimmt. Jedes Fenster durchläuft deshalb Prüfungen; die erste,
die scheitert, ist der **Ablehnungsgrund**, und danach rechnet die Firmware an diesem Fenster nichts mehr.

| Prüfung | wann | Grund (`enum bpm_reason`) | warum |
|---|---|---|---|
| höchstens 1 % übersteuert | vor der Korrelation | `CLIPPING` | Übersteuerung schneidet die lautesten Teile aus der Hüllkurve |
| höchstens 1 % still | vor der Korrelation | `NO_MICROPHONE_SIGNAL` | eine Folge exakter Nullen heißt: kein Mikrofonsignal |
| Mittelwert > 0, Werte nicht alle gleich | Logarithmus-Schritt | `NO_REPEAT` | ohne Variation kein Muster |
| eine Spitze zwischen 30 und 200 | Spitzensuche | `NO_REPEAT` | keine Wiederholung im Bereich |
| 30,0 ≤ BPM ≤ 200,0 nach Rundung | nach der Parabel | `OUTSIDE_RANGE` | die Verfeinerung kann eine Randspitze hinausschieben |
| Stärke ≥ 0,4 | nach der Parabel | `WEAK_REPEAT` | darunter ist Wiederholung nicht von Rauschen zu unterscheiden |
| Kopie intakt, Update nicht ersetzt | im Worker | `ANALYSIS_LATE` | der Worker war zu langsam (5.8) |

### Übersteuerung und Stille zählen

Der BPM-Filter würde eine Übersteuerung verstecken: Abgeschnittene Spitzen sehen nach dem Filter wie
normale Werte aus. Deshalb zählt der Audio-Thread an den **ungefilterten** 24-Bit-Werten jedes Blocks
(Kapitel [1.4](01-grundlagen-digitales-audio.md#14-bitbreite-wie-fein-jede-messung-ist)):

- **übersteuert:** genau +8 388 607 oder −8 388 608, der äußerste 24-Bit-Code;
- **still:** genau 0. Ein Mikrofon mit seinem Eigenrauschen liefert praktisch nie eine Folge exakter
  Nullen; ein fehlendes oder ausgefallenes schon.

*Rechenbeispiel:* Ein Fenster umfasst 800 Hüllkurvenwerte zu je 160 Abtastwerten, also 128 000
Mikrofonwerte. 1 % davon sind **1 280** Werte, bei 16 kHz also 80 ms. Sind mehr als 1 280 Werte
übersteuert, wird das Fenster mit `CLIPPING` abgelehnt; genau 1 280 sind noch erlaubt. Diese Prüfungen
laufen vor der Korrelation und sparen dann deren Rechenzeit.

> **Im Gerät:** `audio_countClippedAndSilentSamples` (audio_processing.c) zählt je Block. Der
> Audio-Thread summiert die Zählungen je Sekunde, hält die letzten 8 Summen in `intervalHistory` und
> übergibt die Fenstersumme mit der Aktualisierung (`audio_closeUpdateInterval` in audio_bpm.c).
> `bpm_decideWindow` vergleicht sie mit der Grenze.

### Die Stärkegrenze 0,4: Wie viel Korrelation liefert reiner Zufall?

Die **Stärke** eines Fensters ist die ungewichtete Korrelation r an der gewählten ganzzahligen Spitze.
Warum muss sie mindestens 0,4 sein?

Auch reines Rauschen erzeugt Korrelationsspitzen. Die Designbegründung schätzt ihre Größe so ab: Wegen
des 5-Hz-Tiefpasses ändert sich die Hüllkurve nur etwa alle 0,1 s merklich. Ein 8-s-Fenster enthält
daher nur rund 8 / 0,1 = **80 voneinander unabhängige Werte**, nicht 800. Die Korrelation zwischen
unabhängigen Zufallswerten streut bei einer Verschiebung etwa mit

$$\frac{1}{\sqrt{80}} \approx 0{,}11.$$

Die Firmware sucht aber das Maximum über 171 Verschiebungen (30 bis 200). Das Maximum vieler zufälliger
Werte liegt deutlich über ihrer typischen Streuung. Die Grenze 0,4 liegt beim 3,6-Fachen von 0,11.

Weil diese Abschätzung grob ist, wurde sie im Design mit einer Simulation geprüft: weißes Rauschen durch
BPM-Filter und Hüllkurve, 200 Sitzungen zu 15 s mit je 8 Fenstern. Gezählt wurde, wie oft die Stärke der
höchsten Spitze eine Grenze erreicht:

| Grenze | Rauschfenster darüber (von 1 600) | Rauschsitzungen, die gültig würden (von 200) |
|---|---|---|
| 0,1 | 95 % | 98,5 % |
| 0,2 | 39 % | 37 % |
| 0,3 | 5,3 % | 0,5 % |
| 0,4 | 0,13 % | 0 |

Median der Rauschstärke 0,18, 99,9-Perzentil 0,40. Eine eigene, vereinfachte Nachrechnung (ohne
Schnellere-Rate-Prüfung und Halteregel, Skript im
[Anhang des Implementierungsberichts](../implementierungsbericht/10-anhang-nachrechnungen.md)) ergibt
dieselbe Größenordnung: 95,8 % / 38,4 % / 2,6 % / 0,06 % über 0,1 / 0,2 / 0,3 / 0,4, Median 0,183,
99,9-Perzentil 0,367.

Bei 0,4 wird ein reines Rauschfenster also fast nie angenommen, und die Sitzungsauswertung (5.7) fängt
das seltene doch angenommene ab. Ein echtes Herzmuster wiederholt sich in jedem Schlag und erreicht
Stärken nahe 1.

Zum Nachschlagen: [Herleitung der Stärkegrenze](../implementierungsbericht/04-bpm-erkennung.md#herleitung-der-stärkegrenze-04).

## 5.7 Vom Fenster zur Sitzung

### Das gleitende Fenster

Eine **Sitzung** ist eine Messung vom Start bis zum Stopp. Die erste Schätzung kommt, sobald 8 s
Hüllkurve vorliegen, danach jede Sekunde eine. Jedes Fenster umfasst die letzten 8 s. Eine Sitzung von
15 s ergibt so 8 Fenster (Strich = 1 s):

```
Zeit (s)      0   2   4   6   8   10  12  14
              |-|-|-|-|-|-|-|-|-|-|-|-|-|-|-|
Fenster  8 s  [===============)                 0 bis 8 s
Fenster  9 s    [===============)               1 bis 9 s
Fenster 10 s      [===============)             2 bis 10 s
Fenster 11 s        [===============)           3 bis 11 s
Fenster 12 s          [===============)         4 bis 12 s
Fenster 13 s            [===============)       5 bis 13 s
Fenster 14 s              [===============)     6 bis 14 s
Fenster 15 s                [===============)   7 bis 15 s
```

Benachbarte Fenster überlappen sich um 7 s. Jede Sekunde Signal steckt in bis zu 8 Fenstern. Jedes Fenster
liefert entweder einen BPM-Wert (angenommen) oder einen Grund (abgelehnt).

### Der Median statt des Mittelwerts

Aus den angenommenen Werten soll **eine** Zahl werden. Die Firmware nimmt den **Median**: Man sortiert
die Werte und nimmt den mittleren; bei gerader Anzahl den Mittelwert der beiden mittleren. Ein einzelner
Ausreißer verschiebt den Median kaum, den Mittelwert dagegen stark.

*Rechenbeispiel:* Acht angenommene Fenster melden 71,0 / 71,2 / 71,4 / 71,6 / 71,8 / 72,0 / 72,2 /
90,0 BPM. Das letzte ist ein Ausreißer, etwa ein Fenster mit falsch gewählter Spitze.

- Sortiert sind es schon. Bei 8 Werten sind die Positionen 3 und 4 (gezählt ab 0) die mittleren: 71,6 und
  71,8.
- Median = (71,6 + 71,8) / 2 = **71,7 BPM**.
- Zum Vergleich der Mittelwert: 591,2 / 8 = 73,9 BPM. Der eine Ausreißer hätte ihn um über 2 BPM verzogen.

**Wie die Firmware sortiert, ohne zu sortieren.** Sie speichert die Werte nicht einzeln, sondern zählt sie
in einem **Histogramm**: eine Zählerliste mit einer Klasse je 0,1 BPM von 30,0 bis 200,0, also **1 701
Klassen** zu je 4 Byte (6 804 Byte). Ein Wert landet in Klasse round((BPM − 30) · 10).

| Wert | 71,0 | 71,2 | 71,4 | 71,6 | 71,8 | 72,0 | 72,2 | 90,0 |
|---|---|---|---|---|---|---|---|---|
| Klasse | 410 | 412 | 414 | 416 | 418 | 420 | 422 | 600 |

Um den Wert an Position 3 zu finden, läuft die Firmware von Klasse 0 aufwärts und summiert die Zähler,
bis die Summe größer als 3 ist: Das passiert bei Klasse 416 (Summe 4). Position 4 liegt in Klasse 418.
Median-Klasse (416 + 418) / 2 = 417, also BPM = 30 + 417/10 = **71,7**. Das Histogramm hat für jede
Sitzungslänge dieselbe feste Größe, und ein 32-Bit-Zähler läuft bei einem Fenster je Sekunde erst nach
über 136 Jahren über.

> **Im Gerät:** `bpm_collectDecision` zählt jedes Fenster ein, `bpm_findHistogramBin` sucht eine Position
> durch Aufsummieren, `bpm_finalizeSession` bildet den Median (alles in bpm.c).

### Abdeckung: Welcher Teil der Sitzung ist belegt?

Die **Abdeckung** misst, welcher Teil der Sitzung in mindestens einem angenommenen Fenster liegt, also die
Länge der Vereinigung aller angenommenen Fensterintervalle. Weil Fenster zeitlich geordnet ankommen, braucht
die Firmware dafür keine Liste, sondern nur zwei Zahlen: die bisher abgedeckte Länge und das Ende E der
abgedeckten Spanne. Für ein neues angenommenes Intervall [a, e):

- a ≥ E (keine Überlappung): abgedeckt += e − a, E = e;
- sonst, wenn e > E (teilweise neu): abgedeckt += e − E, E = e;
- sonst: nichts (schon abgedeckt).

*Rechenbeispiel 1 (15-s-Sitzung, Reiben bei 13,5 s):* Die Fenster 14 s (6 bis 14 s) und 15 s (7 bis
15 s) enthalten das Reiben und werden abgelehnt. Angenommen sind die Fenster 8 bis 13 s.

| Fenster | Intervall | Fall | abgedeckt | E |
|---|---|---|---|---|
| 8 s | [0, 8) | a = 0 ≥ E = 0 | 8 s | 8 |
| 9 s | [1, 9) | a < E, e = 9 > 8 | 9 s | 9 |
| 10 s | [2, 10) | dito | 10 s | 10 |
| 11 s | [3, 11) | dito | 11 s | 11 |
| 12 s | [4, 12) | dito | 12 s | 12 |
| 13 s | [5, 13) | dito | 13 s | 13 |

Abdeckung 13 s von 15 s = 86,7 %. Überlappungen zählen genau einmal.

*Rechenbeispiel 2 (Lücke):* In einer längeren Sitzung seien nur die Fenster 8 s, [0, 8), und 20 s,
[12, 20), angenommen. Das zweite beginnt bei a = 12 ≥ E = 8, zählt also voll: 8 + 8 = 16 s. Die Lücke von
8 bis 12 s bleibt unbelegt.

Im Code zählt die Firmware in Mikrofon-Abtastwerten statt Sekunden: Das Fenster mit Zählerstand u (5.8)
umfasst die Abtastwerte (u − 800) · 160 bis u · 160 − 1.

### Gültig oder ungültig

Eine Sitzung muss mindestens **15 s** (240 000 Abtastwerte) dauern; eine kürzere wird abgebrochen und
liefert kein Ergebnis. Eine Sitzung ab 15 s ist **gültig**, wenn beide Bedingungen gelten:

| Bedingung | Formel im Code |
|---|---|
| **Anteil:** mindestens die Hälfte der Fensterentscheidungen ist angenommen | angenommen > 0 und 2 · angenommen ≥ angenommen + abgelehnt |
| **Abdeckung:** mindestens 80 % der Sitzungslänge | 100 · abgedeckt ≥ 80 · Sitzungslänge |

Dann ist das Ergebnis der Median. Sonst ist es **ungültig** und trägt nur einen Grund, keine Zahl.

**Warum beide?** Jedes Fenster spannt 8 s. Das erste und das letzte angenommene Fenster allein können
eine 15-s-Sitzung schon vollständig abdecken; nur der Anteil merkt dann, dass dazwischen alles gestört war.
Umgekehrt ließe der Anteil allein eine Sitzung bestehen, deren angenommene Fenster alle am Anfang liegen;
das fängt die Abdeckung.

**Vier Beispielsitzungen von 15 s** (Fenster bei 8, 9, …, 15 s):

| Sitzung | angenommen | Anteil erfüllt? | Abdeckung | Ergebnis |
|---|---|---|---|---|
| sauber | 8 von 8 | ja | 15 s = 100 % | gültig, Median der 8 |
| Reiben von 9 bis 13 s | 2 (8 s, 9 s) | nein: 2 · 2 = 4 < 8 | 9 s = 60 % | ungültig, schwache Wiederholung |
| Klopfen bei 7 s, übersteuert, in jedem Fenster | 0 | nein | 0 % | ungültig, Übersteuerung |
| Klopfen bei 11,5 s | 4 (8–11 s) | ja: 2 · 4 = 8 ≥ 8 | 11 s = 73 % | ungültig, Übersteuerung |

Die letzte Zeile zeigt, wozu die Abdeckung da ist: Der Anteil ist gerade erfüllt, aber die letzten 4 s
der Sitzung sind durch kein angenommenes Fenster belegt.

### Welcher Grund gewinnt

Ist die Sitzung ungültig, meldet sie den **häufigsten** Ablehnungsgrund. Bei Gleichstand gewinnt der, der
in dieser Reihenfolge zuerst steht: Übersteuerung, kein Mikrofonsignal, kein Wiederholmuster, außerhalb
des Bereichs, schwache Wiederholung, Analyse zu spät.

*Rechenbeispiel:* 3 Fenster abgelehnt wegen schwacher Wiederholung, 3 wegen Übersteuerung, 2 angenommen.
Der Anteil ist mit 2 · 2 = 4 < 8 verfehlt, die Sitzung also ungültig. Gleichstand 3 : 3, Übersteuerung
steht weiter vorn: Grund **Übersteuerung**.

Jede Sitzung beginnt mit leerem Histogramm, leeren Zählern und leerer Halteregel. Ein Ergebnis enthält
deshalb nie eine Zahl aus einer früheren Sitzung.

> **Im Gerät:** `bpm_finalizeSession`, `bpm_findMostFrequentReason` und die Tabelle
> `bpm_ReasonPriority` in bpm.c; `bpm_beginSession` setzt den ganzen Zustand per `memset` auf 0.

Zum Nachschlagen: [Stufe E im Implementierungsbericht](../implementierungsbericht/04-bpm-erkennung.md#48-stufe-e-sitzungsergebnis).

## 5.8 Zwei Threads ohne Sperre

### Wer was tut

Zwei Threads arbeiten an der Herzfrequenz (Grundlagen: Threads und Prioritäten in Kapitel
[2.10](02-grundlagen-mikrocontroller-rtos.md#210-das-echtzeitbetriebssystem-und-seine-threads) und
[2.11](02-grundlagen-mikrocontroller-rtos.md#211-prioritäten-in-zephyr), Semaphor in
[2.15](02-grundlagen-mikrocontroller-rtos.md#215-werkzeuge-zur-zusammenarbeit-von-threads), Race Condition
und Sperren in [2.16](02-grundlagen-mikrocontroller-rtos.md#216-race-condition-wenn-zwei-threads-sich-in-die-quere-kommen)
und [2.17](02-grundlagen-mikrocontroller-rtos.md#217-sperren-spinlock-und-mutex)):

| Thread | Priorität | Aufgabe |
|---|---|---|
| Audio-Thread | 1 (hoch) | jeden 4-ms-Block verarbeiten, Hüllkurve schreiben, Signale geben |
| BPM-Worker | 7 (niedriger) | einmal je Sekunde ein Fenster analysieren |

In Zephyr hat die kleinere Zahl Vorrang ([zephyr_kernel_services_docs](../quellen.md#zephyr_kernel_services_docs),
Scheduling). Der Audio-Thread kann den Worker also jederzeit unterbrechen, nicht umgekehrt. Der Worker
liegt mit 7 unter `L2_CONTROL` (5) und über `L2_COMMUNICATION` (10).

Die Grundregel: **Der Audio-Thread wartet nie auf den Worker.** Würde er warten, könnte er seinen
nächsten 4-ms-Block verpassen, und man hörte einen Aussetzer (Kapitel
[2.18](02-grundlagen-mikrocontroller-rtos.md#218-warum-ein-wichtiger-thread-nie-auf-einen-unwichtigen-warten-darf)). Eine **Sperre** (engl. *lock*, z. B. ein Mutex) wäre der
übliche Weg, gemeinsame Daten zu schützen, aber wer eine belegte Sperre will, muss warten. Deshalb tauschen
die beiden Threads ihre Daten ohne Sperre aus. Dafür gibt es drei Werkzeuge: einen Ringspeicher mit
Reserve, eine Sequenzsperre und Signal-Bits.

### Werkzeug 1: Ringspeicher mit 100 Werten Reserve

Die Hüllkurvenwerte landen in einem **Ringspeicher**: einem Feld mit 900 Plätzen, in das der Audio-Thread
reihum schreibt. Wert Nummer i (gezählt ab Sitzungsbeginn) liegt auf Platz i mod 900; nach Platz 899 geht
es bei 0 weiter, und der älteste Wert wird überschrieben.

Ein Fenster braucht 800 Werte. Die übrigen 100 sind **Reserve**. Beispiel für das Fenster mit
Zählerstand u = 1500 (Werte 700 bis 1499):

```
Platz:    0 ............... 599 | 600 ........ 699 | 700 .............. 899
Inhalt:   Werte 900 … 1499      | Reserve:         | Werte 700 … 899
          (neuerer Teil des     | hier landen die  | (älterer Teil des
           Fensters)            | Werte 1500…1599  |  Fensters)
                                                   ▲
                    Wert 1600 würde hier (Platz 700) den ältesten Fensterwert überschreiben
```

Während der Worker das Fenster kopiert, schreibt der Audio-Thread weiter, aber zuerst in die Reserve. Erst
Wert 1600, also 1 s später (100 Werte bei 100 Werten je Sekunde), würde einen Fensterwert überschreiben.
**Die Reserve gibt dem Worker genau eine Sekunde Zeit für die Kopie.**

### Woran der Worker erkennt, dass seine Kopie intakt ist

Der Ringspeicher hat einen Zähler `startedCount`: die Zahl der Werte, deren Schreiben **begonnen** hat.
Die Reihenfolge ist entscheidend:

- **Schreiber** (Audio-Thread), für Wert i: erst `startedCount = i + 1` setzen, dann den Wert auf Platz
  i mod 900 schreiben.
- **Leser** (Worker), für Update u: erst die 800 Werte kopieren, dann `startedCount` = S lesen. Die Kopie
  ist intakt genau dann, wenn **S − u ≤ 100**.

Man kann es sich wie ein Schild vorstellen: Bevor der Audio-Thread einen Platz überschreibt, hängt er das
Schild „ich fange Wert i an“ auf. Der Worker schaut **nach** dem Kopieren auf das Schild.

**Warum das ein Beweis ist.** Der älteste kopierte Wert hat den Index u − 800. Ihn überschreibt erst der
Wert mit Index (u − 800) + 900 = u + 100. Bevor dieser geschrieben wird, steht `startedCount` schon auf
u + 101. Hat der Worker beim Kopieren einen überschriebenen Wert erwischt, sieht er danach also mindestens
S = u + 101 und verwirft die Kopie. Sieht er S ≤ u + 100, hat das Schreiben von Wert u + 100 noch nicht
begonnen, und kein Fensterwert ist überschrieben.

*Rechenbeispiel:* Update u = 1500. Der Worker liest nach dem Kopieren S = 1545: 45 ≤ 100, die Kopie ist
intakt. War der Worker aber über eine Sekunde aufgehalten und liest S = 1612: 112 > 100, die Kopie wird
verworfen und zählt als „Analyse zu spät“.

Dass die Reihenfolge „erst Schild, dann Wert“ beim Schreiber und „erst Werte, dann Schild“ beim Leser
wirklich so ausgeführt wird, garantieren zwei **Fences** (Speicherbarrieren): eine Release-Fence beim
Schreiber zwischen Schild und Wert, eine Acquire-Fence beim Leser zwischen Werten und Schild. Ohne sie
dürften Compiler und Prozessor die Zugriffe umordnen. Auf dem Einkernbetrieb des ESP32-S3 (Zephyr läuft
hier auf einem Kern) verhindert eine Fence vor allem, dass der Compiler Zugriffe über sie hinweg verschiebt.

> **Im Gerät:** `bpm_writeEnvelopeValue` und `bpm_copyWindow` in bpm.c, `struct bpm_envelope_store` in
> bpm.h. Die Werte liegen als `atomic_uint` mit dem Bitmuster des `float` im Speicher, damit jeder Zugriff
> atomar ist. Konstanten: `BPM_STORE_SIZE` = 900 = `BPM_WINDOW_SIZE` + `BPM_UPDATE_INTERVAL`.

### Werkzeug 2: die Sequenzsperre für den Aktualisierungsdatensatz

Jede Sekunde schreibt der Audio-Thread einen kleinen **Aktualisierungsdatensatz**: den Zählerstand u
(800, 900, 1 000, …) und die Übersteuerungs- und Stillezahlen des Fensters. Er besteht aus drei Zahlen.
Liest der Worker sie, während der Audio-Thread sie gerade neu schreibt, könnte er eine Mischung aus altem
und neuem Datensatz bekommen.

Die Lösung heißt **Sequenzsperre** (engl. *seqlock*). Neben dem Datensatz steht eine Folgenummer `seq`:

- **gerade** heißt: Der Datensatz ist vollständig;
- **ungerade** heißt: Der Audio-Thread schreibt gerade.

```
Schreiber:  seq ← seq + 1 (ungerade) → Release-Fence → drei Felder schreiben → seq ← seq + 1 (gerade)
Leser:      s1 ← seq → drei Felder lesen → Acquire-Fence → s2 ← seq
            ist s1 ungerade oder s1 ≠ s2: alles nochmal
```

Der Schreiber wartet nie. Der Leser wiederholt notfalls, bis er einen Datensatz erwischt, während dessen
Lesens niemand geschrieben hat.

*Rechenbeispiel, Schritt für Schritt:* Im Datensatz steht Update 1400 mit 0 übersteuerten und 3 stillen
Werten, seq = 14.

| Schritt | Audio-Thread (Schreiber) | Worker (Leser) | seq | Datensatz |
|---|---|---|---|---|
| 1 | – | liest s1 = 14 | 14 | 1400 / 0 / 3 |
| 2 | – | liest Zählerstand = 1400 | 14 | 1400 / 0 / 3 |
| 3 | unterbricht den Worker: seq ← 15 | pausiert | 15 | 1400 / 0 / 3 |
| 4 | schreibt 1500 / 0 / 5 | pausiert | 15 | 1500 / 0 / 5 |
| 5 | seq ← 16, fertig | pausiert | 16 | 1500 / 0 / 5 |
| 6 | – | liest übersteuert = 0, still = 5 | 16 | |
| 7 | – | liest s2 = 16 ≠ 14 → verwerfen, nochmal | 16 | |
| 8 | – | s1 = 16, liest 1500 / 0 / 5, s2 = 16 → fertig | 16 | |

In Schritt 6 hätte der Worker den Zählerstand 1400 mit der Stillezahl von 1500 kombiniert. Der Vergleich
in Schritt 7 entdeckt das, und der zweite Versuch liefert einen stimmigen Datensatz.

Diese Variante mit Fences ist im C11/C++11-Speichermodell korrekt, wenn alle gemeinsam genutzten Felder atomar
sind ([boehm_seqlocks_2012](../quellen.md#boehm_seqlocks_2012)); deshalb sind alle Felder `atomic_uint`.

> **Im Gerät:** `audio_writeUpdateRecord` und `audio_readUpdateRecord` in audio_bpm.c;
> `audio_closeUpdateInterval` schreibt den Datensatz, sobald der Zähler ein Vielfaches von 100 erreicht und
> mindestens 800 ist.

### Werkzeug 3: Signal-Bits und ein Semaphor

Neben den Aktualisierungen gibt es drei einmalige Ereignisse. Jedes hat ein Bit in einem gemeinsamen
Wort `pendingSignals`:

| Signal | Bit | Zusatzdaten |
|---|---|---|
| Beginn | 1 | Sitzungsidentität |
| Mindestlänge (15 s) erreicht | 2 | – |
| Ende | 4 | Sitzungslänge, letzter Zählerstand |

Der Audio-Thread schreibt erst die Zusatzdaten und setzt dann das Bit mit einem atomaren ODER
(`atomic_fetch_or` mit Release-Ordnung). Der Worker holt alle Bits auf einmal und setzt sie dabei auf 0
(`atomic_exchange`). Danach liest er die Zusatzdaten. Ein Bit kann so nie verloren gehen: Was nach dem
Abholen gesetzt wird, bleibt bis zum nächsten Abholen stehen.

Zum Aufwecken gibt der Audio-Thread nach jedem Signal ein **Semaphor** mit Höchststand 1
([zephyr_kernel_services_docs](../quellen.md#zephyr_kernel_services_docs), Semaphores). Kommen zwei Signale,
bevor der Worker läuft, bleibt der Stand bei 1, und der Worker wacht einmal auf. Das genügt, weil er bei
jedem Aufwachen alle Bits und den neuesten Datensatz abarbeitet.

### Die Reihenfolge im Worker

Bei jedem Aufwachen behandelt der Worker die Signale immer in dieser Reihenfolge:

**Beginn → Aktualisierung → Mindestlänge → Ende**

- Beginn zuerst, damit eine Aktualisierung der neuen Sitzung auf geleertem Zustand rechnet.
- Aktualisierung vor dem Ende, damit eine noch fällige Analyse in das Ergebnis eingeht.
- Ausnahme: Endet die Sitzung vor 15 s, wird sie abgebrochen, und die offene Aktualisierung wird gar nicht
  erst analysiert.

> **Im Gerät:** `audio_runBpmWorkerStep` in audio_bpm.c. Was in welchem Zustand passiert, entscheidet die
> reine Funktion `audio_decideBpmAction` ohne Seiteneffekte; sie ist auf dem Host vollständig getestet.

### Jedes fällige Fenster zählt genau einmal: `lastHandledCount`

Der Worker merkt sich den Zählerstand des zuletzt bearbeiteten Updates, `lastHandledCount`. Liegt der
neue Datensatz mehr als 100 darüber, hat der Audio-Thread inzwischen Updates ersetzt, und jedes ersetzte
zählt als „Analyse zu spät“:

$$\text{ersetzt} = \frac{u - \text{lastHandledCount}}{100} - 1$$

Beim Beginn setzt der Worker **`lastHandledCount = 700`** (= 800 − 100). Warum gerade 700?

- Das erste Update hat den Zählerstand 800: (800 − 700)/100 − 1 = **0** ersetzte. Mit 0 als Startwert wären
  es fälschlich (800 − 0)/100 − 1 = 7 gewesen.
- Der Beginn ersetzt außerdem den Datensatz der vorigen Sitzung durch einen leeren mit Zählerstand 0.
  Weil 0 nicht größer als 700 ist, gilt er nicht als neues Update.

*Rechenbeispiel:* Der Worker hat Update 900 bearbeitet und wird dann über zwei Sekunden aufgehalten. Beim
nächsten Lesen steht im Datensatz 1100. Ersetzt: (1100 − 900)/100 − 1 = **1** (Update 1000). Dann kopiert
er das Fenster 1100; ist die Kopie nicht intakt, kommt noch 1 hinzu. Beim Ende gilt dasselbe: Hat der
Audio-Thread zuletzt 1500 signalisiert und der Worker zuletzt 1400 bearbeitet, zählt 1 Fenster als zu spät.

### Berichte an `L2_CONTROL`

Der Worker meldet seine Ergebnisse an `L2_CONTROL`, das die Bedienung und Anzeige steuert (Kapitel
[6](06-steuerung-verstehen.md)):

| Bericht | Weg | kann verloren gehen? |
|---|---|---|
| Fensterentscheidung (angenommen + BPM oder Grund) | Ereigniswarteschlange von `L2_CONTROL`, ohne Warten | ja; sie dient nur der Beobachtung, `L2_CONTROL` schreibt sie ins Debug-Log |
| Mindestlänge erreicht | Ablageplatz unter einem Spinlock, dann Signal | nein |
| Sitzungsergebnis (abgebrochen / gültig + BPM / ungültig + Grund) | Ablageplatz unter einem Spinlock, dann Signal | nein |

Ein **Spinlock** ist eine sehr kurze Sperre, die hier nur das Kopieren weniger Zahlen schützt. Eine
volle Ereigniswarteschlange kann so das Ergebnis nie blockieren.

> **Im Gerät:** `audio_publishBpmReports` in audio.c, aufgerufen in der Schleife `audio_bpmWorkerThread`.

Zum Nachschlagen: [Sitzungsablauf und Worker-Protokoll](../implementierungsbericht/04-bpm-erkennung.md#49-sitzungsablauf-und-worker-protokoll).

## 5.9 Laufzeit, Grenzen und offene Punkte

### Wie lange eine Analyse dauert

Das Design gibt dem Worker **4 ms Prozessorzeit** je Aktualisierung vor und **100 ms** vom Signal bis zur
Entscheidung. Gemessen wurde am 2026-12-01 auf dem Gerät mit der Firmware `f44852ca`
([Messprotokoll](../../Development/system/testing/evidence/2026-12-01-target-bpm-timing-and-delivery.md)):

| Größe | Vorgabe | gemessen mit `-Os` (631 Updates) | nach Optimierung (33 Updates, 2026-12-02) |
|---|---|---|---|
| Prozessorzeit je Update | ≤ 4 ms | 8,64 ms (Median) | **4,40 ms** Median, 4,42 ms Maximum |
| davon Korrelation | – | 7,47 ms | 3,13 ms |
| Signal bis Entscheidung | ≤ 100 ms | 9,0 ms Median, 15,3 ms Maximum | 4,66 ms Median, 5,42 ms Maximum |
| Rechenzeit je Audio-Block | ≤ 3 ms | 85,8 µs Mittel, 398 µs Maximum, 0 verlorene Blöcke | – |

Die Werte nach der Optimierung stammen aus einem Kommentar vom 2026-12-02 in GitHub-Issue #248 (Commit
`35d49c3`). Die Hüllkurve (Stufe A) kostet im Audio-Thread nur zwei Multiplikationen mit Addition je
Abtastwert; der Audio-Block bleibt weit unter seinem Budget.

**Warum es zuerst doppelt so lange dauerte.** Die Designschätzung war ≈ 4 Takte je MAC und ≈ 150 je
Logarithmus: 126 270 · 4 + 800 · 150 ≈ 625 000 Takte, bei 240 MHz ≈ 2,6 ms. Gemessen wurden aber
13,0 Takte je MAC. Der Blick in den erzeugten Maschinencode zeigte zwei Ursachen:

- **Akkumulator auf dem Stack:** Die laufende Summe (der *Akkumulator*) gehört in ein Register des
  Prozessors, den schnellsten Speicher überhaupt. Mit der Option `-Os` (auf kleinen Code optimieren)
  schrieb der Compiler sie in jeder Schleifenrunde in den Arbeitsspeicher (den Stack) und las sie wieder
  zurück. Das kostet je Runde zwei zusätzliche Speicherzugriffe.
- **Kein fused multiply-add:** Der Prozessor kann a · b + c in **einem** Befehl rechnen (`madd.s`,
  *fused multiply-add*). Der Compiler hatte Multiplikation und Addition getrennt gelassen.

Die Firmware übersetzt deshalb nur bpm.c mit `-O2` (auf Geschwindigkeit optimieren), was die Summe im
Register hält, und mit `-ffp-contract=fast`, was das Zusammenfassen zu `madd.s` erlaubt. Die Korrelation
sank von 7,47 auf 3,13 ms; mit dem Logarithmus-Schritt (1,05 ms) und Kopie, Entscheidung und Sammeln
ergeben sich 4,40 ms.

Funktional ist das unkritisch: Bis zur 100-ms-Grenze bleibt viel Abstand, und der Worker läuft unter dem
Audio-Thread. Die Vorgabe von 4 ms ist aber knapp **nicht erreicht**; Issue #248 ist offen. Der Stack des
Workers (2 048 Byte) war bei der Messung zu 720 Byte belegt, 64,8 % frei.

> **Im Gerät:** Die Compileroptionen für bpm.c stehen in der CMakeLists.txt der Anwendung
> (`set_source_files_properties` mit `-O2;-ffp-contract=fast`).

### Was noch nicht validiert ist

- **Formale Genauigkeitsprüfung offen.** Die Abnahme nach REQ-06 (13 Sitzungen gegen ein Pulsoximeter,
  ±5 BPM bzw. ±10 %) ist nicht durchgeführt. Es gibt zwei explorative Einzelsitzungen vom 2026-12-01:
  84,8 BPM gegen Oximeter 84–89 BPM (42 s) und 86,7 BPM gegen etwa 80–97 BPM (11 min, 99,95 % abgedeckt)
  ([Messprotokoll](../../Development/system/testing/evidence/2026-12-01-target-bpm-timing-and-delivery.md)).
- **Parameter sind Ingenieurentscheidungen.** Die Grenzen 0,4 / 0,6 / 0,95 / 15 % / 10 Updates / 1 % /
  50 % / 80 % sind im Design hergeleitet oder per Simulation gestützt, aber nicht an einem klinischen
  Datensatz optimiert.
- **Unregelmäßiger Rhythmus.** Das Verfahren setzt ein sich wiederholendes Muster voraus. Bei stark
  unregelmäßigem Rhythmus sinkt die Stärke, und das Ergebnis wird eher ungültig als falsch. Das ist gewollt
  (lieber ein Grund als eine falsche Zahl), aber nicht systematisch untersucht.

### Was noch fehlt: die Stillstandsüberwachung

Das Design sieht vor, dass das Modul `MONITOR` einen hängenden BPM-Worker erkennt: Hat er 2 s lang keinen
Fortschritt gemacht, obwohl Arbeit ansteht, meldet `MONITOR` den Fehler `HEART_RATE_WORKER_STALL`. Im Stand
`d9cb61a3` ist `MONITOR` aber ein leeres Modul („contains no logic“), und der Worker führt weder ein
Busy-Flag noch einen Fortschrittszähler. Der Fehlercode existiert im Fehlerkatalog, wird aber nie
ausgelöst. Hinge der Worker, wartete `L2_CONTROL` nach dem Stopp im Zustand `CONTROL_STATE_ANALYSING`
ohne Zeitgrenze auf das Sitzungsergebnis, und kein eigener Fehler würde angezeigt.

Zum Nachschlagen: [Laufzeit](../implementierungsbericht/04-bpm-erkennung.md#410-laufzeit-und-speicher-gemessen)
und [Grenzen](../implementierungsbericht/04-bpm-erkennung.md#411-grenzen-und-implementierungsstand) im Implementierungsbericht.

## 5.10 Zusammenfassung

| Begriff | Bedeutung | Wert im Gerät |
|---|---|---|
| Herzfrequenz, Periode | Schläge je Minute; Zeit von Schlag zu Schlag | 30–200 BPM; T = 60 s / BPM |
| Hüllkurve | Lautheit über der Zeit | gleichrichten, 2 × 5 Hz glätten, 100 Werte/s |
| Glätten vor Ausdünnen | verhindert Aliasing | −3,2 dB bei 3,33 Hz, −40,1 dB bei 50 Hz |
| Auflösung | BPM-Änderung je 10-ms-Schritt | ≈ R²/6000, 0,6 BPM bei 60 BPM |
| Fenster | analysierter Ausschnitt | 800 Werte = 8 s, jede Sekunde neu |
| Logarithmus-Schritt | dämpft einzelne laute Ereignisse | ln(1 + v/Mittelwert), dann Mittelwert ab |
| normierte Autokorrelation | Ähnlichkeit mit verschobener Kopie | −1 … 1; Verschiebungen 19–201 |
| Gewichtung | bevorzugt die kürzere Periode | r · (800 − s)/800 |
| Schnellere-Rate-Prüfung | gegen halbierte Rate | Teiler 4, 3, 2; ±10 %; 0,6 bzw. 0,95 ab 70 BPM |
| Halteregel | gegen Springen | ±15 %, 0,2, 10 Updates; Sprung spätestens nach 18 |
| Parabel | Periode zwischen den Schritten | δ = ½(r₋ − r₊)/(r₋ − 2r₀ + r₊), \|δ\| ≤ 0,5 |
| Prüfungen | Grund statt falscher Zahl | ≤ 1 % (1 280) übersteuert/still, Stärke ≥ 0,4 |
| Sitzungsergebnis | eine Zahl oder ein Grund | ≥ 15 s; Median; Anteil ≥ 50 %, Abdeckung ≥ 80 % |
| Zusammenarbeit der Threads | ohne Sperre | Ring 900 = 800 + 100 Reserve, Seqlock, Signal-Bits |
| Laufzeit je Update | gemessen | 8,64 ms mit `-Os`, 4,40 ms nach Optimierung; Vorgabe 4 ms |

**Prüffragen zum Selbsttest**

1. Welche Verschiebung in Hüllkurvenwerten gehört zu 120 BPM? *(6000/120 = 50 Werte, also 0,5 s)*
2. Warum glättet die Firmware die gleichgerichtete Kurve, bevor sie nur jeden 160. Wert behält?
   *(Nach dem Ausdünnen sind nur Frequenzen bis 50 Hz darstellbar; höhere würden als falsche tiefere
   erscheinen. Die Glättung dämpft 50 Hz um 40 dB.)*
3. Um wie viel BPM ändert ein 10-ms-Schritt das Ergebnis bei 120 BPM ungefähr? *(120²/6000 = 2,4 BPM)*
4. Warum zieht man vor der Autokorrelation den Mittelwert ab? *(Sonst sind alle Produkte positiv, und
   jede Verschiebung sammelt Beiträge; erst mit Mittelwertabzug bestraft „laut auf leise“.)*
5. Die höchste Spitze liegt bei 180, eine Spitze bei 90 erreicht 70 % ihrer gewichteten Höhe. Welche Rate
   meldet das Gerät, wenn bei den Teilern 4 und 3 kein Kandidat liegt? *(180 · 70 > 6000, also Schwelle 0,6;
   0,7 ≥ 0,6, also ersetzt 90: 6000/90 = 66,7 BPM.)*
6. Eine Parabel durch r₋ = 0,80, r₀ = 0,90, r₊ = 0,84 an der Spitze 60: Welche Periode ergibt sich?
   *(Krümmung −0,16; δ = ½ · (−0,04)/(−0,16) = 0,125; P = 60,125, also 99,8 BPM.)*
7. Warum genügen 100 Werte Reserve im Ringspeicher? *(Der älteste Fensterwert wird erst von Wert u + 100
   überschrieben, also 1 s nach dem Update; die Kopie selbst dauerte in der Messung 87,7 µs im Median.)*
8. Eine 15-s-Sitzung hat 4 von 8 Fenstern angenommen, die Abdeckung beträgt 11 s. Ist sie gültig?
   *(Nein: Der Anteil ist erfüllt (2 · 4 ≥ 8), aber 11 s sind nur 73 % < 80 %.)*
