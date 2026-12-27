<p align="center"><a href="https://radler-labs.de"><img src="assets/readme-banner.png" alt="UDM WAN Speed Monitor 2.0 · Radler Labs" width="100%"></a></p>

# UDM WAN Speed Monitor

[![Download](https://img.shields.io/badge/Download-Última%20versão-3c88fd?style=for-the-badge&logo=windows&logoColor=white&labelColor=080f18)](https://github.com/maxxxxter/udm-wan-speed-monitor/releases/latest)
[![Na Microsoft Store](https://img.shields.io/badge/-Microsoft%20Store-3c88fd?style=for-the-badge&logo=microsoftstore&logoColor=white&labelColor=080f18)](https://apps.microsoft.com/detail/9NK6ZGQM899R)
[![Build](https://img.shields.io/github/actions/workflow/status/maxxxxter/udm-wan-speed-monitor/build.yml?style=for-the-badge&label=Build&labelColor=080f18)](https://github.com/maxxxxter/udm-wan-speed-monitor/actions/workflows/build.yml)
[![GPL-3.0](https://img.shields.io/badge/License-GPL--3.0-3a4c63?style=for-the-badge&labelColor=080f18)](LICENSE)

[Deutsch](README.md) · [English](README.en.md) · [Español](README.es.md) · [Français](README.fr.md) · [Italiano](README.it.md) · [Nederlands](README.nl.md) · [Polski](README.pl.md) · **Português** · [日本語](README.ja.md) · [한국어](README.ko.md) · [繁體中文](README.zh.md) · [Página do projeto](https://radler-labs.de)

App de desktop para Windows que mostra ao vivo o que passa pelas linhas de internet da sua UniFi Dream Machine: download, upload e ping por WAN, qual linha está ativa, quanto do plano você usa, quem consome mais e quando uma linha caiu. Funciona com UDM, UDM Pro, UDM SE, UDM Pro Max, UCG e UXG. Grátis, código aberto, sem conta, sem nuvem.

![UDM WAN Speed Monitor 2.0](assets/screenshot-2.0-unifi.png)

## Download

**[⬇ Última versão](https://github.com/maxxxxter/udm-wan-speed-monitor/releases/latest)** · **[Na Microsoft Store](https://apps.microsoft.com/detail/9NK6ZGQM899R)**

- **Instalador (MSI)**: instala só para o teu utilizador, sem direitos de administrador, com entrada no menu Iniciar e desinstalação limpa.
- **Portátil (ZIP)**: descompactar e executar. Definições e histórico ficam na pasta "Daten" ao lado do EXE, ideal para uma pen USB.
- **EXE isolado**: só o programa, para scripts e para a atualização integrada.

Os ficheiros ainda não estão assinados, por isso o Windows SmartScreen pode avisar no primeiro arranque: clica em "Mais informações" e depois em "Executar mesmo assim". Cada ficheiro pode ser verificado com `SHA256SUMS.txt`.

## Funções

- **Ao vivo**: download, upload e ping para quantas WANs quiser via fluxo de eventos da UDM, com consulta periódica como reserva. Estado ativa, reserva e offline por linha.
- **Maiores consumidores**: cada linha se preenche com sua parte do tráfego, fica vermelha com um raio acima de 50 %, chamas para os 3 primeiros. O cantinho inferior direito mostra mais três dispositivos.
- **Teste de velocidade honesto**: o tráfego de outros dispositivos durante o teste é descontado. Testes agendados esperam a linha ficar tranquila. Opcional e experimental: uma regra do UniFi freia brevemente os outros dispositivos.
- **Bufferbloat, jitter, perda**: nota de A+ a F em cada teste, consultor de Smart Queues com comparação antes/depois e alerta de congestionamento ao vivo com a causa.
- **Quedas e alertas**: notificações do Windows em queda, troca de linha, novo IP público ou linha lenta. Opcional via webhook (ntfy, Discord, Home Assistant) com teste em um clique.
- **Relatórios**: relatório do plano pelos critérios do regulador alemão, relatório semanal, disponibilidade em %, mapa de calor por hora, volume mensal com limite.
- **Temas**: UniFi (padrão), Silberpfeil metálico, Neon, Grafite, Claro, Alto contraste, Terminal, Hacker, Radler Labs. Crie, importe e compartilhe os seus no editor.
- **Vários routers e router de reserva**: router principal e até mais 4 numa janela. Cada um corre em paralelo ou como router de reserva que avisa quando assume o tráfego, e pode ser desligado sem o apagar.
- **Cadeado aberto**: aparece um pequeno cadeado quando um dispositivo envia muito tráfego sem encriptação (HTTP, FTP, Telnet, e-mail sem TLS) para a internet. A app nunca vê conteúdos, só o que a identificação de tráfego da UDM indica.
- **Mais**: até 4 roteadores, login com chave de API ou conta somente leitura, MQTT com descoberta do Home Assistant, endpoint Prometheus, alfinete, indicador na barra de tarefas, mini janela, teste de DNS, cartão para compartilhar, economia de energia, atualizações automáticas, 11 idiomas, modo portátil, modo demo (`--demo`).

![Mini · simple · standard · full](assets/readme-modes.png)

![Maiores consumidores expandidos](assets/screenshot-2.0-grossverbraucher.png)

![Tema Silberpfeil](assets/screenshot-2.0-silberpfeil.png)

![Consultor de bufferbloat](assets/screenshot-2.0-ratgeber.png)

![Cadeado aberto com explicação](assets/screenshot-2.0-schloss.png)

![Tema Hacker com chuva de caracteres opcional](assets/screenshot-2.0-hacker.png)

## Configuração

1. No UniFi Network, em *Configurações › Control Plane › Integrações*, crie uma **chave de API**, ou em *Administradores e usuários* uma conta **local** com a função **Somente visualização** e sem 2FA.
2. Abra o app e informe o IP do roteador (ex.: `192.168.1.1`) e a chave ou usuário e senha em *Configurações › Conexão*.
3. Clique em **Testar conexão** e depois em **Salvar**.

Senha e chave de API são criptografadas com Windows DPAPI e só podem ser lidas no seu PC. O app não muda nada no seu roteador.

## Privacidade

- Todas as medições ficam em um arquivo SQLite no seu PC. Sem conta, sem nuvem, sem telemetria.
- Só o ping ao destino escolhido e a verificação de atualizações no GitHub (desativável) vão para a internet.
- Webhook, MQTT, Prometheus e teste de DNS só funcionam se você ativar.
- Exportações de diagnóstico e de configurações nunca contêm sua senha ou chave de API.
- As atualizações só são baixadas após sua confirmação e verificadas com os checksums.

## Traduções

Cada idioma é um arquivo JSON em [`wanmonitor/locales/`](wanmonitor/locales/). A chave é o texto original em alemão e o valor a tradução; mantenha marcadores como `{name}`. Coloque seu próprio arquivo na pasta de dados do app, em `locales/`, e ele aparece na lista de idiomas. Novos idiomas são bem-vindos como pull request; `python -m pytest tests/test_i18n.py` verifica se estão completos.

## Executar a partir do código

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m wanmonitor           # ou: python app.py
python -m wanmonitor --demo    # dados de exemplo, sem roteador
python -m pytest               # executar os testes
```

EXE de versão: `build_release.ps1`, MSI: `build_msi.ps1`. Uma tag git `v2.0.10` compila o EXE no GitHub Actions e o publica com checksums.

## Verificar o download

Compare o checksum SHA256 do seu arquivo com `SHA256SUMS.txt` da versão:

```powershell
Get-FileHash .\udm-wan-speed-monitor-2.0.10.exe -Algorithm SHA256
```

## Projeto irmão

[NightmareCatcher](https://github.com/maxxxxter/NightmareCatcher) investiga o lag em toda a rede de casa, com agentes em vários PCs e um painel no navegador. O Speed Monitor é a janela sempre aberta; o NightmareCatcher é a ferramenta para achar a causa.

## Licença

**GPL-3.0-or-later**, © [Radler Labs](https://radler-labs.de) (Marc Radler). Da comunidade, para a comunidade: você pode usar, modificar, fazer fork e compartilhar o app livremente. Se distribuir uma versão própria, precisa publicar também o código sob a GPL e citar o autor. As versões até 1.x foram publicadas sob CC BY 4.0 e continuam assim. Não é um produto oficial da Ubiquiti.

---

<p align="center"><sub><a href="https://radler-labs.de">~/radler-labs</a> · // originals come in blue. copies come in green.</sub></p>

<!-- Looking for green? Hope springs eternal. 💙 -->
