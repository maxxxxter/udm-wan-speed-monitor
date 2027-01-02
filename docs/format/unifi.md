# UniFi: was gelesen wird

Die App liest fast nur. Zwei Dinge schreiben auf dem Router:

- der Speedtest der UDM, den die App auf Wunsch oder nach Plan startet (`POST …/cmd/devmgr` mit
  `{"cmd": "speedtest"}`, Stand über `{"cmd": "speedtest-status"}`),
- die experimentelle Speedtest-Bremse (eine vorhandene Traffic-Regel ein- und ausschalten).

Für die reine Anzeige reicht ein Nur-Anzeigen-Konto oder ein API-Schlüssel. Ob ein Nur-Anzeigen-Konto den
Speedtest starten darf, hängt von der UniFi-Version ab; schlägt es fehl, meldet die App das und misst nicht.

## Verbindung

- Adresse: immer `https://`, ein anderes Schema wird ersetzt. Umleitungen nur auf denselben HTTPS-Host.
- Zertifikat:
  - `pin` (Standard) merkt sich beim ersten Kontakt den SHA-256-Fingerabdruck und lehnt danach jeden anderen ab.
  - `ca` prüft Zertifikat und Hostnamen gegen die vertrauenswürdigen Zertifizierungsstellen des Systems.
  - `off` prüft nicht.
- Anmeldung mit Passwort: `POST /api/auth/login` mit `{"username", "password", "rememberMe": true}`. Danach
  Cookie und `X-CSRF-Token` (aus `X-Updated-CSRF-Token` bzw. `X-CSRF-Token` der Antworten). Bei 401 einmal neu
  anmelden. Die Antwortcodes 429 (zu viele Versuche) und 499 (2FA verlangt) bekommen eigene Meldungen.
- Mit API-Schlüssel: Kopfzeile `X-API-KEY`, keine Anmeldung.
- Antworten über 16 MiB werden verworfen.

## Klassische Endpunkte (Standard)

| Pfad | Zweck |
|---|---|
| `/proxy/network/api/s/<site>/stat/device` | Gateway mit `wan1`, `wan2`, … |
| `/proxy/network/api/s/<site>/stat/health` | Teilsystem `wan`: Rückfall für Raten, Ping, Anbieter |
| `/proxy/network/api/s/<site>/stat/sta` | Geräte für die Großverbraucher-Liste |
| `/proxy/network/api/s/<site>/stat/stadpi` (`{"type": "by_app"}`) | Verkehr nach App, für das offene Schloss |
| `/proxy/network/wss/s/<site>/events?clients=v2` | WebSocket, `device:sync`/`device:update` für Echtzeitwerte |
| `/proxy/network/api/s/<site>/cmd/devmgr` | Speedtest starten und abfragen (schreibt) |
| `/proxy/network/v2/api/site/<site>/aggregated-dashboard?historySeconds=86400` bzw. `604800` | Verlauf des Routers: 24 h in 5-Minuten-, 7 Tage in Stundenabschnitten (nur lesend, siehe unten) |
| `/proxy/network/v2/api/site/<site>/trafficrules` | nur Speedtest-Bremse (experimentell, schreibt) |

Lehnt der Router die klassischen Endpunkte für einen API-Schlüssel mit 401/403 ab, nutzt die App die offizielle
Integration-API (`/proxy/network/integration/v1/sites`, `…/devices`, `…/devices/<id>/statistics/latest`).
Dort gibt es nur das aktive Uplink als WAN 1.

## Auswertung

Weg 1, strukturiert (Fall `unifi/udm_pro_max`):

1. Gateway = erstes Objekt in `stat/device` mit `type` in `udm`, `ugw`, `uxg`, `ucg` und mindestens einem
   Schlüssel `wan<n>` mit Objekt-Wert. Sonst das erste Objekt mit einem solchen Schlüssel.
2. Leitungen = alle `wan<n>` des Gateways, außer mit `"enable": false`. Nummer = n.
3. Aktive Leitung:
   - `uplink.comment` ohne Leerzeichen, in Großbuchstaben, gleich `WAN` (für 1) bzw. `WAN<n>`; sonst
   - `uplink.name`/`uplink.ifname` gleich `ifname` der Leitung; sonst
   - die erste mit `is_uplink` oder `active` gleich `true`.
4. Raten in bit/s, erster passender Schlüssel:
   - Download: `rx_bytes-r`, `download_bps`, `xput_down`, `rx_rate`, `wan_rx_bps`, `throughput_down`
   - Upload: `tx_bytes-r`, `upload_bps`, `xput_up`, `tx_rate`, `wan_tx_bps`, `throughput_up`

   Umrechnung nach Schlüsselname: `…bytes-r` ×8, `…kbps` ×1000, `…mbps` und `xput…` ×10⁶, sonst unverändert. Keiner der Schlüssel oben endet heute auf `kbps`; die Regel gilt für künftige Namen.
   Text wie `"12 ms"` wird gelesen, negative Werte nicht. Fehlt bei der aktiven Leitung eine Rate in der
   Leitung selbst (eine 0 dort bleibt 0), kommt sie aus `uplink`, und erst wenn sie auch dort fehlt, aus
   `stat/health`. Eine 0 in `uplink` ist ein Messwert und bleibt 0 (Fall `unifi/zero_fallback`).
5. Online:
   - `last_wan_status[WAN…]`, dann `last_wan_interfaces[WAN…]`, dann `up` der Leitung.
   - Als online gelten Text `online`, `ok`, `up`, `connected`, `active`. Als offline gelten `offline`, `down`,
     `error`, `disconnected`, `unreachable`.
   - In Objekten zählen `alive`, `up`, `online`, `status`.
6. Ping in ms: `latency`, `latency_ms`, `latency_average`, `avg_latency`, `ping`, `ping_ms`, `rtt`, `rtt_ms`, bei
   Objekten `avg` bzw. `value`. Gesucht wird in der Leitung, dann in `uptime_stats[WAN…]`, bei der aktiven Leitung
   dann in `uplink` und `stat/health`. Ein Ping von 0 bleibt überall erhalten, auch in `uplink`;
   weitergesucht wird nur, wenn der Wert fehlt.
7. Anbieter: `geo_info[WAN…].isp_name`, dann `isp_name` der Leitung, bei der aktiven dann aus `stat/health`.

Weg 2, Heuristik aus 1.x (Fall `unifi/legacy_nested`): Findet Weg 1 nichts, werden alle Objekte in beliebiger
Tiefe nach Bezeichnungen wie `WAN2`, `Internet 2`, `uplink_2` durchsucht. Je Objekt wird das erste Feld dieser Reihenfolge
genommen, dessen Text passt: `wan_name`, `name`, `display_name`, `ifname`, `interface`, `port_name`, `network`,
`role`, `target`, `key`, `uplink`, `uplink_name`, `link_name`, `wan_role`, `type`, zuletzt der Schlüssel im
Elternobjekt. Zum Vergleich werden Kleinbuchstaben genommen und `_`, `-` und Leerzeichen entfernt; der Text muss
dann ganz `wan<n>`, `internet<n>` oder `uplink<n>` sein, mit n ≥ 1. Gezählt wird ein Objekt nur mit Rate oder
Ping. Durchsucht wird `stat/health` vor `stat/device`, Objekte vor ihren Kindern, Schlüssel und Listen in ihrer
Reihenfolge. Gibt es mehrere Treffer für dieselbe Nummer, gewinnt der mit der größeren Summe aus Download und
Upload; bei Gleichstand bleibt der erste. Hat der Gewinner keinen Ping, wird der Ping eines anderen Treffers
übernommen. Die Leitungen werden nach Nummer sortiert ausgegeben. Ganz zuletzt dient `stat/health` allein als
WAN 1 (Fall `unifi/health_only`).

Ergebnis je Leitung: `index`, `down_bps`, `up_bps`, `latency_ms` (oder null), `online` und `active` (je
true/false/null), `ip`, `isp`, `source` (`stat/device`, `heuristic`, `stat/health`, `integration`) und
`rates_known`. `rates_known` ist false, wenn beide Raten fehlen und die Leitung nicht sicher offline oder Reserve
ist; `down_bps`/`up_bps` sind dann nur Platzhalter 0 und zählen weder im Verlauf noch im Alarm (Fall
`unifi/no_rates`). Über die Integration-API (nur API-Schlüssel) ist `online` immer null: sie meldet keinen
Zustand der Leitung (bis 2.0.10 stand dort immer true).

Großverbraucher (Fall `unifi/clients`): Aus Sicht des Access Points ist `tx_bytes-r` der Download des Geräts und
`rx_bytes-r` der Upload (Rückfall `wired-…`), jeweils ×8. Name: `name`, `hostname`, `oui`, `mac`, sonst `?`,
höchstens 40 Zeichen. Sortiert nach Summe, absteigend.

## Verlauf des Routers (`aggregated-dashboard`)

Geprüft an einer UDM Pro Max mit UniFi OS 6.1.13 und Network 11.1.69. Die klassischen Berichte
(`stat/report/5minutes.gw`, `hourly.site` usw.) antworten dort mit leerem `data`, `stat/event`, `stat/alarm` und
`v2/…/wan/<id>/insights/*` mit 404. Ausgewertet werden (`wanmonitor/backfill.py`):

- `wan_activity.activity_by_network_group.<Gruppe>.history[]`: `timestamp` (ms, Beginn des Abschnitts),
  `avg_rx_rate_bps` (Download), `avg_tx_rate_bps` (Upload), `avg_latency_ms`, `avg_packet_loss_pct`. Die Raten
  sind trotz des Namens **Byte/s** (Mittel · Abschnittslänge = `summary.rx_bytes` bzw. `tx_bytes`); die App
  speichert sie ×8 als bit/s.
  Gruppe `WAN` = Leitung 1, `WAN2` = Leitung 2 usw.; andere Gruppen werden übergangen.
- `wan_history.wan_history_details[]` mit `network_group` und `health_history[]`: `timestamp` (ms) und der Merker
  `wan_downtime`. Die Merker `failover_wan_active` und `wan2_failover_active` werden noch nicht genutzt.

Abschnittslänge = Median der Abstände der Zeitstempel (Rückfall 300 s bzw. 3600 s). Zeitstempel über 10¹¹ gelten
als Millisekunden. Werte, die keine Zahl ≥ 0 sind, machen den Punkt ungültig (Rate) bzw. leer (Ping, Verlust).
Mit API-Schlüssel ohne Zugriff auf die klassischen Endpunkte gibt es keinen Verlauf des Routers.
