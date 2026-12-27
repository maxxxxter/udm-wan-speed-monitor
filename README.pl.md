<p align="center"><a href="https://radler-labs.de"><img src="assets/readme-banner.png" alt="UDM WAN Speed Monitor 2.0 · Radler Labs" width="100%"></a></p>

# UDM WAN Speed Monitor

[![Download](https://img.shields.io/badge/Download-Najnowsza%20wersja-3c88fd?style=for-the-badge&logo=windows&logoColor=white&labelColor=080f18)](https://github.com/maxxxxter/udm-wan-speed-monitor/releases/latest)
[![W Microsoft Store](https://img.shields.io/badge/-Microsoft%20Store-3c88fd?style=for-the-badge&logo=microsoftstore&logoColor=white&labelColor=080f18)](https://apps.microsoft.com/detail/9NK6ZGQM899R)
[![Build](https://img.shields.io/github/actions/workflow/status/maxxxxter/udm-wan-speed-monitor/build.yml?style=for-the-badge&label=Build&labelColor=080f18)](https://github.com/maxxxxter/udm-wan-speed-monitor/actions/workflows/build.yml)
[![GPL-3.0](https://img.shields.io/badge/License-GPL--3.0-3a4c63?style=for-the-badge&labelColor=080f18)](LICENSE)

[Deutsch](README.md) · [English](README.en.md) · [Español](README.es.md) · [Français](README.fr.md) · [Italiano](README.it.md) · [Nederlands](README.nl.md) · **Polski** · [Português](README.pt.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [繁體中文](README.zh.md) · [Strona projektu](https://radler-labs.de)

Aplikacja na Windows, która na żywo pokazuje, co płynie łączami internetowymi twojego UniFi Dream Machine: pobieranie, wysyłanie i ping dla każdego WAN, które łącze jest aktywne, ile taryfy wykorzystujesz, kto zużywa najwięcej i kiedy łącze padło. Działa z UDM, UDM Pro, UDM SE, UDM Pro Max, UCG i UXG. Za darmo, open source, bez konta, bez chmury.

![UDM WAN Speed Monitor 2.0](assets/screenshot-2.0-unifi.png)

## Pobieranie

**[⬇ Najnowsza wersja](https://github.com/maxxxxter/udm-wan-speed-monitor/releases/latest)** · **[W Microsoft Store](https://apps.microsoft.com/detail/9NK6ZGQM899R)**

- **Instalator (MSI)**: instaluje tylko dla twojego użytkownika, bez uprawnień administratora, z wpisem w menu Start i czystą deinstalacją.
- **Przenośna (ZIP)**: rozpakuj i uruchom. Ustawienia i historia zostają w folderze "Daten" obok EXE, idealne na pendrive.
- **Sam plik EXE**: sam program, do skryptów i wbudowanej aktualizacji.

Pliki nie są jeszcze podpisane, dlatego Windows SmartScreen może ostrzec przy pierwszym uruchomieniu: kliknij "Więcej informacji", a potem "Uruchom mimo to". Każdy plik można sprawdzić z `SHA256SUMS.txt`.

## Funkcje

- **Na żywo**: pobieranie, wysyłanie i ping dla dowolnej liczby WAN przez strumień zdarzeń UDM, z cyklicznym odpytywaniem jako zapasem. Stan aktywne, zapasowe i offline dla każdego łącza.
- **Najwięksi odbiorcy**: każdy wiersz wypełnia się swoim udziałem w ruchu, powyżej 50 % robi się czerwony z błyskawicą, płomienie dla pierwszej trójki. Mały róg w prawym dolnym rogu pokazuje trzy kolejne urządzenia.
- **Uczciwy test prędkości**: ruch innych urządzeń w trakcie testu jest odejmowany. Zaplanowane testy czekają na spokojne łącze. Opcjonalnie i eksperymentalnie: reguła UniFi krótko hamuje inne urządzenia.
- **Bufferbloat, jitter, utrata**: ocena od A+ do F przy każdym teście, doradca Smart Queues z porównaniem przed/po i ostrzeżenie o przeciążeniu na żywo z przyczyną.
- **Awarie i alarmy**: powiadomienia Windows przy awarii, przełączeniu, nowym publicznym IP lub wolnym łączu. Opcjonalnie przez webhook (ntfy, Discord, Home Assistant) z testem jednym kliknięciem.
- **Raporty**: raport taryfy według kryteriów niemieckiego regulatora, raport tygodniowy, dostępność w %, mapa cieplna według pory dnia, miesięczny wolumen z limitem.
- **Motywy**: UniFi (domyślny), metaliczny Silberpfeil, Neon, Grafit, Jasny, Wysoki kontrast, Terminal, Hacker, Radler Labs. Twórz, importuj i udostępniaj własne w edytorze.
- **Kilka routerów i router zapasowy**: router główny i do 4 kolejnych w jednym oknie. Każdy działa równolegle albo jako router zapasowy, który zgłasza przejęcie ruchu, i można go wyłączyć bez usuwania.
- **Otwarta kłódka**: mała kłódka pojawia się, gdy urządzenie wysyła dużo nieszyfrowanego ruchu (HTTP, FTP, Telnet, poczta bez TLS) do internetu. Aplikacja nigdy nie widzi treści, tylko to, co zgłasza rozpoznawanie ruchu UDM.
- **Więcej**: do 4 routerów, logowanie kluczem API lub kontem tylko do odczytu, MQTT z wykrywaniem Home Assistant, endpoint Prometheus, pinezka, wskaźnik na pasku zadań, mini okno, test DNS, karta wyniku, oszczędzanie energii, automatyczne aktualizacje, 11 języków, tryb przenośny, tryb demo (`--demo`).

![Mini · simple · standard · full](assets/readme-modes.png)

![Rozwinięta lista odbiorców](assets/screenshot-2.0-grossverbraucher.png)

![Motyw Silberpfeil](assets/screenshot-2.0-silberpfeil.png)

![Doradca bufferbloat](assets/screenshot-2.0-ratgeber.png)

![Otwarta kłódka z wyjaśnieniem](assets/screenshot-2.0-schloss.png)

![Motyw Hacker z opcjonalnym deszczem znaków](assets/screenshot-2.0-hacker.png)

## Konfiguracja

1. W UniFi Network w *Ustawienia › Control Plane › Integracje* utwórz **klucz API** albo w *Administratorzy i użytkownicy* **lokalne** konto z rolą **Tylko podgląd**, bez 2FA.
2. Uruchom aplikację i w *Ustawienia › Połączenie* wpisz IP routera (np. `192.168.1.1`) oraz klucz albo użytkownika i hasło.
3. Kliknij **Testuj połączenie**, a potem **Zapisz**.

Hasło i klucz API są szyfrowane przez Windows DPAPI i czytelne tylko na twoim komputerze. Aplikacja niczego nie zmienia w routerze.

## Prywatność

- Wszystkie pomiary zostają w pliku SQLite na twoim komputerze. Bez konta, bez chmury, bez telemetrii.
- Do internetu trafia tylko ping do wybranego celu i sprawdzanie aktualizacji na GitHub (można wyłączyć).
- Webhook, MQTT, Prometheus i test DNS działają tylko, gdy sam je włączysz.
- Eksport diagnostyki i ustawień nigdy nie zawiera hasła ani klucza API.
- Aktualizacje są pobierane dopiero po twoim potwierdzeniu i sprawdzane sumami kontrolnymi.

## Tłumaczenia

Każdy język to jeden plik JSON w [`wanmonitor/locales/`](wanmonitor/locales/). Kluczem jest niemiecki tekst źródłowy, wartością tłumaczenie; zachowaj symbole zastępcze jak `{name}`. Własny plik wrzuć do folderu danych aplikacji w `locales/`, a pojawi się na liście języków. Nowe języki mile widziane jako pull request; `python -m pytest tests/test_i18n.py` sprawdza kompletność.

## Uruchamianie z kodu źródłowego

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m wanmonitor           # lub: python app.py
python -m wanmonitor --demo    # przykładowe dane, bez routera
python -m pytest               # uruchom testy
```

EXE wydania: `build_release.ps1`, MSI: `build_msi.ps1`. Tag git `v2.0.10` buduje EXE w GitHub Actions i publikuje je z sumami kontrolnymi.

## Sprawdzanie pobranego pliku

Porównaj sumę SHA256 swojego pliku z `SHA256SUMS.txt` z wydania:

```powershell
Get-FileHash .\udm-wan-speed-monitor-2.0.10.exe -Algorithm SHA256
```

## Projekt siostrzany

[NightmareCatcher](https://github.com/maxxxxter/NightmareCatcher) bada lagi w całej sieci domowej, z agentami na kilku komputerach i panelem w przeglądarce. Speed Monitor to okno, które jest zawsze otwarte; NightmareCatcher to narzędzie do szukania przyczyny.

## Licencja

**GPL-3.0-or-later**, © [Radler Labs](https://radler-labs.de) (Marc Radler). Od społeczności, dla społeczności: możesz swobodnie używać, zmieniać, forkować i udostępniać aplikację. Jeśli rozpowszechniasz własną wersję, musisz też opublikować jej kod na licencji GPL i wymienić autora. Wersje do 1.x zostały wydane na CC BY 4.0 i tak pozostają. To nie jest oficjalny produkt Ubiquiti.

---

<p align="center"><sub><a href="https://radler-labs.de">~/radler-labs</a> · // originals come in blue. copies come in green.</sub></p>

<!-- Looking for green? Hope springs eternal. 💙 -->
