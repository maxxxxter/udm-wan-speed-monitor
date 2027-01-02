# Einstellungen (`config.json`)

UTF-8-JSON, ein Objekt, mit Einrückung 2 geschrieben. Beim Lesen wird ein BOM toleriert. Geschrieben wird atomar:
zuerst `config.tmp`, dann ersetzt sie `config.json`.

## Lesen und Normalisieren

Jede Fassung **muss** beim Lesen genau so normalisieren (Fälle `settings/empty`, `settings/clamp_and_types`):

1. Ein BOM am Anfang wird toleriert (Fall `settings/load_bom`). Ist die Datei kein gültiges JSON oder kein Objekt (Fälle `settings/load_broken_json`, `settings/load_not_object`), gelten die Standardwerte, und die Datei wird als
   `config.json.broken-…` beiseitegelegt. War sie nur vorübergehend nicht lesbar (gesperrt), bleibt sie liegen.
   Sie wird erst vor dem nächsten Speichern gesichert.
2. Unbekannte Schlüssel fallen weg.
3. Ein Wert mit falschem Typ fällt auf den Standard zurück. `true`/`false` zählen nie als Zahl. Eine Zahl
   zählt nie als Wahrheitswert, und Text zählt nie als Zahl.
4. Zahlen werden in ihre Grenzen gesetzt und dann je nach Standardtyp zu `int` (abgeschnitten) oder `float`.
   `NaN` und `±Inf` gelten als falscher Typ.
5. Text mit fester Auswahl muss einer der erlaubten Werte sein, sonst gilt der Standard. `quality_target` muss
   ein Hostname oder eine IP-Adresse ohne führendes `-` sein und wird getrimmt.
6. Sonderfälle:
   - `visible_wans`: nur ganze Zahlen 1 bis 9999.
   - `known_devices`: nur Text, kleingeschrieben, auf 17 Zeichen gekürzt, höchstens 2000 Einträge.
   - `wan_names`: Schlüssel nur aus Ziffern, Wert getrimmt, höchstens 24 Zeichen.
   - `plans`: je Leitung ein Objekt mit den Zahlen `down`, `up`, `down_normal`, `down_min`, `up_normal`, `up_min`
     (Mbit/s, jeweils ≥ 0).
   - `volume_limits`: GB je Leitung, nur > 0, höchstens 1 000 000.
   - `routers`: siehe unten.
7. Migration aus 1.x: Gibt es `show_wan2`, aber kein `visible_wans`, gilt `[1, 2]` bzw. `[1]`.

## Alle Schlüssel

| Schlüssel | Typ | Standard | Grenzen / Werte |
|---|---|---|---|
| `host` | text | `""` |  |
| `username` | text | `""` |  |
| `password_encrypted` | text | `""` |  |
| `remember_password` | bool | `true` |  |
| `site` | text | `"default"` |  |
| `poll_seconds` | float | `2.0` | 1 bis 60 |
| `tls_mode` | text | `"pin"` | `pin`, `ca`, `off` |
| `tls_fingerprint` | text | `""` |  |
| `auth_mode` | text | `"password"` | `password`, `api_key` |
| `api_key_encrypted` | text | `""` |  |
| `realtime` | bool | `true` |  |
| `routers` | Liste | `[]` |  |
| `router_next_id` | int | `1` | 1 bis 100 |
| `language` | text | `"de"` |  |
| `theme` | text | `"UniFi"` |  |
| `theme_light` | text | `"Hell"` |  |
| `follow_windows_theme` | bool | `false` |  |
| `units` | text | `"bits"` | `bits`, `bps`, `mbit`, `gbit`, `bytes`, `mbyte`, `bytes_bin` |
| `chart_range` | text | `"5m"` | `5m`, `1h`, `24h`, `7d`, `30d` |
| `visible_wans` | Liste | `[]` |  |
| `wan_names` | Objekt | `{}` |  |
| `always_on_top` | bool | `false` |  |
| `start_minimized` | bool | `false` |  |
| `minimize_to_tray` | bool | `true` |  |
| `close_to_tray` | bool | `false` |  |
| `mini_window` | bool | `false` |  |
| `mini_desktop` | bool | `false` |  |
| `mini_x` | int | `-1` |  |
| `mini_y` | int | `-1` |  |
| `mini_width` | int | `0` | 0–10000, 0 = automatische Größe |
| `mini_height` | int | `0` | 0–10000, 0 = automatische Größe |
| `main_desktop` | bool | `false` | Hauptfenster hinter allen Fenstern am Desktop |
| `tray_values` | bool | `true` |  |
| `plans` | Objekt | `{}` |  |
| `volume_limits` | Objekt | `{}` |  |
| `billing_day` | int | `1` | 1 bis 28 |
| `alert_volume` | bool | `true` |  |
| `quality_enabled` | bool | `true` |  |
| `quality_target` | text | `"1.1.1.1"` |  |
| `quality_gateway_check` | bool | `true` | Verlorene Pings gegen die UDM im Heimnetz gegenprüfen |
| `alert_loss_enabled` | bool | `false` |  |
| `alert_loss_pct` | float | `2.0` | 0.1 bis 100 |
| `speedtest_every_hours` | int | `0` | 0 bis 24 |
| `brake_enabled` | bool | `false` |  |
| `brake_rule` | text | `"Speedtest-Bremse"` |  |
| `brake_active` | bool | `false` |  |
| `brake_active_rule` | text | `""` |  |
| `top_clients` | bool | `true` |  |
| `top_expanded` | bool | `false` |  |
| `heavy_share_pct` | float | `25.0` | 5 bis 100 |
| `heavy_min_mbps` | float | `10.0` | 0 bis 100000 |
| `plaintext_warn` | bool | `true` |  |
| `plaintext_min_mb` | float | `100.0` | 10 bis 100000 |
| `taskbar_widget` | bool | `false` |  |
| `taskbar_x` | int | `-1` |  |
| `taskbar_y` | int | `-1` |  |
| `prometheus_enabled` | bool | `false` |  |
| `prometheus_port` | int | `9877` | 1024 bis 65535 |
| `prometheus_lan` | bool | `false` |  |
| `mqtt_enabled` | bool | `false` |  |
| `mqtt_host` | text | `""` |  |
| `mqtt_port` | int | `1883` | 1 bis 65535 |
| `mqtt_username` | text | `""` |  |
| `mqtt_password_encrypted` | text | `""` |  |
| `mqtt_prefix` | text | `"udm_wan"` |  |
| `mqtt_tls` | bool | `false` |  |
| `call_light` | bool | `false` |  |
| `notify_new_devices` | bool | `false` |  |
| `known_devices` | Liste | `[]` |  |
| `failover_measure` | bool | `false` |  |
| `notify_ip_change` | bool | `true` |  |
| `weekly_report` | bool | `true` |  |
| `weekly_last` | float | `0.0` |  |
| `power_saver` | bool | `true` |  |
| `history_enabled` | bool | `true` |  |
| `history_days` | int | `30` | 1 bis 365 |
| `router_backfill` | bool | `true` | Lücken aus dem Verlauf des Routers füllen, siehe [Verlauf](verlauf.md) |
| `notify_offline` | bool | `true` |  |
| `notify_failover` | bool | `true` |  |
| `notify_recovered` | bool | `true` |  |
| `alert_low_enabled` | bool | `false` |  |
| `alert_low_mbps` | float | `100.0` | 0.1 bis 100000 |
| `alert_low_minutes` | int | `5` | 1 bis 240 |
| `alert_latency_enabled` | bool | `false` |  |
| `alert_latency_ms` | float | `80.0` | 1 bis 10000 |
| `alert_latency_minutes` | int | `2` | 1 bis 240 |
| `alert_cooldown_minutes` | int | `30` | 1 bis 1440 |
| `webhook_url` | text | `""` |  |
| `autostart` | bool | `false` |  |
| `check_updates` | bool | `true` |  |
| `skipped_version` | text | `""` |  |
| `window_width` | int | `1100` | 220 bis 10000 |
| `window_height` | int | `360` | 120 bis 10000 |
| `window_x` | int | `120` |  |
| `window_y` | int | `120` |  |

Leitungsbezogene Objekte (`wan_names`, `plans`, `volume_limits`) haben die WAN-Nummer als Text-Schlüssel, z. B. `"302"`.

## Weitere Router (`routers`, `router_next_id`)

Höchstens 4 Einträge. Einträge, die keine Objekte sind, zählen dabei nicht mit. Jeder Eintrag wird auf diese
Felder gebracht (Fall `settings/routers`):

| Feld | Standard | Regel |
|---|---|---|
| `id` | – | Kennung 1 bis 99, siehe unten |
| `name` | `""` | getrimmt, höchstens 24 Zeichen |
| `host`, `username`, `site`, `tls_fingerprint` | `""`, `""`, `"default"`, `""` | getrimmt, höchstens 200 Zeichen |
| `auth_mode` | `"password"` | `password` oder `api_key` |
| `tls_mode` | `"pin"` | `pin`, `ca` oder `off` |
| `role` | `"parallel"` | `parallel` oder `standby` (Ausfall-Router) |
| `enabled` | `"on"` | `on` oder `off` |
| `password_encrypted`, `api_key_encrypted` | `""` | unverändert |

Kennungen:

- Eine gültige, nicht doppelte Kennung bleibt. An ihr hängen die WAN-Nummern `id·100 + n` im Verlauf und in den
  leitungsbezogenen Einstellungen. Sie **darf sich nie ändern**, solange der Router eingetragen ist.
- Einträge ohne gültige Kennung bekommen die kleinste freie Kennung ≥ `router_next_id`. Gibt es keine, gilt die
  kleinste freie überhaupt. So erbt ein neuer Router keinen Verlauf eines gelöschten.
- Dateien aus 2.0.1 und älter haben kein `router_next_id`. Dort bekommt ein Eintrag seine Position (1, 2, …) als
  Kennung, wie damals (Fall `settings/legacy_1x`).
- Danach ist `router_next_id` = max(bisher, größte Kennung + 1), höchstens 100.

## Geheimnisse

Klartext-Passwörter und API-Schlüssel stehen **nie** in der Datei, nur in diesen Feldern:
`password_encrypted`, `api_key_encrypted`, `mqtt_password_encrypted` (und je Router `password_encrypted`,
`api_key_encrypted`).

- Unter Windows ist der Wert die Hex-Darstellung (Kleinbuchstaben) eines DPAPI-Blobs. Er entsteht mit
  `CryptProtectData`, Beschreibung `UDM WAN Speed Monitor` (wie in 1.x), Flag `CRYPTPROTECT_UI_FORBIDDEN`, ohne
  zusätzliche Entropie, für den angemeldeten Benutzer.
- `dev:` + Hex des UTF-8-Texts ist das unverschlüsselte Entwicklerformat außerhalb von Windows. Eine Fassung
  **darf** es lesen und **darf** es unter Windows nie schreiben.
- Lässt sich ein Wert nicht entschlüsseln (anderer Benutzer, anderer PC), gilt das Geheimnis als leer. Die App
  fragt neu.

## Export und Import

Export (Fall `settings/export`): die normalisierten Einstellungen plus `"udm_wan_speed_monitor_settings": 1`.
Ohne alle Geheimnisse, ohne `tls_fingerprint`, `webhook_url`, `brake_active` und `brake_active_rule`. Bei den
Routern bleiben nur die Felder der Tabelle oben, ohne Geheimnisse und Fingerabdruck.

Import (Fälle `settings/import_*`):

- Eine Datei ohne `udm_wan_speed_monitor_settings` wird abgelehnt.
- Geheimnisse und die vier ausgelassenen Felder aus der Datei werden ignoriert.
- Passwort, API-Schlüssel und Fingerabdruck bleiben nur, wenn Router-Adresse und Benutzer gleich sind. Zum
  Vergleich wird die Adresse getrimmt, ein Schrägstrich am Ende entfernt und ein beliebiges Schema durch `https://`
  ersetzt bzw. ergänzt. Danach zählt nur der Hostname ohne Rücksicht auf Groß- und Kleinschreibung, der Rest
  (Port, Pfad) muss exakt gleich sein.
  Das MQTT-Passwort bleibt nur bei gleichem Broker, Port, Benutzer und TLS-Schalter.
- `tls_mode` wird **nie** importiert: Ein Import darf die Zertifikatsprüfung nicht abschwächen.
- `routers` und `router_next_id` bleiben die des PCs. Leitungseinstellungen weiterer Router werden über
  (Adresse, Name, Site) auf die hiesigen Kennungen umgeschrieben, nur bei eindeutiger Zuordnung. Leitungen von
  Routern, die es hier nicht gibt, fallen weg. Hiesige Router ohne eindeutiges Gegenstück in der Datei behalten
  ihre bisherigen Leitungseinstellungen (Fall `settings/import_router_mapping`).
- `visible_wans` wird nur übernommen, wenn sich jede Nummer abbilden lässt und jeder hiesige Router ein Gegenstück
  hat; dann ohne Doppelte und aufsteigend sortiert (Fall `settings/import_router_mapping_full`). Sonst bleibt die
  Auswahl des PCs.
