<p align="center"><a href="https://radler-labs.de"><img src="assets/readme-banner.png" alt="UDM WAN Speed Monitor 2.0 · Radler Labs" width="100%"></a></p>

# UDM WAN Speed Monitor

[![Download](https://img.shields.io/badge/Download-Ultima%20versione-3c88fd?style=for-the-badge&logo=windows&logoColor=white&labelColor=080f18)](https://github.com/maxxxxter/udm-wan-speed-monitor/releases/latest)
[![Su Microsoft Store](https://img.shields.io/badge/-Microsoft%20Store-3c88fd?style=for-the-badge&logo=microsoftstore&logoColor=white&labelColor=080f18)](https://apps.microsoft.com/detail/9NK6ZGQM899R)
[![Build](https://img.shields.io/github/actions/workflow/status/maxxxxter/udm-wan-speed-monitor/build.yml?style=for-the-badge&label=Build&labelColor=080f18)](https://github.com/maxxxxter/udm-wan-speed-monitor/actions/workflows/build.yml)
[![GPL-3.0](https://img.shields.io/badge/License-GPL--3.0-3a4c63?style=for-the-badge&labelColor=080f18)](LICENSE)

[Deutsch](README.md) · [English](README.en.md) · [Español](README.es.md) · [Français](README.fr.md) · **Italiano** · [Nederlands](README.nl.md) · [Polski](README.pl.md) · [Português](README.pt.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [繁體中文](README.zh.md) · [Pagina del progetto](https://radler-labs.de)

App desktop per Windows che mostra dal vivo cosa passa sulle linee internet della tua UniFi Dream Machine: download, upload e ping per WAN, quale linea è attiva, quanto usi della tua tariffa, chi consuma di più e quando una linea è caduta. Funziona con UDM, UDM Pro, UDM SE, UDM Pro Max, UCG e UXG. Gratuita, open source, senza account, senza cloud.

![UDM WAN Speed Monitor 2.0](assets/screenshot-2.0-unifi.png)

## Download

**[⬇ Ultima versione](https://github.com/maxxxxter/udm-wan-speed-monitor/releases/latest)** · **[Su Microsoft Store](https://apps.microsoft.com/detail/9NK6ZGQM899R)**

- **Installer (MSI)**: installa solo per il tuo utente, senza diritti di amministratore, con voce nel menu Start e disinstallazione pulita.
- **Portatile (ZIP)**: estrai e avvia. Impostazioni e cronologia restano nella cartella "Daten" accanto all’EXE, ideale per una chiavetta USB.
- **EXE singolo**: solo il programma, per script e per l’aggiornamento integrato.

I file non sono ancora firmati, quindi Windows SmartScreen può avvisare al primo avvio: fai clic su "Ulteriori informazioni" e poi su "Esegui comunque". Ogni file si verifica con `SHA256SUMS.txt`.

## Funzioni

- **Dal vivo**: download, upload e ping per qualsiasi numero di WAN tramite il flusso di eventi della UDM, con interrogazione periodica di riserva. Stato attiva, riserva e offline per linea.
- **Grandi consumatori**: ogni riga si riempie con la sua quota di traffico, diventa rossa con un fulmine sopra il 50 %, fiamme per i primi 3. Il piccolo angolo in basso a destra mostra altri tre dispositivi.
- **Speedtest onesto**: il traffico degli altri dispositivi durante il test viene sottratto. I test pianificati aspettano una linea tranquilla. Opzionale e sperimentale: una regola UniFi rallenta brevemente gli altri dispositivi.
- **Bufferbloat, jitter, perdita**: voto da A+ a F per ogni test, consulente Smart Queues con confronto prima/dopo e avviso di congestione dal vivo con la causa.
- **Interruzioni e avvisi**: notifiche di Windows per interruzione, failover, nuovo IP pubblico o linea lenta. Opzionale via webhook (ntfy, Discord, Home Assistant) con test a un clic.
- **Report**: report della tariffa secondo i criteri del regolatore tedesco, report settimanale, disponibilità in %, mappa di calore per ora del giorno, volume mensile con limite.
- **Temi**: UniFi (predefinito), Silberpfeil metallico, Neon, Grafite, Chiaro, Alto contrasto, Terminal, Hacker, Radler Labs. Crea, importa e condividi i tuoi nell’editor.
- **Più router e router di riserva**: router principale più fino a 4 altri in una finestra. Ognuno funziona in parallelo o come router di riserva che avvisa quando subentra, e si può disattivare senza eliminarlo.
- **Lucchetto aperto**: compare un piccolo lucchetto quando un dispositivo invia molto traffico non cifrato (HTTP, FTP, Telnet, posta senza TLS) verso internet. L’app non vede mai i contenuti, solo ciò che segnala l’identificazione del traffico della UDM.
- **Altro**: fino a 4 router, accesso con chiave API o account in sola lettura, MQTT con discovery di Home Assistant, endpoint Prometheus, puntina, indicatore nella barra delle applicazioni, mini finestra, test DNS, scheda da condividere, risparmio energetico, aggiornamenti automatici, 11 lingue, modalità portatile, modalità demo (`--demo`).

![Mini · simple · standard · full](assets/readme-modes.png)

![Grandi consumatori espansi](assets/screenshot-2.0-grossverbraucher.png)

![Tema Silberpfeil](assets/screenshot-2.0-silberpfeil.png)

![Consulente bufferbloat](assets/screenshot-2.0-ratgeber.png)

![Lucchetto aperto con spiegazione](assets/screenshot-2.0-schloss.png)

![Tema Hacker con pioggia di caratteri opzionale](assets/screenshot-2.0-hacker.png)

## Configurazione

1. In UniFi Network, in *Impostazioni › Control Plane › Integrazioni*, crea una **chiave API**, oppure in *Amministratori e utenti* un account **locale** con ruolo **Sola visualizzazione** e senza 2FA.
2. Avvia l’app e inserisci l’IP del router (es. `192.168.1.1`) e la chiave oppure utente e password in *Impostazioni › Connessione*.
3. Clicca **Prova connessione**, poi **Salva**.

Password e chiave API sono cifrate con Windows DPAPI e leggibili solo sul tuo PC. L’app non modifica nulla sul router.

## Privacy

- Tutte le misurazioni restano in un file SQLite sul tuo PC. Nessun account, nessun cloud, nessuna telemetria.
- Vanno su internet solo il ping verso la destinazione scelta e il controllo aggiornamenti su GitHub (disattivabile).
- Webhook, MQTT, Prometheus e test DNS funzionano solo se li attivi tu.
- Le esportazioni di diagnostica e impostazioni non contengono mai password o chiave API.
- Gli aggiornamenti vengono scaricati solo dopo la tua conferma e verificati con i checksum.

## Traduzioni

Ogni lingua è un file JSON in [`wanmonitor/locales/`](wanmonitor/locales/). La chiave è il testo originale tedesco, il valore la traduzione; mantieni i segnaposto come `{name}`. Metti il tuo file nella cartella dati dell’app, in `locales/`, e comparirà nell’elenco delle lingue. Le nuove lingue sono benvenute come pull request; `python -m pytest tests/test_i18n.py` verifica che siano complete.

## Avvio dal codice sorgente

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m wanmonitor           # oppure: python app.py
python -m wanmonitor --demo    # dati di esempio, senza router
python -m pytest               # eseguire i test
```

EXE di rilascio: `build_release.ps1`, MSI: `build_msi.ps1`. Un tag git `v2.0.10` compila l’EXE in GitHub Actions e lo pubblica con i checksum.

## Verificare il download

Confronta il checksum SHA256 del tuo file con `SHA256SUMS.txt` del rilascio:

```powershell
Get-FileHash .\udm-wan-speed-monitor-2.0.10.exe -Algorithm SHA256
```

## Progetto fratello

[NightmareCatcher](https://github.com/maxxxxter/NightmareCatcher) indaga il lag in tutta la rete di casa, con agenti su più PC e una dashboard nel browser. Lo Speed Monitor è la finestra sempre aperta; NightmareCatcher è lo strumento per trovare la causa.

## Licenza

**GPL-3.0-or-later**, © [Radler Labs](https://radler-labs.de) (Marc Radler). Dalla community, per la community: puoi usare, modificare, fare fork e condividere l’app liberamente. Se distribuisci una tua versione, devi pubblicarne anche il codice sotto GPL e citare l’autore. Le versioni fino alla 1.x sono state pubblicate sotto CC BY 4.0 e restano tali. Non è un prodotto ufficiale Ubiquiti.

---

<p align="center"><sub><a href="https://radler-labs.de">~/radler-labs</a> · // originals come in blue. copies come in green.</sub></p>

<!-- Looking for green? Hope springs eternal. 💙 -->
