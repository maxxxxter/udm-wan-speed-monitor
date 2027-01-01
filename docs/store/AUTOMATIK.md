# Microsoft-Store-Updates

## Halbautomatik ohne Entra (für das Einzelkonto)

Das Store-Konto ist ein Einzelkonto ohne Entra-Mandanten. Dafür gibt es `tools/store_update.py`. Marc bestätigt zweimal:
vor der ersten Änderung durch Eintippen der Version und am Ende mit dem eigenen Klick auf „Submit for certification“.

1. In `docs/store/listing.json` die Neuigkeiten (`whats_new`) je Sprache aktualisieren, dann das Release bauen.
2. Im GitHub-Actions-Lauf des Tags das Artefakt `store-paket` herunterladen.
3. Einmalig `python -m pip install playwright` ausführen. Benutzt wird das vorhandene Microsoft Edge mit eigenem Profil.
4. `python tools/store_update.py store-paket.zip` starten und sich im Edge-Fenster selbst anmelden.
5. Plan lesen und die Version eintippen. Das Skript legt den Entwurf an, lädt das Paket hoch und trägt die Neuigkeiten ein.
6. Entwurf im Browser ansehen und selbst abschicken.

Bei laufender Zertifizierung oder offenem Entwurf stoppt das Skript, ohne etwas zu ändern. Nach einem Abbruch mittendrin den
Entwurf ansehen und mit `--weiter` fortsetzen. Bilder, Beschreibung, Preis und Altersfreigabe bleiben unverändert.
Die Anmeldung liegt in `%LOCALAPPDATA%\RadlerLabs\store-browser`. Den Ordner nicht weitergeben, zum Abmelden löschen.

Nicht gleichzeitig mit der folgenden Vollautomatik benutzen: `STORE_AUTO_SUBMIT` bleibt dafür ausgeschaltet.

## Vollautomatik über Entra (derzeit aus)

Der Job `store` in [Test und Build](../../.github/workflows/build.yml) reicht ein MSIX für
**UDM WAN Speed Monitor** (9NK6ZGQM899R) zur Zertifizierung ein. Die erste Store-Veröffentlichung
muss bereits vorliegen. Die letzte veröffentlichte Fassung liefert Texte, Neuigkeiten, Bilder,
Altersfreigabe und Preis. Änderungen daran separat im Partner Center einplanen.

## Gemeinsamer Ablauf für Marc, Claude und Codex

1. Vor dem Release die Freigabe für die konkrete Version einholen. Die Freigabe eines
   stabilen Release-Tags bei eingeschalteter Automatik umfasst auch das Store-Update.
   Keine parallelen Store-Entwürfe anlegen.
2. Version und Paketnamen wie gewohnt aktualisieren, Änderungen prüfen und in main übernehmen.
   Den freigegebenen Commit auf main mit einem neuen Tag `vX.Y.Z` veröffentlichen.
   Der normale Tag-Push löst den Workflow aus. Ein PR, ein Push auf main oder ein manueller
   Workflow-Start reicht kein Paket im Store ein. Alte Tags bleiben unverändert.
3. In GitHub Actions den Lauf für den Tag und den Job `store` prüfen. Ein grüner Build bei
   übersprungenem Store-Job bedeutet keine Einreichung. Nach erfolgreicher Übermittlung den
   [Zertifizierungsstatus](https://partner.microsoft.com/dashboard/products/9NK6ZGQM899R/overview)
   prüfen. Microsoft entscheidet über Freigabe und Veröffentlichung.
4. Bei einem Fehler zuerst den Status kontrollieren. Bei einer offenen Einreichung anhalten.
   Nach Fehlerbehebung nur den fehlgeschlagenen Store-Job erneut starten, sofern noch
   keine Einreichung für die Version besteht. Keine Tags verschieben oder Entwürfe löschen.

## Einmalige Einrichtung

- [Microsoft-Anleitung](https://learn.microsoft.com/windows/apps/publish/msstore-dev-cli/github-actions)
  beachten. Einen Entra-Mandanten (für das Einzelkonto gibt es bisher keinen) im Partner Center unter Kontoeinstellungen →
  Mandanten [zuordnen](https://learn.microsoft.com/windows/apps/publish/partner-center/associate-existing-azure-ad-tenant-with-partner-center-account).
  Laut Microsoft reicht für die Zuordnung die Managerrolle im Partner Center.
  Änderungen im Entra-Verzeichnis können zusätzliche Administratorrechte erfordern.
- Unter Benutzerverwaltung → Microsoft Entra-Anwendungen die dedizierte Anwendung
  `udm-wan-store-ci` mit der für die Submission API erforderlichen Managerrolle verknüpfen.
  Berechtigung vor der Vergabe prüfen. Keine persönlichen Anmeldedaten teilen.
- GitHub-Umgebung `store` auf Release-Tags `v*` beschränken. Nur vertrauenswürdige Personen
  dürfen solche Tags anlegen oder Workflows ändern. Umgebungs-Secrets
  `STORE_TENANT_ID`, `STORE_SELLER_ID`, `STORE_CLIENT_ID` und `STORE_CLIENT_SECRET`
  aus dem geschützten Tresor bereitstellen. Ablaufdatum des Schlüssels beachten.
- Repository-Variablen `STORE_PRODUCT_ID=9NK6ZGQM899R`, `MSIX_IDENTITY_NAME`,
  `MSIX_PUBLISHER` und `MSIX_PUBLISHER_DISPLAY_NAME` mit der Produktidentität abgleichen.
  Den Zugriff zunächst lesend mit der Store-API prüfen. Erst dann die Repository-Variable
  `STORE_AUTO_SUBMIT=true` setzen. Zum Pausieren auf `false` setzen.

## Sicherheitsprüfungen

Nach erfolgreichem Build prüft der Job die Abstammung von main, die SHA-256-Prüfsumme der
Microsoft Store CLI sowie Version, Name und Herausgeber des Pakets. Der Workflow führt
Store-Jobs nacheinander aus. Unmittelbar vor `msstore publish` prüft `msstore apps get`
die Produktidentität, die veröffentlichte Fassung und offene Einreichungen.
Bei vorhandenem oder unklarem Entwurfsstatus stoppt der Job. Zwischen Prüfung und Upload
darf niemand einen Entwurf anlegen, da die CLI diesen sonst verwerfen kann.
Lokaler Test ohne Zugangsdaten mit `pwsh -File tools/test_store_guard.ps1`.

Die CLI erhält das Client-Secret als Argument auf dem kurzlebigen GitHub-Runner.
Keine Diagnoseausgaben mit Anmeldedaten aktivieren. Bei einem CLI-Update Version,
Prüfsumme und JSON-Felder gemeinsam prüfen.
