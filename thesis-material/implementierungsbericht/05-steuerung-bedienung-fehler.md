# 5 Steuerung, Bedienung und Fehlerbehandlung

[Zur Übersicht](README.md) · zurück: [4 BPM-Erkennung](04-bpm-erkennung.md) · weiter: [6 WLAN, Portal, Speicher](06-wlan-portal-speicher.md)

`L2_CONTROL` ist der einzige Schreiber des Betriebszustands. Alle anderen Module melden Ereignisse und
führen Kommandos aus. Code: [control.c](../../Development/system/coding/app/L2_application/L2_CONTROL/control.c),
[control_error_policy.c](../../Development/system/coding/app/L2_application/L2_CONTROL/control_error_policy.c),
[control_delivery_policy.c](../../Development/system/coding/app/L2_application/L2_CONTROL/control_delivery_policy.c);
Eingaben und Leuchten: `L1_PHYSICALINTERFACE`.

## 5.1 Zustandsautomat

| Zustand | Bedeutung | RGB-Anzeige |
|---|---|---|
| STARTUP | bis Lampentest-Ende (≥ 1 s) | weiß dauernd + rote LED an |
| IDLE | Audio aus (stumm), Netzwerkarbeit erlaubt | grün gedimmt (20 %); bei WLAN-Aktivität violett |
| STARTING | Start an `L2_AUDIO` gesendet, warten auf „started“ | – |
| LISTENING | Hören **und** Messen (jede Hörsitzung ist eine Messsitzung) | cyan langsam blinkend (< 15 s), cyan dauernd (≥ 15 s) |
| STOPPING | Stopp gesendet, warten auf „stopped“ | cyan „atmend“ |
| ANALYSING | auf das Sitzungsergebnis warten; Start → „Busy“ | cyan „atmend“ |
| SENDING | Ergebnis oder Fehlerbericht bei `L2_COMMUNICATION` | blau „atmend“; Erfolg: 3 blaue Kurzblitze |
| HALTED | Fehler mit Neustartpflicht wirkt; Eingaben werden verworfen | Kontextfarbe dauernd + roter Blinkcode |

Ereignisse: kurzer Tastendruck, langer Tastendruck (≥ 2 s), `AUDIO_STARTED`, `AUDIO_STOPPED`,
`AUDIO_FAULT`, Wi-Fi-Rückmeldung, `STARTUP_COMPLETED`, Gültigkeitsupdate; dazu Berichte über das
Signal (Mindestlänge, Ergebnis) und die Abfrage des Zustellergebnisses.

```
STARTUP ──► IDLE ──kurz──► STARTING ──started──► LISTENING ──kurz──► STOPPING ──stopped──► ANALYSING
             ▲                                                                                │
             │                    abgebrochen (<15 s) oder nicht sendbar                      │
             ├────────────────────────────────────────────────────────────────────────────────┤
             │                                                                    Ergebnis    ▼
             └──────────────── Zustellergebnis ◄──────────────────────────────── SENDING
   SENDING ──kurz (Start)──► STARTING: Zustellung abgebrochen
   Audiofehler aus jedem Zustand ──► HALTED (stumm, bis Neustart)
```

**Ereignisschleife** (Z. 616 ff.): `k_poll` wartet auf Ereigniswarteschlange **und** Berichtssignal, mit
100 ms Timeout. Je Durchlauf: höchstens ein Ereignis, Eingaben prüfen, Berichte lesen (Signal vorher
zurücksetzen), Zustellung prüfen, Kurzblitze prüfen. Eingaben werden vor Berichten geprüft, damit ein
haltender Eingabefehler ein im selben Durchlauf eintreffendes Ergebnis verwirft.

**Ereigniswarteschlange:** 16 Einträge (P11). Eingabeereignisse werden nur eingereiht, solange mehr als
2 Plätze frei sind; diese 2 bleiben für Audioberichte reserviert, damit ein Tastengewitter nie ein
„started/stopped/fault“ verdrängt. Ein abgewiesener Tastendruck zeigt `INPUT_REJECTED` (aktuelle RGB-Helligkeit 250 ms halbiert, z. B. Idle von 20 % auf 10 %).

## 5.2 Messsitzung aus Sicht von `L2_CONTROL`

1. **Start** (kurz in IDLE, `control_startListening`):
   - Ohne gültige Schalterstellung → `CONTROL_INPUT_FAILURE`, Audio bleibt aus.
   - Sitzungsidentität +1, Zustand STARTING, `LISTENING_STARTED` an `L2_COMMUNICATION`.
   - **Bis 5 s warten**, bis die Netzwerkarbeit bestätigt ruht (P23); sonst kein Audio, `INPUT_REJECTED`.
   - `AUDIO_COMMAND_START` mit Sitzungsidentität.
2. **Mindestlänge:** Der Bericht des BPM-Workers schaltet die LED von cyan blinkend auf cyan dauernd.
   Berichte werden nur für die aktuelle Sitzungsidentität angenommen.
3. **Stopp** (kurz in LISTENING): Kommando STOP; Zeitstempel des Messendes = `k_uptime` in µs bei Annahme
   des Stopps; **Zustellfrist = Stopp + 10 s** (P13).
4. **ANALYSING** bis das Ergebnis da ist (typisch einige ms, Kapitel [4.10](04-bpm-erkennung.md#410-laufzeit-und-speicher-gemessen)).
5. **Ergebnis** → `control_buildDelivery`:

| Ergebnis | Zustellung | Anzeige |
|---|---|---|
| abgebrochen (< 15 s) | nichts | zurück nach Idle (REQ-07) |
| gültig | `HEART_RATE`, `heartRateScaled = (uint32_t)(BPM·10 + 0,5)` (eine Nachkommastelle) | SENDING |
| ungültig | `POOR_SIGNAL` ohne Zahlenwert → Fehlerbericht-Observation (REQ-08) | `MEASUREMENT_INVALID` (cyan + 3 rot) und SENDING |

6. **Einreichen** `communication_submitDelivery(&delivery, deadline)`:

| Rückgabe | Bedeutung | Folge |
|---|---|---|
| 0 | angenommen, Netzwerk-Lease übergeben | SENDING |
| `-ENOENT` | kein WLAN eingerichtet | kein Fehler; Ergebnis wird nicht gesendet und nicht behalten |
| `-ENODEV`, `-EBUSY`, `-EINVAL` | keine Registrierung/kein Serverprofil, Slot belegt, ungültig | `DELIVERY_NOT_POSSIBLE` (blau + 4 rot) |

7. **Zustellergebnis** (Abfrage in jedem Schleifendurchlauf):

| Ergebnis | Anzeige |
|---|---|
| zugestellt (HTTP 201/200) | `DELIVERY_RECEIVED`: 3 blaue Kurzblitze (1,5 s) |
| fehlgeschlagen | `DELIVERY_FAILURE` (blau + 3 rot); Ergebnis verloren (REQ-10) |
| keine Uhrzeit verfügbar | `SERVER_CONNECTION_FAILURE` (blau + 1 rot) |

Ein Start während SENDING bricht die Zustellung ab; das Ergebnis geht verloren. Gespeichert wird `DELIVERY_FAILURE` (bzw. `SERVER_CONNECTION_FAILURE` ohne Zeitanker); der Fehler erscheint nach dem nächsten Stopp und sperrt Start bis zur Quittung.

## 5.3 Netzwerk-Lease: kein Netzwerkverkehr während des Hörens

Netzwerk und Audio teilen sich Funk, CPU und Speicherbus. Damit das Hören nie unter TLS-Handshakes oder
Scans leidet, gilt ein **Lease-Protokoll** zwischen `L2_CONTROL` und `L2_COMMUNICATION`:

- Vor jedem Audio-Start stoppt `L2_COMMUNICATION` alle laufende Netzwerkarbeit in fester Reihenfolge
  (SNTP → sichere Verbindung → Scan → Verbindungsauftrag → Portal → DHCP → Hotspot), jede Stufe höchstens
  1 s. `L2_CONTROL` wartet höchstens 5 s auf die Bestätigung.
- Jede Wartestelle im Kommunikations-Thread ist in Scheiben ≤ 200 ms zerlegt, die Worker prüfen ≤ 100 ms:
  ein Start wird spätestens nach 200 ms gesehen.
- Während des Hörens blockiert der Kommunikations-Thread ohne Timeout. Es laufen kein SNTP, kein TLS, kein
  HTTP, keine Registrierung, kein Wiederverbinden. Die WLAN-Assoziation und eine gehaltene TLS-Verbindung
  bleiben bestehen, aber ruhend.
- Die Zustellung beginnt erst nach dem Stopp; `L2_CONTROL` gibt die Lease mit der Einreichung ab.
- Schlägt ein Stopp fehl → `WIFI_CLEANUP_FAILURE`: Netzwerkarbeit bis Neustart deaktiviert, **Audio startet
  trotzdem** (REQ-13: WLAN-Fehler erhalten das Hören).

(Belege: [communication.c](../../Development/system/coding/app/L2_application/L2_COMMUNICATION/communication.c), Z. 174–183, 2261–2276, 2391–2419; [control.c](../../Development/system/coding/app/L2_application/L2_CONTROL/control.c), Z. 856–881.)

## 5.4 Bedienelemente: Taster, Schalter, Potentiometer

Alle drei liegen in `L1_PHYSICALINTERFACE` und laufen auf der System-Work-Queue; Interrupt-Handler
planen nur Arbeit ein.

| Element | Pins | Verfahren | Zeiten |
|---|---|---|---|
| Start/Stopp-Taster (J6) | GPIO16, Pull-up, aktiv low | Interrupt auf beiden Flanken; jede Flanke verschiebt die Entprellarbeit auf +30 ms; danach Pegel lesen. Druck plant Langdruckarbeit auf 2 000 ms; Loslassen bricht sie ab und meldet **kurz** (nur wenn kein langer gemeldet wurde). | Entprellung 30 ms (P10); lang ≥ 2 s |
| Filterschalter (J8) | GPIO18, GPIO21, GPIO38, Pull-ups | Abfrage alle 10 ms: GPIO18 lesen (Raw zieht nach Masse). Sonst GPIO18 auf low treiben, 20 µs warten, GPIO21 (Murmur) und GPIO38 (BPM) lesen, GPIO18 wieder Eingang. Genau einer aktiv = gültig. Zeitbasierte Entprellung 30 ms. | Änderung nach ≈ 40 ms |
| Potentiometer (J7) | GPIO1, ADC1 Kanal 0, Verstärkung 1/4, interne Referenz, 12 Bit | Abfrage alle 50 ms; mV → % linear mit 3 083 mV = 100 %, auf 0–100 begrenzt; Meldung bei ≥ 2 Prozentpunkten Änderung, an 0/100 % und beim Überschreiten von 95 % | – |

**Warum der Schalter so gelesen wird:** Der Dreistufenschalter verbindet in Murmur GPIO18 mit GPIO21 und
in BPM GPIO18 mit GPIO38. Nur Raw erzeugt ein Signal gegen Masse; für die anderen Stellungen erzeugt die
Firmware selbst das Prüfsignal, indem sie GPIO18 kurz auf low treibt. GPIO18 wird nur low getrieben, nie
high, damit ein Kontakt nach Masse keinen Kurzschluss gegen einen high getriebenen Ausgang bildet.

**Warum 30 ms:** Der Schalter unterbricht beim Umschalten höchstens 21 ms (break-before-make), die
Entprellung überbrückt diese Lücke; der Taster nutzt dasselbe Intervall
([cross-module.md, P10](../../Development/system/design/cross-module.md)).

**Warum 3 083 mV:** Der höchste Schleiferwert, den der ADC am 3V3-Ende mit Dämpfung 1/4 liest (P10). Die
volle Lautstärke liegt ohnehin ab 95 % an (Kapitel [3.6](03-hoerpfad-filter-lautstaerke-limiter.md#36-lautstärke)).

**Fehlerbehandlung der Eingaben:**

- Schalter ohne gültige Stellung: Der Hörpfad bleibt, `L2_CONTROL` meldet `CONTROL_INPUT_FAILURE`, wenn die
  Lesung beim Start ungültig ist oder während STARTING/LISTENING ≥ 1 s ungültig bleibt.
- Potentiometer-ADC-Fehler: Lautstärke → 0 % (sicherer Wert), dann `CONTROL_INPUT_FAILURE`.
- Ein beim Booten gehaltener Taster gilt als Ausgangslage; sein Loslassen ist kein Druck.

## 5.5 Leuchten

**RGB-LED** (WS2812 auf dem DevKit, GPIO48): angesteuert über die SPI3-MOSI-Leitung mit 6,4 MHz; ein
SPI-Byte kodiert ein WS2812-Bit (0xF0 = 1, 0xC0 = 0), Farbreihenfolge GRB
([Overlay](../../Development/system/coding/app/boards/esp32s3_devkitc_procpu.overlay)). Die Ansteuerung über SPI
erzeugt das WS2812-Timing in Hardware; die I²S-Variante des Treibers kommt nicht in Frage, weil beide
I²S-Controller dem Audio gehören (Kommentar im Overlay).

**Rote LED** im Taster (GPIO17, aktiv high, 330 Ω).

**Farben = Kontext:** blau Server/FHIR, cyan Audio/Messung, grün Idle, violett WLAN, weiß Gerät. Rot ist der
Fehler-LED vorbehalten; die RGB-LED zeigt kein Rot, Gelb oder Orange, und Grün nur für Idle
(IEC 60601-1, Abschnitt 7.8.1, nach [led-indication-standards.md](../../Development/system/design/FEEDBACK/led-indication-standards.md)).

**Muster** (P22, [physicalinterface_indication.h](../../Development/system/coding/app/L1_services/L1_PHYSICALINTERFACE/physicalinterface_indication.h)):

| Muster | Zeitverlauf |
|---|---|
| langsam blinkend | 1 s an / 1 s aus (0,5 Hz) |
| atmend | 3-s-Dreieck |
| 3 Kurzblitze | 3 × 250 ms an/aus (2 Hz) |
| roter Code N | N × 250 ms an mit je 250 ms Abstand, nach dem letzten Blink 2 000 ms dunkel; Gruppendauer (2N−1)·250 ms + 2 000 ms |
| Quittung | rote LED 1 s lang an |
| akzeptierter Langdruck | rote LED 4 Hz, solange gehalten |

0,5 Hz und 2 Hz entsprechen dem in IEC 60073 empfohlenen Paar aus langsamem und normalem Blinken im
Verhältnis 1:4 (nach led-indication-standards.md). Die Leuchten werden alle 20 ms neu berechnet, solange
eine Animation läuft, und nur bei Änderung geschrieben.

**Fehlercodes** (Kontextfarbe dauernd + N rote Blinks):

| Kontext | Code: N |
|---|---|
| Server (blau) | `SERVER_CONNECTION_FAILURE` 1, `DEVICE_REGISTRATION_FAILURE` 2, `DELIVERY_FAILURE` 3, `DELIVERY_NOT_POSSIBLE` 4 |
| Audio (cyan) | `AUDIO_WORKER_STALL` 1, `HEART_RATE_WORKER_STALL` 2, `MEASUREMENT_INVALID` 3, `MICROPHONE_FAILURE` 4, `AUDIO_OUTPUT_FAILURE` 5, `CONTROL_INPUT_FAILURE` 6 |
| WLAN (violett) | `WIFI_SETTINGS_SAVE_FAILURE` 1, `SCAN_FAILURE` 2, `JOIN_FAILURE` 3, `RECONNECT_FAILURE` 4, `HOTSPOT_START_FAILURE` 5, `WIFI_CLEANUP_FAILURE` 6 |
| Gerät (weiß) | `SETTINGS_READ_FAILURE` 1, `STARTUP_FAILURE` 2, `RESET_UNEXPECTED` 3, `SETTINGS_SAVE_FAILURE` 4, `SESSION_CONTEXT_CHANGE` 5 |

(Quelle: [physicalinterface_indication.c](../../Development/system/coding/app/L1_services/L1_PHYSICALINTERFACE/physicalinterface_indication.c), Z. 28–66.)

## 5.6 Fehlerpolitik

Jede Zeile des Fehlerkatalogs hat drei Merkmale ([control_error_policy.c](../../Development/system/coding/app/L2_application/L2_CONTROL/control_error_policy.c), Z. 28–50):

| Zulassung | Löschregel | Fehler | Wirkung |
|---|---|---|---|
| sofort halten, Priorität mittel | Neustart | `MICROPHONE_FAILURE`, `AUDIO_OUTPUT_FAILURE`, `AUDIO_WORKER_STALL` | sofort stumm, jede Eingabe gesperrt |
| halten, mittel | Neustart | `CONTROL_INPUT_FAILURE` | während des Hörens zurückgestellt, nach dem Stopp angezeigt; dann gesperrt |
| halten, niedrig | Neustart | `HEART_RATE_WORKER_STALL`, `SETTINGS_READ/SAVE_FAILURE`, `STARTUP_FAILURE`, `SESSION_CONTEXT_CHANGE` | wie oben |
| Start gesperrt, niedrig | kurzer Druck | `DELIVERY_FAILURE`, `DELIVERY_NOT_POSSIBLE`, `MEASUREMENT_INVALID`, `RESET_UNEXPECTED` | nach Quittung wieder startbereit |
| Start erlaubt, niedrig | kurzer Druck | `SERVER_CONNECTION_FAILURE`, `DEVICE_REGISTRATION_FAILURE`, alle WLAN-Fehler außer Aufräumen | Hören weiter möglich |
| Start erlaubt, niedrig | Neustart | `WIFI_CLEANUP_FAILURE` | Hören möglich, Netzwerk aus bis Neustart |

**Regeln:**

- Gespeicherte Fehler bilden eine geordnete Liste, jeder Code höchstens einmal.
- **Angezeigt** wird der Fehler mit der höchsten Priorität, bei Gleichstand der zuerst gespeicherte.
- **Kurzer Druck** (`control_decideShortPress`):
  1. sofort haltend gespeichert, oder haltend und Anzeige nicht zurückgestellt → ignorieren;
  2. angezeigter Fehler per Druck löschbar → **quittieren**: diesen Fehler entfernen, rote LED 1 s;
  3. ein Start sperrender Fehler gespeichert → abweisen;
  4. sonst normaler Ablauf (Start/Stopp).
- Eine Quittung startet nie implizit eine Messung oder Wiederholung (REQ-14).
- **Zurückgestellte Anzeige:** In STARTUP, STARTING, LISTENING, STOPPING und ANALYSING zeigt die Firmware nur
  sofort haltende Fehler. Andere Fehler werden still gespeichert und erst nach dem Stopp gezeigt; das
  Hören läuft weiter (REQ-13).
- Ein haltender Fehler in ANALYSING verwirft das Ergebnis.

### Befund: Startsperre nach einem Aufräumfehler

Aus dem Code folgt ein Fall, den kein Test abdeckt: `WIFI_CLEANUP_FAILURE` hat niedrige Priorität und ist
nur durch Neustart löschbar, erlaubt aber den Start. Tritt danach ein Start sperrender Fehler gleicher
Priorität auf (z. B. `MEASUREMENT_INVALID` nach einer schlechten Messung oder `DELIVERY_FAILURE`, weil die
Zustellung bei gespeichertem Aufräumfehler sofort endgültig scheitert; ohne zuvor eingefrorenes Messende
endet sie stattdessen mit `SERVER_CONNECTION_FAILURE`, das Start nicht sperrt), bleibt der Aufräumfehler der
angezeigte (zuerst gespeichert). Er ist nicht per Druck löschbar, also greift Regel 2 nicht; Regel 3
weist jeden Druck ab. Der zweite Fehler kann nie quittiert werden, **Start bleibt bis zum Neustart
gesperrt**. Das widerspricht REQ-13 („nach WLAN-Fehlern startet das Hören offline“). Eine mögliche
Korrektur: bei der Quittung den höchstpriorisierten **löschbaren** Fehler wählen, oder
`WIFI_CLEANUP_FAILURE` nicht vor löschbaren Fehlern anzeigen.

## 5.7 Weitere Abweichungen zwischen Design und Code

| Thema | Design | Code |
|---|---|---|
| Zustände | Boot, Portal, Listening, Measuring, ReportingError, Muted | STARTUP, STARTING, LISTENING (Hören = Messen), STOPPING, ANALYSING, SENDING (auch Fehlerbericht), HALTED; Portal ist kein Steuerzustand |
| Schalter zwischen zwei Stellungen | „kein Fehler“ | `CONTROL_INPUT_FAILURE` nach 1 s beim Hören bzw. sofort beim Start |
| Nie ausgelöste Codes | – | `SESSION_CONTEXT_CHANGE`, `RESET_UNEXPECTED`, `STARTUP_FAILURE`, `SETTINGS_READ/SAVE_FAILURE`, `AUDIO_WORKER_STALL`, `HEART_RATE_WORKER_STALL`; Status `LISTENING` und `DELIVERY_PENDING` werden nie gezeigt |
| `MONITOR`, `L2_SHELL` | Stillstandsüberwachung, Watermark-Berichte, Zustandsabbild | leere Module |
| Messende | Ende des Aggregationsintervalls | `k_uptime` bei Annahme des Stopps; Unterschied höchstens eine Blockgrenze (≤ 4 ms) zuzüglich Warteschlangenlaufzeit |
| HALTED | „keine Eingabe hat Wirkung“ | Schalter und Lautstärke werden weiter an `L2_AUDIO` gereicht; ohne hörbare Wirkung, da Audio steht |
