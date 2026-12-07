# 7 Serverkommunikation: Zeit, TLS 1.3, HTTP und FHIR

[Zur Übersicht](README.md) · zurück: [6 WLAN, Portal, Speicher](06-wlan-portal-speicher.md) · weiter: [8 Ressourcen, Build, Verifikation](08-ressourcen-build-verifikation.md)

Dieses Kapitel verfolgt ein Messergebnis vom Stopp bis zur Quittung des Servers. Code:
[communication.c](../../Development/system/coding/app/L2_application/L2_COMMUNICATION/communication.c) (Ablauf),
[fhir.c](../../Development/system/coding/app/L1_services/L1_FHIR/fhir.c) (Inhalt),
[wifi_http.c](../../Development/system/coding/app/L1_services/L1_WIFI/wifi_http.c) (HTTP),
[wifi_secure_connection.c](../../Development/system/coding/app/L1_services/L1_WIFI/wifi_secure_connection.c) (TLS),
[wifi_dns.c](../../Development/system/coding/app/L1_services/L1_WIFI/wifi_dns.c),
SNTP in [wifi.c](../../Development/system/coding/app/L1_services/L1_WIFI/wifi.c).

## 7.1 Überblick

```
Boot:  Serverprofil laden ─► Registrierung laden ─► WLAN ─► (Idle) SNTP+TLS vorbereiten ─► Device registrieren
Messung (≥15 s) ─► Stopp ─► Ergebnis ─► Einreichen (Frist Stopp+10 s)
       ─► [gehaltene Verbindung wiederverwenden | SNTP ─► DNS ─► TCP ─► TLS 1.3]
       ─► POST /Observation, If-None-Exist ─► 201/200 = Quittung (kein Zurücklesen)
```

Drei Leitgedanken:

1. **Kein Netzwerk während des Hörens** (Kapitel [5.3](05-steuerung-bedienung-fehler.md#53-netzwerk-lease-kein-netzwerkverkehr-während-des-hörens)).
   Vorbereitung (Zeit, TLS, Registrierung) läuft in Idle, damit nach dem Stopp oft nur noch ein Request nötig ist.
2. **Idempotente Zustellung:** Jede Observation trägt eine stabile Kennung; der Server legt sie per
   bedingtem Anlegen höchstens einmal an, auch wenn die Quittung verloren geht und das Gerät wiederholt.
3. **Kein Puffer:** Ein Ergebnis wird zugestellt oder sichtbar verloren; es gibt keine Warteschlange und
   kein späteres Nachsenden (REQ-10).

## 7.2 Zeit: SNTP und Zeitanker

**Wozu Zeit?** (a) Gültigkeitsprüfung des Serverzertifikats, (b) `effectiveDateTime` und die Kennung der
Observation in UTC. Die Firmware bezieht die Uhrzeit nach jedem Start per SNTP neu.

**Ablauf** (`wifi.c`, Z. 1086–1325; `communication.c`, Z. 2040–2229):

- Server `pool.ntp.org`, UDP/123, **eine** Anfrage je Vorgang (`sntp_query`); begrenzt durch die Aufbaufrist (10 s in Idle, 3 s je Zustellversuch, geteilt mit DNS, TCP und TLS).
- Vor dem Auswerten prüft die Firmware den Kopf: **Leap Indicator 3** (Uhr nicht synchronisiert) oder
  **Stratum außerhalb 1–15** → verworfen ([ietf_sntp_4330_2006](../quellen.md#ietf_sntp_4330_2006)).
- Zephyr liefert mit `CONFIG_SNTP_UNCERTAINTY` eine Unsicherheit; ist sie > **100 ms**, wird die Probe
  verworfen ([zephyr_sntp_pinned](../quellen.md#zephyr_sntp_pinned)).
- Angewandt wird: UTC<sub>jetzt</sub> = UTC<sub>Probe</sub> + (t<sub>mono,jetzt</sub> − t<sub>mono,Empfang</sub>), dann `sys_clock_settime`.
  Gespeichert wird ein **Zeitanker** {UTC, monotone Zeit, Unsicherheit}.
- **Platzierung:** Eine SNTP-Abfrage läuft direkt vor jedem neuen TLS-Handshake; ein wiederverwendeter
  Kanal braucht keine.

**Abbildung des Messendes auf UTC:**

$$\text{UTC}_{\text{Ende}} = \text{UTC}_{\text{Anker}} + (t_{\text{mono,Ende}} - t_{\text{mono,Anker}}),\qquad |t_{\text{mono,Ende}} - t_{\text{mono,Anker}}| \le 12{,}5\ \text{h}$$

Herleitung der 12,5 h: Erlaubte Gesamtabweichung 1 s (Konsistenzanforderung nach IHE Consistent Time,
[ihe_iti_consistent_time_rev20_2023](../quellen.md#ihe_iti_consistent_time_rev20_2023)), davon 100 ms für SNTP;
die restlichen 900 ms dürfen durch Quarzdrift entstehen. Mit ±10 ppm Quarztoleranz, doppelt angesetzt
(20 ppm): 0,9 s / 20·10⁻⁶ = 45 000 s = 12,5 h (`COMMUNICATION_TIME_MAPPING_LIMIT_MICROSECONDS`).
Ein späterer Uhrsprung ändert einen einmal eingefrorenen Wert nicht.

**Grenze:** SNTP ist nicht authentifiziert. Ein Angreifer im Netz könnte die Zeit verschieben; die
Plausibilitätsprüfungen (Unsicherheit, Stratum, Leap) mildern das nur.

## 7.3 TLS 1.3

**Architektur:** mbedTLS läuft direkt über einen nicht blockierenden Zephyr-TCP-Socket mit eigenen
BIO-Rückrufen, auf einer eigenen Work-Queue (8 KB Stack, Priorität 10). Zephyrs TLS-Sockets wurden nicht
verwendet, weil sie den ganzen Handshake blockieren und ein Start dann nicht schnell abbrechen könnte
(Kommentar in [prj.conf](../../Development/system/coding/app/prj.conf), Z. 94–95).

| Einstellung | Wert |
|---|---|
| Version | min = max = **TLS 1.3** ([ietf_tls13_8446_2018](../quellen.md#ietf_tls13_8446_2018)); kein Fallback, kein Klartext-HTTP |
| Schlüsselaustausch | nur ephemeral (ECDHE auf secp256r1); kein PSK, keine Sitzungswiederaufnahme, kein 0-RTT |
| Cipher-Suites | nicht explizit gesetzt; aus den aktivierten PSA-Algorithmen (AES-GCM, SHA-256/384) folgen TLS_AES_128_GCM_SHA256 und TLS_AES_256_GCM_SHA384 (abgeleitet, nicht am Gerät mitgeschnitten) |
| Signaturen | ECDSA P-256, RSA-PSS (CertificateVerify), RSA-PKCS#1 v1.5 (Zertifikatssignatur) |
| Prüfung | `MBEDTLS_SSL_VERIFY_REQUIRED`; Vertrauensanker = **genau ein** Zertifikat aus dem Serverprofil |
| Client-Zertifikat | keines |
| Puffer | Empfang 8 192 B, Senden 2 048 B, mbedTLS-Heap 40 000 B im PSRAM |
| SNI | aktiviert, `mbedtls_ssl_set_hostname(konfigurierter Host)` |

**Zertifikatsprüfung in drei Schritten:**

1. **Beim Booten** (`wifi_configureSecureServer`): PEM parsen, genau ein Zertifikat; es muss eine
   Subject-Alternative-Name-Erweiterung haben, ein DNS-SAN muss dem Host exakt entsprechen
   (Groß/Kleinschreibung egal, keine Wildcards), ein IPv4-SAN den Adressbytes; **kein Rückfall auf den
   Common Name** ([ietf_service_identity_9525_2023](../quellen.md#ietf_service_identity_9525_2023)).
   Gültig-ab/bis werden in UTC-Sekunden umgerechnet.
2. **Vor jedem ClientHello:** frische SNTP-Zeit gegen Gültig-ab/bis; außerhalb → `-EACCES`, kein Byte gesendet.
3. **Im Handshake:** mbedTLS prüft Signatur, Hostname und Datum erneut; Verify-Fehler → `-EACCES`
   (Ursache TRUST), andere → `-EPROTO`.

Das PC-Werkzeug prüft zusätzlich beim Erzeugen des Profils: selbst ausgestellt mit gültiger
Selbstsignatur; falls vorhanden muss KeyUsage digitalSignature und ExtendedKeyUsage serverAuth oder anyExtendedKeyUsage enthalten
([server_profile.py](../../Development/system/coding/tools/server-profile/server_profile.py), Z. 131–184;
Hintergrund [mbedtls_cert_usage_098e120](../quellen.md#mbedtls_cert_usage_098e120)).

**Verbindung halten:** Eine verifizierte Verbindung bleibt nach der Vorbereitung bzw. Zustellung offen und
wird in Idle geschlossen, wenn (a) der Server-Keep-Alive minus 5 s abläuft (Gerät schließt vor dem Server)
oder (b) ihr Zeitanker älter als 12,5 h ist. Während des Hörens ruht sie; eine vom Server inzwischen
geschlossene Verbindung erkennt die Firmware beim Gebrauch (`-ENOTCONN` vor dem ersten Antwortbyte) und
ersetzt sie einmal, ohne einen Versuch zu zählen.

## 7.4 Geräteregistrierung (FHIR `Device`)

Damit Observations auf ein Gerät verweisen können, legt das Gerät einmal eine `Device`-Ressource an und
merkt sich die vom Server vergebene ID dauerhaft (REQ-15).

**Anfrage** (`fhir_buildDeviceRegistration`, [fhir.c](../../Development/system/coding/app/L1_services/L1_FHIR/fhir.c), Z. 412):

```http
POST /fhir/Device HTTP/1.1
If-None-Exist: identifier=urn%3Astethoscope%3Adevice|stetho-AABBCCDDEEFF

{"resourceType":"Device","identifier":[{"system":"urn:stethoscope:device","value":"stetho-AABBCCDDEEFF"}],"status":"active"}
```

**Bedingtes Anlegen** ([hl7_fhir_r4_conditional_create_2019](../quellen.md#hl7_fhir_r4_conditional_create_2019)):
Gibt es keine Ressource mit diesem Identifier, legt der Server sie an (201); gibt es genau eine, liefert er
sie (200) statt eine zweite anzulegen; gibt es mehrere, antwortet er 412. So ist das Registrieren
wiederholbar und nach einem Werksreset auffindbar.

**Antwort auswerten:** ID aus `Location` (`…/Device/<id>[/_history/<v>]`) und/oder Body; beide müssen
übereinstimmen. Gültige ID: 1–64 Zeichen aus `[A-Za-z0-9-.]` (FHIR-R4-`id`). Der JSON-Leser ist
nicht rekursiv (16-stufiger Klammerstapel), verwirft doppelte `resourceType`, `id` und `identifier`, Escape-Sequenzen in erfassten
Strings und Restbytes.

**Speichern:** 343-Byte-Datensatz `fhir/device-registration` = Version (1) + Basis-URL [257] +
physische Kennung [20] + Server-ID [65], NUL-terminiert und mit Nullen aufgefüllt. Beim Laden muss alles
exakt passen; eine andere Basis-URL oder ein anderes Board → `-ESTALE` → neu registrieren (bedingtes
Anlegen findet dieselbe Ressource). „Bereit“ wird erst nach erfolgreichem Speichern gemeldet.

**Wiederholung** (P27): ein Versuch ≤ 10 s; Pausen 60 · 2<sup>n−1</sup> s (60, 120, 240 s); `DEVICE_REGISTRATION_FAILURE` schon beim ersten Fehlversuch einer
Fehlerserie; nach 4 Fehlversuchen ist die Registrierung bis zum Neustart nicht verfügbar.

## 7.5 Die Observation

**Kennung (Idempotenzschlüssel):** `<Server-Device-ID>:<Messende UTC, ms, Z>`, z. B.
`7:2026-12-07T10:15:30.123Z`, im System `urn:stethoscope:measurement`. Sie wird beim Einreichen bzw.
spätestens nach der ersten Zeitsynchronisation **eingefroren**, ebenso der ganze Body; jede Wiederholung
sendet exakt dieselben Bytes.

**Body bei gültigem Ergebnis** (Feldreihenfolge fest, ohne Leerzeichen):

```json
{"resourceType":"Observation",
 "identifier":[{"system":"urn:stethoscope:measurement","value":"7:2026-12-07T10:15:30.123Z"}],
 "status":"final",
 "category":[{"coding":[{"system":"http://terminology.hl7.org/CodeSystem/observation-category","code":"vital-signs"}]}],
 "code":{"coding":[{"system":"http://loinc.org","code":"8867-4"}]},
 "effectiveDateTime":"2026-12-07T10:15:30.123Z",
 "device":{"reference":"Device/7"},
 "valueQuantity":{"value":72.5,"unit":"/min","system":"http://unitsofmeasure.org","code":"/min"}}
```

| Feld | Bedeutung | Quelle |
|---|---|---|
| `category` vital-signs | Vitalparameter | [hl7_fhir_r4_vitalsigns_2019](../quellen.md#hl7_fhir_r4_vitalsigns_2019) |
| `code` LOINC 8867-4 | Herzfrequenz | [loinc_8867_official](../quellen.md#loinc_8867_official) |
| `valueQuantity` UCUM `/min` | Schläge pro Minute, eine Nachkommastelle | [hl7_fhir_r4_vitalsigns_2019](../quellen.md#hl7_fhir_r4_vitalsigns_2019) |
| `effectiveDateTime` | Messende in UTC | [hl7_fhir_r4_observation_2019](../quellen.md#hl7_fhir_r4_observation_2019) |
| `device` | Verweis auf die registrierte Device-Ressource | [hl7_fhir_r4_device_2019](../quellen.md#hl7_fhir_r4_device_2019) |

**Bei ungültigem Ergebnis** (REQ-08) ersetzt
`"dataAbsentReason":{"coding":[{"system":"http://terminology.hl7.org/CodeSystem/data-absent-reason","code":"error"}]}`
den Wert ([hl7_fhir_r4_data_absent_reason_2019](../quellen.md#hl7_fhir_r4_data_absent_reason_2019)). Es gibt also
nie eine Ersatzzahl wie 0.

**Festkomma-BPM:** `scaled = (uint32)(BPM · 10 + 0,5)`, ausgegeben als `scaled/10 "." scaled%10`, damit
keine `printf`-Gleitkommaformatierung nötig ist.

**Datum ohne Bibliothek:** UTC-Sekunden → Kalenderdatum mit dem ganzzahligen Algorithmus
`civil_from_days` (Verschiebung um 719 468 Tage auf den 1. März 0000, 400-Jahres-Ären à 146 097 Tage,
Monat über (5·doy + 2)/153) ([hinnant_date_algorithms_2021](../quellen.md#hinnant_date_algorithms_2021)). Der Code
nennt die Quelle nicht.

**Prüfung vor dem Serialisieren:** Device-ID-Zeichensatz, Millisekunden < 1 000, Sekunden ≤ Ende des
Jahres 9999, BPM > 0. ID und Zeit werden ohne JSON-Escaping eingefügt; das ist nur wegen dieser
Zeichensatzprüfung sicher. Fehlt Platz im Puffer, entsteht nie halbes JSON (leere Ausgabe + `-ENOSPC`).

**`subject` (Patient):** Der Code kann ein `subject` einfügen, `L2_COMMUNICATION` übergibt aber immer
keinen Patientenverweis. Das Basisprofil der Observation erlaubt das; das Vital-Signs-Profil verlangt ein
`subject`. Weil die Firmware kein `meta.profile` angibt, beansprucht sie keine Profilkonformität.

## 7.6 HTTP

**Anfragekopf** (`wifi_http.c`, Z. 181–243):

```
POST <Basispfad>/<Ressource> HTTP/1.1
Host: <host>:<port>
Content-Type: application/fhir+json
Accept: application/fhir+json
Prefer: return=representation
If-None-Exist: <Bedingung>
Content-Length: <n>
```

- Keine Authentifizierung (kein `Authorization`-Header); HTTP/1.1-Standard-Keep-Alive
  ([ietf_http_semantics_2022](../quellen.md#ietf_http_semantics_2022)).
- **Schutz vor Header-Injection:** Bedingung und Host nur sichtbares ASCII 0x21–0x7E (kein CR/LF),
  Ressourcenname nur Buchstaben; eine leere Bedingung wird abgewiesen, ein unbedingtes POST ist also unmöglich.
- Prozentkodierung nur des Kennungswerts der Observation nach RFC 3986 (Präfix und `|` bleiben wörtlich, die Device-Bedingung ist eine Konstante) (unreservierte Zeichen bleiben;
  [ietf_uri_3986_2005](../quellen.md#ietf_uri_3986_2005)).

**Antwort:** Zephyrs inkrementeller `http_parser` (Content-Length und chunked). Grenzen: Kopfzeilen
insgesamt 4 096 B, `Location` 512 B (nie abgeschnitten, doppelt → Fehler), Body 4 096 B (Überlauf wird
verworfen, aber zu Ende gelesen, damit die Rahmung stimmt). Die Verbindung bleibt nur offen, wenn die
Antwort sie erlaubt, keine Restbytes folgen und mbedTLS nichts mehr gepuffert hat.

**Statusklassen** (`fhir_classifyStatus`, Z. 588):

| Status | Klasse | Folge |
|---|---|---|
| genau 201 oder 200 | Erfolg | Quittung |
| 500–599 außer 501 | Serverfehler | wiederholbar |
| 412 | mehrere Treffer | endgültig |
| 501 | nicht unterstützt | endgültig |
| alles andere (andere 2xx, 1xx, 3xx, 4xx) | abgewiesen | endgültig |

Für eine Observation zählt nur der Status; es gibt kein Zurücklesen.

## 7.7 Zustellung: Frist, Versuche, Abbruch

| Größe | Wert (P13) |
|---|---|
| Gesamtfrist | **10 s ab Stopp**, Versuche enden 1 s früher (Aufräumreserve) |
| Versuche | höchstens 4 (= 1 + 3 Wiederholungen, REQ-10) |
| Pause nach Fehlversuch | 2 s; nur wenn danach noch > 2 s bleiben |
| Verbindungsaufbau je Versuch | ≤ 3 s (SNTP + DNS + TCP + TLS) |
| Senden + Quittung | ≤ 1 s |

**Rechnung:** Laufen Versuche voll in ihre Zeitgrenzen, passen nur zwei in die 9 s
(0–4 s, Pause 4–6 s, 6–9 s). Vier Versuche gibt es nur bei schnellen Fehlern (z. B. sofortige 503).

| wiederholbar | endgültig |
|---|---|
| Transportfehler, Timeouts, Verbindungsabbrüche, fehlerhafte/zu große Antworten, 5xx außer 501, SNTP/DNS/TCP-Fehler, noch keine Uhrzeit | jede gescheiterte Serverprüfung (`-EACCES`: Signatur, Name, Gültigkeit; andere TLS-Fehler sind wiederholbar), fehlende Konfiguration, Start während der Zustellung, Aufräumfehler, 412, 501, jeder andere Nicht-2xx-Status |

Ergebnisse: zugestellt → `DELIVERY_RECEIVED`; nie mit Zeit versehen → `SERVER_CONNECTION_FAILURE`; sonst
`DELIVERY_FAILURE`. Das Ergebnis wird in keinem Fehlerfall behalten.

**Keine Warteschlange:** REQ-10 legt fest, dass ein endgültig gescheitertes Ergebnis verworfen und auch
nach Wiederherstellung von Verbindung oder Server nicht nachgesendet wird; die Architektur ergänzt, dass
ein Ergebnis seine Identität behält und nie automatisch neu zugeordnet wird
([server-communication.md](../../Development/system/architecture/COMMUNICATION/server-communication.md), Delivery boundary).
Der Verlust wird stattdessen angezeigt.

**Idempotenzfall (REQ-10, Prüffall „Quittung verloren“):** Der Server legt die Observation an, die
Antwort geht verloren, das Gerät wiederholt. Wegen derselben Kennung findet der Server die vorhandene
Ressource und antwortet 200; es existiert genau eine Observation.

## 7.8 DNS

`dns_get_addr_info(host, A)`, erste IPv4-Antwort; Abfrage in 100-ms-Schritten auf Abbruch und Frist
geprüft; Abbruch mit `dns_cancel_addr_info_with_name`, damit kein später Rückruf mehr läuft. Der
DNS-Server kommt per DHCP. Ist der Host eine IPv4-Adresse, entfällt DNS. Die TLS-Prüfung nutzt immer den
**konfigurierten** Host, nicht das DNS-Ergebnis: DNS ändert nur das Ziel, nicht die geprüfte Identität.

## 7.9 Sicherheit im Überblick

| Maßnahme | Wirkung |
|---|---|
| TLS 1.3 only, Verifikation Pflicht, ein gepinnter Anker, SAN-Identität, frische Zeit | Server-Authentizität, Vertraulichkeit, Integrität |
| Begrenzte Parser, kein halbes JSON, kein Header-Injection | robuste Eingabeverarbeitung |
| Fuzzing (libFuzzer + ASan/UBSan) des Registrierungs-Parsers und des HTTP-Antwortlesers | sucht Speicherfehler mit zufälligen Eingaben |
| Keine Patientendaten im Gerät; Logs ohne Geheimnisse | Datenminimierung |

| Grenze | Bedeutung |
|---|---|
| keine Client-Authentifizierung am Server | jeder im Netz könnte Observations schreiben, sofern der Server das zulässt |
| SNTP unauthentifiziert | Zeit manipulierbar (begrenzt durch Plausibilitätsprüfungen) |
| Serverprofil nur CRC, kein Secure Boot | wer flashen kann, kann den Server ändern |
| Empfangspuffer 8 192 B < 16 384 B maximale TLS-Record-Größe | Server mit vollen Records würden scheitern; mit HAPI unkritisch, nicht gemessen |

## 7.10 Gemessen

Am 2026-12-01 (lokaler HAPI-FHIR-Server mit TLS; Sitzung 2 mit Firmware `f44852ca`, einem nicht gemergten Messzweig): `Observation/7603` mit 86,7 /min,
LOINC 8867-4, `Device/7505`, HTTP 201 im ersten Versuch nach 554 ms; in Sitzung 1 (Firmware `5f53417c`)
`Observation/7601` nach einer Wiederholung ([Messprotokoll](../../Development/system/testing/evidence/2026-12-01-target-bpm-timing-and-delivery.md)).

## 7.11 Abweichungen zwischen Design und Code

| Thema | Design | Code |
|---|---|---|
| Wiederverwendung einer gehaltenen Verbindung | vor jedem Request nicht blockierend auf Schließen prüfen, Zertifikatsgültigkeit und Uhr neu prüfen | nur Leerlauffrist und 12,5-h-Anker; veraltete Verbindung wird beim Gebrauch erkannt und einmal ersetzt |
| Patientenverweis / serverseitig angeforderte Untersuchung | vorgesehen (REQ-09) | `patientReference` immer NULL; kein Adapter |
| Abgleich bei gelöschter Device-Ressource | autoritatives Lesen invalidiert die Bereitschaft | kein Codepfad |
