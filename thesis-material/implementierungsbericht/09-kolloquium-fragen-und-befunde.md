# 9 Kolloquium: erwartbare Fragen und Befunde

[Zur Übersicht](README.md) · zurück: [8 Ressourcen, Build, Verifikation](08-ressourcen-build-verifikation.md) · weiter: [Anhang A](10-anhang-nachrechnungen.md)

Kurzantworten mit Verweis auf die ausführliche Stelle. Die Antworten beschreiben den Stand `d9cb61a3`.

## 9.1 Signalverarbeitung

**Warum 16 kHz und nicht 8 kHz oder 44,1 kHz?**
16 kHz ist die niedrigste Rate, die Mikrofon (≥ 7,8 kHz) und DAC im PLL-Betrieb der Trägerplatine (Tabelle
ab 16 kHz) gemeinsam können; sie stellt bis 8 kHz dar, weit über dem Herzschallband. Höhere Raten kosten
nur Rechenzeit und Speicher. → [2.2](02-audiopfad-i2s.md#22-abtastrate-16-khz)

**Woher kommen die 22 ms Latenz?**
16 ms Transport (4 vorgefüllte Blöcke à 4 ms) + 4 ms Begrenzer-Vorausschau + 1,08 ms Mikrofonfilter +
1,25 ms DAC-Filter. Gerechnet, nicht gemessen. → [2.4](02-audiopfad-i2s.md#latenz-und-reserve-die-zentralen-formeln)

**Warum vier vorgefüllte Blöcke?**
Sie geben 12 ms Reserve; bei 3 ms Rechenbudget darf ein Block 9 ms zu spät starten, bevor TX leerläuft. Der
Treiber verlangt außerdem eine nicht leere TX-Queue vor Start. → [2.4](02-audiopfad-i2s.md#24-blockgröße-64-frames-und-puffer)

**Warum IIR (Butterworth) und nicht FIR?**
Eigene Abschätzung: Ein FIR-Filter, das bei 40 Hz trennen soll, braucht eine Impulsantwort von
mindestens etwa einer Periode dieser Frequenz (25 ms = 400 Koeffizienten bei 16 kHz); linearphasig
verzögert es um die Hälfte, ≥ 12,5 ms, also mehr als die halbe Latenzreserve. Zwei Biquads kosten 10 MAC je
Abtastwert und verzögern tiefe Anteile nur um wenige ms. Lineare Phase ist fürs Hören und für die Hüllkurve nicht nötig. Butterworth ist maximal flach im
Durchlass, ohne Welligkeit. → [3.4](03-hoerpfad-filter-lautstaerke-limiter.md#34-koeffizienten-pole-und-frequenzgang)

**Warum 2. und nicht 4. Ordnung?**
Weniger Nachschwingen (4,3 % statt 10,8 % Überschwingen beim 150-Hz-Tiefpass) und weniger Verzögerung
tiefer Anteile; Herztöne bleiben scharf, ihre Lage in der Hüllkurve genau. → [3.3](03-hoerpfad-filter-lautstaerke-limiter.md#33-filterkennlinien-und-ihre-begründung)

**Warum Gleitkomma auf einem Mikrocontroller?**
Der 40-Hz-Hochpass hat Pole bei r = 0,989; in Festkomma bräuchte man zusätzliche Nachkommabits und
Skalierung je Sektion. Die FPU des ESP32-S3 macht `float` billig; die 24-Bit-Werte passen exakt in den
Signifikanden. → [3.2](03-hoerpfad-filter-lautstaerke-limiter.md#32-zahlenformat-warum-gleitkomma)

**Wie verhindern Sie Knackser beim Umschalten?**
Alle drei Pfade rechnen immer (Filter sind eingeschwungen), Umschalten blendet 20 ms linear über, die
Lautstärke rampt über 4 ms. → [3.5](03-hoerpfad-filter-lautstaerke-limiter.md#35-umschalten-lineare-überblendung-über-20-ms)

**Kann der Ausgang übersteuern?**
Nein: Der Vorausschau-Begrenzer hält jeden Wert unter 85 % Vollaussteuerung; der Beweis steht in 3.7, und
zusätzlich wird vor der Wandlung geklemmt. → [3.7](03-hoerpfad-filter-lautstaerke-limiter.md#37-spitzenbegrenzer-mit-vorausschau)

## 9.2 BPM-Erkennung

**Warum Autokorrelation statt Spitzenzählung?**
Spitzenzählung verwechselt S1/S2 mit zwei Schlägen oder verliert schwache Schläge. Die Autokorrelation sucht
die Wiederholperiode des ganzen Musters; ob S1 und S2 getrennt oder verschmolzen sind, spielt keine Rolle. Das
Prinzip ist in der Herzschallsegmentierung etabliert (Schmidt et al. 2010). → [4.1](04-bpm-erkennung.md#41-grundidee-periodizität-statt-einzelschlagerkennung)

**Warum ein Hüllkurven-Tiefpass bei 5 Hz?**
Er macht aus jedem Schlag eine glatte Form, lässt die Wiederholrate bis 200 BPM (3,33 Hz) durch und dämpft
50 Hz um 40 dB, so dass die Reduktion auf 100 Werte/s kein Aliasing erzeugt. → [4.3](04-bpm-erkennung.md#43-stufe-a-hüllkurve)

**Warum der Logarithmus?**
Pegelunabhängigkeit (Division durch den Mittelwert) und Kompression: ein einzelnes lautes Ereignis dominiert
die Korrelation nicht. → [4.5](04-bpm-erkennung.md#45-stufe-c-periodenschätzung)

**Wie verhindern Sie Verdopplung und Halbierung?**
Halbierung: Gewichtung mit dem Überlappungsanteil und die Schnellere-Rate-Prüfung (Teiler 4, 3, 2 bei 60 %
Höhe). Verdopplung: liegt die höchste Spitze bei ≥ 70 BPM, muss jeder Kandidat (¼, ⅓, ½ der Periode) 95 % erreichen, weil eine Spitze bei halber Periode dort meist
S1-auf-S2 ist. → [4.7](04-bpm-erkennung.md#d2-schnellere-rate-prüfung-gegen-halbierung)

**Woher kommt die Stärkegrenze 0,4?**
Aus der Statistik von Rauschfenstern: 99,9-Perzentil der Rauschstärke ≈ 0,4; bei 0,4 werden 0,13 % der
Rauschfenster und keine Rauschsitzung angenommen. Selbst nachgerechnet bestätigt. → [4.7](04-bpm-erkennung.md#herleitung-der-stärkegrenze-04)

**Wie genau ist das Ergebnis?**
Rasterfehler ohne Verfeinerung ≤ 3,3 BPM bei 200 BPM, ≤ 0,3 BPM bei 60 BPM; die Parabel interpoliert dazwischen.
Klinische Genauigkeit ist noch nicht formal validiert; zwei explorative Sitzungen lagen im Bereich des
Pulsoximeters. → [4.3](04-bpm-erkennung.md#43-stufe-a-hüllkurve), [4.11](04-bpm-erkennung.md#411-grenzen-und-implementierungsstand)

**Warum der Median und warum zwei Gültigkeitsbedingungen?**
Der Median ignoriert einzelne Ausreißerfenster. Anteil ≥ 50 % fängt Störungen in der Mitte, Abdeckung ≥ 80 %
fängt Störungen am Ende; jede allein lässt einen Fall durch. → [4.8](04-bpm-erkennung.md#48-stufe-e-sitzungsergebnis)

**Warum 15 s Mindestdauer und 8 s Fenster?**
15 s sind die Anforderung (REQ-06/07). Ein 8-s-Fenster enthält bei 30 BPM vier Perioden, genug für eine
belastbare Korrelation; damit liefert eine 15-s-Sitzung 8 Fensterentscheidungen.

**Wie arbeiten Audio-Thread und Worker ohne Sperre zusammen?**
Ringspeicher mit Reserve und „gestartet“-Zähler (Kopie gültig, wenn ≤ 100 Werte nachgeschrieben),
Seqlock für den Aktualisierungsdatensatz, Pending-Bits, Semaphor. Der Audio-Thread wartet nie. → [4.9](04-bpm-erkennung.md#49-sitzungsablauf-und-worker-protokoll)

**Warum hält der Worker sein 4-ms-Budget nicht?**
Mit `-Os` lag der Akkumulator im Speicher und es gab kein fused multiply-add (13 Zyklen/MAC). `-O2
-ffp-contract=fast` halbierte die Zeit auf 4,40 ms: Korrelation 3,13 ms, Log-Schritt (800 `logf` + Divisionen) 1,05 ms, Rest Kopie/Entscheidung. CPU-Last 0,44 %, Latenz
5 ms von 100 ms erlaubt: funktional unkritisch, als Vorgabe offen (Issue #248). Mögliche nächste Schritte:
schnellere Logarithmus-Näherung oder FFT-Korrelation. → [4.10](04-bpm-erkennung.md#410-laufzeit-und-speicher-gemessen)

## 9.3 System, Steuerung, Echtzeit

**Wie garantieren Sie Echtzeit fürs Audio?**
Höchste Priorität unter den Anwendungsthreads, präemptiver Scheduler, der Audio-Thread wartet nie auf andere Threads (Atomics, nicht blockierende
Queues), statische Puffer im internen RAM, Netzwerkarbeit ruht während des Hörens, gemessene Blockzeit
≤ 0,4 ms von 3 ms. → [1.4](01-system-und-firmwarestruktur.md#14-threads-und-prioritäten), [5.3](05-steuerung-bedienung-fehler.md#53-netzwerk-lease-kein-netzwerkverkehr-während-des-hörens)

**Warum stehen Stacks nicht im PSRAM?**
Flash-Schreiben (Settings) schaltet den PSRAM-Cache ab; ein Thread mit Stack im PSRAM würde dann abstürzen.
→ [1.5](01-system-und-firmwarestruktur.md#15-speicherorte)

**Was passiert bei einem Mikrofonausfall?**
Lese-Timeout nach 20 ms → `MICROPHONE_FAILURE`: sofort stumm, alle Eingaben gesperrt, Neustart nötig;
Anzeige cyan + 4 rote Blinks. → [2.7](02-audiopfad-i2s.md#27-fehlerabbildung)

**Warum ist ein Neustart nötig und nicht automatische Wiederherstellung?**
Der Fehlerkatalog legt Audiofehler als „Neustart“ fest (Reset-Taste oder Aus/Ein,
[catalogue.md](../../Development/system/design/FEEDBACK/catalogue.md)). Technisch: Nach einem Fehler verwirft
`i2s_abort` die Warteschlangen ohne zu warten; Blöcke, die der Treiber in diesem Moment hielt, können belegt
bleiben, und erst der Neustart gibt sie sicher frei. Die Ursache (Kabel, Bauteil) muss ohnehin die
Untersuchende beheben. → [2.6](02-audiopfad-i2s.md#26-stop--und-fehlersequenz-des-i²s-treibers)

**Gibt es einen Watchdog?** Nein, weder Hardware- noch Thread-Watchdog; auch die geplante Stillstandsüberwachung
(`MONITOR`) fehlt. → [9.5](#95-befunde-aus-der-codeanalyse)

## 9.4 Kommunikation und Sicherheit

**Warum FHIR?**
Standardisiertes Gesundheitsdatenformat; Herzfrequenz ist mit LOINC 8867-4 und UCUM `/min` eindeutig kodiert;
Server wie HAPI FHIR nehmen es ohne Anpassung an. → [7.5](07-serverkommunikation-fhir-tls.md#75-die-observation)

**Wie verhindern Sie doppelte Observations bei Wiederholung?**
Bedingtes Anlegen mit `If-None-Exist` über eine stabile Kennung aus Device-ID und Messende; der Body ist
eingefroren. → [7.7](07-serverkommunikation-fhir-tls.md#77-zustellung-frist-versuche-abbruch)

**Warum TLS 1.3 only, warum ein selbstsigniertes Zertifikat?**
TLS 1.3 entfernt veraltete Verfahren und hat einen kürzeren Handshake. Das Gerät vertraut genau dem Zertifikat
aus seinem Serverprofil (Pinning); eine öffentliche CA ist im Labornetz nicht nötig und würde die
Vertrauensbasis vergrößern. → [7.3](07-serverkommunikation-fhir-tls.md#73-tls-13)

**Warum braucht das Gerät die Uhrzeit?**
Für die Zertifikatsgültigkeit und den Zeitstempel. Daher SNTP direkt vor jedem Handshake und die 12,5-h-Grenze
für die Zuordnung. → [7.2](07-serverkommunikation-fhir-tls.md#72-zeit-sntp-und-zeitanker)

**Ist das Einrichtungsportal sicher?**
Nein, nicht gegen einen Angreifer in Funkreichweite während der Einrichtung: offener Hotspot, Klartext-HTTP,
keine Authentifizierung. Begrenzt durch 1 Client, Öffnen nur ohne gespeichertes Netz, per 2-s-Druck oder nach gescheitertem Wiederverbinden, 5-min-Timeout. Bewusst
akzeptiertes Risiko. → [6.4](06-wlan-portal-speicher.md#sicherheitsabwägung)

**Wo liegen Patientendaten?**
Nirgends im Gerät. Es speichert kein Audio, keinen Patienten und sendet keinen Patientenverweis.

## 9.5 Befunde aus der Codeanalyse

Diese Punkte sind bei der Erstellung dieses Berichts aufgefallen. Sie sollten vor dem Kolloquium bekannt
sein, weil Prüfende danach fragen können.

| Nr. | Befund | Schwere | Ort |
|---|---|---|---|
| B1 | Startsperre bis Neustart, wenn nach `WIFI_CLEANUP_FAILURE` ein Start sperrender Fehler gleicher Priorität auftritt; widerspricht REQ-13 | Fehler, ungetestet | [5.6](05-steuerung-bedienung-fehler.md#befund-startsperre-nach-einem-aufräumfehler) |
| B2 | `MONITOR` leer: keine Stillstandserkennung für Audio-Thread und BPM-Worker; zwei Katalogcodes werden nie ausgelöst; kein Watchdog | fehlende Funktion | [4.11](04-bpm-erkennung.md#411-grenzen-und-implementierungsstand) |
| B3 | BPM-Worker 4,40 ms > 4 ms Budget | Vorgabe verfehlt, funktional unkritisch | [4.10](04-bpm-erkennung.md#410-laufzeit-und-speicher-gemessen) |
| B4 | Schalter zwischen zwei Stellungen ist im Code beim Start bzw. nach 1 s während des Hörens ein Neustartfehler, im Design „kein Fehler“ | Design-Code-Abweichung | [5.7](05-steuerung-bedienung-fehler.md#57-weitere-abweichungen-zwischen-design-und-code) |
| B5 | Patientenverweis (`subject`) und serverseitig angeforderte Untersuchung nicht implementiert (REQ-09 teilweise) | fehlende Funktion | [7.11](07-serverkommunikation-fhir-tls.md#711-abweichungen-zwischen-design-und-code) |
| B6 | Wiederverwendung einer gehaltenen TLS-Verbindung prüft weniger als im Design beschrieben | Design-Code-Abweichung | 7.11 |
| B7 | Mehrere Fehlercodes werden nie ausgelöst (`SESSION_CONTEXT_CHANGE`, `RESET_UNEXPECTED`, `STARTUP_FAILURE`, `SETTINGS_READ/SAVE_FAILURE`) | fehlende Funktion | 5.7 |
| B8 | Stack-Watermarks nach den Vergrößerungen nicht neu gemessen; Wirkung von `-O2` nur über 33 Aktualisierungen gemessen | Nachweislücke | [8.2](08-ressourcen-build-verifikation.md#82-stacks) |
| B9 | Designdokument: 6,0 ms Gruppenlaufzeit für „4. Ordnung“ gilt für zwei kaskadierte Sektionen 2. Ordnung; echter Butterworth 4. Ordnung: 4,6 ms | Dokumentfehler | [3.3](03-hoerpfad-filter-lautstaerke-limiter.md#33-filterkennlinien-und-ihre-begründung) |
| B10 | Formale Geräteprüfungen (VT-01 … VT-15, 13 BPM-Sitzungen) nicht durchgeführt; Prüfanleitungen VT-14 ohne Ergebnisse | Nachweislücke | [8.5](08-ressourcen-build-verifikation.md#85-anforderungen-und-prüffälle) |
