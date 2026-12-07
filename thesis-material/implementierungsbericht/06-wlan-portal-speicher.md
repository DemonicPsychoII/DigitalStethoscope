# 6 WLAN, Einrichtungsportal und Speicher

[Zur Übersicht](README.md) · zurück: [5 Steuerung](05-steuerung-bedienung-fehler.md) · weiter: [7 Serverkommunikation](07-serverkommunikation-fhir-tls.md)

Code: [wifi.c](../../Development/system/coding/app/L1_services/L1_WIFI/wifi.c) (Funkschritte),
[portal.c](../../Development/system/coding/app/L1_services/L1_PORTAL/portal.c) und
[portal.html](../../Development/system/coding/app/L1_services/L1_PORTAL/portal.html) (Seite),
[storage.c](../../Development/system/coding/app/L1_services/L1_STORAGE/storage.c) (Flash),
Ablaufsteuerung in [communication.c](../../Development/system/coding/app/L2_application/L2_COMMUNICATION/communication.c).
`L1_WIFI` macht nur einzelne Funkschritte; Versuchszahlen, Wartezeiten und Speichern liegen in
`L2_COMMUNICATION`.

## 6.1 Gleichzeitig Station und Hotspot

`CONFIG_WIFI_USAGE_MODE_STA_AP=y` lässt Station (Client) und SoftAP gleichzeitig laufen. Das Gerät kann
dadurch scannen und einem Netz beitreten, **während der Hotspot offen bleibt**, und die Einrichtungsseite
zeigt den Beitritt live. Der ESP32-S3 hat ein Funkmodul; der Hotspot folgt dem Kanal der Station
(`WIFI_CHANNEL_ANY`); laut Kommentar im Seitencode kann ein Kanalwechsel den Hotspot kurz trennen, die Seite zeigt dann „No answer from the device …“ und fragt weiter ab.

**Ereignisse** (`net_mgmt`): CONNECT_RESULT, DISCONNECT_RESULT, SCAN_RESULT, SCAN_DONE, IPV4_ADDR_ADD,
IPV4_ADDR_DEL, nur von der Station-Schnittstelle. Der Handler setzt Bits in einem `k_event`; die
`wifi_waitFor*`-Funktionen warten darauf.

**„Verbunden“ heißt assoziiert und adressiert.** CONNECTED wird erst gesetzt, wenn der Beitritt
erfolgreich ist **und** eine globale IPv4-Adresse (per DHCP) vorliegt (`wifi.c`, Z. 1432–1446, 1498–1510).
Fehlerursachen werden abgebildet: falsches Passwort → `-EACCES`, Netz nicht gefunden → `-ENOENT`,
Zeitüberschreitung → `-ETIMEDOUT`, sonst `-ECONNREFUSED`.

**Beitritt** (`wifi_connect`): erst `wifi_disconnect()`, weil Treiberereignisse keine Auftragskennung
tragen und alte Ereignisse vorher abgearbeitet sein müssen; Sicherheit `NONE` bei leerem Passwort, sonst
`PSK`; nur 2,4 GHz; Management-Frame-Protection optional. Beim Trennen entfernt die Firmware zusätzlich
alle globalen IPv4-Adressen, weil der Zephyr-DHCP-Client eine Adresse behalten kann.

**Scan:** Netze ohne Namen und Sicherheitsarten außer offen/PSK (Enterprise, WEP, SAE) werden verworfen;
Duplikate behalten das stärkere Signal; höchstens 16 Einträge, bei vollem Speicher ersetzt ein stärkeres
Netz das schwächste. Der ESP32-Treiber kann einen Scan nicht abbrechen; die Firmware verwirft dann nur
seine Ergebnisse und wartet ≤ 1 s auf SCAN_DONE.

## 6.2 Hotspot

| Merkmal | Wert | Code |
|---|---|---|
| SSID | `Stetho-` + 12 Hex-Ziffern der Werks-MAC, z. B. `Stetho-7CDFA10B2C3D` | `wifi.c`, Z. 761 |
| Sicherheit | offen, ohne Passwort | Z. 766 |
| Adresse | 192.168.4.1/24 fest | `wifi.h`, Z. 38 |
| DHCP-Server | Pool ab 192.168.4.10, 4 Adressen (Zephyr-Standard `CONFIG_NET_DHCPV4_SERVER_ADDR_COUNT`) | Z. 825–840 |
| Clients | **höchstens 1**: Der Zephyr-Treiber setzt 5 fest; die Firmware liest die Konfiguration nach dem Einschalten mit `esp_wifi_get_config`, setzt `max_connection = 1` und schreibt sie zurück | Z. 775–794 |

**Geräteidentität:** `"stetho-"` + `%02X` × 6 der Werks-MAC aus dem eFuse (`esp_efuse_mac_get_default`,
nicht die Laufzeit-MAC). Eine Multicast-MAC (niedrigstes Bit des ersten Bytes gesetzt) oder eine
Null-MAC wird abgewiesen; der ESP32-S3 speichert keine Prüfsumme der MAC, also bleibt nur die
Plausibilitätsprüfung. Dieselbe Kennung dient als FHIR-Device-Identifier (Kapitel [7](07-serverkommunikation-fhir-tls.md)).

DHCP-Server-Stopp und AP-Abschaltung blockieren in Zephyr bzw. im ESP-Treiber ohne Timeout; sie laufen
deshalb auf einer eigenen Work-Queue, und der Aufrufer wartet höchstens 1 s (P23).

## 6.3 Abläufe und Zeitgrenzen

**Beim Booten:** Datensatz `wifi/network` lesen und prüfen. Fehlt er oder ist er ungültig → Einrichtung
öffnet sich. Sonst bis zu **4 Beitrittsversuche** à ≤ 15 s mit 5 s Pause. Erfolg → TLS-Vorbereitung und
Registrierung (Kapitel 7). Misserfolg → `JOIN_FAILURE`; Einrichtung nur per 2-s-Druck.

**In Idle:** Verbindung alle 2 min prüfen. Verloren → 4 Versuche mit 5 s Pause; scheitern alle →
`RECONNECT_FAILURE` und die Einrichtung öffnet sich automatisch.

**Einrichtung** (2-s-Druck in Idle, kein gespeichertes Netz, oder erschöpftes Wiederverbinden):

1. **Erst scannen** (bis 4 Versuche à ≤ 10 s), damit die Liste bereitsteht, wenn sich das Telefon verbindet.
2. Hotspot → DHCP-Server → Portal starten. Jedes „läuft“-Bit wird **vor** dem Start gesetzt, damit auch ein
   halb gestarteter Dienst sicher gestoppt wird.
3. Seite bedienen. Inaktivitätsgrenze **5 min**; der Zeitgeber startet nach jeder bearbeiteten Anfrage neu
   (Statusabfragen zählen nicht).
4. Verbinden (ein Versuch ≤ 15 s). Erfolg → Speichern (bis 2 Versuche), Ergebnis 10 s auf der Seite.
   Misserfolg → Ursache anzeigen, automatisch neu scannen. Das Passwort wird in jedem Fall im RAM genullt.
5. Schließen: Abbruch/Inaktivität zeigen 2 s einen Hinweis; dann alles stoppen.

**Zugangsdaten werden erst gespeichert, wenn der Beitritt mit Adresse gelungen ist** (REQ-12). Scheitert
das Speichern zweimal → `WIFI_SETTINGS_SAVE_FAILURE`; die Verbindung bleibt, im Flash bleibt der alte
Datensatz.

| Konstante | Wert |
|---|---|
| Beitritt | 15 s, 4 Versuche (Boot/Verlust), 1 Versuch (Seite) |
| Scan | 10 s, 4 Versuche |
| Pause nach Fehlversuch | 5 s |
| Speichern | 2 Versuche |
| Inaktivität Einrichtung | 300 s |
| Verbindungsprüfung Idle | 120 s |
| Wartescheibe (Start erkennen) | 200 ms |
| Trennen, Scanabbruch, Dienststopp | je 1 s |

([communication.c](../../Development/system/coding/app/L2_application/L2_COMMUNICATION/communication.c), Z. 69–80.)

## 6.4 Einrichtungsportal

**Server:** Zephyr-HTTP-Server, nur HTTP/1.1, höchstens 8 Clients, 5 s Leerlauf-Timeout, Backlog 4,
**nur an 192.168.4.1:80 gebunden**: die Seite erscheint nie im Kliniknetz.

**Seite einbetten:** `portal.html` wird beim Bauen mit `generate_inc_file_for_target()` in eine Byteliste
umgewandelt und als `static const char portal_Page[]` eingebunden. Zephyrs `HTTP_RESOURCE_DEFINE()` legt
die Ressourcen in einen iterierbaren Linkerabschnitt, den `portal-sections.ld` deklariert und CMake mit
`zephyr_linker_sources(SECTIONS …)` einbindet.

| Pfad | Methode | Antwort |
|---|---|---|
| `/` | GET | Seite, `text/html` |
| `/status` | GET | JSON: `{"status","cause","address","networks":[{"name","password":bool}]}` |
| `/connect` | POST | 202 / 400 / 409 / 413 / 503 |
| `/rescan`, `/cancel`, `/activity` | POST | 202 / 409 / 503 |

**Eingabeprüfung `/connect`:**

- Format `network=<Name>&password=<Passwort>`, URL-kodiert (`+` = Leerzeichen, `%HH`).
- Puffer 320 Byte. Schlimmstfall: 8 + 32·3 + 10 + 64·3 = 306 Byte; länger → 413.
- Der erste Client, der Fragmente sendet, besitzt das Formular; ein zweiter bekommt 409.
- Dekodiertes NUL oder Überlauf → abgewiesen.
- `wifi_isValidNetwork`: Name 1–32 Byte; Passwort leer, oder 8–63 Byte, oder genau 64 Hex-Zeichen (roher PSK).
- Das Netz muss in der veröffentlichten Liste stehen, und ein Passwort muss genau dann kommen, wenn die
  Liste es verlangt; sonst 400.
- Formular und Warteschlangeneintrag werden nach Gebrauch mit `volatile`-Schreibzugriffen genullt, damit
  der Compiler das Löschen nicht wegoptimiert.

**JSON und HTML:** Namen werden für JSON escaped (`"`, `\`; Steuerzeichen → `?`), auf der Seite vor dem
Einfügen HTML-escaped. Eine SSID ist angreiferkontrolliert (jedes Nachbar-AP kann sie wählen).

**Anfragewarteschlange:** Ring aus 4 Einträgen. Angenommen wird nur im Zustand „Auswahl“ oder „Verbinden
fehlgeschlagen“; der Status wechselt **sofort** (Connect → connecting), damit die nächste Abfrage keinen
alten Zustand sieht. Während eines Beitritts (CONNECTING) und nach einem erfolgreichen Beitritt
lehnt das Portal Anfragen mit 409 ab, damit ein Abbruch weder den Beitritt noch das Speichern unterbricht;
nach einem gescheiterten Beitritt (CONNECT_FAILED) sind `/connect` und `/rescan` wieder möglich. Die Seite fragt `/status` jede Sekunde ab, immer nur
eine Anfrage gleichzeitig.

### Sicherheitsabwägung

| Eigenschaft | Folge | Gegenmaßnahme |
|---|---|---|
| offener Hotspot, Klartext-HTTP | WLAN-Passwort ist zwischen Telefon und Gerät mitlesbar | nur 1 Client, nur geöffnet ohne gespeichertes Netz, nach 2-s-Druck oder nach gescheitertem Wiederverbinden, 5 min Inaktivität, Server nur am AP |
| keine Authentifizierung, kein CSRF-Token, keine Origin-Prüfung | jeder verbundene Client darf Connect/Cancel senden | 1 Client; begrenzte Puffer, Queue (4), Clients (8), Timeouts |
| Passwort im Flash unverschlüsselt (`wifi/network`, 98 Byte roh) | physischer Zugriff liest es aus | Settings-Shell deaktiviert; keine Passwörter in Logs |

Diese Risiken sind im Projekt bewusst angenommen (Risikoakzeptanz unter `Development/system/planning/`);
für die Arbeit sollten sie als Grenzen benannt werden.

## 6.5 Persistenter Speicher

**Flash-Aufteilung** ([flash-layout.dtsi](../../Development/system/coding/app/boards/flash-layout.dtsi)):
Anwendung ab 0x0 (14 848 KiB), Settings ab 0xE80000 (192 KiB, ZMS), Serverprofil ab 0xF00000 (192 KiB,
schreibgeschützt). `BUILD_ASSERT`s prüfen, dass die Bereiche sich nicht überlappen und das Profil in die
16 MB passt.

**Settings auf ZMS** (Zephyr Memory Storage, ein Schlüssel-Wert-Speicher mit Hash-Index):

| Schlüssel | Inhalt | Format |
|---|---|---|
| `wifi/network` | Name (33 B) + Passwort (65 B) | 98 Byte roh, ohne Version, ohne CRC; beim Laden mit `wifi_isValidNetwork` geprüft |
| `fhir/device-registration` | Basis-URL, Gerätekennung, Server-Device-ID | 343 Byte versioniert (Kapitel 7) |

- `storage_read` lädt mit `settings_load_subtree_direct(name, …)` genau einen Schlüssel. Länge 0 →
  `-ENOENT`; **Länge ≠ erwartet → `-EINVAL`** („von einer anderen Firmwareversion mit anderem Layout
  gespeichert“). Die Größe ist die einzige Versionsprüfung des WLAN-Datensatzes.
- `storage_write` lehnt Größe 0 ab, weil ein Speichern mit Länge 0 den Datensatz löschen und trotzdem
  Erfolg melden würde.
- Die Geräteidentität wird bei jedem Start aus der eFuse-MAC abgeleitet; `fhir/device-registration` speichert eine Kopie nur für die Bindungsprüfung.
- Es gibt keinen Werksreset in der Firmware; ein externes Löschen der Settings-Partition entfernt WLAN und
  Registrierung.

**Serverprofil-Image** (P28, Format 1, Little-Endian; geschrieben vom PC-Werkzeug
[server_profile.py](../../Development/system/coding/tools/server-profile/server_profile.py), nur gelesen von der Firmware):

| Feld | Byte | Prüfung |
|---|---|---|
| Magic `STPV` | 4 | alles 0xFF → fehlt (`-ENOENT`); anderes → ungültig |
| Version | 1 | = 1 |
| URL-Länge | 2 | 1…256 |
| Basis-URL | n | |
| Server-Keep-Alive (s) | 4 | > 5 s |
| Zertifikatslänge | 2 | 1…8 192 |
| Zertifikat (PEM) | m | |
| CRC-32 (IEEE) | 4 | über alle vorigen Byte |

Maximal 4+1+2+256+4+2+8 192+4 = **8 465 Byte**. Danach: kein eingebettetes NUL (`strlen` = gespeicherte
Länge). Die CRC erkennt nur Beschädigung, sie ist keine Signatur. Wer das Gerät flashen kann, kann den
Server ändern (Vertrauensannahme physischer Zugriff).
