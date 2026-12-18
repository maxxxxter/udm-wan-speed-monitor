# Einreichen im Partner Center: Klick-Anleitung

Für Marc. Erst starten, wenn PR 30 und PR 31 in main sind, die Website „live“ ist und Claude das finale Paket aus
main gemeldet hat. Werte in `Code` genau so übernehmen.

## 0. Vorab prüfen (Pflicht)

Partner Center › Apps und Spiele › UDM WAN Speed Monitor › Produktverwaltung › **Produktidentität**:

| Feld | muss lauten |
|---|---|
| Package/Identity/Name | `RadlerLabs.UDMWANSpeedMonitor` |
| Package/Identity/Publisher | `CN=D39AA920-2C85-49D9-92B7-887BA180A82A` |
| Package/Properties/PublisherDisplayName | `Marc Radler` |

Steht beim Anzeigenamen noch „Radler Labs“: **nicht einreichen**, Claude Bescheid geben (warten oder Paket anpassen).

## 1. Einreichung starten

Produktübersicht › **Einreichung starten** (Start your submission).

## 2. Preise und Verfügbarkeit (Pricing and availability)

- Märkte: **alle Märkte**
- Sichtbarkeit: **Öffentlich im Store**
- Preis: **Kostenlos** (Free), keine Testversion
- Veröffentlichung: **Sobald die Zertifizierung bestanden ist** (oder „Manuell“, wenn du den Moment selbst wählen willst)

## 3. Eigenschaften (Properties)

- Kategorie: **Hilfsprogramme und Tools** (Utilities & tools)
- Datenschutzrichtlinie: `https://radler-labs.de/datenschutz.html`
- Website: `https://radler-labs.de`
- Support-Kontakt: `https://github.com/maxxxxter/udm-wan-speed-monitor/issues`
- Systemanforderungen: nichts ankreuzen außer Tastatur und Maus „empfohlen“
- Produkterklärungen: „Diese App greift auf Inhalte Dritter zu …“ **nein**; alles andere leer lassen

## 4. Altersfreigabe (Age ratings, IARC-Fragebogen)

- Kategorie: **App** (kein Spiel)
- Alle Fragen zu Gewalt, Sex, Sprache, Drogen, Glücksspiel: **Nein**
- Austausch zwischen Nutzern / nutzergenerierte Inhalte: **Nein**
- Teilt die App den Standort: **Nein**
- Digitale Käufe: **Nein**
- Ergebnis sollte „ab 3 / PEGI 3 / USK 0“ sein.

## 5. Pakete (Packages)

- Datei: `udm-wan-speed-monitor-<version>.msix` aus dem GitHub-Release-Lauf (Claude nennt dir den genauen Link)
- Gerätefamilie: nur **Windows 10/11 Desktop**
- Partner Center prüft das Paket sofort. Grün = Name und Herausgeber passen.

## 6. Store-Einträge (Store listings)

- Sprachen hinzufügen: Deutsch, Englisch, Spanisch, Französisch, Italienisch, Niederländisch, Polnisch,
  Portugiesisch, Japanisch, Koreanisch, Chinesisch (traditionell).
- Am schnellsten: Store-Einträge › **Exportieren**, die CSV an Claude geben; Claude füllt sie mit
  `tools/store_listing.py` aus, du lädst sie über **Importieren** wieder hoch.
- Screenshots: 7 Bilder (1920 × 1080, ohne Text, für alle Sprachen gleich), Claude erzeugt sie mit `tools/store_screenshots.py` und legt dir den Ordner hin.

## 7. Einreichungsoptionen (Submission options)

- **Notes for certification**: englischen Block aus `docs/store/certification-notes.md` einfügen.
- Begründung für **runFullTrust**: nur den Absatz „Restricted capability runFullTrust“ daraus.

## 8. Absenden

**An den Store senden** (Submit to the Store). Die Zertifizierung dauert meist 1–3 Werktage. Fragen oder
Ablehnungsgründe von Microsoft einfach an Claude weitergeben.
