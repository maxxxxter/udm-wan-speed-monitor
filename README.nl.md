<p align="center"><a href="https://radler-labs.de"><img src="assets/readme-banner.png" alt="UDM WAN Speed Monitor 2.0 · Radler Labs" width="100%"></a></p>

# UDM WAN Speed Monitor

[![Download](https://img.shields.io/badge/Download-Nieuwste%20versie-3c88fd?style=for-the-badge&logo=windows&logoColor=white&labelColor=080f18)](https://github.com/maxxxxter/udm-wan-speed-monitor/releases/latest)
[![In de Microsoft Store](https://img.shields.io/badge/-Microsoft%20Store-3c88fd?style=for-the-badge&logo=microsoftstore&logoColor=white&labelColor=080f18)](https://apps.microsoft.com/detail/9NK6ZGQM899R)
[![Build](https://img.shields.io/github/actions/workflow/status/maxxxxter/udm-wan-speed-monitor/build.yml?style=for-the-badge&label=Build&labelColor=080f18)](https://github.com/maxxxxter/udm-wan-speed-monitor/actions/workflows/build.yml)
[![GPL-3.0](https://img.shields.io/badge/License-GPL--3.0-3a4c63?style=for-the-badge&labelColor=080f18)](LICENSE)

[Deutsch](README.md) · [English](README.en.md) · [Español](README.es.md) · [Français](README.fr.md) · [Italiano](README.it.md) · **Nederlands** · [Polski](README.pl.md) · [Português](README.pt.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [繁體中文](README.zh.md) · [Projectpagina](https://radler-labs.de)

Windows-desktopapp die live laat zien wat er over de internetlijnen van je UniFi Dream Machine gaat: download, upload en ping per WAN, welke lijn actief is, hoeveel van je abonnement je gebruikt, wie de grootverbruikers zijn en wanneer een lijn uitviel. Werkt met UDM, UDM Pro, UDM SE, UDM Pro Max, UCG en UXG. Gratis, open source, geen account, geen cloud.

![UDM WAN Speed Monitor 2.0](assets/screenshot-2.0-unifi.png)

## Downloaden

**[⬇ Nieuwste versie](https://github.com/maxxxxter/udm-wan-speed-monitor/releases/latest)** · **[In de Microsoft Store](https://apps.microsoft.com/detail/9NK6ZGQM899R)**

- **Installatie (MSI)**: installeert alleen voor jouw gebruiker, zonder beheerdersrechten, met item in het Startmenu en nette verwijdering.
- **Portable (ZIP)**: uitpakken en starten. Instellingen en geschiedenis blijven in de map "Daten" naast de EXE, ideaal voor een USB-stick.
- **Losse EXE**: alleen het programma, voor scripts en de ingebouwde updater.

De bestanden zijn nog niet ondertekend, daarom kan Windows SmartScreen bij de eerste start waarschuwen: klik op "Meer informatie" en dan "Toch uitvoeren". Elk bestand is te controleren met `SHA256SUMS.txt`.

## Functies

- **Live**: download, upload en ping voor zoveel WAN’s als je wilt via de event-stream van de UDM, met periodiek opvragen als terugval. Status actief, reserve en offline per lijn.
- **Grootverbruikers**: elke rij vult zich met zijn aandeel in het verkeer, wordt boven 50 % rood met een bliksem, vlammen voor de top 3. Het hoekje rechtsonder klapt drie extra apparaten uit.
- **Eerlijke snelheidstest**: verkeer van andere apparaten tijdens de test wordt eraf getrokken. Geplande tests wachten op een rustige lijn. Optioneel en experimenteel: een UniFi-regel remt andere apparaten kort af.
- **Bufferbloat, jitter, verlies**: cijfer A+ tot F bij elke test, Smart Queues-adviseur met voor/na-vergelijking en live congestiewaarschuwing met oorzaak.
- **Storingen en alarmen**: Windows-meldingen bij storing, omschakeling, nieuw publiek IP-adres of trage lijn. Optioneel via webhook (ntfy, Discord, Home Assistant) met test in één klik.
- **Rapporten**: abonnementsrapport volgens de criteria van de Duitse toezichthouder, weekrapport, beschikbaarheid in %, heatmap per tijdstip, maandvolume met limiet.
- **Thema’s**: UniFi (standaard), metallic Silberpfeil, Neon, Grafiet, Licht, Hoog contrast, Terminal, Hacker, Radler Labs. Maak, importeer en deel je eigen thema’s in de editor.
- **Meerdere routers en reserverouter**: hoofdrouter plus tot 4 andere in één venster. Elke router draait parallel of als reserverouter die meldt wanneer hij het overneemt, en is uit te schakelen zonder hem te verwijderen.
- **Open slot**: een klein slotje verschijnt als een apparaat veel onversleuteld verkeer (HTTP, FTP, Telnet, mail zonder TLS) naar internet stuurt. De app ziet nooit inhoud, alleen wat de verkeersherkenning van de UDM meldt.
- **Meer**: tot 4 routers, aanmelden met API-sleutel of alleen-lezen account, MQTT met Home Assistant-discovery, Prometheus-endpoint, speld, taakbalkweergave, minivenster, DNS-check, resultaatkaart, energiebesparing, automatische updates, 11 talen, portable modus, demomodus (`--demo`).

![Mini · simple · standard · full](assets/readme-modes.png)

![Grootverbruikers uitgeklapt](assets/screenshot-2.0-grossverbraucher.png)

![Thema Silberpfeil](assets/screenshot-2.0-silberpfeil.png)

![Bufferbloat-adviseur](assets/screenshot-2.0-ratgeber.png)

![Open slot met uitleg](assets/screenshot-2.0-schloss.png)

![Hacker-thema met optionele tekenregen](assets/screenshot-2.0-hacker.png)

## Installatie

1. Maak in UniFi Network onder *Instellingen › Control Plane › Integraties* een **API-sleutel** aan, of onder *Beheerders en gebruikers* een **lokaal** account met de rol **Alleen bekijken** en zonder 2FA.
2. Start de app en vul onder *Instellingen › Verbinding* het router-IP (bijv. `192.168.1.1`) en de sleutel of gebruiker en wachtwoord in.
3. Klik op **Verbinding testen** en dan **Opslaan**.

Wachtwoord en API-sleutel zijn versleuteld met Windows DPAPI en alleen op jouw pc leesbaar. De app verandert niets aan je router.

## Privacy

- Alle meetwaarden blijven in een SQLite-bestand op je pc. Geen account, geen cloud, geen telemetrie.
- Alleen de ping naar het gekozen doel en de updatecontrole bij GitHub (uit te zetten) gaan het internet op.
- Webhook, MQTT, Prometheus en DNS-check werken alleen als je ze zelf aanzet.
- Diagnose- en instellingenexports bevatten nooit je wachtwoord of API-sleutel.
- Updates worden pas na jouw bevestiging gedownload en met checksums gecontroleerd.

## Vertalingen

Elke taal is één JSON-bestand in [`wanmonitor/locales/`](wanmonitor/locales/). De sleutel is de Duitse brontekst, de waarde de vertaling; laat plaatshouders zoals `{name}` staan. Zet je eigen bestand in de gegevensmap van de app onder `locales/` en het verschijnt in de taalkeuze. Nieuwe talen zijn welkom als pull request; `python -m pytest tests/test_i18n.py` controleert of ze compleet zijn.

## Starten vanuit de broncode

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m wanmonitor           # of: python app.py
python -m wanmonitor --demo    # voorbeeldgegevens, geen router nodig
python -m pytest               # tests uitvoeren
```

Release-EXE: `build_release.ps1`, MSI: `build_msi.ps1`. Een git-tag `v2.0.10` bouwt de EXE in GitHub Actions en publiceert hem met checksums.

## Download controleren

Vergelijk de SHA256-checksum van je bestand met `SHA256SUMS.txt` uit de release:

```powershell
Get-FileHash .\udm-wan-speed-monitor-2.0.10.exe -Algorithm SHA256
```

## Zusterproject

[NightmareCatcher](https://github.com/maxxxxter/NightmareCatcher) zoekt lag in je hele thuisnetwerk uit, met agents op meerdere pc’s en een dashboard in de browser. De Speed Monitor is het venster dat altijd open staat; NightmareCatcher is het gereedschap om de oorzaak te vinden.

## Licentie

**GPL-3.0-or-later**, © [Radler Labs](https://radler-labs.de) (Marc Radler). Door de community, voor de community: je mag de app vrij gebruiken, aanpassen, forken en delen. Verspreid je een eigen versie, dan moet je ook die broncode onder de GPL publiceren en de auteur vermelden. Versies tot en met 1.x zijn onder CC BY 4.0 uitgebracht en blijven dat. Geen officieel product van Ubiquiti.

---

<p align="center"><sub><a href="https://radler-labs.de">~/radler-labs</a> · // originals come in blue. copies come in green.</sub></p>

<!-- Looking for green? Hope springs eternal. 💙 -->
