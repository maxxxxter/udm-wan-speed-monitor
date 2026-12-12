# Mitmachen · Contributing

Von der Community, für die Community. Jeder Beitrag ist willkommen: Fehlermeldungen, Ideen, Übersetzungen, Themes und Code.
From the community, for the community. Bug reports, ideas, translations, themes and code are all welcome.

## Fehler und Ideen · Bugs and ideas

- **Fehler:** [Issue anlegen](https://github.com/maxxxxter/udm-wan-speed-monitor/issues/new/choose) mit der Vorlage „Fehler melden“. Hänge nach Möglichkeit den Diagnose-Export an (*Menü → Diagnose speichern*). Er enthält keine Passwörter und keine API-Schlüssel.
- **Ideen und Fragen:** gern in den [Discussions](https://github.com/maxxxxter/udm-wan-speed-monitor/discussions).
- **Sicherheitslücken:** bitte nie öffentlich, siehe [SECURITY.md](SECURITY.md).

## Übersetzen · Translating

Jede Sprache ist eine JSON-Datei in [`wanmonitor/locales/`](wanmonitor/locales/). Schlüssel ist der deutsche Text, Wert die Übersetzung. Platzhalter wie `{name}` bleiben stehen.
`python -m pytest tests/test_i18n.py` prüft, ob alles vollständig ist.

## Code

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt pytest
python -m pytest
python -m wanmonitor --demo
```

- Ein Pull Request pro Thema, mit kurzer Beschreibung, was und warum.
- Neue Funktionen brauchen einen Test. Alle Tests müssen grün sein (die CI prüft Windows und Linux).
- `unifi_core/` bleibt ohne Oberfläche und ohne Fremdpakete.
- Die App braucht nur Leserechte auf der UDM. Funktionen, die mehr Rechte verlangen, sind optional und ab Werk aus.
- Geheimnisse (Passwörter, Schlüssel, Webhook-Adressen) gehören nie in Logs, Exporte oder Tests.

Mit einem Beitrag stimmst du zu, dass er unter der [GPL-3.0-or-later](LICENSE) veröffentlicht wird.
By contributing you agree that your contribution is licensed under the [GPL-3.0-or-later](LICENSE).

## Umgang · Conduct

Sei freundlich und respektvoll, siehe [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
