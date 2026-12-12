# Code-Signatur über die SignPath Foundation

Die SignPath Foundation signiert Open-Source-Programme kostenlos. Danach zeigt Windows beim
Start der EXE und des MSI-Installers „SignPath Foundation“ als Herausgeber statt „Unbekannter
Herausgeber“ (das Zertifikat gehört der Foundation), und SmartScreen warnt mit der Zeit seltener.

Alles, was im Repo vorbereitet werden kann, ist fertig:

| Was | Wo |
|---|---|
| Datenschutz-Hinweis (wird im MSI vor der Lizenz angezeigt) | `PRIVACY.md` |
| Code signing policy (Pflichtseite der Foundation) | `docs/signing/CODE_SIGNING_POLICY.md` |
| Artefakt-Konfiguration EXE | `docs/signing/artifact-configuration-exe.xml` |
| Artefakt-Konfiguration MSI | `docs/signing/artifact-configuration-msi.xml` |
| Signierschritte im Build | `.github/workflows/build.yml` (laufen erst, wenn Variable und Token unten gesetzt sind) |

## 1. Antrag stellen (nur Marc)

Formular: <https://signpath.org/apply>

Antworten zum Abtippen:

- **Project name:** UDM WAN Speed Monitor
- **Repository:** https://github.com/maxxxxter/udm-wan-speed-monitor
- **Homepage:** https://radler-labs.de/
- **License:** GPL-3.0-or-later
- **Description:** Windows desktop app that shows live download/upload rates, latency, jitter and
  packet loss of the WAN links of a UniFi Dream Machine. Read-only access (view-only account or
  API key), no telemetry. Releases are built by GitHub Actions from tagged commits on main.
- **What will be signed:** the application EXE (PyInstaller one-file) and the MSI installer (WiX).
  The Microsoft Store package (MSIX) is signed by Microsoft and is not submitted.
- **Build system:** GitHub Actions, workflow `.github/workflows/build.yml`, hosted runner windows-latest.
- **Team / roles:** Marc Radler (author, reviewer, approver). MFA is enabled on GitHub.
- **Code signing policy URL:**
  https://github.com/maxxxxter/udm-wan-speed-monitor/blob/main/docs/signing/CODE_SIGNING_POLICY.md
- **Privacy policy URL:**
  https://github.com/maxxxxter/udm-wan-speed-monitor/blob/main/PRIVACY.md

Bedingungen, die erfüllt sein müssen (sind es bereits):

- OSI-Lizenz (GPL-3.0), keine proprietären Bestandteile im Paket.
- Datenschutz-Hinweis vor der Installation (MSI-Lizenzdialog) und abschaltbare Verbindungen.
- Zwei-Faktor-Anmeldung bei GitHub für alle mit Schreibrechten.
- Jedes Release wird von Hand freigegeben.

## 2. Nach der Zusage in SignPath einrichten (nur Marc)

1. In SignPath das Projekt öffnen, das die Foundation angelegt hat. **Project slug** notieren.
2. Unter **Trusted Build Systems** „GitHub.com“ verbinden und die **SignPath GitHub App** für das
   Repo installieren.
3. Zwei **Artifact Configurations** anlegen:
   - Slug `exe`, Inhalt aus `docs/signing/artifact-configuration-exe.xml`
   - Slug `msi`, Inhalt aus `docs/signing/artifact-configuration-msi.xml`
4. **Signing policy** „release-signing“ prüfen: Freigabe durch Marc, Herkunft nur Branch `main`
   bzw. Tags `v*`. **Policy slug** notieren.
5. Einen **CI-Benutzer** anlegen und dessen **API-Token** kopieren.

## 3. In GitHub eintragen (nur Marc)

Repo › Settings › Secrets and variables › Actions:

- Secret `SIGNPATH_API_TOKEN` = API-Token aus Schritt 2.5
- Variable `SIGNPATH_ORGANIZATION_ID` = Organization ID (steht in SignPath oben rechts unter dem Profil)
- Variable `SIGNPATH_PROJECT_SLUG` = aus Schritt 2.1
- Variable `SIGNPATH_POLICY_SLUG` = aus Schritt 2.4

Ab dem nächsten Tag `v*` wartet der Build, bis du die Signatur in SignPath freigibst (E-Mail von
SignPath, ein Klick). EXE und MSI kommen signiert ins Release; die Prüfsummen werden erst danach
berechnet und mit dem Update-Schlüssel signiert.

## 4. Danach

- README und radler-labs.de verlinken die Code signing policy (Pflicht der Foundation, Text:
  „Free code signing provided by SignPath.io, certificate by SignPath Foundation“).
  Das ergänze ich nach der Zusage.
