# UniFi: was gelesen wird

Die App liest nur. Mit Ausnahme der experimentellen Speedtest-Bremse (eine vorhandene Traffic-Regel ein- und
ausschalten) schreibt sie nichts auf dem Router. Ein Nur-Anzeigen-Konto oder ein API-Schlüssel reicht.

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
| `/proxy/network/v2/api/site/<site>/trafficrules` | nur Speedtest-Bremse (experimentell) |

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

   Umrechnung nach Schlüsselname: `…bytes-r` ×8, `…kbps` ×1000, `…mbps` und `xput…` ×10⁶, sonst unverändert.
   Text wie `"12 ms"` wird gelesen, negative Werte nicht. Fehlt bei der aktiven Leitung eine Rate, kommt sie aus
   `uplink`, dann aus `stat/health`.
5. Online:
   - `last_wan_status[WAN…]`, dann `last_wan_interfaces[WAN…]`, dann `up` der Leitung.
   - Als online gelten Text `online`, `ok`, `up`, `connected`, `active`. Als offline gelten `offline`, `down`,
     `error`, `disconnected`, `unreachable`.
   - In Objekten zählen `alive`, `up`, `online`, `status`.
6. Ping in ms: `latency`, `latency_ms`, `latency_average`, `avg_latency`, `ping`, `ping_ms`, `rtt`, `rtt_ms`, bei
   Objekten `avg` bzw. `value`. Gesucht wird in der Leitung, dann in `uptime_stats[WAN…]`, bei der aktiven Leitung
   dann in `uplink` und `stat/health`.
7. Anbieter: `geo_info[WAN…].isp_name`, dann `isp_name` der Leitung, bei der aktiven dann aus `stat/health`.

Weg 2, Heuristik aus 1.x (Fall `unifi/legacy_nested`): Findet Weg 1 nichts, werden alle Objekte in beliebiger
Tiefe nach Bezeichnungen wie `WAN2`, `Internet 2`, `uplink_2` durchsucht. Gewertet werden die Felder `wan_name`,
`name`, `display_name`, `ifname`, `interface` u. a., zuletzt der Schlüssel im Elternobjekt. Gibt es mehrere
Treffer, gewinnt der mit der größten Summe aus Download und Upload. Ganz zuletzt dient `stat/health` allein als
WAN 1 (Fall `unifi/health_only`).

Ergebnis je Leitung: `index`, `down_bps`, `up_bps`, `latency_ms` (oder null), `online` und `active` (je
true/false/null), `ip`, `isp`, `source` (`stat/device`, `heuristic`, `stat/health`, `integration`).

Großverbraucher (Fall `unifi/clients`): Aus Sicht des Access Points ist `tx_bytes-r` der Download des Geräts und
`rx_bytes-r` der Upload (Rückfall `wired-…`), jeweils ×8. Name: `name`, `hostname`, `oui`, `mac`, sonst `?`,
höchstens 40 Zeichen. Sortiert nach Summe, absteigend.
