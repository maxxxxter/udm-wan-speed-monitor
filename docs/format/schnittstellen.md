# Schnittstellen nach außen

Dashboards, Automationen und Skripte der Nutzer hängen an diesen Namen. Eine neue Fassung **darf** Werte
ergänzen und **darf** vorhandene Namen, Einheiten und Bedeutungen nicht ändern. Fall: `exporters/three_wans`.

## Prometheus

`GET http://<pc>:<prometheus_port>/metrics`, Standard-Port 9877. Erreichbar nur über `127.0.0.1`, mit dem Schalter
„im LAN“ (`prometheus_lan`) auf allen Adressen. Andere Pfade liefern 404.

| Metrik | Labels | Einheit |
|---|---|---|
| `udm_wan_download_bps`, `udm_wan_upload_bps` | `wan`, `name` | bit/s |
| `udm_wan_latency_ms` | `wan`, `name` | ms, laut UDM |
| `udm_wan_up` | `wan`, `name` | 1 online, 0 offline, fehlt wenn unbekannt |
| `udm_wan_active` | `wan`, `name` | 1 trägt den Verkehr, 0 nicht, fehlt wenn unbekannt (bis 2.0.10: 0) |
| `udm_wan_stale` | `wan`, `name` | 1 = seit einer Weile keine frischen Werte vom Router, sonst 0 (ab 2.0.11) |
| `udm_wan_period_bytes` | `wan`, `name` | Byte im Abrechnungszeitraum |
| `udm_internet_rtt_ms`, `udm_internet_jitter_ms` | – | ms, eigener Ping |
| `udm_internet_loss_percent` | – | % |

- Alle Metriken sind `gauge`, mit `# HELP` und `# TYPE`. Eine Metrik ohne einen einzigen Wert fehlt ganz.
- `wan` ist die WAN-Nummer (z. B. `302`). In `name` werden `\` und `"` maskiert, Zeilenumbrüche werden zu
  Leerzeichen.
- Zahlen: ganze Werte mit Betrag unter 10¹⁵ ohne Komma (`912345678`), alle anderen in der kürzesten Form, die
  denselben double ergibt (`0.5`, `31.25`, `1000000000000000.0`, `1e+20`), also Pythons `repr(float)`.
  Bis 2.0.7 wurde auf 6 Stellen gerundet (`9.12346e+08`).
- Hat eine Leitung keine frischen Werte (`stale`), fehlen Raten, Ping, `udm_wan_up` und `udm_wan_active`, und
  `udm_wan_stale` ist 1. Bis 2.0.10 standen dort Raten 0 und `online` 0, was wie ein Ausfall aussah.
- Hat die UDM für eine Leitung, die Verkehr tragen kann, gar keine Rate geliefert, fehlen die Raten ebenso (statt 0).

## MQTT / Home Assistant

MQTT 3.1.1, Client-ID `udm-wan-<Rechnername>` (höchstens 23 Zeichen). Port 8883 bedeutet TLS, sonst nur mit
Schalter. Präfix Standard `udm_wan` (`/` am Rand entfernt).

| Thema | Inhalt | retain |
|---|---|---|
| `<prefix>/status` | `online`, als Last Will `offline` | ja |
| `<prefix>/state` | JSON, regulär höchstens alle 5 s | nein |
| `homeassistant/sensor/<node>/<key>/config` | Discovery | ja |

- Der Zustand geht höchstens alle 5 s raus (nach jeder Messung geprüft, dazwischen verworfen). Ohne diese Pause geht er
  sofort raus, wenn ein Router offline gemeldet wird (Anmelde- oder Zertifikatsfehler, gestoppte Verbindung).
- Hängt die Verbindung, zählt nur der neueste Zustand; ältere werden verworfen.
- Discovery geht für alle Leitungen raus, sobald eine Leitung zum ersten Mal auftaucht, und nach jeder neuen
  Verbindung zum Broker erneut für alle.
- Ohne Zustand schickt die App alle 30 s ein `PINGREQ`.

`<node>` ist das Präfix mit `_` statt `/`. Zustand:

```json
{"gateway": "UDM Pro Max",
 "quality": {"rtt_ms": 11.5, "jitter_ms": 0.8, "loss_pct": 0.0},
 "wan1": {"name": "…", "down_mbps": 912.4, "up_mbps": 486.1, "latency_ms": 9, "online": true,
          "active": true, "stale": false, "period_gb": 1234.0}}
```

`down_mbps`, `up_mbps` und `period_gb` sind auf 2 Nachkommastellen gerundet (Dezimal-Mega bzw. -Giga).
Bei `stale` oder fehlenden Raten sind `down_mbps`, `up_mbps`, `latency_ms`, `online` und `active` `null`
(bis 2.0.10: Raten 0, `online` und `active` false). Home Assistant zeigt dann „unbekannt“.
Discovery legt je Leitung `wan<n>_down`, `wan<n>_up`, `wan<n>_ping` an, dazu `loss` und `jitter`.
`unique_id` = `<node>_<key>`, Gerät `{"identifiers": [<node>], "manufacturer": "Radler Labs", …}`.

## Webhook

`POST` an die eingetragene `http(s)`-Adresse, Zeitlimit 8 s, `User-Agent: udm-wan-speed-monitor`.

- Enthält die Adresse `ntfy`: Text der Meldung als Body, Kopfzeilen `Title`, `Priority` (`high` bei Fehlern,
  sonst `default`) und `Tags: globe_with_meridians`.
- Sonst JSON: `{"title", "message", "wan", "level", "content", "source": "udm-wan-speed-monitor"}`. Dabei ist
  `content` = `**Titel**\nText` (für Discord), `level` ist `info`, `warning` oder `error`.

## CSV-Export

Menü „Verlauf exportieren“ (Fälle `history/day`, `history/dst_berlin`, Abfragen `export_samples_csv` und
`export_events_csv`). Für beide Dateien gilt:

- UTF-8 mit BOM, Trennzeichen `;`, Zeilenende `\r\n`, Felder mit `;`, `"` oder Zeilenumbruch in `"…"` mit
  verdoppeltem `"` (Pythons `csv`-Standard).
- Zeit als `JJJJ-MM-TT hh:mm:ss` in Ortszeit des PCs, Dezimalkomma, keine Tausendertrennung.

Messwerte: Kopf `Zeit;WAN;Download Mbit/s;Upload Mbit/s;Ping ms`, je Block eine Zeile, sortiert nach Zeit und dann
WAN. Raten in Mbit/s mit 3 Nachkommastellen, Ping mit 1, ein fehlender Ping bleibt leer.

Ereignisse: Kopf `Beginn;Ende;Dauer s;WAN;Art;Details`, alle Ereignisse, älteste zuerst. Ende und Dauer bleiben bei
offenen Ereignissen leer, Dauer in ganzen Sekunden (gerundet zur geraden Zahl bei ,5).

Die HTML-Berichte (Wochenbericht, Tarif-Bericht als Datei) sind Darstellung, nicht Vertrag. Ihre Rechenregeln
schon: Der Tarif-Check steht im Fall `logic/tarif_report`.

## Anzeigeformate

Raten (Fälle `logic/format_*`), Einheit aus `units`:

| `units` | Teiler | Stufen |
|---|---|---|
| `bits` | 1 | bit/s, kbit/s, Mbit/s, Gbit/s, Tbit/s (Schritt 1000) |
| `bps` | 1 | bps, kbps, Mbps, Gbps, Tbps (1000) |
| `mbit` | 10⁶ | nur Mbit/s |
| `gbit` | 10⁹ | nur Gbit/s |
| `bytes` | 8 | B/s, kB/s, MB/s, GB/s, TB/s (1000) |
| `mbyte` | 8·10⁶ | nur MB/s |
| `bytes_bin` | 8 | B/s, KiB/s, MiB/s, GiB/s, TiB/s (1024) |

Nachkommastellen: 0 ab 100, 1 ab 10, sonst 2. Fehlender Wert: `--`. Datenmengen: dezimal (B, kB, MB, GB, TB),
bei `bytes_bin` binär (KiB …). Eine Nachkommastelle unter 100, sonst keine. Dezimal- und Tausenderzeichen kommen
aus der Sprache ([sprachen.md](sprachen.md#zahlen)).

Weitere Regeln mit eigenen Fällen:

- `logic/bufferbloat`: Note aus dem Anstieg des Pings unter Last. Unter 5 ms A+, unter 30 A, unter 60 B,
  unter 200 C, unter 400 D, sonst F.
- `logic/period_start`: Stichtag 1 bis 28. Vom Stichtag bis zum Tag davor im Folgemonat.
- `logic/classify`: Anteil an der Referenz (Tarif oder aktuelle Leitung). Der Blitz erscheint ab 50 % Anteil,
  und nur wenn das Gerät zugleich mindestens `heavy_min_mbps` verbraucht. Die Flamme erscheint
  ab `heavy_share_pct` und `heavy_min_mbps`, groß auf Platz 1, sonst klein.
