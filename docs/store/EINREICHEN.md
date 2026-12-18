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

## 3. Eigenschaften (Properties)

- Kategorie: **Hilfsprogramme und Tools** (Utilities & tools)
- Frage „Greift dein Produkt auf personenbezogene Daten zu oder überträgt sie?“: **Ja** (Router-Zugangsdaten,
  Gerätenamen im Netz, alles nur lokal)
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
- Store-Einträge › **Exportieren**: die CSV auf maxx speichern und Claude Bescheid geben. Claude macht daraus auf
  maxx den Ordner `store-import` mit der ausgefüllten CSV und den 7 Screenshots (1920 × 1080, ohne Text, für alle
  Sprachen gleich):
  `python tools/store_listing.py export.csv store-import <store-bilder>` (Bilder aus dem CI-Artefakt
  „store-paket“, Ordner `store-bilder`, oder lokal `dist/store-bilder`). Im Ordner liegt nur diese eine CSV.
- Im Partner Center **Importieren › Ordner importieren** und den Ordner `store-import` wählen. Danach in jeder Sprache kurz nachsehen,
  ob Text und mindestens ein Screenshot da sind (Pflicht je Sprache).

## 7. Einreichungsoptionen (Submission options)

- **Notes for certification**: englischen Block aus `docs/store/certification-notes.md` einfügen.
- Begründung für **runFullTrust**: nur den Absatz „Restricted capability runFullTrust“ daraus.
- Veröffentlichung (Publishing hold options): **Sobald die Zertifizierung bestanden ist**. Wählst du „Manuell“,
  musst du nach der Zertifizierung in der Einreichung selbst auf **Jetzt veröffentlichen** klicken.

## 8. Absenden

**An den Store senden** (Submit to the Store). Die Zertifizierung dauert meist 1–3 Werktage. Fragen oder
Ablehnungsgründe von Microsoft einfach an Claude weitergeben.
