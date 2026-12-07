# Implementierungsbericht: Firmware des digitalen Stethoskops

[Zum Schreibbaukasten](../README.md) · [Lesefassung ohne Vorwissen: Die Firmware erklärt](../firmware-erklaert/README.md) · [Quellenverzeichnis](../quellen.md)

Dieser Bericht erklärt die Firmware so genau, dass sich jede Zahl, jede Formel und jede Entscheidung in
der Bachelorarbeit und im Kolloquium begründen lässt. Er beschreibt den Stand **`d9cb61a3`** auf
`integration` (2026-12-03). Codeverweise nennen Datei und Zeile dieses Stands; externe Aussagen verweisen
auf das [Quellenverzeichnis](../quellen.md). Eigene Nachrechnungen stehen in [Anhang A](10-anhang-nachrechnungen.md),
Messwerte mit Datum und Firmwarestand im jeweiligen Kapitel.

Der Bericht ist Arbeitsmaterial, kein Thesistext: Er enthält auch Abweichungen zwischen Design und Code und
offene Punkte, die in die Diskussion der Arbeit gehören.

## Kapitel

| Nr. | Kapitel | Inhalt |
|---|---|---|
| 1 | [System und Firmwarestruktur](01-system-und-firmwarestruktur.md) | Plattform, Schichten, Module, Threads, Speicher, Startablauf |
| 2 | [Audiopfad](02-audiopfad-i2s.md) | I²S, Bitformat, 16 kHz, Blockgröße, Latenz- und Reserveformeln, Blockschleife, Fehler |
| 3 | [Hörpfad](03-hoerpfad-filter-lautstaerke-limiter.md) | Butterworth-Biquads, Koeffizienten, Frequenzgang, Überblendung, Lautstärkekurve, Vorausschau-Begrenzer |
| 4 | [Herzfrequenzerkennung](04-bpm-erkennung.md) | Hüllkurve, normierte Autokorrelation, Oktavfehlerschutz, Halteregel, Parabel, Stärkegrenze, Median und Abdeckung, sperrfreie Threadkopplung, Laufzeit |
| 5 | [Steuerung, Bedienung, Fehler](05-steuerung-bedienung-fehler.md) | Zustandsautomat, Messsitzung, Netzwerk-Lease, Entprellung, Schalterabfrage, LED-Codes, Fehlerpolitik |
| 6 | [WLAN, Portal, Speicher](06-wlan-portal-speicher.md) | STA+AP, Hotspot, Einrichtungsablauf, HTTP-Portal, Eingabeprüfung, ZMS-Settings, Serverprofil-Image |
| 7 | [Serverkommunikation](07-serverkommunikation-fhir-tls.md) | SNTP und Zeitanker, TLS 1.3, Geräteregistrierung, Observation, HTTP, Zustellung, Sicherheit |
| 8 | [Ressourcen, Build, Verifikation](08-ressourcen-build-verifikation.md) | Zeitbudgets und Messungen, Stacks, Build, Host-Tests, Fuzzing, Anforderungen ↔ Prüffälle |
| 9 | [Kolloquium](09-kolloquium-fragen-und-befunde.md) | Erwartbare Fragen mit Kurzantwort; Befunde B1–B10 aus der Codeanalyse |
| A | [Nachrechnungen](10-anhang-nachrechnungen.md) | Python-Skripte und kleine Herleitungen |

## Das System auf einer Seite

```
 Bruststück ─► INMP441 ─I²S 16 kHz, 24 Bit─► ESP32-S3 (Zephyr, 1 Kern, 240 MHz) ─I²S─► PCM5102A ─► Kopfhörer
                                                │
       Audio-Thread (Prio 1, alle 4 ms): Raw | Murmur 40 Hz–1 kHz | BPM 40–150 Hz ─► Blende ─► Lautstärke ─► Begrenzer
                                                │  BPM-Filter ─► |x| ─► 2× Tiefpass 5 Hz ─► 100 Werte/s ─► Ring (900)
       BPM-Worker (Prio 7, 1×/s): log ─► normierte Autokorrelation ─► Spitzenwahl ─► Fensterentscheidung ─► Median
                                                │
       Control (Prio 5): Zustände, Taster/Schalter/Poti, LEDs, Fehlerkatalog
                                                │  (nach Stopp, ≥ 15 s)
       Communication (Prio 10): SNTP ─► TLS 1.3 ─► POST FHIR Observation (If-None-Exist) ─► 201/200
```

## Wichtigste Zahlen

| Größe | Wert | Kapitel |
|---|---|---|
| Abtastrate / Block | 16 kHz / 64 Werte = 4 ms | 2 |
| Raw-Hörlatenz (berechnet) | ≈ 22,3 ms (Ziel < 30 ms) | 2.4 |
| Rechenzeit je Audioblock (gemessen) | Mittel 86 µs, Max 398 µs (Budget 3 ms) | 8.1 |
| Filter | 2. Ordnung Butterworth: HP 40 Hz; TP 1 kHz (Murmur) bzw. 150 Hz (BPM) | 3.3 |
| Lautstärke | 0–80 % linear bis 1; 80–95 % bis 16× (+24 dB) | 3.6 |
| Begrenzer | Decke 85 %, Vorausschau 4 ms, Release 150 ms | 3.7 |
| BPM-Bereich | 30–200 BPM, Auflösung 0,1 BPM | 4 |
| Hüllkurve / Fenster / Takt | 100 Werte/s, 8 s, 1 Schätzung/s ab 8 s | 4.3–4.4 |
| Stärkegrenze | 0,4 (normierte Autokorrelation) | 4.7 |
| Gültigkeit | ≥ 50 % Fenster angenommen und ≥ 80 % Abdeckung; Median | 4.8 |
| Mindestdauer | 15 s = 240 000 Abtastwerte | 4.9 |
| Zustellung | 10 s ab Stopp, ≤ 4 Versuche, 2 s Pause | 7.7 |
| Zeit | SNTP-Unsicherheit ≤ 100 ms; Anker gültig 12,5 h | 7.2 |

## Glossar

| Begriff | Bedeutung |
|---|---|
| Biquad / SOS | Filtersektion 2. Ordnung (second-order section) mit Koeffizienten b0, b1, b2, a1, a2 |
| TDF-II | transponierte Direktform II, Rechenschema eines Biquads mit zwei Zustandswerten |
| Hüllkurve | Lautheitsverlauf eines Signals ohne seine Schwingung |
| Verschiebung (Lag) | Zeitversatz in ganzen Hüllkurvenwerten (10 ms) |
| Stärke | normierte Autokorrelation an der gewählten Periode, −1 … 1 |
| Abdeckung | Vereinigung der Zeitintervalle angenommener Fenster |
| Seqlock | Sequenzsperre: Schreiber blockiert nie, Leser wiederholt bei gleichzeitiger Änderung |
| Lease | befristetes Nutzungsrecht; hier: Netzwerkarbeit nur, solange `L2_CONTROL` es zulässt |
| ZMS | Zephyr Memory Storage, Schlüssel-Wert-Speicher im Flash |
| SAN | Subject Alternative Name, die geprüfte Identität im Serverzertifikat |
| Bedingtes Anlegen | FHIR `POST` mit `If-None-Exist`: anlegen nur, wenn noch keine passende Ressource existiert |
| LOINC 8867-4 / UCUM `/min` | Code für Herzfrequenz / Einheit „pro Minute“ |
| MAC (Rechnen) | multiply-accumulate, eine Multiplikation mit Addition |
| P01 … P29, REQ-01 … 15, VT-01 … 15 | Designparameter, Systemanforderungen, Geräteprüffälle |

Written by Claude-Opus-5.5 on behalf of Nico running in T3 Code through Claude Code.
