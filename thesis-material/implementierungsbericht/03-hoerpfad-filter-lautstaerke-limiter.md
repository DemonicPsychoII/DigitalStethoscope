# 3 Hörpfad: Filter, Überblendung, Lautstärke, Begrenzer

[Zur Übersicht](README.md) · zurück: [2 Audiopfad](02-audiopfad-i2s.md) · weiter: [4 BPM-Erkennung](04-bpm-erkennung.md)

Der Hörpfad formt aus dem Mikrofonsignal das, was die Untersuchende hört. Drei Schalterstellungen
(Raw, Murmur, BPM), eine Lautstärke und ein Spitzenbegrenzer wirken nacheinander. Alles läuft auf dem
Audio-Thread innerhalb des 3-ms-Budgets je Block. Code: `L1_FILTER`
([filter.c](../../Development/system/coding/app/L1_services/L1_FILTER/filter.c),
[filter_coefficients.c](../../Development/system/coding/app/L1_services/L1_FILTER/filter_coefficients.c)) und
`audio_processing.c` in `L2_AUDIO`
([audio_processing.c](../../Development/system/coding/app/L2_application/L2_AUDIO/audio_processing.c)).

## 3.1 Signalfluss

```
                    ┌──────────── Raw ───────────────────────────┐
int32 (24 Bit) → ÷256 → float ─┼── Murmur-Filter (HP 40 Hz, TP 1 kHz) ──────┼─► Wahl/Überblendung ─► × Lautstärke ─► Begrenzer (4 ms Vorausschau) ─► runden, ±85 % klemmen ─► ×256 → DAC
                    └── BPM-Filter (HP 40 Hz, TP 150 Hz) ───┬────┘
                                                            └──► Analyse (Stufe A, Kapitel 4), vor der Lautstärke
```

Drei Eigenschaften folgen aus diesem Fluss
([audio-processing.md](../../Development/system/architecture/AUDIO/audio-processing.md), Signal paths):

- **Alle Pfade rechnen immer** (`audio_processChunk`, Z. 225 ff.). Beim Umschalten ist der neue Filter
  daher schon eingeschwungen; es gibt keinen Einschwingknacks.
- **Die Analyse ist unabhängig von Schalter und Lautstärke**: Sie bekommt die Ausgabe derselben
  BPM-Filterinstanz, aber vor der Lautstärke.
- **Der Begrenzer wirkt nur aufs Hören**, nie auf die Analyse.

## 3.2 Zahlenformat: warum Gleitkomma

`L2_AUDIO` dividiert den linksbündigen Wert durch 256 (`AUDIO_SAMPLE_STEP`). Weil die unteren 8 Bit
gelöscht sind, ist die Division exakt und vorzeichenerhaltend; das Ergebnis −2<sup>23</sup> … 2<sup>23</sup>−1 passt
verlustfrei in den 24-Bit-Signifikanden von `float` (IEEE 754 binary32). Filter, Lautstärke und Hüllkurve
rechnen in diesen 24-Bit-Einheiten ohne Skalierung
([audio-processing.md (Design), Sample format](../../Development/system/design/AUDIO/audio-processing.md)).

Begründung: Der 40-Hz-Hochpass hat Pole bei Radius r = 0,98895 (berechnet aus den Koeffizienten unten,
Winkel entsprechend 28,3 Hz). Sein Ausgang entsteht als kleine Differenz großer Zustandswerte. In
Festkomma bräuchte der Zustand zusätzliche Nachkommabits und jede Sektion eine Überlaufskalierung; in
`float` erledigt der Exponent beides.

## 3.3 Filterkennlinien und ihre Begründung

| Filter | Sektionen | Verwendung |
|---|---|---|
| Murmur | Hochpass 40 Hz, dann Tiefpass 1 kHz, je Butterworth 2. Ordnung | Hören, Stellung Murmur |
| BPM | Hochpass 40 Hz, dann Tiefpass 150 Hz | Hören (Stellung BPM) und Analyse, eine Instanz |
| Raw | kein Bandfilter | Hören, Stellung Raw |

(P08 in [parameters.md](../../Development/system/design/AUDIO/parameters.md).)

| Kante | Begründung |
|---|---|
| 40 Hz Hochpass | S1 und S2 liegen zwischen 50 und 500 Hz ([roh_wearable_stethoscope_cureus_2024](../quellen.md#roh_wearable_stethoscope_cureus_2024), Tab. 1). Bei 50 Hz nimmt die Kante nur 1,5 dB weg; darunter fällt das Signal mit 12 dB/Oktave (−24 dB bei 10 Hz). Entfernt Körperbewegung, Atemdruck, Gleichanteil. |
| 1 kHz Tiefpass (Murmur) | Pathologische Geräusche reichen über 200 Hz (ebd., Tab. 2); ein Ductus-arteriosus-Geräusch hat sein Spektralmaximum bei 786 Hz ([noponen_murmur_bmcpediatrics_2007](../quellen.md#noponen_murmur_bmcpediatrics_2007), Abb. 6). Eine Kante 2. Ordnung beginnt eine Oktave darunter zu dämpfen, daher liegt sie oberhalb des Nutzbands: bei 786 Hz −1,4 dB (eine 800-Hz-Kante gäbe −2,9 dB). Rauschen fällt bei 2 kHz um 13 dB, bei 4 kHz um 28 dB. |
| 150 Hz Tiefpass (BPM) | Behält den lautesten, tieffrequenten Anteil von S1/S2 und dämpft Geräusche über 200 Hz (−12 dB bei 300 Hz). Weil Geräusche die Zeit zwischen den Herztönen füllen, bleibt so die Hüllkurve zwischen den Schlägen niedrig, was die Periodensuche erleichtert. |

**Warum 2. Ordnung je Kante:** Eine steilere Kante schwingt nach einem kurzen Ereignis länger nach und
verzögert tiefe Anteile stärker. Nachgerechnet (SciPy, `butter`, f<sub>S</sub> = 16 kHz; [Anhang A](10-anhang-nachrechnungen.md)):

| Größe | 2. Ordnung | 4. Ordnung |
|---|---|---|
| Überschwingen der Sprungantwort, Tiefpass 150 Hz | 4,3 % | 10,8 % |
| Gruppenlaufzeit bei 60 Hz, Hochpass 40 Hz | 3,0 ms | 4,6 ms |

Herztöne sind kurze Schallereignisse; flache Kanten halten ihre Einsätze für das Hören scharf und ihre Lage in der Hüllkurve genau.
Zudem verarbeitet bei genau einer Sektion je Kante eine einzige Routine jeden Filter.

> Hinweis zum Designdokument: [audio-processing.md (Design)](../../Development/system/design/AUDIO/audio-processing.md)
> nennt für den 40-Hz-Hochpass 4. Ordnung 6,0 ms bei 60 Hz. Das ist der Wert für **zwei hintereinander
> geschaltete Sektionen 2. Ordnung** (2 × 3,0 ms); ein echter Butterworth-Hochpass 4. Ordnung hat 4,6 ms.
> Die Aussage „4. Ordnung verzögert stärker“ bleibt richtig.

## 3.4 Koeffizienten, Pole und Frequenzgang

### Die Biquad-Sektion

Jede Kante ist eine Sektion zweiter Ordnung mit der Übertragungsfunktion

$$H(z) = \frac{b_0 + b_1 z^{-1} + b_2 z^{-2}}{1 + a_1 z^{-1} + a_2 z^{-2}}.$$

`filter_processBlock` ([filter.c](../../Development/system/coding/app/L1_services/L1_FILTER/filter.c), Z. 78–99)
rechnet sie in **transponierter Direktform II** mit zwei Zustandswerten s<sub>0</sub>, s<sub>1</sub>:

```
y[n]  = b0·x[n] + s0
s0    = b1·x[n] − a1·y[n] + s1
s1    = b2·x[n] − a2·y[n]
```

Die TDF-II braucht nur zwei Speicherwerte je Sektion. Zwei Sektionen laufen je Abtastwert
hintereinander (`FILTER_SECTION_COUNT 2`).

### Entwurf: bilineare Transformation

Analog hat ein Butterworth-Tiefpass n-ter Ordnung |H(jΩ)|² = 1 / (1 + (Ω/Ω<sub>c</sub>)<sup>2n</sup>): maximal flach im
Durchlass, −3 dB an der Kante. `scipy.signal.butter(2, f, btype, fs=16000, output="sos")`
([scipy_signal_butter_1180](../quellen.md#scipy_signal_butter_1180)) bildet ihn mit der bilinearen Transformation und
Vorverzerrung der Kantenfrequenz ab. Für 2. Ordnung ist das identisch mit den geschlossenen Formeln des
Audio-EQ-Kochbuchs mit Güte Q = 1/√2 ([w3c_audio_eq_cookbook_2021](../quellen.md#w3c_audio_eq_cookbook_2021)):

- ω<sub>0</sub> = 2π f<sub>0</sub> / f<sub>S</sub>, α = sin ω<sub>0</sub> / (2Q)
- Tiefpass: b = [(1−cos ω<sub>0</sub>)/2, 1−cos ω<sub>0</sub>, (1−cos ω<sub>0</sub>)/2]
- Hochpass: b = [(1+cos ω<sub>0</sub>)/2, −(1+cos ω<sub>0</sub>), (1+cos ω<sub>0</sub>)/2]
- a = [1+α, −2 cos ω<sub>0</sub>, 1−α], alles durch a<sub>0</sub> = 1+α geteilt.

Beide Wege sind mit SciPy nachgerechnet (Skript in [Anhang A](10-anhang-nachrechnungen.md)); sie stimmen in allen angegebenen Stellen mit der generierten Tabelle überein:

| Sektion | b0 | b1 | b2 | a1 | a2 | Polradius |
|---|---|---|---|---|---|---|
| HP 40 Hz | 0,98895425 | −1,9779085 | 0,98895425 | −1,9777865 | 0,9780305 | 0,9890 |
| TP 1 kHz | 0,029954582 | 0,059909165 | 0,029954582 | −1,4542435 | 0,57406193 | 0,7577 |
| TP 150 Hz | 0,00083253806 | 0,0016650761 | 0,00083253806 | −1,9167413 | 0,92007136 | 0,9592 |

(Quelle der Werte: [filter_coefficients.c](../../Development/system/coding/app/L1_services/L1_FILTER/filter_coefficients.c), Z. 31–45.)
Der Polradius ist √a<sub>2</sub>; alle < 1, also stabil. Je näher an 1, desto empfindlicher reagiert die Sektion
auf Rundung, daher der Hochpass als kritischste Sektion (Abschnitt 3.2).

### Generator statt Handarbeit

[generate_filter_coefficients.py](../../Development/system/coding/tools/generate_filter_coefficients.py) liest die
Parameterzeilen P08 und P29-ENVELOPE aus dem Designdokument per regulärem Ausdruck, rechnet mit SciPy
und schreibt eine C-Datei mit `float`-Literalen in kürzester eindeutiger Darstellung (`numpy.format_float_scientific(..., unique=True)`).
Er prüft dabei:

- dass jede Kante 2. Ordnung ist (sonst Abbruch: eine Sektion je Kante),
- dass der im Dokument genannte Hüllkurvenkoeffizient (0,001962) mit dem aus der Kante berechneten auf
  6 Stellen übereinstimmt,
- mit `_Static_assert`, dass jede Tabelle genau `FILTER_SECTION_COUNT` Sektionen hat.

Mit `--check` erzeugt er die Datei neu und vergleicht sie mit der eingecheckten; eine Abweichung lässt die
statische CI-Stufe scheitern. So können Design und Code nicht auseinanderlaufen.

### Frequenzgang (nachgerechnet, Betrag in dB)

| f / Hz | 10 | 20 | 40 | 50 | 100 | 150 | 200 | 300 | 400 | 786 | 1 000 | 2 000 | 4 000 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Murmur | −24,1 | −12,3 | −3,0 | −1,5 | −0,1 | 0,0 | 0,0 | 0,0 | −0,1 | −1,4 | −3,0 | −13,0 | −28,1 |
| BPM | −24,1 | −12,3 | −3,0 | −1,5 | −0,9 | −3,0 | −6,2 | −12,3 | −17,2 | −28,9 | −33,2 | −45,9 | −61,2 |

Kein Filter hebt ein Band an; ein Bandfilter lässt daher in keinem Band mehr Rauschen durch als Raw,
und die Lautstärke allein bestimmt die Lautheit. Das erklärt den Prüfaufbau von REQ-03 (Töne 100 Hz,
400 Hz, 2 kHz): Murmur behält 100 und 400 Hz und dämpft 2 kHz um 13 dB; BPM behält 100 Hz und dämpft
400 Hz um 17 dB und 2 kHz um 46 dB ([system-requirements.md](../../Development/system/requirements/system-requirements.md)).

## 3.5 Umschalten: lineare Überblendung über 20 ms

Bei neuer Schalterstellung blendet `audio_processChunk` linear vom alten zum neuen Pfad über
N<sub>X</sub> = 320 Abtastwerte = 20 ms = 5 Blöcke (`AUDIO_CROSSFADE_SAMPLES 320`):

$$y[k] = g_k\,x_{\text{neu}}[k] + (1-g_k)\,x_{\text{alt}}[k],\qquad g_k = \frac{k}{320},\ k = 1 \ldots 320.$$

Beide Pfade filtern dasselbe Mikrofonsignal und liefern im gemeinsamen Band fast dasselbe Signal
(korreliert), daher hält die lineare Überblendung den Pegel (bei unkorrelierten Signalen wäre eine
Gleichleistungsblende nötig). Kommt während einer Blende eine neue Stellung, endet die laufende Blende
sofort und die neue startet von dem Pfad, der gerade eingeblendet wurde
(`fadingOutPath = selectedPath`, Z. 160–166). Die Entprellung der Schaltereingänge (30 ms, P10) sorgt
dafür, dass eine neue Stellung frühestens 30 ms nach der vorigen ankommt, so dass eine Blende normalerweise
vor der nächsten endet. Ein Schalter ohne geschlossenen Kontakt (zwischen zwei Stellungen) behält
zunächst den letzten Hörpfad; bleibt die Lesung aber beim Start oder während des Hörens länger als 1 s
ungültig, meldet `L2_CONTROL` `CONTROL_INPUT_FAILURE` (Kapitel
[5.4](05-steuerung-bedienung-fehler.md#54-bedienelemente-taster-schalter-potentiometer)). Das Design
beschreibt diesen Fall als „kein Fehler“; der Code ist hier strenger.

## 3.6 Lautstärke

Das Potentiometer liefert p = 0…100 % (ADC1, Skalierung in Kapitel
[5](05-steuerung-bedienung-fehler.md)). `audio_getListeningGain`
([audio_processing.c](../../Development/system/coding/app/L2_application/L2_AUDIO/audio_processing.c), Z. 207):

| Bereich | Verstärkung g(p) | in dB |
|---|---|---|
| 0 ≤ p ≤ 80 % | p / 80 (linear, stumm bis 1) | −∞ … 0 dB |
| 80 % < p < 95 % | 16<sup>(p−80)/15</sup>, als Tabelle `audio_BoostGains` | 0 … +24 dB in gleichen dB-Schritten von 20·log₁₀(16)/15 = 1,61 dB je Prozentpunkt |
| 95 ≤ p ≤ 100 % | 16 | +24,08 dB |

Begründung: Linear im unteren Bereich ergibt echtes „stumm“ am Anschlag; der obere Bereich ist für das
Verstärken leiser Herztöne reserviert und steigt in gleichen Dezibelschritten. Das Maximum liegt vor dem Anschlag, weil
der Potentiometer-ADC 100 % nicht immer erreicht. Eine neue Verstärkung wird linear über einen Block
(64 Werte, 4 ms) gerampt: g<sub>i</sub> = g<sub>alt</sub> + (g<sub>neu</sub> − g<sub>alt</sub>)·(i+1)/64. Der erste Block nach Start beginnt
direkt mit der angeforderten Verstärkung. Die Rampe vermeidet Zipper-Geräusche (REQ-04: „kein Knistern“).

Lautstärke und Filterstellung übergibt `L2_CONTROL` als `atomic_t` (`audio_setVolume`, `audio_setListeningPath`);
der Audio-Thread liest sie einmal je Block ohne Sperre und wartet nie.

## 3.7 Spitzenbegrenzer mit Vorausschau

Bei +24 dB würde ein lautes Ereignis (Klopfen am Bruststück) den DAC hart übersteuern. Der Begrenzer
verhindert das ohne harte Clipping-Verzerrung (Code Z. 274–306):

**Parameter (P09):** Decke C = 0,85 · 2<sup>23</sup> = 7 130 316,8 (85 % Vollaussteuerung), Release 150 ms,
Vorausschau 1 Block (64 Werte, 4 ms).

**Ablauf je Block** (Index b; T<sub>B</sub> = 4 ms):

1. Aktuellen Block nach Lautstärke berechnen, Spitze P<sub>b</sub> = max |x|.
2. Hüllkurve: E<sub>b</sub> = max(P<sub>b</sub>, P<sub>b−1</sub>, E<sub>b−1</sub> · r) mit r = e<sup>−T<sub>B</sub>/150 ms</sup> = e<sup>−4/150</sup> = 0,973686.
3. Zielverstärkung: G<sub>b</sub> = min(1, C / E<sub>b</sub>).
4. **Ausgegeben wird der vorige Block** (Verzögerung), mit linear von G<sub>b−1</sub> nach G<sub>b</sub> gerampter Verstärkung.
5. Aktuellen Block in die Verzögerungsleitung legen.

**Warum dann nie über die Decke?** Für den ausgegebenen Block b−1 mit Spitze P<sub>b−1</sub> gilt
E<sub>b−1</sub> ≥ P<sub>b−1</sub> (er war in Schritt b−1 der „aktuelle“) und E<sub>b</sub> ≥ P<sub>b−1</sub> (als verzögerte Spitze). Also sind
G<sub>b−1</sub> ≤ C/P<sub>b−1</sub> und G<sub>b</sub> ≤ C/P<sub>b−1</sub>, und jede lineare Zwischenstufe auch. Jeder Ausgabewert bleibt so innerhalb
±C. Die Vorausschau lässt die Verstärkung schon vor einer Spitze sinken, statt sie abzuschneiden.
Danach fällt die Hüllkurve mit τ = 150 ms; die Verstärkung C/E verdoppelt sich daher etwa alle 150 ms · ln 2 ≈ 104 ms (≈ 0,058 dB/ms), bis sie 1 erreicht.

**Ausgangswandlung** (`audio_convertToOutputSample`, Z. 329): runden, auf ±7 130 316 klemmen (Rundungsschutz),
× 256 zurück in den linksbündigen 32-Bit-Slot. Bei 80 % Lautstärke und Werten unter der Decke gibt Raw die
Abtastwerte nach einem Block unverändert weiter; das prüft der Host-Test `test_raw_at_unity_gain_passes_every_sample_unchanged` (64 stille Werte, danach gleich dem Eingang).

**Startverhalten:** Verzögerung und Hüllkurve beginnen bei 0, die Begrenzerverstärkung bei 1; der erste
ausgegebene Block ist deshalb still. Das ist der vierte Millisekundenblock in der Latenzrechnung von
[2.4](02-audiopfad-i2s.md#latenz-und-reserve-die-zentralen-formeln).

## 3.8 Rechenaufwand je Block

Je Abtastwert: 2 Filter × 2 Sektionen × 5 Multiplikationen = 20 MAC, dazu Blende, Lautstärke,
Spitzenwert, Begrenzerrampe und Stufe A der Hüllkurve (2 MAC + Betrag). Für 64 Werte sind das einige
Tausend Gleitkommaoperationen, bei 240 MHz deutlich unter dem 3-ms-Budget. Die tatsächliche
Rechenzeit misst die Firmware je Block mit dem Zykluszähler und protokolliert sie im Debug-Log
(Kapitel [2.5](02-audiopfad-i2s.md#25-der-audio-thread-und-seine-blockschleife)).
