# Anhang A: Nachrechnungen

[Zur Übersicht](README.md) · zurück: [9 Kolloquium](09-kolloquium-fragen-und-befunde.md)

Die Zahlen in Kapitel 3 und 4, die nicht aus dem Code oder einem Messprotokoll stammen, sind mit den
folgenden Skripten nachgerechnet (Python 3 mit NumPy und SciPy, wie der Koeffizientengenerator). Ausgeführt
am 2026-12-07 gegen den Firmwarestand `d9cb61a3`.

## A.1 Filterkoeffizienten, Frequenzgang, Gruppenlaufzeit, Hüllkurve

```python
import math, numpy as np
from scipy import signal

fs = 16000

def cookbook(kind, f0, q=1 / math.sqrt(2)):
    """Biquad nach dem W3C Audio EQ Cookbook; Q = 1/sqrt(2) ergibt Butterworth 2. Ordnung."""
    w0 = 2 * math.pi * f0 / fs
    c, alpha = math.cos(w0), math.sin(w0) / (2 * q)
    b = [(1 - c) / 2, 1 - c, (1 - c) / 2] if kind == "lp" else [(1 + c) / 2, -(1 + c), (1 + c) / 2]
    a = [1 + alpha, -2 * c, 1 - alpha]
    return [x / a[0] for x in b], [x / a[0] for x in a]

for kind, f0 in [("hp", 40), ("lp", 1000), ("lp", 150)]:
    b, a = cookbook(kind, f0)
    sos = signal.butter(2, f0, btype="highpass" if kind == "hp" else "lowpass", fs=fs, output="sos")
    print(kind, f0, b, a, sos, "Polradius", math.sqrt(a[2]))

murmur = np.vstack([signal.butter(2, 40, "highpass", fs=fs, output="sos"),
                    signal.butter(2, 1000, "lowpass", fs=fs, output="sos")])
bpm = np.vstack([signal.butter(2, 40, "highpass", fs=fs, output="sos"),
                 signal.butter(2, 150, "lowpass", fs=fs, output="sos")])
frequencies = [10, 20, 40, 50, 100, 150, 200, 300, 400, 786, 1000, 2000, 4000]
for name, sos in [("Murmur", murmur), ("BPM", bpm)]:
    _, h = signal.sosfreqz(sos, worN=frequencies, fs=fs)
    print(name, [f"{f}: {20 * np.log10(abs(x)):.1f} dB" for f, x in zip(frequencies, h)])

for order in (2, 4):
    # Gruppenlaufzeit als Phasenableitung der SOS-Form; signal.group_delay auf (b, a) ist für
    # 4. Ordnung numerisch ungenau und liefert dort 4,6 statt 6,0 ms.
    sos = signal.butter(order, 40, "highpass", fs=fs, output="sos")
    _, h = signal.sosfreqz(sos, worN=[59.99, 60.01], fs=fs)
    phase = np.unwrap(np.angle(h))
    delay = -(phase[1] - phase[0]) / (2 * np.pi * 0.02) * fs
    b, a = signal.butter(order, 150, "lowpass", fs=fs)
    step = signal.lfilter(b, a, np.ones(4000))
    print(order, "Gruppenlaufzeit 60 Hz:", delay / fs * 1000, "ms; Überschwingen:", (step.max() - 1) * 100, "%")

k = 1 - math.exp(-2 * math.pi * 5 / fs)
for f in [1, 2, 3.333, 5, 10, 50]:
    _, h = signal.freqz([k], [1, -(1 - k)], worN=[f], fs=fs)
    print("Hüllkurve", f, "Hz:", 20 * np.log10(abs(h[0]) ** 2), "dB")   # zwei Stufen: Quadrat
```

Ergebnis: die Tabellen in [3.3](03-hoerpfad-filter-lautstaerke-limiter.md#33-filterkennlinien-und-ihre-begründung),
[3.4](03-hoerpfad-filter-lautstaerke-limiter.md#34-koeffizienten-pole-und-frequenzgang) und
[4.3](04-bpm-erkennung.md#43-stufe-a-hüllkurve).

## A.2 Stärke von Rauschfenstern

Vereinfachtes Modell von Stufe A bis D1 (ohne Schnellere-Rate-Prüfung und Halteregel; Stärke an der
höchsten gewichteten Spitze zwischen 30 und 200), 200 Sitzungen à 15 s weißes Rauschen, 8 Fenster je
Sitzung, Startwert des Zufallsgenerators 1:

```python
import math, numpy as np
from scipy import signal

rng = np.random.default_rng(1)
fs = 16000
bpm = np.vstack([signal.butter(2, 40, "highpass", fs=fs, output="sos"),
                 signal.butter(2, 150, "lowpass", fs=fs, output="sos")])
k = 1 - math.exp(-2 * math.pi * 5 / fs)

def envelope(x):
    rectified = np.abs(signal.sosfilt(bpm, x))
    smoothed = signal.lfilter([k], [1, -(1 - k)], signal.lfilter([k], [1, -(1 - k)], rectified))
    return smoothed[159::160]                       # jeder 160. Wert

def correlation(window):
    x = np.log1p(window / window.mean()); x -= x.mean()
    return {s: (x[:800 - s] @ x[s:]) / math.sqrt((x[:800 - s] @ x[:800 - s]) * (x[s:] @ x[s:]))
            for s in range(19, 202)}

def strength(r):
    weighted = lambda s: r[s] * (800 - s) / 800
    best = None
    for s in range(30, 201):
        if weighted(s) > weighted(s - 1) and weighted(s) >= weighted(s + 1) and (best is None or weighted(s) > weighted(best)):
            best = s
    return None if best is None else r[best]

strengths = []
for _ in range(200):
    e = envelope(rng.standard_normal(15 * fs))
    strengths += [s for s in (strength(correlation(e[n - 800:n])) for n in range(800, 1501, 100)) if s is not None]
strengths = np.array(strengths)
for limit in (0.1, 0.2, 0.3, 0.4):
    print(limit, (strengths >= limit).mean() * 100, "%")
print("Median", np.median(strengths), "99,9-Perzentil", np.percentile(strengths, 99.9))
```

Ausgabe: 95,8 % / 38,4 % / 2,6 % / 0,06 % der 1 600 Fenster über 0,1 / 0,2 / 0,3 / 0,4; Median 0,183;
99,9-Perzentil 0,367. Die Designwerte (95 % / 39 % / 5,3 % / 0,13 %, Median 0,18, 99,9-Perzentil 0,40)
stammen aus dem vollständigen Algorithmus und liegen in derselben Größenordnung; die kleinen Unterschiede
passen zum vereinfachten Modell (andere Spitzenwahl, anderer Zufallsstrom).

## A.3 Kleine Herleitungen

| Größe | Rechnung |
|---|---|
| Hüllkurvenkoeffizient | 1 − e^(−2π·5/16 000) = 0,0019616 |
| Zeitkonstante | 1 / (2π·5 Hz) = 31,8 ms |
| Begrenzer-Release je Block | e^(−4 ms / 150 ms) = 0,973686 |
| Begrenzer-Halbwertszeit | 150 ms · ln 2 = 104 ms |
| Begrenzerdecke | 0,85 · 2²³ = 7 130 316,8 |
| Lautstärke-dB-Schritt | 20 · log₁₀(16) / 15 = 1,605 dB je Prozentpunkt; Maximum 24,08 dB |
| Korrelations-MAC | Σ (800 − s), s = 19…201 = 126 270 |
| Fensterschwelle Übersteuerung/Stille | 1 % · 128 000 = 1 280 Abtastwerte |
| Mindestlänge | 15 s · 16 000 Hz = 240 000 Abtastwerte |
| Zuordnungsgrenze Zeitanker | (1 s − 0,1 s) / 20 ppm = 45 000 s = 12,5 h |
| Serverprofil maximal | 4 + 1 + 2 + 256 + 4 + 2 + 8 192 + 4 = 8 465 Byte |
| Portalformular maximal | 8 + 3·32 + 10 + 3·64 = 306 Byte |
| I²S-Teiler | 160 MHz / (256 · 16 kHz) = 39,0625 |
