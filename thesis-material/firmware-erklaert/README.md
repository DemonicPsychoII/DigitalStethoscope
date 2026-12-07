# Die Firmware erklärt: ein Lesebuch zum digitalen Stethoskop

[Zum Schreibbaukasten](../README.md) · [Implementierungsbericht zum Nachschlagen](../implementierungsbericht/README.md) · [Quellenverzeichnis](../quellen.md)

Dieses Lesebuch erklärt die Firmware des digitalen Stethoskops **ohne Vorwissen**. Jedes Kapitel führt
erst die nötigen Begriffe ein, baut dann ein anschauliches Bild auf, zeigt, wie die Firmware es
umsetzt, und rechnet Beispiele mit den echten Zahlen des Geräts durch. Am Ende jedes Kapitels stehen eine
Zusammenfassung und Prüffragen zum Selbsttest.

Der [Implementierungsbericht](../implementierungsbericht/README.md) ist das Gegenstück zum Nachschlagen:
knapp, mit allen Zeilenverweisen, Abweichungen und Befunden. Beide beschreiben denselben Stand der
Firmware, Commit `d9cb61a3` auf `integration`.

## Lesereihenfolge

| Nr. | Kapitel | Worum es geht | setzt voraus |
|---|---|---|---|
| 1 | [Wie aus Schall Zahlen werden](01-grundlagen-digitales-audio.md) | Frequenz, Abtastung, Bitbreite, Dezibel, Blöcke | nichts |
| 2 | [Mikrocontroller und Echtzeitbetriebssystem](02-grundlagen-mikrocontroller-rtos.md) | Speicher, Peripherie, DMA, Threads, Prioritäten, Warteschlangen | nichts |
| 3 | [Vom Schall zur Zahl und zurück](03-vom-schall-zur-zahl.md) | Mikrofon, I²S, Blockschleife, Latenz | 1, 2 |
| 4 | [Filter, Lautstärke und Begrenzer](04-filter-verstehen.md) | Was ein Filter tut, wie man ihn rechnet, warum diese Grenzen | 1, 3 |
| 5 | [Herzfrequenz verstehen](05-herzfrequenz-verstehen.md) | Hüllkurve, Autokorrelation, Fehlerquellen, Sitzungsergebnis | 1, 2, 4 |
| 6 | [Steuerung, Bedienung und Fehler](06-steuerung-verstehen.md) | Zustandsautomat, Taster, Schalter, LEDs, Fehlerkatalog | 2 |
| 7 | [Netzwerk, Speicher und Server](07-netzwerk-verstehen.md) | WLAN, HTTP, Flash, Uhrzeit, TLS, FHIR | 2 |
| 8 | [Wie die Firmware geprüft wird](08-pruefen-verstehen.md) | Anforderungen, Tests, Messungen, offene Punkte | alle |

Wer wenig Zeit hat: Kapitel 1 und 2 überfliegen, dann 5 (der algorithmische Kern) und 8 (was belegt ist
und was nicht).

## Eine Untersuchung von Anfang bis Ende

Bevor die Kapitel ins Detail gehen, hier der ganze Ablauf als Geschichte. Jeder Schritt verweist auf das
Kapitel, das ihn erklärt.

**1. Einschalten.** Beide Leuchten gehen für eine Sekunde an: die RGB-Leuchte weiß, die rote Leuchte im
Taster. Das ist ein Lampentest. Währenddessen prüft die Firmware, ob die beiden Audio-Schnittstellen des Prozessors
bereit sind, startet ihre Programmteile (Threads) und liest aus dem Flash-Speicher, mit welchem WLAN und
welchem Server sie arbeiten soll. Danach leuchtet die RGB-Leuchte gedimmt grün: bereit. Aus dem Kopfhörer
kommt nichts, bis jemand Start drückt. → Kapitel [2](02-grundlagen-mikrocontroller-rtos.md), [6](06-steuerung-verstehen.md)

**2. Im Hintergrund: Netzwerk vorbereiten.** Kennt das Gerät ein WLAN, tritt es bei, holt die Uhrzeit aus
dem Internet, baut eine verschlüsselte Verbindung zum Server auf und meldet sich dort einmalig als
Gerät an. Kennt es kein WLAN, öffnet es einen eigenen Hotspot mit einer kleinen Webseite, über die man es
einrichtet. All das passiert nur, solange niemand hört. → Kapitel [7](07-netzwerk-verstehen.md)

**3. Start.** Die Untersuchende setzt das Bruststück auf und drückt kurz den Taster. Die Firmware stoppt
zuerst jede Netzwerkarbeit, damit nichts das Hören stört, und startet dann den Audiostrom. Ab jetzt läuft
alle 4 ms derselbe Kreislauf: 64 Messwerte vom Mikrofon holen, verarbeiten, an den Wandler zum Kopfhörer
schicken. Nach rund 22 ms ist ein Geräusch am Bruststück im Kopfhörer. → Kapitel [3](03-vom-schall-zur-zahl.md)

**4. Hören und Filtern.** Mit dem Dreistufenschalter wählt man, was man hört: alles (Raw), den Bereich der
Herztöne und Herzgeräusche (Murmur) oder nur die tiefen Herztöne (BPM). Das Potentiometer regelt die
Lautstärke bis zum 16-Fachen; ein Begrenzer verhindert, dass ein Stoß gegen das Bruststück im Ohr knallt.
→ Kapitel [4](04-filter-verstehen.md)

**5. Messen.** Ohne dass man es merkt, misst das Gerät mit jedem Start auch die Herzfrequenz. Es formt den
Herzschall zu einer Lautheitskurve, sucht darin jede Sekunde nach dem Abstand, in dem sich das Muster
wiederholt, und merkt sich jeden Schätzwert. Die Leuchte blinkt cyan; nach 15 s leuchtet sie dauerhaft
cyan: Jetzt reicht die Messung für ein Ergebnis. → Kapitel [5](05-herzfrequenz-verstehen.md)

**6. Stopp.** Ein weiterer kurzer Druck beendet das Hören. War die Untersuchung kürzer als 15 s, verwirft
das Gerät die Messung still. Sonst entscheidet es: Waren genug Schätzwerte gut und decken sie die
Untersuchung ab, ist das Ergebnis der mittlere (Median-)Wert, zum Beispiel 72,5 Schläge pro Minute.
Sonst ist das Ergebnis „ungültig“ mit einem Grund, etwa „Übersteuerung“; dann leuchtet zusätzlich die rote
Leuchte mit einem Blinkcode. → Kapitel [5](05-herzfrequenz-verstehen.md), [6](06-steuerung-verstehen.md)

**7. Senden.** Das Ergebnis geht als medizinischer Datensatz im Format HL7 FHIR verschlüsselt an den
Server; ein ungültiges Ergebnis geht als Fehlermeldung ohne Zahlenwert hinaus. Ist kein WLAN eingerichtet,
entfällt dieser Schritt. Die Leuchte „atmet“ blau. Bestätigt der Server innerhalb von 10 s, blinkt sie dreimal blau. Klappt
es auch nach Wiederholungen nicht, zeigt das Gerät einen Fehler, und das Ergebnis ist verloren; es wird
nie später nachgeschickt. → Kapitel [7](07-netzwerk-verstehen.md)

**8. Bereit für die nächste Untersuchung.** Das Gerät ist wieder grün. Jede Untersuchung beginnt bei null;
nichts aus der vorigen fließt in die nächste ein.

## Das Gerät in einem Bild

```
 Bruststück ─► Mikrofon INMP441 ──(I²S, 16 000 Werte/s, 24 Bit)──► ESP32-S3 ──(I²S)──► Wandler PCM5102A ─► Kopfhörer
                                                                     │
         ┌───────────────────────────────────────────────────────────┼─────────────────────────────┐
         │ Audio-Thread (wichtigster Programmteil, alle 4 ms):        │                             │
         │   Filter Raw / Murmur / BPM ─► Überblendung ─► Lautstärke ─► Begrenzer ─► Kopfhörer      │
         │   BPM-Filter ─► Lautheitskurve (100 Werte/s) ─► Ringspeicher                            │
         │ BPM-Worker (1 × je Sekunde): Wiederholabstand suchen ─► Schätzwert ─► am Ende Median     │
         │ Steuerung: Taster, Schalter, Potentiometer, Leuchten, Fehler                              │
         │ Kommunikation (nur wenn niemand hört): WLAN, Uhrzeit, TLS, FHIR an den Server            │
         └──────────────────────────────────────────────────────────────────────────────────────────┘
```

## Glossar

| Begriff | Erklärung | Kapitel |
|---|---|---|
| Abtastwert (Sample) | eine Messung des Schalldrucks als Zahl | 1 |
| Abtastrate | Messungen je Sekunde, hier 16 000 Hz | 1 |
| Block | 64 Abtastwerte, die gemeinsam verarbeitet werden (4 ms) | 1, 3 |
| dB (Dezibel) | logarithmisches Maß für Verhältnisse; −3 dB ≈ Faktor 0,707 | 1 |
| Thread | eigenständig laufender Programmteil mit eigener Priorität | 2 |
| DMA | Hardware, die Daten ohne Zutun des Prozessors in den Speicher kopiert | 2 |
| I²S | serielle Leitung für digitale Audiodaten zwischen Bauteilen | 3 |
| Latenz | Verzögerung zwischen Schall am Bruststück und Ton im Kopfhörer | 3 |
| Filter | Rechenvorschrift, die bestimmte Frequenzen abschwächt | 4 |
| Butterworth | Filterart mit möglichst flachem Durchlassbereich | 4 |
| Begrenzer (Limiter) | senkt die Verstärkung vor lauten Spitzen, damit nichts übersteuert | 4 |
| BPM | Schläge pro Minute (beats per minute) | 5 |
| Hüllkurve | Lautheitsverlauf ohne die einzelnen Schwingungen | 5 |
| Autokorrelation | Maß, wie ähnlich ein Signal einer verschobenen Kopie seiner selbst ist | 5 |
| Median | mittlerer Wert einer sortierten Liste; unempfindlich gegen Ausreißer | 5 |
| Zustandsautomat | Programm, das in genau einem von mehreren Zuständen ist und auf Ereignisse reagiert | 6 |
| Entprellen | mechanisches Flackern eines Kontakts herausfiltern | 6 |
| Hotspot / Access Point | WLAN, das das Gerät selbst aufspannt | 7 |
| TLS | Verschlüsselung und Echtheitsprüfung einer Netzwerkverbindung | 7 |
| Zertifikat | digitaler Ausweis eines Servers | 7 |
| FHIR | Standard für den Austausch medizinischer Daten | 7 |
| Observation | FHIR-Datensatz für einen Messwert | 7 |
| Host-Test | Test, der Firmwarecode auf einem PC statt auf dem Gerät ausführt | 8 |
| REQ / VT | Systemanforderung / Geräteprüffall | 8 |

Written by Claude-Opus-5.5 on behalf of Nico running in T3 Code through Claude Code.
