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
| `udm_wan_active` | `wan`, `name` | 1 trägt den Verkehr |
| `udm_wan_period_bytes` | `wan`, `name` | Byte im Abrechnungszeitraum |
| `udm_internet_rtt_ms`, `udm_internet_jitter_ms` | – | ms, eigener Ping |
| `udm_internet_loss_percent` | – | % |

- Alle Metriken sind `gauge`, mit `# HELP` und `# TYPE`. Eine Metrik ohne einen einzigen Wert fehlt ganz.
- `wan` ist die WAN-Nummer (z. B. `302`). In `name` werden `\` und `"` maskiert, Zeilenumbrüche werden zu
  Leerzeichen.
- Zahlen: ganze Werte ohne Komma (`912345678`), sonst die kürzeste exakte Dezimalform (`0.5`, `31.25`).
  Bis 2.0.7 wurde auf 6 Stellen gerundet (`9.12346e+08`).
- Hat eine Leitung keine frischen Werte (`stale`), gelten Raten 0, Ping fehlt, `online` und `active` sind 0.

## MQTT / Home Assistant

MQTT 3.1.1, Client-ID `udm-wan-<Rechnername>` (höchstens 23 Zeichen). Port 8883 bedeutet TLS, sonst nur mit
Schalter. Präfix Standard `udm_wan` (`/` am Rand entfernt).

| Thema | Inhalt | retain |
|---|---|---|
| `<prefix>/status` | `online`, als Last Will `offline` | ja |
| `<prefix>/state` | JSON, höchstens alle 5 s | nein |
| `homeassistant/sensor/<node>/<key>/config` | Discovery, einmal je Leitung | ja |

`<node>` ist das Präfix mit `_` statt `/`. Zustand:

```json
{"gateway": "UDM Pro Max",
 "quality": {"rtt_ms": 11.5, "jitter_ms": 0.8, "loss_pct": 0.0},
 "wan1": {"name": "…", "down_mbps": 912.4, "up_mbps": 486.1, "latency_ms": 9, "online": true,
          "active": true, "stale": false, "period_gb": 1234.0}}
```

`down_mbps`, `up_mbps` und `period_gb` sind auf 2 Nachkommastellen gerundet (Dezimal-Mega bzw. -Giga).
Discovery legt je Leitung `wan<n>_down`, `wan<n>_up`, `wan<n>_ping` an, dazu `loss` und `jitter`.
`unique_id` = `<node>_<key>`, Gerät `{"identifiers": [<node>], "manufacturer": "Radler Labs", …}`.

## Webhook

`POST` an die eingetragene `http(s)`-Adresse, Zeitlimit 8 s, `User-Agent: udm-wan-speed-monitor`.

- Enthält die Adresse `ntfy`: Text der Meldung als Body, Kopfzeilen `Title`, `Priority` (`high` bei Fehlern,
  sonst `default`) und `Tags: globe_with_meridians`.
- Sonst JSON: `{"title", "message", "wan", "level", "content", "source": "udm-wan-speed-monitor"}`. Dabei ist
  `content` = `**Titel**\nText` (für Discord), `level` ist `info`, `warning` oder `error`.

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
- `logic/classify`: Anteil an der Referenz (Tarif oder aktuelle Leitung), Blitz ab 50 %. Die Flamme erscheint
  ab `heavy_share_pct` und `heavy_min_mbps`, groß auf Platz 1, sonst klein.
