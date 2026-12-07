# 7 Netzwerk, Speicher und Server verstehen

[Zur Übersicht](README.md) · zurück: [6 Steuerung, Bedienung und Fehler](06-steuerung-verstehen.md) · weiter: [8 Wie die Firmware geprüft wird](08-pruefen-verstehen.md)

Dieses Kapitel setzt kein Wissen über Netzwerke oder Sicherheit voraus. Es baut Schicht für Schicht auf,
wie ein Messergebnis vom Gerät zum Server kommt: Funk, Adressen, Anfragen, Speicher, Uhrzeit,
Verschlüsselung und das medizinische Datenformat. Threads, Prioritäten und Warteschlangen erklärt Kapitel
[2](02-grundlagen-mikrocontroller-rtos.md); hier werden sie nur benutzt.

Zum Nachschlagen: [6 WLAN, Portal, Speicher](../implementierungsbericht/06-wlan-portal-speicher.md) und
[7 Serverkommunikation](../implementierungsbericht/07-serverkommunikation-fhir-tls.md) im Implementierungsbericht.

## 7.1 Der Weg eines Ergebnisses: Schichten

Ein Netzwerk funktioniert wie ein Brief in mehreren Umschlägen. Jede Schicht löst genau eine Aufgabe und
verlässt sich darauf, dass die Schicht darunter ihre Aufgabe erledigt:

```
 Schicht         Aufgabe                                   Im Gerät
 ─────────────────────────────────────────────────────────────────────────────────────
 FHIR            Was steht im Brief? (Herzfrequenz, Gerät)   L1_FHIR
 HTTP            Wie fragt man, wie antwortet man?           L1_WIFI (wifi_http.c), L1_PORTAL
 TLS             Niemand liest mit, der Server ist echt      L1_WIFI (wifi_secure_connection.c)
 TCP / UDP       Bytes zuverlässig (TCP) oder schnell (UDP)  Zephyr-Netzwerkstapel
 IP              Wohin? Adressen von Gerät und Server        Zephyr, DHCP, DNS
 WLAN            Funkverbindung zum nächsten Router          ESP32-S3-Funk, L1_WIFI (wifi.c)
```

Die Ablaufsteuerung über allen Schichten liegt in `L2_COMMUNICATION`: Sie entscheidet, wann beigetreten,
wann die Uhr gestellt, wann gesendet und wie oft wiederholt wird. Die `L1`-Module führen jeweils nur einen
Schritt aus.

> **Im Gerät:** Netzwerkarbeit ruht, solange jemand hört. `L2_CONTROL` gibt dem Kommunikationsthread das
> Netzwerk nur in Idle frei (Kapitel [6](06-steuerung-verstehen.md)). Deshalb bereitet die Firmware alles
> Teure (Uhrzeit, Verschlüsselung, Anmeldung) vorher vor, damit nach dem Stopp oft nur noch eine einzige
> Anfrage nötig ist.

## 7.2 WLAN: Station und Access Point

### Begriffe

- **Access Point (AP):** das Gerät, das ein WLAN aufspannt, etwa der Router der Klinik. Ein Access Point,
  den ein Gerät selbst öffnet, heißt umgangssprachlich **Hotspot**.
- **Station (STA):** ein Gerät, das einem fremden WLAN beitritt, etwa ein Telefon im Klinik-WLAN.
- **SSID** (*Service Set Identifier*): der Name eines WLANs, den man in der Netzliste sieht, höchstens 32 Byte.
- **Scan:** die Station hört alle Kanäle ab und sammelt die Namen der Netze in Reichweite.

Ein WLAN kann **offen** sein (jeder darf beitreten, der Funk ist unverschlüsselt) oder **geschützt**. Die
Firmware unterstützt als geschützte Art nur **PSK** (*pre-shared key*, „vorab geteilter Schlüssel“): Alle
Teilnehmer kennen dasselbe Passwort. Netze ohne Namen, Netze, die mehr als ein Passwort brauchen
(Enterprise mit Benutzerkonto), sowie WEP und WPA3 (SAE) verwirft die Firmware schon beim Scan; sie zeigt
höchstens 16 Netze, bei Doppelungen mit dem stärkeren Signal.

### Warum das Gerät beides zugleich ist

Das Stethoskop hat keinen Bildschirm und keine Tastatur. Um ihm das Klinik-WLAN und das Passwort
mitzuteilen, öffnet es einen eigenen Hotspot; ein Telefon verbindet sich damit und zeigt eine kleine
Webseite. Gleichzeitig muss das Gerät als Station nach Netzen suchen und einem Netz probeweise beitreten.
Die Konfiguration `CONFIG_WIFI_USAGE_MODE_STA_AP=y` lässt beide Rollen gleichzeitig laufen:

```
   Telefon ─── Hotspot "Stetho-7CDFA10B2C3D" ───┐
   (Station)   offen, 192.168.4.1                │  ESP32-S3: ein Funkmodul,
                                                 │  zwei Rollen gleichzeitig
   Klinik-Router ◄── Station tritt bei ──────────┘
   (Access Point)
```

Der Vorteil: Während das Gerät dem Klinik-WLAN beitritt, bleibt der Hotspot offen, und die Webseite kann
live anzeigen, ob der Beitritt klappt. Der Preis: Es gibt nur ein Funkmodul, also nur einen Kanal. Der
Hotspot folgt dem Kanal der Station. Wechselt die Station den Kanal, kann der Hotspot kurz wegfallen; die
Seite zeigt dann „No answer from the device …“ und fragt weiter ab.

> **Im Gerät:** `wifi_startHotspot` (L1_WIFI) öffnet den Hotspot **offen, ohne Passwort**, mit dem Namen
> `Stetho-` und den 12 Hex-Ziffern der Werks-MAC-Adresse aus dem eFuse. Der Zephyr-Treiber erlaubt fest 5
> Clients; die Firmware liest die Treiberkonfiguration danach mit `esp_wifi_get_config` und setzt sie auf
> **höchstens einen Client**. `wifi_connect` tritt als Station bei: ohne Passwort als offenes Netz, mit
> Passwort als PSK, immer im 2,4-GHz-Band, weil der Funk des ESP32-S3 kein 5-GHz-Band hat.

### Was „verbunden“ heißt

Funkverbindung allein reicht nicht; ohne Adresse kann das Gerät nichts senden. Die Firmware meldet
„verbunden“ deshalb erst, wenn der Beitritt gelungen ist **und** das Gerät eine IPv4-Adresse hat. Ein
Fehlschlag wird in eine Ursache übersetzt, die auch die Webseite anzeigt:

| Ursache vom Treiber | Fehlercode | Text auf der Seite |
|---|---|---|
| falsches Passwort | `-EACCES` | „Wrong password.“ |
| Netz nicht gefunden | `-ENOENT` | „Network not found.“ |
| keine Antwort | `-ETIMEDOUT` | „No answer from the network.“ |
| sonstige Ablehnung | `-ECONNREFUSED` | „The network refused the connection.“ |

(`wifi_mapFailure` in L1_WIFI, `portal_describeError` in L1_PORTAL.)

## 7.3 Adressen: IP, DHCP und DNS

### IP-Adresse und Netzmaske

Jedes Gerät in einem Netz braucht eine Adresse, damit Pakete es finden. Eine **IPv4-Adresse** besteht aus
4 Byte, geschrieben als vier Zahlen von 0 bis 255, z. B. `192.168.4.1`. Die **Netzmaske** sagt, welcher
vordere Teil das Netz bezeichnet und welcher hintere Teil das einzelne Gerät. Die Schreibweise `/24` heißt:
Die ersten 24 Bit (drei Zahlen) sind das Netz.

*Beispiel:* Der Hotspot hat die feste Adresse `192.168.4.1/24`, Maske `255.255.255.0`. Alles von
`192.168.4.0` bis `192.168.4.255` gehört zu diesem kleinen Netz; das Telefon bekommt eine Adresse daraus.

### DHCP: Wie das Telefon eine Adresse bekommt

Niemand tippt am Telefon eine Adresse ein. Stattdessen fragt das Telefon nach dem Verbinden einen
**DHCP-Server** (*Dynamic Host Configuration Protocol*), und der teilt ihm eine Adresse für eine bestimmte
Zeit zu (eine „Lease“). Das Gerät spielt dabei zwei Rollen:

- **Im Hotspot ist das Gerät selbst DHCP-Server.** Sein Adressvorrat beginnt bei `192.168.4.10` und umfasst
  nach Zephyrs Standard vier aufeinanderfolgende Adressen
  ([zephyr_dhcpv4_kconfig_pinned](../quellen.md#zephyr_dhcpv4_kconfig_pinned)). Das Telefon erhält also eine
  Adresse zwischen `192.168.4.10` und `192.168.4.13`; die Seite erreicht es unter `http://192.168.4.1`.
- **Im Klinik-WLAN ist das Gerät DHCP-Client.** Der Klinik-Router teilt ihm eine Adresse zu, zusammen mit
  der Adresse eines DNS-Servers.

> **Im Gerät:** `wifi_startDHCPServer` startet den Zephyr-DHCP-Server auf der Hotspot-Schnittstelle mit
> dem Vorratsbeginn `.10`. Beim Trennen entfernt `wifi_disconnect` zusätzlich alle globalen IPv4-Adressen
> der Station, weil der Zephyr-DHCP-Client eine Adresse in einem bestimmten Zustand behalten kann; eine
> alte Adresse darf nie als „verbunden“ zählen.

### DNS: Namen in Adressen übersetzen

Menschen merken sich Namen wie `pool.ntp.org`, Pakete brauchen Adressen. Ein **DNS-Server** (*Domain Name
System*) übersetzt den Namen in eine IP-Adresse. Die Firmware nutzt dafür Zephyrs DNS-Resolver
([zephyr_sntp_pinned](../quellen.md#zephyr_sntp_pinned), DNS-Resolver) und fragt zweimal: nach dem
Zeitserver `pool.ntp.org` und nach dem Namen des FHIR-Servers. Ist der Server im Profil schon als
IPv4-Adresse angegeben, entfällt die zweite Abfrage.

Wichtig für die Sicherheit (Abschnitt 7.10): DNS ändert nur, **wohin** das Gerät Pakete schickt. Welche
Identität der Server beweisen muss, kommt immer aus dem gespeicherten Serverprofil, nie aus der DNS-Antwort.

## 7.4 HTTP: Anfrage und Antwort

**HTTP** (*Hypertext Transfer Protocol*) ist die Sprache, in der ein Browser oder ein Gerät mit einem
Webserver spricht. Das Prinzip ist immer gleich: Der Client schickt eine **Anfrage** (Request), der Server
schickt genau eine **Antwort** (Response) zurück ([ietf_http_semantics_2022](../quellen.md#ietf_http_semantics_2022)).

Eine Anfrage besteht aus:

- **Methode:** was der Client will. `GET` holt etwas ab, `POST` schickt etwas zur Verarbeitung.
- **Pfad:** welche Ressource gemeint ist, z. B. `/status`.
- **Kopfzeilen (Header):** Zusatzangaben als `Name: Wert`, z. B. welches Format der Inhalt hat.
- **Inhalt (Body):** optional, die eigentlichen Daten.

Eine Antwort beginnt mit einem dreistelligen **Statuscode**. Die erste Ziffer gibt die Klasse an
([ietf_http_semantics_2022](../quellen.md#ietf_http_semantics_2022)):

| Klasse | Bedeutung | Beispiele, die in diesem Gerät vorkommen |
|---|---|---|
| 2xx | Erfolg | 200 OK, 201 Created, 202 Accepted |
| 3xx | Umleitung | wird von der Firmware als Ablehnung gewertet |
| 4xx | Fehler des Clients | 400 Bad Request, 409 Conflict, 412 Precondition Failed, 413 Payload Too Large |
| 5xx | Fehler des Servers | 501 Not Implemented, 503 Service Unavailable |

### Die echten Anfragen des Einrichtungsportals

Das Portal ist ein kleiner HTTP-Server im Gerät (Zephyr-HTTP-Server, nur HTTP/1.1). Er kennt sechs Pfade:

| Pfad | Methode | Zweck | mögliche Antworten |
|---|---|---|---|
| `/` | GET | die Webseite selbst | 200 mit HTML |
| `/status` | GET | aktueller Zustand und Netzliste | 200 mit JSON |
| `/connect` | POST | Netz und Passwort übergeben | 202, 400, 409, 413, 503 |
| `/rescan` | POST | erneut nach Netzen suchen | 202, 409, 503 |
| `/cancel` | POST | Einrichtung abbrechen | 202, 409, 503 |
| `/activity` | POST | „ich tippe noch“ | 202, 409, 503 |

*Beispiel 1, Zustand abfragen* (vereinfacht, weitere Kopfzeilen weggelassen). Die Seite schickt diese
Anfrage jede Sekunde:

```http
GET /status HTTP/1.1
Host: 192.168.4.1

HTTP/1.1 200 OK
Content-Type: application/json

{"status":"selecting","cause":"","address":"","networks":[{"name":"Klinik","password":true},{"name":"Gast","password":false}]}
```

`status` ist einer der Zustände `scanning`, `selecting`, `connecting`, `connect_failed`, `connected`,
`save_failed` oder `closing`; `password:true` heißt, das Netz verlangt ein Passwort.

*Beispiel 2, verbinden:*

```http
POST /connect HTTP/1.1
Host: 192.168.4.1

network=Klinik&password=geheim123

HTTP/1.1 202 Accepted
Content-Type: application/json

{}
```

**202 Accepted** heißt: „angenommen, aber noch nicht erledigt“. Der Beitritt dauert bis zu 15 s; sein
Ergebnis erfährt die Seite über die nächsten `/status`-Abfragen, nicht aus dieser Antwort.

Die Fehlercodes haben im Portal eine genaue Bedeutung:

| Code | Bedeutung im Portal |
|---|---|
| 400 | Formular unvollständig, Passwort ungültig, Netz nicht in der Liste oder Passwort passt nicht zur Liste |
| 409 | gerade nicht erlaubt: ein Beitritt läuft, ist gelungen, oder ein anderer Client füllt gerade das Formular |
| 413 | Formular länger als der 320-Byte-Puffer |
| 503 | Warteschlange (4 Einträge) voll; die Antwort trägt `Retry-After: 1` („in 1 s noch einmal“) |

> **Im Gerät:** `portal_receiveConnect` sammelt das Formular, prüft es und legt einen Auftrag in eine
> Ringwarteschlange mit 4 Einträgen (`portal_queueRequest`). Der Kommunikationsthread holt ihn mit
> `portal_waitForRequest` ab. Der Server ist **nur an `192.168.4.1:80` gebunden**; im Klinik-WLAN ist die
> Seite nie erreichbar. Höchstens 8 gleichzeitige Clients, 5 s Leerlauf-Timeout je Verbindung.

## 7.5 URL- und Formularkodierung

Im Formular `network=…&password=…` haben `=` und `&` eine Bedeutung: `=` trennt Name und Wert, `&` trennt
Felder. Was passiert, wenn ein Netzname selbst ein `&` enthält? Dafür gibt es die
**Prozentkodierung**: Jedes Byte, das nicht wörtlich stehen darf, wird als `%` plus zwei Hex-Ziffern
geschrieben ([ietf_uri_3986_2005](../quellen.md#ietf_uri_3986_2005)). Buchstaben, Ziffern und `- . _ ~`
bleiben stehen. Im Formular gilt zusätzlich: Ein Leerzeichen wird zu `+`.

*Rechenbeispiel:* Netzname `Café & Co`, Passwort `pa ss+1%`.

| Zeichen | Byte(s) in UTF-8 | kodiert | Grund |
|---|---|---|---|
| `C`, `a`, `f` | 43, 61, 66 | `C`, `a`, `f` | unreserviert |
| `é` | C3 A9 | `%C3%A9` | kein ASCII, zwei Byte |
| Leerzeichen | 20 | `+` | Formularregel |
| `&` | 26 | `%26` | sonst Feldtrenner |
| `+` | 2B | `%2B` | sonst Leerzeichen |
| `%` | 25 | `%25` | sonst Beginn einer Kodierung |

Ergebnis (mit Python `urllib.parse.urlencode` nachgerechnet):

```
network=Caf%C3%A9+%26+Co&password=pa+ss%2B1%25
```

Die Seite kodiert mit `URLSearchParams`, das Gerät dekodiert mit `portal_readFormValue`: `+` wird zum
Leerzeichen, `%HH` zum Byte HH. Ein `%` ohne zwei gültige Hex-Ziffern macht das Formular ungültig.

**Warum 320 Byte reichen.** Im ungünstigsten Fall ist jedes Byte kodiert, also dreimal so lang. Ein
Netzname hat höchstens 32 Byte, ein Passwort höchstens 64 Byte:

$$8\ (\texttt{network=}) + 32 \cdot 3 + 10\ (\texttt{\&password=}) + 64 \cdot 3 = 306\ \text{Byte} \le 320$$

Ein längeres Formular kann also kein gültiges sein und bekommt 413.

> **Im Gerät:** Ein dekodiertes NUL-Byte (`%00`) wird abgewiesen, weil es in C einen Text vorzeitig beenden
> und damit unbemerkt kürzen würde. `wifi_isValidNetwork` prüft danach: Name 1–32 Byte; Passwort leer
> (offenes Netz), 8–63 Zeichen oder genau 64 Hex-Zeichen (der rohe Schlüssel). Netzname, Passwort und die
> Liste müssen zusammenpassen: Ein Netz mit `password:true` braucht ein Passwort, eines ohne darf keines bekommen.

## 7.6 Das Einrichtungsportal als Geschichte

Wann öffnet sich die Einrichtung? In drei Fällen: Beim Start ist kein gültiges Netz gespeichert; jemand
hält den Taster in Idle 2 s; oder das Gerät hat die Verbindung verloren und vier Wiederverbindungsversuche
sind gescheitert. Die Geschichte des ersten Falls:

**1. Kein Netz gespeichert.** Beim Booten liest die Firmware den Datensatz `wifi/network` aus dem Flash
(Abschnitt 7.7). Er fehlt. Die Einrichtung beginnt.

**2. Erst scannen, dann öffnen.** Das Gerät sucht zuerst nach Netzen (bis 4 Versuche à ≤ 10 s). Erst dann
öffnet es Hotspot, DHCP-Server und Webseite. So ist die Liste fertig, wenn sich das Telefon verbindet.

**3. Telefon verbindet sich.** Die Untersuchende wählt `Stetho-…` in den WLAN-Einstellungen, bekommt
per DHCP eine Adresse aus dem Vorrat, etwa `192.168.4.10`, und öffnet `http://192.168.4.1`. Die Seite fragt jede Sekunde `/status`.

**4. Auswahl.** Sie tippt auf „Klinik“, gibt das Passwort ein und drückt Connect. Die Seite schickt
`POST /connect`; das Gerät antwortet 202 und schaltet sofort auf `connecting`, damit die nächste Abfrage
keinen alten Zustand sieht.

**5. Beitritt mit offenem Hotspot.** Das Gerät versucht **einmal** (≤ 15 s), dem Klinik-WLAN beizutreten.
Die Seite zeigt „Connecting…“.

**6a. Erfolg.** Erst jetzt, mit Funkverbindung **und** Adresse, speichert das Gerät Netz und Passwort (bis 2
Versuche). Die Seite zeigt „Connected and saved. Device address: 10.1.2.3.“ 10 s lang. Dann schließt
das Gerät Hotspot, DHCP-Server und Seite. Ist ein gültiges Serverprofil vorhanden, stellt es danach die
Uhr, baut die sichere Verbindung auf und meldet sich beim Server an.

**6b. Fehlschlag.** Die Seite zeigt z. B. „Could not connect. Wrong password.“ Das Gerät scannt
automatisch neu, und man kann es erneut versuchen.

In jedem Fall wird das Passwort im Arbeitsspeicher mit Nullen überschrieben, sobald es nicht mehr gebraucht
wird.

```
Telefon                    Gerät (Portal)              Gerät (Kommunikation)        Klinik-Router
  │  GET /status ─────────►│                            │                             │
  │◄──── selecting, Liste ─│                            │                             │
  │  POST /connect ───────►│── Auftrag in Warteschlange ►│                             │
  │◄──────────────── 202 ──│   Status = connecting      │── Beitritt (≤ 15 s) ───────►│
  │  GET /status ─────────►│                            │◄──── verbunden + Adresse ───│
  │◄────────── connecting ─│                            │── speichern (≤ 2 Versuche)  │
  │  GET /status ─────────►│◄── connected, Adresse ─────│                             │
  │◄─ connected, 10.1.2.3 ─│                            │   10 s anzeigen, schließen  │
```

### Warum erst nach dem Beitritt speichern?

Angenommen, das Gerät würde sofort speichern und das Passwort enthielte einen Tippfehler. Dann stünde ein
unbrauchbarer Datensatz im Flash, der vorher gültige wäre überschrieben, und das Gerät würde bei jedem
Neustart vier vergebliche Beitrittsversuche machen. Weil die Firmware nur speichert, was nachweislich
funktioniert hat, bleibt bei einem Fehler der alte Datensatz unangetastet (REQ-12). Scheitert das Speichern
selbst zweimal, meldet das Gerät `WIFI_SETTINGS_SAVE_FAILURE`, die Seite zeigt „Connected, but the network
could not be saved“; die Verbindung bleibt bis zum nächsten Neustart bestehen.

### Grenzen der Einrichtung

| Regel | Wert | Zweck |
|---|---|---|
| Inaktivität | 5 min ohne bearbeitete Anfrage | offener Hotspot schließt sich von selbst |
| Statusabfragen | zählen nicht als Aktivität | ein offener Browser hält das Portal nicht ewig offen |
| Tippen | `/activity` höchstens einmal je Sekunde | Eingabe verlängert die Frist |
| Abbruch oder Inaktivität | 2 s Hinweis, dann alles stoppen | die Seite erklärt, warum sie verschwindet |
| Start während der Einrichtung | Einrichtung bricht ab (geprüft alle 200 ms) | Hören hat Vorrang |

> **Im Gerät:** `communication_runSetup` → `communication_scanNetworks` → `communication_openSetup`
> (`wifi_startHotspot`, `wifi_startDHCPServer`, `portal_start`) → `communication_servePage` →
> `communication_handleConnectRequest` → `communication_saveNetwork` → `communication_closeSetup`. Jedes
> „läuft“-Bit wird **vor** dem Start eines Dienstes gesetzt, damit auch ein halb gestarteter Dienst sicher
> wieder gestoppt wird.

## 7.7 Flash, Partitionen und Schlüssel-Wert-Speicher

### Flash und Partitionen

Der Arbeitsspeicher (RAM) vergisst beim Ausschalten alles. Was überdauern soll, steht im **Flash**, einem
Speicher, der seinen Inhalt ohne Strom behält. Das Gerät hat 16 MB Flash. Dieser ist in feste Bereiche
aufgeteilt, die **Partitionen**; jeder Bereich hat eine Aufgabe und darf die anderen nicht überlappen
([zephyr_esp32s3_flash_layout_357467a](../quellen.md#zephyr_esp32s3_flash_layout_357467a)):

```
 Adresse   0x000000                         0xE80000      0xEB0000  0xF00000      0xF30000   0xFFFFFF
           ├──────── Firmware (14 848 KiB) ──┼─ Settings ──┼── frei ──┼─ Serverprofil ─┼── frei ──┤
                                              192 KiB, ZMS            192 KiB, nur lesen
```

*Rechenbeispiel:* 0xE80000 = 15 204 352 Byte = 14 848 KiB. Settings enden bei 0xE80000 + 192 KiB = 0xEB0000,
also vor dem Serverprofil. Der Code prüft solche Bedingungen schon beim Übersetzen (`BUILD_ASSERT` in
`storage.c`): Überlappen sich Bereiche oder passt das größte Serverprofil nicht hinein, entsteht gar
keine Firmware.

Das Serverprofil hat eine **feste Startadresse** 0xF00000. So findet auch eine neue Firmwareversion das
Profil, das vorher geschrieben wurde.

### Schlüssel-Wert-Speicher (Settings auf ZMS)

Statt mit Flashadressen zu hantieren, legt die Firmware Datensätze unter einem **Namen** ab, wie in einem
Wörterbuch: Name → Bytes. Das übernimmt Zephyrs Settings-Dienst; darunter verwaltet **ZMS** (*Zephyr
Memory Storage*) die Einträge im Settings-Bereich und findet einen Eintrag über einen Hash seines Namens
([zephyr_zms_sizing_357467a](../quellen.md#zephyr_zms_sizing_357467a)).

| Name | Inhalt | Größe |
|---|---|---|
| `wifi/network` | Netzname (33 Byte inkl. Endzeichen) + Passwort (65 Byte) | 98 Byte |
| `fhir/device-registration` | Version, Server-Adresse, Gerätekennung, vom Server vergebene Device-ID | 343 Byte |

> **Im Gerät:** `storage_read` (L1_STORAGE) lädt genau einen Namen. Fehlt er, kommt `-ENOENT`. Hat der
> gespeicherte Eintrag eine **andere Länge** als erwartet, kommt `-EINVAL`: Er stammt dann von einer
> Firmwareversion mit anderem Aufbau. Für `wifi/network` ist die Länge die einzige Versionsprüfung; beim
> Laden prüft zusätzlich `wifi_isValidNetwork` den Inhalt. `storage_write` lehnt Länge 0 ab, weil der
> Settings-Dienst ein Speichern mit Länge 0 als Löschen ausführt und trotzdem Erfolg meldet.

Das WLAN-Passwort liegt **unverschlüsselt** im Flash. Wer das Gerät in der Hand hat und den Flash ausliest,
kann es lesen. Die Firmware mildert das nur: Die Settings-Shell ist abgeschaltet, Logs enthalten keine Passwörter.

## 7.8 Das Serverprofil Byte für Byte

Mit welchem Server das Gerät spricht und welchem Zertifikat es vertraut, steht nicht in der Firmware,
sondern in einem eigenen **Serverprofil-Image**. Ein PC-Werkzeug
([server_profile.py](../../Development/system/coding/tools/server-profile/server_profile.py)) prüft eine
Einstellungsdatei im TOML-Format ([toml_v1_2021](../quellen.md#toml_v1_2021)), baut daraus das Image und
schreibt es an 0xF00000. Die Firmware liest es nur.

Alle Mehrbytezahlen sind **Little-Endian**: das niedrigstwertige Byte zuerst. Die Zahl 60 als 4-Byte-Wert ist
also `3C 00 00 00`.

| Feld | Byte | Regel beim Lesen |
|---|---|---|
| Kennung `STPV` | 4 | alle 0xFF → kein Profil (`-ENOENT`); etwas anderes → ungültig |
| Formatversion | 1 | muss 1 sein |
| Länge der Basis-URL | 2 | 1 … 256 |
| Basis-URL | n | Text ohne Endzeichen |
| Server-Keep-Alive in s | 4 | Firmware verlangt > 5 s |
| Länge des Zertifikats | 2 | 1 … 8 192 |
| Zertifikat im PEM-Format | m | Text ohne Endzeichen |
| CRC-32 | 4 | über alle Byte davor |

*Rechenbeispiel:* Basis-URL `https://fhir.example.org:443/fhir` (33 Zeichen = 0x21), Keep-Alive 60 s,
Zertifikat 1 200 Byte (0x04B0):

```
53 54 50 56 | 01 | 21 00 | 68 74 74 70 73 3A 2F 2F … 66 68 69 72 | 3C 00 00 00 | B0 04 | 2D 2D 2D 2D 2D 42 45 47 … | xx xx xx xx
 S  T  P  V   V=1  33      h  t  t  p  s  :  /  / … f  h  i  r    60 s          1 200   - - - - - B E G …           CRC-32
```

Größe: 4 + 1 + 2 + 33 + 4 + 2 + 1 200 + 4 = **1 250 Byte**. Das größte erlaubte Image hat
4 + 1 + 2 + 256 + 4 + 2 + 8 192 + 4 = **8 465 Byte** und passt mühelos in die 192 KiB.

Gelöschter Flash liest sich als 0xFF (Konstante `STORAGE_ERASED_FLASH_BYTE`). Deshalb bedeutet „vier mal
0xFF statt `STPV`“: Hier wurde nie ein Profil geschrieben.

**PEM** ist das Textformat für Zertifikate: Base64-Text zwischen `-----BEGIN CERTIFICATE-----` und
`-----END CERTIFICATE-----` ([ietf_pem_7468_2015](../quellen.md#ietf_pem_7468_2015)). Das Werkzeug lässt
genau einen solchen Block zu und lehnt jeden anderen Block ab, etwa einen privaten Schlüssel.

### Die Idee der CRC-32

Flash kann beschädigt werden, ein Schreibvorgang kann abbrechen. Eine **Prüfsumme** erkennt das: Der
Schreiber rechnet aus allen Byte eine 32-Bit-Zahl und hängt sie an; der Leser rechnet dieselbe Zahl neu und
vergleicht. Die **CRC-32** (*Cyclic Redundancy Check*) ist eine solche Rechnung: Vereinfacht gesagt
behandelt sie die Bytes wie die Koeffizienten eines langen Polynoms und nimmt den Rest einer
Polynomdivision durch ein festes Polynom. Wie stark schon eine kleine Änderung das Ergebnis verschiebt,
zeigt das Beispiel.

*Rechenbeispiel (mit Python `zlib.crc32` nachgerechnet, dieselbe IEEE-CRC-32 wie in Firmware und Werkzeug):*

| Eingabe | CRC-32 | im Image gespeichert (Little-Endian) |
|---|---|---|
| `123456789` | `0xCBF43926` | `26 39 F4 CB` |
| `123456788` (letztes Byte um 1 geändert) | `0xBCF309B0` | `B0 09 F3 BC` |

Eine einzige Ziffer anders, und die Prüfsumme hat kaum noch Ähnlichkeit. Das Gerät verwirft ein Image, dessen
CRC nicht passt.

**Was die CRC nicht leistet:** Sie ist keine Signatur. Wer absichtlich ein anderes Profil schreibt,
rechnet einfach die passende CRC dazu. Wer das Gerät flashen kann, kann also den Server ändern. Die Firmware
nimmt an, dass physischer Zugriff auf das Gerät vertrauenswürdig ist.

> **Im Gerät:** `storage_readServerProfile` liest das Image Feld für Feld (`storage_readImage` addiert jedes
> gelesene Byte mit `crc32_ieee_update` zur laufenden Prüfsumme) und prüft zum Schluss, dass URL und
> Zertifikat kein eingebettetes NUL-Byte enthalten: `strlen` muss der gespeicherten Länge entsprechen.

## 7.9 Zeit: warum ein Gerät eine Uhr braucht

### Wozu?

Nach dem Einschalten kennt die Firmware nur, wie lange das Gerät schon läuft (die **monotone Zeit**, die
nie rückwärts geht). Das Datum holt sie nach jedem Start neu aus dem Netz. Sie braucht es aus zwei Gründen:

1. **Zertifikate haben ein Gültigkeitsdatum** („gültig von … bis …“). Ohne Datum kann das Gerät nicht
   prüfen, ob das Serverzertifikat noch gilt (Abschnitt 7.10).
2. **Messergebnisse brauchen einen Zeitstempel**: Das Messende steht in UTC in der Observation, und es ist
   Teil ihrer Kennung (Abschnitt 7.11).

### NTP und SNTP

Das **Network Time Protocol (NTP)** holt die Zeit von einem Zeitserver über das Netz
([ietf_ntp_5905_2010](../quellen.md#ietf_ntp_5905_2010)). **SNTP** ist die einfache Variante für Geräte, die
nur eine Antwort brauchen und keine Uhr für andere bereitstellen
([ietf_sntp_4330_2006](../quellen.md#ietf_sntp_4330_2006)). Das Gerät schickt ein Paket per UDP an Port 123
und bekommt die Zeit des Servers zurück.

Das Problem: Das Paket ist unterwegs. Deshalb notiert man vier Zeitpunkte
([ietf_sntp_4330_2006](../quellen.md#ietf_sntp_4330_2006)):

```
 Gerät                         Server
   T1 ── Anfrage ──────────────► T2
   T4 ◄────────────── Antwort ── T3
```

$$\text{Laufzeit } d = (T_4 - T_1) - (T_3 - T_2), \qquad \text{Versatz } t = \frac{(T_2 - T_1) + (T_3 - T_4)}{2}$$

*Rechenbeispiel:* Die Geräteuhr zeigt beim Senden T1 = 100,000 s; der Server empfängt bei T2 = 150,020 s und
antwortet bei T3 = 150,021 s; das Gerät empfängt bei T4 = 100,041 s. Laufzeit
d = 0,041 − 0,001 = 0,040 s; Versatz t = (50,020 + 49,980) / 2 = 50,000 s. Die Geräteuhr geht also 50 s nach.
Die Formel nimmt an, dass Hin- und Rückweg gleich lang sind. Weil man das nicht weiß, bleibt eine
**Unsicherheit**, die mit der Laufzeit wächst.

Zephyrs SNTP-Client rechnet mit `CONFIG_SNTP_UNCERTAINTY` genau diesen Versatz und liefert die korrigierte
UTC-Zeit. Dazu schätzt er die Unsicherheit als halbe Laufzeit plus Angaben, die der Server über seine eigene
Genauigkeit mitschickt: (d + *root delay* + *precision*) / 2 + *root dispersion*
([zephyr_sntp_pinned](../quellen.md#zephyr_sntp_pinned), Parser `sntp.c`). Im Beispiel oben trägt allein
die Laufzeit 20 ms bei.

### Stratum und Leap Indicator

Jede NTP-Antwort trägt im Kopf zwei Angaben, die die Firmware vor dem Auswerten prüft
([ietf_sntp_4330_2006](../quellen.md#ietf_sntp_4330_2006)):

- **Stratum:** wie weit der Server von einer Referenzuhr entfernt ist. Stratum 1 hängt direkt an einer
  Referenz (z. B. eine Funkuhr), Stratum 2 an einem Stratum-1-Server usw. Stratum 0 ist eine Sondermeldung
  („Kiss-o'-Death“, der Server lehnt ab), 16 und mehr sind reserviert. Die Firmware nimmt nur **1 bis 15**.
- **Leap Indicator (LI):** zwei Bit. Der Wert **3** heißt „Alarm: die Uhr des Servers ist nicht
  synchronisiert“. Die Firmware verwirft eine solche Antwort.

### Die 100-ms-Grenze und der Zeitanker

Ist die gemeldete Unsicherheit größer als **100 ms**, verwirft die Firmware die Antwort. Sonst stellt sie die
Uhr und merkt sich einen **Zeitanker**: das Paar „diese UTC-Zeit entsprach jener monotonen Zeit“, dazu die
Unsicherheit.

$$\text{UTC}_\text{jetzt} = \text{UTC}_\text{Probe} + (t_\text{mono,jetzt} - t_\text{mono,Empfang})$$

Mit dem Anker kann die Firmware jedem späteren Zeitpunkt ein Datum geben, ohne neu zu fragen. Das Messende
wird so umgerechnet:

$$\text{UTC}_\text{Ende} = \text{UTC}_\text{Anker} + (t_\text{mono,Ende} - t_\text{mono,Anker})$$

### Warum der Anker nur 12,5 Stunden gilt

Die monotone Zeit zählt der Quarz des Prozessors. Kein Quarz ist perfekt; er läuft etwas zu schnell oder zu
langsam. Je länger der Anker her ist, desto größer der aufgelaufene Fehler.

*Herleitung:*

| Schritt | Wert | Herkunft |
|---|---|---|
| erlaubte Gesamtabweichung | 1 s | IHE Consistent Time verlangt Synchronisation auf unter 1 s; die Firmware nimmt das als Obergrenze ([ihe_iti_consistent_time_rev20_2023](../quellen.md#ihe_iti_consistent_time_rev20_2023)) |
| davon für SNTP | 100 ms | Unsicherheitsgrenze oben |
| bleibt für Quarzdrift | 900 ms | 1 s − 100 ms |
| Quarztoleranz | ±10 ppm | Modul-Datenblatt ([espressif_esp32s3_wroom1_datasheet_v18](../quellen.md#espressif_esp32s3_wroom1_datasheet_v18)) |
| angesetzte Drift | 20 ppm | Toleranz × Sicherheitsfaktor 2 |
| zulässiger Abstand | 0,9 s / 20·10⁻⁶ = 45 000 s | **= 12,5 h** |

1 ppm (*parts per million*) heißt 1 Millionstel: 20 ppm Fehler sind nach 45 000 s genau 0,9 s.

> **Im Gerät:** `wifi_receiveTimeResponse` (L1_WIFI) liest die ersten 2 Byte der Antwort, bevor Zephyr sie
> auswertet, und verwirft LI = 3 oder Stratum außerhalb 1–15; Zephyrs eigener Parser prüft nur Stratum 0.
> Es wird **genau eine** Anfrage gesendet, an `pool.ntp.org`. `communication_applyTimeSample` verwirft
> Unsicherheiten über 100 ms (`COMMUNICATION_TIME_UNCERTAINTY_BUDGET_MICROSECONDS`) und speichert den Anker.
> `communication_mapMeasurementEndTime` weist einen Abstand über 12,5 h ab
> (`COMMUNICATION_TIME_MAPPING_LIMIT_MICROSECONDS` = 45 000 000 000 µs). Eine SNTP-Abfrage läuft direkt vor
> jedem neuen TLS-Aufbau; die Uhr eines Verbindungsaufbaus stammt immer aus dessen eigener Abfrage.

## 7.10 TLS von null

### Das Problem

Im WLAN kann jeder in Funkreichweite Pakete mitlesen, und jeder im Netz kann sich als Server ausgeben.
**TLS** (*Transport Layer Security*) löst drei Dinge zugleich: **Vertraulichkeit** (niemand liest mit),
**Integrität** (niemand ändert unbemerkt etwas) und **Authentizität** (der Server ist der, der er vorgibt
zu sein) ([ietf_tls13_8446_2018](../quellen.md#ietf_tls13_8446_2018)). Die Firmware nutzt ausschließlich TLS 1.3.

### Baustein 1: symmetrische Verschlüsselung

Beide Seiten haben denselben geheimen Schlüssel; damit verschlüsseln und entschlüsseln sie. Das ist schnell,
aber wie kommen beide an denselben Schlüssel, ohne ihn über das abgehörte Netz zu schicken?

### Baustein 2: öffentliche Schlüssel

Bei **Public-Key-Verfahren** hat jede Seite ein Schlüsselpaar: einen **privaten** Schlüssel, den nur sie
kennt, und einen **öffentlichen**, den jeder sehen darf. Zwei Anwendungen:

- **Schlüsselaustausch (ECDHE):** Beide Seiten erzeugen für diese eine Verbindung ein frisches Paar und
  tauschen nur die öffentlichen Hälften aus. Aus der eigenen privaten und der fremden öffentlichen Hälfte
  berechnet jede Seite dasselbe Geheimnis; ein Mithörer, der nur die öffentlichen Hälften sieht, kann es
  nicht berechnen. Das letzte „E“ steht für *ephemeral*: Das Paar gilt nur für diese eine Verbindung
  ([ietf_tls13_8446_2018](../quellen.md#ietf_tls13_8446_2018)).
- **Signatur:** Mit dem privaten Schlüssel „unterschreibt“ man Daten; mit dem öffentlichen kann jeder
  prüfen, dass genau dieser Schlüssel unterschrieben hat und die Daten unverändert sind.

### Baustein 3: das Zertifikat

Ein **Zertifikat** ist ein digitaler Ausweis: Es verbindet einen öffentlichen Schlüssel mit einem Namen
(dem Servernamen) und einer Gültigkeitsdauer, und es ist unterschrieben. Der Name steht im Feld
**Subject Alternative Name (SAN)**: als DNS-Name (`fhir.example.org`) oder als IP-Adresse
([ietf_service_identity_9525_2023](../quellen.md#ietf_service_identity_9525_2023)).

Wer hat unterschrieben? Im Web unterschreibt meist eine **Zertifizierungsstelle (CA)**, deren eigenes
Zertifikat im Browser vorinstalliert ist; der Browser vertraut allen Servern, für die eine dieser Stellen
bürgt. Das Gerät macht es anders und einfacher:

| | Web-Browser | dieses Gerät |
|---|---|---|
| Vertrauensanker | viele vorinstallierte CAs | **genau ein** Zertifikat aus dem Serverprofil |
| Serverzertifikat | von einer CA unterschrieben | **selbst unterschrieben** (selbstsigniert) |
| Wechsel des Servers | automatisch, wenn eine CA bürgt | nur durch Schreiben eines neuen Profils |

Das nennt man **Pinning**: Das Gerät „heftet“ sein Vertrauen an ein einziges Zertifikat. Ein Angreifer
bräuchte den privaten Schlüssel genau dieses Servers; ein beliebiges CA-Zertifikat hilft ihm nicht.

### Die Prüfungen des Geräts

**Name (SAN).** Das Gerät vergleicht den Servernamen aus dem Profil mit dem SAN des Zertifikats: ein
DNS-Name muss exakt gleich sein (Groß/Kleinschreibung egal, keine Platzhalter wie `*.example.org`), eine
IPv4-Adresse muss Byte für Byte gleich sein. Hat das Zertifikat keinen SAN, wird es abgelehnt. Früher stand
der Servername oft im Feld *Common Name*; RFC 9525 lässt diesen Rückgriff nicht mehr zu, und die Firmware
auch nicht ([ietf_service_identity_9525_2023](../quellen.md#ietf_service_identity_9525_2023)).

**Gültigkeit.** Vor jedem Verbindungsaufbau vergleicht das Gerät die frische SNTP-Zeit mit „gültig ab“
und „gültig bis“. Liegt sie außerhalb, sendet es **kein einziges Byte** an den Server.

*Beispiel:* Zertifikat gültig bis 2027-03-01. Am 2027-03-02 meldet SNTP das Datum; die Firmware bricht vor dem
ersten Paket mit `-EACCES` ab. Das ist ein endgültiger Fehler: Eine Wiederholung würde nichts ändern.

**Signatur und Besitz.** Im Handshake beweist der Server mit einer Signatur über die bisherigen Nachrichten
(*CertificateVerify*), dass er den privaten Schlüssel zum Zertifikat besitzt
([ietf_tls13_8446_2018](../quellen.md#ietf_tls13_8446_2018)). mbedTLS prüft Signatur, Name und Datum dabei
noch einmal.

### Der TLS-1.3-Handshake, vereinfacht

```
 Gerät (Client)                                         Server
   │── ClientHello ─────────────────────────────────────►│  unterstützte Verfahren,
   │   + öffentliche ECDHE-Hälfte, Servername (SNI)      │  eigene ECDHE-Hälfte
   │◄─────────────────────────────────────── ServerHello ─│  + öffentliche ECDHE-Hälfte
   │        ab hier ist alles verschlüsselt              │
   │◄─────────────────────────────── EncryptedExtensions ─│
   │◄─────────────────────────────────────── Certificate ─│  das Zertifikat
   │◄───────────────────────────────── CertificateVerify ─│  Signatur: „ich habe den Schlüssel“
   │◄────────────────────────────────────────── Finished ─│
   │   Gerät prüft Zertifikat = gepinntes, SAN, Datum,   │
   │   Signatur                                          │
   │── Finished ────────────────────────────────────────►│
   │── HTTP-Anfrage (verschlüsselt) ────────────────────►│
   │◄─────────────────────────── HTTP-Antwort (verschl.) ─│
```

Ein Hin und Her genügt, dann fließen Nutzdaten ([ietf_tls13_8446_2018](../quellen.md#ietf_tls13_8446_2018)).
Das Gerät schickt kein eigenes Zertifikat; der Server weiß also nicht, welches Gerät spricht (Abschnitt 7.13).

| Einstellung | Wert im Gerät |
|---|---|
| Version | nur TLS 1.3, kein Rückfall, kein unverschlüsseltes HTTP |
| Schlüsselaustausch | nur ephemeral, ECDHE auf der Kurve secp256r1; keine Sitzungswiederaufnahme |
| Prüfung | Pflicht (`MBEDTLS_SSL_VERIFY_REQUIRED`), Anker = genau ein Zertifikat |
| Empfangspuffer | 8 192 Byte; TLS erlaubt Datensätze bis 16 384 Byte ([ietf_tls13_8446_2018](../quellen.md#ietf_tls13_8446_2018)) |

Der Empfangspuffer ist kleiner als der größte erlaubte TLS-Datensatz. Ein Server, der volle Datensätze
schickt, würde scheitern; mit dem Laborserver ist das nicht aufgefallen, gemessen wurde es nicht.

> **Im Gerät:** `wifi_configureSecureServer` liest beim Booten das Zertifikat (genau eines, sonst ungültig)
> und prüft den SAN mit `wifi_checkSubjectAlternativeName`. `communication_prepareSecureConnection`
> stellt erst die Uhr, prüft dann die Gültigkeit und startet erst danach den Aufbau. `wifi_runHandshake`
> setzt den Servernamen mit `mbedtls_ssl_set_hostname` und ordnet Fehler ein: Prüffehler → `-EACCES`
> (Vertrauen), andere TLS-Fehler → `-EPROTO`. mbedTLS läuft auf einer eigenen Work-Queue
> (`wifi_secure_connection`, 8 KB Stack, Priorität 10) über einen nicht blockierenden Socket, damit ein
> Start den Aufbau jederzeit schnell abbrechen kann.

**Verbindung halten.** Ein Handshake kostet Zeit. Deshalb bleibt eine geprüfte Verbindung nach der
Vorbereitung offen und wird beim nächsten Senden wiederverwendet. In Idle schließt das Gerät sie, wenn
(a) die Keep-Alive-Zeit des Servers minus 5 s abläuft (das Gerät schließt vor dem Server) oder (b) ihr
Zeitanker älter als 12,5 h ist. Hat der Server die Verbindung inzwischen doch geschlossen, merkt das Gerät
es beim ersten Gebrauch und ersetzt sie einmal, ohne dafür einen Zustellversuch zu zählen.

## 7.11 FHIR: das medizinische Datenformat

### Ressourcen und REST

**HL7 FHIR** (*Fast Healthcare Interoperability Resources*) ist ein Standard für Gesundheitsdaten. Alles
ist eine **Ressource** mit festem Aufbau: ein `Patient`, ein `Device` (Gerät), eine `Observation`
(Beobachtung, z. B. ein Messwert) ([hl7_fhir_r4_observation_2019](../quellen.md#hl7_fhir_r4_observation_2019),
[hl7_fhir_r4_device_2019](../quellen.md#hl7_fhir_r4_device_2019)). Ressourcen werden als JSON übertragen.

FHIR nutzt HTTP im **REST**-Stil: Jede Ressourcenart hat einen Pfad, und die HTTP-Methode sagt, was
geschehen soll. `POST [Basis]/Observation` legt eine neue Observation an; der Server antwortet mit
**201 Created** und nennt in der Kopfzeile `Location` die Adresse der neuen Ressource, z. B.
`…/Observation/7603` ([hl7_fhir_r4_conditional_create_2019](../quellen.md#hl7_fhir_r4_conditional_create_2019),
RESTful API).

### Schritt 1: Das Gerät meldet sich an (Device)

Damit ein Messwert sagen kann, von welchem Gerät er stammt, legt das Gerät einmal eine `Device`-Ressource an
und merkt sich die **ID, die der Server vergibt** (REQ-15):

```http
POST /fhir/Device HTTP/1.1
If-None-Exist: identifier=urn%3Astethoscope%3Adevice|stetho-AABBCCDDEEFF

{"resourceType":"Device","identifier":[{"system":"urn:stethoscope:device","value":"stetho-AABBCCDDEEFF"}],"status":"active"}
```

Die Kennung `stetho-AABBCCDDEEFF` ist aus der Werks-MAC abgeleitet, also für jedes Gerät anders und nach
jedem Neustart gleich. Die Antwort enthält z. B. `Location: …/Device/7`; die Firmware speichert „7“ im
Datensatz `fhir/device-registration`. Ändert sich die Server-Adresse oder steckt der Speicher in einem
anderen Board, passt der Datensatz nicht mehr, und das Gerät meldet sich neu an.

Scheitert die Anmeldung, wartet das Gerät 60 s, dann 120 s, dann 240 s; nach 4 Fehlversuchen gibt es bis
zum nächsten Neustart auf.

### Schritt 2: Die Observation, Feld für Feld

So sieht ein gültiges Ergebnis aus (hier umgebrochen; das Gerät sendet es ohne Leerzeichen):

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
| `identifier` | eindeutige Kennung dieser Messung: Device-ID + Messende in UTC | Abschnitt „Idempotenz“ unten |
| `status` `final` | das Ergebnis ist abgeschlossen | [hl7_fhir_r4_observation_2019](../quellen.md#hl7_fhir_r4_observation_2019) |
| `category` `vital-signs` | ein Vitalparameter | [hl7_fhir_r4_vitalsigns_2019](../quellen.md#hl7_fhir_r4_vitalsigns_2019) |
| `code` LOINC `8867-4` | „Herzfrequenz“ im Codesystem LOINC; jeder Empfänger weiß ohne Absprache, was gemessen wurde | [loinc_8867_official](../quellen.md#loinc_8867_official) |
| `effectiveDateTime` | Zeitpunkt des Messendes, UTC, Millisekunden, `Z` = UTC | [hl7_fhir_r4_observation_2019](../quellen.md#hl7_fhir_r4_observation_2019) |
| `device` | Verweis auf die angemeldete Device-Ressource | [hl7_fhir_r4_device_2019](../quellen.md#hl7_fhir_r4_device_2019) |
| `valueQuantity` | Zahl mit Einheit; UCUM-Code `/min` = „pro Minute“, eine Nachkommastelle | [hl7_fhir_r4_vitalsigns_2019](../quellen.md#hl7_fhir_r4_vitalsigns_2019) |

**Ungültiges Ergebnis.** Ist die Messung ungültig (REQ-08), fehlt `valueQuantity`. An seiner Stelle steht

```json
"dataAbsentReason":{"coding":[{"system":"http://terminology.hl7.org/CodeSystem/data-absent-reason","code":"error"}]}
```

Das Codesystem für fehlende Werte ([hl7_fhir_r4_data_absent_reason_2019](../quellen.md#hl7_fhir_r4_data_absent_reason_2019))
bietet den Code `error`; die Firmware wählt ihn für ein schlechtes Signal. Es gibt also nie eine Ersatzzahl
wie 0, die jemand für einen echten Wert halten könnte.

**Kein Patient.** Die Firmware sendet kein `subject` (Patientenverweis). Das Gerät kennt keinen Patienten und
speichert keinen. Das Vital-Signs-Profil von FHIR verlangt ein `subject`; weil die Firmware kein Profil
angibt (`meta.profile`), beansprucht sie diese Konformität nicht
([hl7_fhir_r4_vitalsigns_2019](../quellen.md#hl7_fhir_r4_vitalsigns_2019)).

> **Im Gerät:** `fhir_buildObservation` (L1_FHIR) schreibt das JSON in fester Feldreihenfolge. Die Zahl
> 72,5 kommt als Festkommawert 725 mit einer Nachkommastelle und wird als `725/10 "." 725%10` geschrieben,
> ganz ohne Gleitkomma-Formatierung. Das Datum rechnet `fhir_appendUtcTime` aus UTC-Sekunden mit reiner
> Ganzzahlarithmetik in ein Kalenderdatum um ([hinnant_date_algorithms_2021](../quellen.md#hinnant_date_algorithms_2021)).
> Passt das JSON nicht in den Puffer, entsteht nie ein halbes JSON, sondern eine leere Ausgabe mit `-ENOSPC`.

### Idempotenz: Die Geschichte von der verlorenen Quittung

**Idempotent** heißt: Eine Aktion zweimal auszuführen hat dieselbe Wirkung wie einmal. Warum das wichtig
ist, zeigt diese Geschichte.

Das Gerät schickt die Observation. Der Server legt sie an und antwortet 201. Doch die Antwort geht unterwegs
verloren, etwa weil das WLAN kurz aussetzt. Das Gerät weiß nur: keine Quittung. Es wiederholt. Ohne
Vorkehrung legt der Server eine **zweite**, identische Observation an; in der Akte stünde dieselbe Messung
doppelt.

Die Lösung ist das **bedingte Anlegen** (*conditional create*): Die Anfrage trägt die Kopfzeile
`If-None-Exist` mit einer Suchbedingung. Der Server sucht zuerst
([hl7_fhir_r4_conditional_create_2019](../quellen.md#hl7_fhir_r4_conditional_create_2019)):

| Treffer | Antwort des Servers | Bedeutung für das Gerät |
|---|---|---|
| keiner | legt an, **201 Created** | Quittung |
| genau einer | legt nichts an, **200 OK** | Quittung: die Messung ist schon da |
| mehrere | **412 Precondition Failed** | endgültiger Fehler |

```
 Gerät                                        Server
   │── POST Observation, If-None-Exist: K ───►│  sucht K: kein Treffer → legt Observation/7603 an
   │          ✗ ◄──────────────── 201 ────────│  Antwort geht verloren
   │   (keine Quittung, 2 s Pause)            │
   │── POST Observation, If-None-Exist: K ───►│  sucht K: genau ein Treffer → legt nichts an
   │◄────────────────────────────── 200 ──────│
   │   Quittung. Auf dem Server: genau eine Observation.
```

Damit das funktioniert, muss die Bedingung bei jeder Wiederholung **exakt gleich** sein. Die Kennung K ist
deshalb `<Device-ID>:<Messende UTC>`, z. B. `7:2026-12-07T10:15:30.123Z`, und wird zusammen mit dem
ganzen JSON beim ersten Versuch **eingefroren**: Jede Wiederholung sendet exakt dieselben Bytes. In der
Kopfzeile wird der Kennungswert prozentkodiert (Abschnitt 7.5); `:` wird zu `%3A`:

```
If-None-Exist: identifier=urn%3Astethoscope%3Ameasurement|7%3A2026-12-07T10%3A15%3A30.123Z
```

> **Im Gerät:** `communication_freezeObservation` baut Body und Bedingung einmal und setzt
> `communication_ObservationIsFrozen`. `fhir_buildObservationCondition` kodiert mit
> `fhir_appendPercentEncoded`: Buchstaben, Ziffern und `- . _ ~` bleiben, alles andere wird `%HH`. Die
> HTTP-Schicht lehnt eine leere Bedingung ab; ein unbedingtes POST ist damit unmöglich.

### Antworten einordnen

| Status | Einordnung | Folge |
|---|---|---|
| 201 oder 200 | Erfolg | Quittung; das Gerät liest die Observation nicht zurück |
| 500–599 außer 501 | Serverfehler | wiederholen |
| 412 | mehrere Treffer | endgültig |
| 501 | Server kann kein bedingtes Anlegen | endgültig |
| alles andere | abgewiesen | endgültig |

(`fhir_classifyStatus` in L1_FHIR.)

## 7.12 Das Zustellbudget: 10 s, 4 Versuche, 2 s Pause

Nach dem Stopp hat die Zustellung eine feste **Gesamtfrist von 10 s** (REQ-09, REQ-10). Die Versuche enden
1 s früher, damit Abbruch und Aufräumen noch in die Frist passen.

| Größe | Wert |
|---|---|
| Gesamtfrist | 10 s ab Stopp; Versuche enden bei 9 s |
| Versuche | höchstens 4 (1 + 3 Wiederholungen) |
| Pause nach einem Fehlversuch | 2 s, nur wenn danach noch mehr als 2 s bis zur 9-s-Marke bleiben |
| Verbindungsaufbau je Versuch | ≤ 3 s für SNTP + DNS + TCP + TLS (entfällt bei gehaltener Verbindung) |
| Senden und Quittung | ≤ 1 s |

*Zeitleiste A, langsame Fehler* (jeder Versuch läuft voll in seine Grenzen, z. B. weil der Server nicht antwortet):

```
 0 s           3 s        4 s           6 s                 9 s        10 s
 ├── Aufbau ────┼─ Quitt. ─┤─── Pause ───┼── Aufbau ─────────┤─ Reserve ─┤
 │        Versuch 1        │     2 s     │ Versuch 2 (≤ 3 s) │ Aufräumen │
```

Versuch 1 dauert 3 s Aufbau + 1 s Quittung = 4 s. Nach der Pause beginnt Versuch 2 bei 6 s; bis zur 9-s-Marke
bleiben nur 3 s. Braucht sein Aufbau die vollen 3 s, bleibt für das Senden keine Zeit mehr. Danach bleiben
auch keine 2 s für eine Pause: Schluss. **Nur zwei langsame Versuche passen.**

*Zeitleiste B, schnelle Fehler* (der Server antwortet sofort mit 503):

```
 0 s   2 s   4 s   6 s         9 s
 ├V1┤──┼V2┤──┼V3┤──┼V4┤ fertig  │
```

Hier reichen die 9 s für alle **vier** Versuche. Die „bis zu 3 Wiederholungen“ aus REQ-10 sind also eine
Obergrenze, die nur bei schnellen Fehlern erreicht wird.

Was wird wiederholt, was nicht?

| wiederholen | sofort aufgeben |
|---|---|
| Verbindungsabbruch, Zeitüberschreitung, fehlerhafte oder zu große Antwort, 5xx außer 501, Fehler bei SNTP, DNS oder TCP, noch keine Uhrzeit | jede gescheiterte Serverprüfung (Zertifikat, Name, Gültigkeit), fehlendes Serverprofil, Start während der Zustellung, 412, 501, jeder andere Status |

Eine gescheiterte Serverprüfung ist endgültig, weil sich ein falsches Zertifikat in 2 s nicht ändert.
Eine Ausnahme weicht davon im Code ab: Findet DNS zum Servernamen keinen IPv4-Eintrag, gibt die Firmware
sofort auf, statt zu wiederholen. Das ist ein bekannter Fehler (GitHub-Issue #131); die Tests halten ihn als
erwarteten Fehlschlag fest (Kapitel [8](08-pruefen-verstehen.md)).

> **Im Gerät:** `communication_retryDelivery` zählt die Versuche und prüft vor jeder Pause
> `sys_timepoint_timeout(deadline).ticks > gap.ticks`. `communication_attemptDelivery` begrenzt Aufbau und
> Quittung mit `communication_limitDeadline` auf 3 s bzw. 1 s, aber nie über die Frist hinaus. Ergebnis:
> zugestellt → `DELIVERY_RECEIVED` (dreimal blau); nie mit Zeit versehen → `SERVER_CONNECTION_FAILURE`;
> sonst `DELIVERY_FAILURE`. Gemessen: Am 2026-12-01 kam `Observation/7603` (86,7 /min, `Device/7505`) im
> ersten Versuch nach 554 ms mit HTTP 201 an (Firmware `f44852ca`, ein nicht gemergter Messzweig;
> [Messprotokoll](../../Development/system/testing/evidence/2026-12-01-target-bpm-timing-and-delivery.md)).

### Warum keine Warteschlange?

Man könnte gescheiterte Ergebnisse speichern und später nachsenden. Die Firmware tut das nicht. REQ-10 legt
fest: Ein endgültig gescheitertes Ergebnis wird verworfen und auch nach Wiederherstellung von WLAN oder
Server nicht nachgesendet. Die Architektur ergänzt, dass ein Ergebnis seine Identität behält und nie
automatisch einer anderen Untersuchung zugeordnet wird. Was daraus für die Bedienung folgt:

- Der Verlust ist sofort sichtbar (Fehlercode), statt still in einem Speicher zu liegen; die Untersuchende
  kann neu messen.
- Das Gerät speichert keine Messergebnisse, also liegen keine Gesundheitsdaten in seinem Flash.

## 7.13 Sicherheitsgrenzen

Die Maßnahmen oben schützen die Verbindung zum Server gut. Einige Grenzen bleiben und sollten offen genannt
werden:

| Grenze | was ein Angreifer könnte | wodurch sie begrenzt ist |
|---|---|---|
| Hotspot offen, Portal in Klartext-HTTP | in Funkreichweite das WLAN-Passwort mitlesen, während es eingegeben wird; Connect oder Cancel senden | nur 1 Client, Portal nur in den drei Fällen aus 7.6 offen, 5 min Inaktivität, Server nur an 192.168.4.1 |
| keine Authentifizierung im Portal | jeder verbundene Client darf Anfragen senden | 1 Client, begrenzte Puffer, Warteschlange und Timeouts |
| keine Geräte-Authentifizierung am Server | jeder im Netz könnte Observations schreiben, falls der Server das zulässt | Sache des Servers; kein Patientenbezug im Gerät |
| SNTP nicht authentifiziert | die Zeit verschieben, etwa um ein abgelaufenes Zertifikat gültig erscheinen zu lassen | Plausibilitätsprüfungen (Stratum, LI, 100 ms) mildern das nur |
| Serverprofil nur mit CRC, kein Secure Boot | wer flashen kann, kann Server und Zertifikat ändern | physischer Zugriff gilt als vertrauenswürdig |
| WLAN-Passwort unverschlüsselt im Flash | bei physischem Zugriff auslesen | Settings-Shell aus, keine Passwörter in Logs |

Eine Netzwerkangabe ist dabei besonders tückisch: Ein WLAN-Name ist **angreiferkontrolliert**, denn jeder
Nachbar-Access-Point kann einen beliebigen Namen ausstrahlen, etwa `<script>…`. Die Firmware maskiert Namen
deshalb für JSON (`"` und `\`, Steuerzeichen → `?`), und die Seite maskiert sie vor dem Einfügen in HTML.

## 7.14 Zusammenfassung

| Begriff | Bedeutung | Wert im Gerät |
|---|---|---|
| Station + Access Point | gleichzeitig Netz beitreten und Hotspot anbieten | ein Funkmodul, 2,4 GHz |
| Hotspot | `Stetho-` + 12 Hex-Ziffern, offen | 192.168.4.1/24, höchstens 1 Client |
| DHCP-Vorrat | Adressen für das Telefon | 192.168.4.10 … .13 |
| Portal | HTTP-Server im Gerät | 6 Pfade, Formular ≤ 320 Byte, 5 min Inaktivität |
| Speichern | erst nach Beitritt mit Adresse | 2 Versuche, sonst `WIFI_SETTINGS_SAVE_FAILURE` |
| Flash | Firmware, Settings (ZMS), Serverprofil | 0x0 / 0xE80000 / 0xF00000 |
| Serverprofil | URL, Keep-Alive, Zertifikat, CRC-32 | höchstens 8 465 Byte |
| SNTP | Uhrzeit vom Netz | Stratum 1–15, LI ≠ 3, Unsicherheit ≤ 100 ms |
| Zeitanker | UTC ↔ monotone Zeit | gültig 12,5 h = 0,9 s / 20 ppm |
| TLS | Vertraulichkeit, Integrität, Echtheit | nur 1.3, ein gepinntes Zertifikat, SAN exakt |
| FHIR Observation | Herzfrequenz als Datensatz | LOINC 8867-4, UCUM `/min`, sonst `dataAbsentReason` `error` |
| Bedingtes Anlegen | `If-None-Exist` mit fester Kennung | 201/200 = Quittung, 412 = Fehler |
| Zustellung | Frist und Versuche | 10 s, ≤ 4 Versuche, 2 s Pause, kein Nachsenden |

**Prüffragen zum Selbsttest**

1. Warum speichert das Gerät das WLAN-Passwort erst nach einem erfolgreichen Beitritt mit Adresse? *(Damit ein
   falsches Passwort nie einen funktionierenden alten Datensatz überschreibt.)*
2. Wie wird der Netzname `A&B` im Formular kodiert? *(`A%26B`)*
3. Woher kommen die 12,5 h? *((1 s − 100 ms) / 20 ppm = 45 000 s.)*
4. Was unterscheidet das Pinning des Geräts vom Vertrauensmodell eines Browsers? *(Das Gerät vertraut genau
   einem Zertifikat aus seinem Profil statt einer Liste von Zertifizierungsstellen.)*
5. Der Server antwortet bei jedem Versuch nach voller Wartezeit nicht. Wie viele Versuche passen in die
   Frist? *(Zwei: 0–4 s, Pause bis 6 s, 6–9 s.)*
