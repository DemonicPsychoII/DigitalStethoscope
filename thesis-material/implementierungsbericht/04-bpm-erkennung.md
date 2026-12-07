# 4 Herzfrequenzerkennung (BPM)

[Zur Übersicht](README.md) · zurück: [3 Hörpfad](03-hoerpfad-filter-lautstaerke-limiter.md) · weiter: [5 Steuerung](05-steuerung-bedienung-fehler.md)

Dieses Kapitel ist der algorithmische Kern der Firmware. Es erklärt, wie aus 16 000 Abtastwerten je
Sekunde ein Herzfrequenzwert oder eine begründete Ablehnung entsteht, welche Formeln dahinterstehen,
warum jede Konstante so gewählt ist und wie zwei Threads ohne Sperre zusammenarbeiten.

Code: `L1_BPM` ([bpm.c](../../Development/system/coding/app/L1_services/L1_BPM/bpm.c),
[bpm.h](../../Development/system/coding/app/L1_services/L1_BPM/bpm.h)) und die Sitzungslogik in `L2_AUDIO`
([audio_bpm.c](../../Development/system/coding/app/L2_application/L2_AUDIO/audio_bpm.c)). Design:
[audio-processing.md (Design)](../../Development/system/design/AUDIO/audio-processing.md), Parameter P05–P07 und
P29 in [parameters.md](../../Development/system/design/AUDIO/parameters.md).

## 4.1 Grundidee: Periodizität statt Einzelschlagerkennung

Ein naheliegender Ansatz wäre, jeden Herzton (S1, S2) als Spitze zu erkennen und die Abstände zu messen.
Das scheitert an zwei Stellen: Ob S1 und S2 als zwei getrennte Ereignisse oder als eines erscheinen,
hängt von Herzfrequenz, Auskultationsort und Filter ab, so dass ein Spitzenzähler die Frequenz leicht
verdoppelt oder halbiert. Und Störungen (Reiben, Klopfen) erzeugen zusätzliche Spitzen.

Die Firmware fragt deshalb: **Nach welcher Zeit wiederholt sich das ganze Lautheitsmuster?** Dafür
reduziert sie das Signal auf seine Hüllkurve und sucht deren Wiederholperiode mit der normierten
Autokorrelation. Das ist ein etabliertes Prinzip: Schmidt et al. schätzen die Dauer des Herzzyklus als
Zeit vom Lag 0 bis zum höchsten Autokorrelationsmaximum der Hüllkurve zwischen 500 und 2 000 ms
([schmidt_pcg_dhmm_2010](../quellen.md#schmidt_pcg_dhmm_2010), zitiert nach
[springer_hss_physionet_2019](../quellen.md#springer_hss_physionet_2019)); Springer et al. verwenden eine
Herzfrequenzschätzung als Vorstufe ihrer Segmentierung ([springer_hsmm_segmentation_2016](../quellen.md#springer_hsmm_segmentation_2016)).
In der Sprachverarbeitung ist die Autokorrelation das klassische Verfahren zur Grundperiodenschätzung,
einschließlich nichtlinearer Vorverarbeitung, die einzelne dominante Anteile abschwächt
([rabiner_autocorrelation_pitch_1977](../quellen.md#rabiner_autocorrelation_pitch_1977)).

Die Implementierung erweitert dieses Prinzip um Maßnahmen gegen die typischen Fehler (Oktavfehler,
Rauschen, Übersteuerung) und um eine Sitzungsbewertung, die einen einzelnen Wert oder einen Grund liefert.

## 4.2 Die fünf Stufen im Überblick

| Stufe | Läuft auf | Takt | Aufgabe | Ergebnis |
|---|---|---|---|---|
| A Hüllkurve | Audio-Thread | jeder Block (4 ms) | Gleichrichten, zweimal glätten, jeden 160. Wert behalten | 100 Werte/s |
| B Fenster | Audio-Thread | jeder Block | Werte in Ringspeicher, Aktualisierung signalisieren | Fenster von 800 Werten (8 s) |
| C Periodenschätzung | BPM-Worker | 1 × je Sekunde | Log-Kompression, normierte Autokorrelation, Gewichtung, Spitzen | Korrelationsverlauf über 183 Verschiebungen |
| D Fensterentscheidung | BPM-Worker | 1 × je Sekunde | Höchste Spitze, Schnellere-Rate-Prüfung, Halteregel, Verfeinerung, Prüfungen | BPM + Stärke **oder** Ablehnungsgrund |
| E Sitzungsergebnis | BPM-Worker | je Fenster und am Ende | Histogramm, Abdeckung, Gültigkeit, Median | ein BPM-Wert **oder** ein Grund |

A und B kosten je Block wenig und konstant; C bis E laufen auf einem eigenen, niedriger priorisierten
Thread, damit das Hören nie auf die Schätzung wartet.

## 4.3 Stufe A: Hüllkurve

`bpm_addFilteredBlock` ([bpm.c](../../Development/system/coding/app/L1_services/L1_BPM/bpm.c), Z. 258) nimmt die
Ausgabe des BPM-Filters (40–150 Hz, Kapitel [3.3](03-hoerpfad-filter-lautstaerke-limiter.md#33-filterkennlinien-und-ihre-begründung)):

1. **Gleichrichten:** u[n] = |x[n]|.
2. **Glätten:** zwei einpolige Tiefpässe hintereinander (`filter_smoothEnvelope`,
   [filter.c](../../Development/system/coding/app/L1_services/L1_FILTER/filter.c), Z. 107):

   $$s_1[n] = s_1[n-1] + k\,(u[n] - s_1[n-1]),\qquad s_2[n] = s_2[n-1] + k\,(s_1[n] - s_2[n-1])$$

   mit $k = 1 - e^{-2\pi f_c / f_S} = 1 - e^{-2\pi \cdot 5/16000} = 0{,}001962$. Das ist die exakte
   Diskretisierung eines RC-Glieds (Impulsinvarianz) mit Zeitkonstante τ = 1/(2π·5 Hz) = 31,8 ms.
3. **Dezimieren:** jeden 160. Wert behalten: 16 000 / 160 = **100 Hüllkurvenwerte je Sekunde**. Der Zähler
   läuft über Blockgrenzen (160 Werte = 2,5 Blöcke), ein Block liefert 0 oder 1 Wert.

**Warum zweimal 5 Hz und 100 Werte/s** (nachgerechnet, Betrag der Kaskade):

| Frequenz | 1 Hz | 2 Hz | 3,33 Hz (= 200 BPM) | 5 Hz | 10 Hz | 50 Hz (Nyquist bei 100/s) |
|---|---|---|---|---|---|---|
| Dämpfung | −0,3 dB | −1,3 dB | −3,2 dB | −6,0 dB | −14,0 dB | −40,1 dB |

- Die Wiederholrate von 200 BPM (3,33 Hz) bleibt erhalten (−3,2 dB).
- Bei 50 Hz, der höchsten Frequenz, die 100 Werte/s darstellen, ist die Kurve 40 dB gedämpft. Das
  Dezimieren faltet daher praktisch nichts zurück (kein Aliasing).
- Speicher: 8 s Fenster = 800 Werte = 3,2 KB statt 128 000 Abtastwerte = 512 KB.

**Auflösung der Periode.** Die Periodensuche verschiebt um ganze Werte von 10 ms. Eine Frequenz R (BPM)
hat die Periode 6 000 / R Werte. Ein Schritt ändert das Ergebnis um ungefähr R² / 6 000:

| Herzfrequenz | Periode | Werte/Periode | Änderung je Schritt | max. Fehler des nächsten Schritts |
|---|---|---|---|---|
| 30 BPM | 2,0 s | 200 | 0,15 BPM | 0,075 BPM |
| 60 BPM | 1,0 s | 100 | 0,6 BPM | 0,3 BPM |
| 100 BPM | 0,6 s | 60 | 1,7 BPM | 0,8 BPM |
| 200 BPM | 0,3 s | 30 | 6,5 BPM | 3,2 BPM |

Schon ohne Verfeinerung bleibt der Rundungsfehler im Bereich 30–200 BPM unter der Abnahmegrenze (±5 BPM bzw. ±10 %, der größere Wert)
(P06). 50 Werte/s gäben bei 200 BPM Stufen von 12,5 BPM und bis 6,3 BPM Rundungsfehler, über ±5 BPM; 200 Werte/s vervierfachten den
Korrelationsaufwand für Details, die die Glättung schon entfernt hat.

## 4.4 Stufe B: Fenster und Ringspeicher

| Konstante | Wert | Code |
|---|---|---|
| `BPM_WINDOW_SIZE` | 800 Werte = 8 s | [bpm.h](../../Development/system/coding/app/L1_services/L1_BPM/bpm.h), Z. 32 |
| `BPM_UPDATE_INTERVAL` | 100 Werte = 1 s | Z. 33 |
| `BPM_STORE_SIZE` | 900 = Fenster + 1 Intervall Reserve | Z. 34 |

Der Ringspeicher `bpm_envelope_store` hält 900 Werte als `atomic_uint` (Bitmuster des `float`) und einen
32-Bit-Zähler `startedCount`: die Zahl der Werte, deren Schreiben seit Sitzungsbeginn begonnen hat. Wert
Nummer i liegt an Position i mod 900.

**Aktualisierungen:** Immer wenn der Zähler ein Vielfaches von 100 erreicht und mindestens 800 ist,
schreibt der Audio-Thread einen Aktualisierungsdatensatz mit dem Zählerstand u (800, 900, 1 000, …) und
weckt den Worker (`audio_closeUpdateInterval`,
[audio_bpm.c](../../Development/system/coding/app/L2_application/L2_AUDIO/audio_bpm.c), Z. 332). Das Fenster der
Aktualisierung u sind die Werte u−800 … u−1; es überdeckt die Mikrofonabtastwerte

$$[(u-800)\cdot 160,\ u\cdot 160 - 1].$$

Die **erste Schätzung** kommt also 8 s nach dem ersten Block einer Sitzung, danach eine je Sekunde.

**Warum 100 Werte Reserve, und der Beweis, dass eine Kopie intakt ist.** Der Worker kopiert das Fenster,
während der Audio-Thread weiterschreibt (`bpm_copyWindow`, Z. 299):

- Schreiber (`bpm_writeEnvelopeValue`, Z. 404): `startedCount = i+1` → Release-Fence → Wert an i mod 900 schreiben.
- Leser: 800 Werte kopieren → Acquire-Fence → `startedCount` = S lesen → intakt genau dann, wenn S − u ≤ 100.

Ein kopierter Wert mit Index k ∈ [u−800, u−1] wird erst vom Wert k+900 ≥ u+100 überschrieben, dessen
Schreiben `startedCount` vorher auf ≥ u+101 setzt. Hat der Leser einen überschriebenen Wert gesehen,
garantiert das Fence-Paar (Release vor dem Wertschreiben, Acquire nach dem Wertlesen), dass er danach
auch S ≥ u+101 sieht, und verwirft die Kopie. Ist S ≤ u+100, wurde kein Fensterwert überschrieben. Die
100 Werte Reserve geben dem Worker also genau eine Sekunde Zeit für die Kopie. Eine verworfene Kopie zählt
als „Analyse zu spät“.

## 4.5 Stufe C: Periodenschätzung

Läuft in `bpm_decideWindow` (Z. 320) auf der Kopie (`estimator->window`, 3,2 KB); der Ring bleibt unberührt.

### Schritt 1: Logarithmische Kompression

$$v'[n] = \ln\!\left(1 + \frac{v[n]}{\bar v}\right),\qquad x[n] = v'[n] - \overline{v'}$$

(`bpm_applyLogStep`, Z. 415). Die Division durch den Fenstermittelwert $\bar v$ macht das Verfahren
unabhängig vom absoluten Pegel (Lautstärke, Anpressdruck). Der Logarithmus komprimiert große Werte: Ein
einzelner sehr lauter Schlag, ein Klopfen oder ein dominanter S1 beherrscht die Korrelation nicht, das
Muster jedes Schlags zählt. Das ist vergleichbar mit der nichtlinearen Vorverarbeitung bei Rabiner
([rabiner_autocorrelation_pitch_1977](../quellen.md#rabiner_autocorrelation_pitch_1977)). Abzug des Mittelwerts
entfernt den Gleichanteil, der sonst jede Verschiebung positiv korrelieren ließe.

Abbruch mit „kein Wiederholmuster“ (`NO_REPEAT`), wenn $\bar v \le 0$ oder alle Werte nach dem
Logarithmus gleich sind: Ein Fenster ohne Variation hat keine definierte Korrelation.

### Schritt 2: Normierte Autokorrelation

Für jede Verschiebung s = 19 … 201 (`bpm_correlateWindow`, Z. 449), N = 800:

$$r(s) = \frac{\displaystyle\sum_{n=0}^{N-s-1} x[n]\,x[n+s]}{\sqrt{\displaystyle\sum_{n=0}^{N-s-1} x[n]^2 \cdot \sum_{n=s}^{N-1} x[n]^2}} \in [-1, 1]$$

Nur der überlappende Teil zählt, normiert auf die Energie **beider** überlappender Teile (nicht auf die
Gesamtenergie). Das ist der Pearson-Korrelationskoeffizient zwischen Fenster und verschobenem Fenster
(ohne erneute Mittelwertbereinigung); r = 1 bedeutet perfekte Wiederholung.

**Welche Verschiebungen und warum:**

| Bereich | Bedeutung |
|---|---|
| 30 … 200 | Perioden von 200 BPM (6 000/30) bis 30 BPM (6 000/200): jedes Ergebnis im Bereich |
| 20 … 29 | 300 … 207 BPM: nur als Kandidaten der Schnellere-Rate-Prüfung. Eine Frequenz über 200 BPM hat auch bei zwei Perioden ein Maximum (innerhalb 30…200). Ohne diese Verschiebungen würde Stufe D dieses Maximum als halbe Frequenz akzeptieren; mit ihnen findet die Prüfung die wahre Periode, und die Bereichsprüfung lehnt sie ab. |
| 19 und 201 | nur Nachbarn: die Spitzensuche vergleicht jede Verschiebung mit beiden Nachbarn, die Parabel braucht sie |

Längere Verschiebungen sind unnötig: Ein Herzmuster hat auch Maxima bei 2, 3, … Perioden, aber die wahre
Periode ist immer die kürzeste, und Stufe D sucht unterhalb der höchsten Spitze nur nach kürzeren.

**Effiziente Energieberechnung.** Statt die beiden Energien für jede Verschiebung neu zu summieren,
beginnt der Code bei s = 201 (599 Werte je Teil) und addiert bei jeder kleineren Verschiebung genau einen
Wert je Teil: x[N−s−1]² zum ersten, x[s]² zum zweiten. Jede Teilsumme wächst nur und bleibt in
`float` nicht negativ (keine Auslöschung durch Subtraktion). Ist eine Energie 0, ist r(s) = 0.

**Aufwand je Aktualisierung:**

- Korrelation: $\sum_{s=19}^{201} (800-s) = 183\cdot 800 - \sum_{s=19}^{201} s = 146\,400 - 20\,130 = 126\,270$ Multiplikations-Additionen (MAC)
- Energien: 2 × 599 + 2 × 182 = 1 562 MAC
- dazu 800 Logarithmen, 800 Divisionen, 183 Quadratwurzeln.

Eine FFT-basierte Korrelation wäre asymptotisch günstiger, aber für 183 Verschiebungen auf 800 Werten
ist die direkte Summe einfach, deterministisch und ohne zusätzlichen Speicher; die tatsächliche Laufzeit
steht in [4.10](#410-laufzeit-und-speicher-gemessen).

### Schritt 3: Gewichtung

$$w(s) = r(s)\cdot\frac{800-s}{800}$$

(`bpm_getWeightedCorrelation`, Z. 537). Jedes Vielfache der Periode erzeugt ebenfalls ein Maximum, das
bei einem sauberen Signal fast so hoch sein kann wie das der Periode selbst. Die Gewichtung mit dem
Überlappungsanteil macht die Spitze der wahren (kürzeren) Periode höher als die ihrer Vielfachen.

### Schritt 4: Spitzen

Eine Verschiebung s ist eine Spitze, wenn w(s) > w(s−1) und w(s) ≥ w(s+1) (`bpm_isPeak`, Z. 544). Die
Asymmetrie (> links, ≥ rechts) macht bei einem Plateau die erste Verschiebung zur Spitze.

Typisches Bild bei 60 BPM:

| Verschiebung | Ursache | Höhe |
|---|---|---|
| 100 | die Periode: jeder Schlag passt auf den nächsten | höchste |
| 200 | zwei Perioden | niedriger (Gewichtung) |
| ≈ 30–70 | S1 passt auf S2 desselben Schlags, wenn beide getrennt sind | deutlich niedriger; Lage hängt vom S1-S2-Abstand ab |

## 4.6 Qualitätsprüfungen: Übersteuerung und Stille

Der BPM-Filter würde eine Übersteuerung verstecken: Abgeschnittene Spitzen sehen nach dem Filter wie
normale Werte aus. Deshalb zählt der Audio-Thread an den **ungefilterten** Werten jedes Blocks
(`audio_countClippedAndSilentSamples`, [audio_processing.c](../../Development/system/coding/app/L2_application/L2_AUDIO/audio_processing.c), Z. 179):

- **übersteuert:** Wert = +8 388 607 oder −8 388 608 (äußerster 24-Bit-Code),
- **still:** Wert exakt 0 (ein MEMS-Mikrofon mit Rauschen liefert praktisch nie eine Folge exakter Nullen;
  ein fehlendes oder ausgefallenes Mikrofon schon).

Er summiert beide je Aktualisierungsintervall (1 s), hält die letzten 8 Summen (ein Fenster) in
`intervalHistory` und übergibt die Fenstersummen mit der Aktualisierung. Stufe D lehnt ab, wenn mehr als
1 % der 128 000 Fensterwerte, also mehr als **1 280** Werte, übersteuert (`CLIPPING`) bzw. still
(`NO_MICROPHONE_SIGNAL`) sind. Diese Prüfungen laufen **vor** Stufe C und sparen dann die Rechenzeit.

## 4.7 Stufe D: Fensterentscheidung

`bpm_decidePeriod` (Z. 488). Reihenfolge:

### D1 Höchste Spitze

Die höchste gewichtete Spitze zwischen 30 und 200. Gibt es keine: Ablehnung `NO_REPEAT`.

### D2 Schnellere-Rate-Prüfung (gegen Halbierung)

`bpm_checkFasterRate` (Z. 583). Für die Teiler d = 4, 3, 2 in dieser Reihenfolge:

1. Kandidat = höchste Spitze s<sub>c</sub> ∈ [20, 200] mit |s<sub>c</sub>·d − s<sub>max</sub>| ≤ 10 % · s<sub>max</sub>
   (`bpm_findHighestPeakNear`, Z. 562; ganzzahlig: |s·d − s<sub>max</sub>|·100 ≤ 10·s<sub>max</sub>).
2. Erreicht w(s<sub>c</sub>) ≥ f · w(s<sub>max</sub>), ersetzt der erste solche Kandidat die höchste Spitze.
3. Schwelle f = 0,6, **aber** f = 0,95, wenn die höchste Spitze schon bei ≥ 70 BPM liegt
   (Bedingung s<sub>max</sub> · 70 ≤ 6 000, also s<sub>max</sub> ≤ 85).

*Warum:* Liegt die höchste Spitze bei 200 (30 BPM), weil zwei Schläge zusammen ein besonders ähnliches
Muster bilden, findet der Teiler 2 die Spitze bei 100 (60 BPM); erreicht sie 60 % der Höhe, ist die
Antwort 60 BPM, nicht 30. Ab 70 BPM ist eine Spitze bei halber Periode meist S1-auf-S2; die strenge
Schwelle 0,95 verhindert dann eine Verdopplung. Der Teiler 4 kommt zuerst, damit bei mehreren passenden
Teilern die schnellste plausible Rate gewinnt.

### D3 Halteregel (gegen Springen)

`bpm_applyHoldRule` (Z. 610). Zustand: gehaltene Verschiebung h, Zähler „Uneinigkeit“ c<sub>d</sub>, Zähler
„schwach“ c<sub>w</sub>.

1. Weicht die neue Verschiebung um mehr als 15 % von h ab und gibt es nahe h (±15 %, nur Bereich 30…200)
   eine Spitze, deren gewichtete Höhe ≥ 0,2 · höchste Spitze ist, **wird die h-nahe Spitze genommen**.
   Hat die neue Spitze dabei eine Stärke r ≥ 0,4, zählt c<sub>d</sub> hoch.
2. Nach 10 Uneinigkeiten in Folge wird doch die neue Verschiebung genommen und c<sub>d</sub> = 0.
   Ohne Uneinigkeit wird c<sub>d</sub> = 0.
3. Hat die gewählte Verschiebung Stärke ≥ 0,4, wird sie zur neuen gehaltenen (c<sub>w</sub> = 0); sonst
   c<sub>w</sub>++, und nach 10 schwachen Aktualisierungen in Folge wird h gelöscht.

*Warum:* Eine stabile Frequenz übersteht einzelne Fenster, in denen eine Konkurrenzperiode gewinnt
(z. B. S1-S2-Abstand, Atemartefakt), und folgt trotzdem einer echten Änderung nach 10 s. Beispiel aus der
Host-Testspezifikation: Sprung von 70 auf 110 BPM wird nach höchstens 18 Aktualisierungen übernommen
(8 bis das Fenster nur noch die neue Rate enthält, 10 für die Halteregel).

Wichtig: Ein Fenster, das schon vor oder in Stufe C abgelehnt wird (Übersteuerung, Stille, kein Muster),
oder eine zu späte Analyse ändern den Haltezustand nicht. Ein Fenster mit Spitze ändert ihn auch dann,
wenn es danach an Bereich oder Stärke scheitert.

### D4 Parabolische Verfeinerung

Eine Parabel durch die **ungewichtete** Korrelation an s−1, s, s+1 (`bpm_refinePeriod`, Z. 674):

$$\delta = \frac{\tfrac12\,(r_{-} - r_{+})}{r_{-} - 2r_0 + r_{+}},\qquad |\delta| \le 0{,}5,\qquad P = s + \delta$$

Herleitung: Die Parabel $p(t)=at^2+bt+c$ durch (−1, r₋), (0, r₀), (1, r₊) hat $a = (r_- - 2r_0 + r_+)/2$,
$b = (r_+ - r_-)/2$ und ihren Scheitel bei $t^* = -b/(2a)$, das ist δ oben. Nur bei Krümmung nach unten
(Nenner < 0) wird verfeinert; sonst ist P = s. Die Begrenzung auf ±0,5 ist nötig, weil die Spitze auf der
gewichteten Kurve gewählt wurde, die Parabel aber auf der ungewichteten liegt; steigt diese zu einer Seite
weiter an, liefe ein unbegrenzter Scheitel weit von der Spitze weg.

$$\text{BPM} = \frac{60 \cdot 100}{P}\ \text{gerundet auf } 0{,}1\ \text{BPM}$$

### D5 Prüfungen und Ablehnungsgründe

Der erste nicht bestandene Test ist der Grund; danach läuft nichts mehr.

| Prüfung | Wann | Grund (`enum bpm_reason`) | Zweck |
|---|---|---|---|
| ≤ 1 % übersteuert | vor C | `CLIPPING` | Übersteuerung schneidet die lautesten Teile aus der Hüllkurve |
| ≤ 1 % still | vor C | `NO_MICROPHONE_SIGNAL` | Folge exakter Nullen = kein Mikrofonsignal |
| Mittel > 0, Werte nicht alle gleich | C, Schritt 1 | `NO_REPEAT` | ohne Variation kein Muster |
| Spitze zwischen 30 und 200 | D1 | `NO_REPEAT` | keine Wiederholung im Bereich |
| 30,0 ≤ BPM ≤ 200,0 (nach Rundung) | nach D4 | `OUTSIDE_RANGE` | die Verfeinerung kann eine Randspitze hinausschieben; die Rundung hält ein exaktes 200-BPM-Muster im Bereich |
| Stärke r(s) ≥ 0,4 | nach D4 | `WEAK_REPEAT` | darunter ist Wiederholung nicht von Rauschen unterscheidbar |
| Kopie überschrieben / Aktualisierung ersetzt | Worker | `ANALYSIS_LATE` | Worker war zu langsam |

Die **Stärke** ist die ungewichtete Korrelation r an der gewählten ganzzahligen Verschiebung.

### Herleitung der Stärkegrenze 0,4

Auch reines Rauschen erzeugt Korrelationsspitzen. Wegen des 5-Hz-Tiefpasses ändert sich die Hüllkurve nur
etwa alle 0,1 s; ein 8-s-Fenster hat daher nur rund 80 unabhängige Werte. Die Korrelation unabhängiger
Werte streut an einer Verschiebung etwa mit $1/\sqrt{80} \approx 0{,}11$, und das Maximum über 171
Verschiebungen liegt deutlich darüber. Die Designsimulation (weißes Rauschen durch BPM-Filter und Stufe A,
200 Sitzungen à 15 s, 8 Fenster je Sitzung) ergibt für die Stärke an der höchsten Spitze:

| Grenze | Rauschfenster darüber (von 1 600) | Rauschsitzungen, die gültig würden (von 200) |
|---|---|---|
| 0,1 | 95 % | 98,5 % |
| 0,2 | 39 % | 37 % |
| 0,3 | 5,3 % | 0,5 % |
| 0,4 | 0,13 % | 0 |

Median 0,18, 99,9-Perzentil 0,40 ([audio-processing.md (Design), Strength limit](../../Development/system/design/AUDIO/audio-processing.md)).
Eine eigene, vereinfachte Nachrechnung (ohne Schnellere-Rate-Prüfung und Halteregel, Skript in
[Anhang A](10-anhang-nachrechnungen.md)) ergibt dieselbe Größenordnung: 95,8 % / 38,4 % / 2,6 % / 0,06 % über
0,1 / 0,2 / 0,3 / 0,4, Median 0,183, 99,9-Perzentil 0,367. Ein echtes Herzmuster wiederholt sich in jedem
Schlag und erreicht Stärken nahe 1.

## 4.8 Stufe E: Sitzungsergebnis

### Sammeln

Je Fensterentscheidung (`bpm_collectDecision`, Z. 703):

| Größe | Inhalt | Speicher |
|---|---|---|
| angenommene / abgelehnte Fenster | inkl. zu später | 2 × 4 B |
| Ablehnungen je Grund | 6 Gründe | 6 × 4 B |
| BPM-Histogramm | eine 32-Bit-Zahl je 0,1 BPM von 30,0 bis 200,0: **1 701 Klassen** | 6 804 B |
| Abdeckung | abgedeckte Abtastwerte, Ende der abgedeckten Spanne | 2 × 8 B |

Klasse eines Werts: $\text{bin} = \operatorname{round}((\text{BPM} - 30)\cdot 10)$. Das Histogramm hat eine feste
Größe für jede Sitzungslänge und liefert den Median auf 0,1 BPM genau; ein 32-Bit-Zähler läuft bei einer
Schätzung je Sekunde erst nach über 136 Jahren über.

**Abdeckung ohne Intervallliste.** Fenster kommen zeitlich geordnet, jedes beginnt nach dem vorigen.
Ein neues angenommenes Intervall [a, e) mit bisherigem Ende E:

- a ≥ E: abgedeckt += e − a, E = e (neue Spanne);
- sonst, wenn e > E: abgedeckt += e − E, E = e (nur der überstehende Teil);
- sonst nichts.

So zählen Überlappungen genau einmal (Vereinigung der Intervalle).

### Gültigkeit

`bpm_finalizeSession` (Z. 366), bei einer Sitzung von mindestens 15 s:

| Bedingung | Formel im Code |
|---|---|
| Anteil: mindestens die Hälfte der Entscheidungen angenommen | `accepted > 0 && 2·accepted ≥ accepted + rejected` |
| Abdeckung ≥ 80 % der Sitzungslänge | `100·covered ≥ 80·sessionLengthSamples` |
| Wert: Median der angenommenen Werte | ungerade Anzahl: mittlere Klasse; gerade: Mittel der zwei mittleren Klassen; BPM = 30 + bin/10 |

Den Median findet `bpm_findHistogramBin` (Z. 748) durch Aufsummieren der Klassen bis zur gesuchten Position.

Sonst ist das Ergebnis **ungültig mit dem häufigsten Ablehnungsgrund**; bei Gleichstand gewinnt der Grund,
der in `bpm_ReasonPriority` zuerst steht: Übersteuerung, kein Mikrofonsignal, kein Muster, außerhalb des
Bereichs, schwache Wiederholung, Analyse zu spät (`bpm_ReasonPriority`, bpm.c Z. 72–79).

**Warum beide Bedingungen?** Jedes Fenster spannt 8 s. Das erste und das letzte angenommene Fenster
allein können eine 15-s-Sitzung vollständig abdecken; dann lässt der Anteil eine Sitzung durchfallen, die
dazwischen gerieben oder still war. Der Anteil allein ließe eine Sitzung bestehen, deren angenommene
Fenster alle im ersten Teil liegen (z. B. Klopfen gegen Ende); die Abdeckung fängt das. Der Median
ignoriert einzelne falsche Fenster (etwa ein Fenster mit verdoppelter Rate).

**Beispiele für 15-s-Sitzungen** (Fenster bei 8, 9, …, 15 s):

| Sitzung | angenommen | Abdeckung | Ergebnis |
|---|---|---|---|
| sauber | 8 von 8 | 15 s = 100 % | gültig, Median der 8 |
| Reiben von 9 bis 13 s | 2 (8 s, 9 s) | 9 s = 60 % | ungültig, schwache Wiederholung |
| Klopfen bei 7 s, übersteuert, in jedem Fenster | 0 | 0 % | ungültig, Übersteuerung |
| Klopfen bei 11,5 s | 4 (8–11 s) | 11 s = 73 % | ungültig, Übersteuerung |
| 71,0 / 71,2 / 71,4 / 71,6 / 71,8 / 72,0 / 72,2 / 90,0 | 8 | 100 % | gültig, (71,6 + 71,8)/2 = **71,7 BPM** |

### Ein Ergebnis enthält nie eine alte oder erfundene Zahl

Ein ungültiges Ergebnis trägt nur einen Grund, keinen Zahlenwert. Jede Sitzung beginnt mit leerem
Histogramm, leeren Zählern und leerer Halteregel (`bpm_beginSession` setzt den ganzen Zustand per `memset`
auf 0). Ein früherer Wert wird nie wiederverwendet.

## 4.9 Sitzungsablauf und Worker-Protokoll

### Zeitlicher Ablauf einer Sitzung

| Zeitpunkt nach Start | Ereignis |
|---|---|
| 0 | `audio_beginBpmSession`: Stufen A/B leeren, Signal „Beginn“ |
| 8 s | Zählerstand 800: erste Aktualisierung |
| 9, 10, … s | je eine Aktualisierung |
| 15 s (240 000 Abtastwerte, `AUDIO_MINIMUM_SESSION_SAMPLES`) | Signal „Mindestlänge erreicht“ (einmal) → LED-Anzeige |
| Stop | an der nächsten Blockgrenze: Signal „Ende“ mit Sitzungslänge und letztem Aktualisierungsstand |

Stop vor 15 s → **abgebrochen**, kein Ergebnis, nichts gesendet (REQ-07). Stop ab 15 s → **finalisiert**:
gültig oder ungültig. Anzeige und Entscheidung nutzen dieselbe Abtastwertzählung, daher wird eine Sitzung,
die „Mindestlänge erreicht“ gezeigt hat, nie als zu kurz abgebrochen. Die Sitzungslänge sättigt bei
2³² − 1 Abtastwerten (≈ 74,6 h) statt überzulaufen.

### Signale vom Audio-Thread zum Worker (ohne Sperre)

Der Audio-Thread wartet nie auf den Worker. Er legt jedes Signal an einem Ort ab, den nur der Worker
löscht, und gibt dann ein Semaphor mit Höchststand 1 (`K_SEM_DEFINE(audio_BpmWorkerWakeUp, 0, 1)`).

| Signal | Ort | Verhalten, wenn der Worker das vorige noch nicht genommen hat |
|---|---|---|
| Beginn | Bit + Sitzungsidentität | nicht möglich: Start wird während der Analyse abgewiesen |
| Aktualisierung | Datensatz mit Sequenzsperre | neuer Datensatz ersetzt den alten; der Worker erkennt das am Zählerstand und zählt die ersetzte als „zu spät“ |
| Mindestlänge | Bit | einmal je Sitzung |
| Ende | Bit + Länge + letzter Stand | einmal je Sitzung |

**Sequenzsperre (Seqlock)** für den Aktualisierungsdatensatz (`audio_writeUpdateRecord` / `audio_readUpdateRecord`,
Z. 300–330):

```
Schreiber:  seq ← seq+1 (ungerade); Release-Fence; Felder schreiben; seq ← seq+1 (wieder gerade, Release-Store)
Leser:      s1 ← seq (Acquire); Felder lesen; Acquire-Fence; s2 ← seq
            wiederholen, solange s1 ungerade oder s1 ≠ s2
```

Der Schreiber wird nie blockiert, der Leser sieht immer einen vollständigen Datensatz. Diese fence-basierte
Variante ist im C11/C++11-Speichermodell korrekt, wenn alle gemeinsam genutzten Felder atomar sind
([boehm_seqlocks_2012](../quellen.md#boehm_seqlocks_2012)); deshalb sind alle Felder `atomic_uint` mit
`memory_order_relaxed`, geordnet durch die Fences. Auf dem Einkernbetrieb des ESP32-S3 (Zephyr läuft hier
auf einem Kern) wird ein relaxed-Zugriff zu einem normalen Laden/Speichern, und ein Fence verhindert nur,
dass der Compiler Zugriffe darüber hinweg verschiebt.

**Pending-Bits:** Schreiber setzt das Bit mit `atomic_fetch_or(..., release)` nach dem Schreiben der
Zusatzdaten; der Worker nimmt alle Bits mit einem `atomic_exchange(..., acq_rel)` und liest danach die Daten.

### Verarbeitungsreihenfolge im Worker

`audio_runBpmWorkerStep` (Z. 204) behandelt die genommenen Signale immer in der Reihenfolge
**Beginn → Aktualisierung → Mindestlänge → Ende**. So geht eine vor dem Ende fällige Aktualisierung in das
Ergebnis ein. Die Entscheidung trifft die reine Funktion `audio_decideBpmAction` (Z. 253), ohne
Seiteneffekte und auf dem Host vollständig getestet:

| Zustand | Beginn | Aktualisierung | Mindestlänge | Ende ≥ 15 s | Ende < 15 s |
|---|---|---|---|---|---|
| Idle | leeren → Collecting | ignorieren | ignorieren | ignorieren | ignorieren |
| Collecting | leeren → Collecting | schätzen | melden → MinimumReached | finalisieren → Idle | abbrechen → Idle |
| MinimumReached | leeren → Collecting | schätzen | ignorieren | finalisieren → Idle | (nicht möglich) |

Ein Ende unter der Mindestlänge überspringt die noch offene Aktualisierung (sie würde ohnehin verworfen).

### Zählung zu später Fenster

Jede fällige Aktualisierung zählt genau einmal: bearbeitet, ersetzt oder überschrieben.

- Beim Beginn setzt der Worker `lastHandledCount = 700` (= 800 − 100). Die erste Aktualisierung 800 zählt
  damit keine verspätete, und kein Datensatz der vorigen Sitzung sieht neu aus.
- Bei einer Aktualisierung u > `lastHandledCount`: ersetzte = (u − last)/100 − 1 werden als „zu spät“
  gezählt; dann Kopie (ggf. +1 „zu spät“), Schätzung, `lastHandledCount = u`.
- Beim Finalisieren: alle Aktualisierungen zwischen der letzten bearbeiteten und der letzten signalisierten
  zählen als „zu spät“.
- Beim Abbrechen: `lastHandledCount` = Stand des Datensatzes, damit keine offene Aktualisierung bleibt.

### Berichte an `L2_CONTROL`

| Bericht | Weg | verlierbar? |
|---|---|---|
| Gültigkeitsupdate je Fenster (angenommen + BPM oder Grund) | Ereigniswarteschlange von `L2_CONTROL`, ohne Warten | ja: verworfen, wenn höchstens die Reserve von 2 Plätzen frei ist oder die Eingabesperre belegt ist (nur Anzeige) |
| Mindestlänge erreicht | Slot unter Spinlock + Signal | nein, `L2_CONTROL` leert den Slot beim Lesen |
| Ergebnis (abgebrochen / gültig + BPM / ungültig + Grund) | Slot unter Spinlock + Signal | nein |

(`audio_publishBpmReports`, [audio.c](../../Development/system/coding/app/L2_application/L2_AUDIO/audio.c), Z. 536.)
Damit blockiert eine volle Ereigniswarteschlange nie das Ergebnis, und `L2_CONTROL` verlässt den Zustand
„Analysing/Busy“ sicher. Was danach mit dem Ergebnis geschieht, steht in Kapitel
[5](05-steuerung-bedienung-fehler.md) und [7](07-serverkommunikation-fhir-tls.md).

## 4.10 Laufzeit und Speicher (gemessen)

| Größe | Vorgabe (P29-WORKER) | Messung |
|---|---|---|
| Worker-Priorität | 7: unter Audio (1) und `L2_CONTROL` (5), über `L2_COMMUNICATION` (10) | Code: [audio.c](../../Development/system/coding/app/L2_application/L2_AUDIO/audio.c), Z. 36–37 |
| Stack | 2 048 B, ≥ 25 % frei | 720 B benutzt, 64,8 % frei (2026-12-01, `f44852ca`) |
| Prozessorzeit je Aktualisierung | ≤ 4 ms | **nicht erfüllt:** mit `-Os` 8,64 ms (Median, 631 Aktualisierungen, 2026-12-01); nach `-O2 -ffp-contract=fast` für bpm.c (Commit `35d49c3`) **4,40 ms** Median, 4,42 ms Maximum (33 Aktualisierungen, 2026-12-02) |
| Signal bis Entscheidung | ≤ 100 ms | 9,0 ms Median / 15,3 ms Max (`-Os`); 4,66 ms / 5,42 ms (nach Optimierung) |
| Audio-Block-Rechenzeit (P02) | ≤ 3 ms | 85,8 µs Mittel, 398 µs Maximum über 165 591 Blöcke, 0 verlorene Blöcke |

Quellen: [Messprotokoll 2026-12-01](../../Development/system/testing/evidence/2026-12-01-target-bpm-timing-and-delivery.md)
(Firmware `f44852ca`, SHA-256 der `zephyr.bin` dort angegeben) und Kommentar vom 2026-12-02 in GitHub-Issue #248.

**Ursachenanalyse:** Die Designschätzung war ≈ 4 Zyklen je MAC und ≈ 150 je `logf`, zusammen ≈ 630 000 Zyklen ≈ 2,6 ms. Ein Mikrobenchmark beim Booten
maß 13,0 Zyklen/MAC mit `-Os`; die Disassemblierung zeigte, dass der Akkumulator in jeder Iteration auf den
Stack geschrieben und nicht zu `madd.s` (fused multiply-add) zusammengefasst wurde. `-O2` hält ihn im
Register, `-ffp-contract=fast` erlaubt `madd.s`: die Korrelation sank von 7,47 auf 3,13 ms. Korrelation 3,13 ms + Log-Schritt
(800 `logf` + Divisionen) 1,05 ms = 4,18 ms; Kopie, Entscheidung und Sammeln ergeben zusammen 4,40 ms. Funktional ist das unkritisch,
weil der Abstand zur 100-ms-Grenze groß ist und der Worker unter dem Audio-Thread läuft; das Budget von
4 ms ist aber als Vorgabe nicht erreicht (Issue #248 offen).

**Speicher, alles statisch, kein Heap:**

| Posten | Größe |
|---|---|
| Ringspeicher 900 Werte + Zähler | 3 604 B |
| Kopierfenster 800 Werte | 3 200 B |
| Korrelation 183 Verschiebungen | 732 B |
| Stufe E (Histogramm + Zähler) | ≈ 6 852 B |
| Halteregel, Hüllkurvenzustand, Intervallsummen | < 100 B |

## 4.11 Grenzen und Implementierungsstand

- **Stillstandsüberwachung nicht implementiert.** Das Design sieht vor, dass `MONITOR` einen hängenden
  BPM-Worker nach 2 s ohne Fortschritt als `HEART_RATE_WORKER_STALL` meldet. Im Stand `d9cb61a3` ist
  `MONITOR` ein leeres Modul ([monitor.c](../../Development/system/coding/app/MONITOR/monitor.c),
  [README](../../Development/system/coding/app/MONITOR/README.md): „contains no logic“), und der Worker
  führt weder Busy-Flag noch Fortschrittszähler. Der Fehlercode existiert im Katalog, wird aber nicht ausgelöst.
- **Parameter sind Ingenieurentscheidungen.** Die Grenzen 0,4 / 0,6 / 0,95 / 15 % / 10 Aktualisierungen /
  1 % / 50 % / 80 % sind im Design hergeleitet bzw. per Simulation abgestützt, aber nicht an einem
  klinischen Datensatz optimiert.
- **Formale Validierung offen.** Die Abnahme nach REQ-06 (13 Sitzungen gegen Pulsoximeter) ist nicht
  durchgeführt. Vorhanden sind zwei explorative Einzelsitzungen am 2026-12-01: 84,8 BPM gegen Oximeter
  84–89 BPM (42 s) und 86,7 BPM gegen ≈ 80–97 BPM (11 min, 99,95 % abgedeckt)
  ([Messprotokoll](../../Development/system/testing/evidence/2026-12-01-target-bpm-timing-and-delivery.md)).
- **Arrhythmie.** Das Verfahren setzt ein sich wiederholendes Muster voraus. Bei stark unregelmäßigem
  Rhythmus sinkt die Stärke, und das Ergebnis wird eher ungültig als falsch; das ist so gewollt
  (lieber ein Grund als eine falsche Zahl, REQ-08), aber nicht systematisch untersucht.
