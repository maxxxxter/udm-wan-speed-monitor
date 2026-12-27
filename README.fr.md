<p align="center"><a href="https://radler-labs.de"><img src="assets/readme-banner.png" alt="UDM WAN Speed Monitor 2.0 · Radler Labs" width="100%"></a></p>

# UDM WAN Speed Monitor

[![Download](https://img.shields.io/badge/Download-Dernière%20version-3c88fd?style=for-the-badge&logo=windows&logoColor=white&labelColor=080f18)](https://github.com/maxxxxter/udm-wan-speed-monitor/releases/latest)
[![Sur le Microsoft Store](https://img.shields.io/badge/-Microsoft%20Store-3c88fd?style=for-the-badge&logo=microsoftstore&logoColor=white&labelColor=080f18)](https://apps.microsoft.com/detail/9NK6ZGQM899R)
[![Build](https://img.shields.io/github/actions/workflow/status/maxxxxter/udm-wan-speed-monitor/build.yml?style=for-the-badge&label=Build&labelColor=080f18)](https://github.com/maxxxxter/udm-wan-speed-monitor/actions/workflows/build.yml)
[![GPL-3.0](https://img.shields.io/badge/License-GPL--3.0-3a4c63?style=for-the-badge&labelColor=080f18)](LICENSE)

[Deutsch](README.md) · [English](README.en.md) · [Español](README.es.md) · **Français** · [Italiano](README.it.md) · [Nederlands](README.nl.md) · [Polski](README.pl.md) · [Português](README.pt.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [繁體中文](README.zh.md) · [Page du projet](https://radler-labs.de)

Application de bureau Windows qui montre en direct ce qui passe sur les lignes internet de ton UniFi Dream Machine : débit descendant, montant et ping par WAN, ligne active, utilisation de l’abonnement, plus gros consommateurs et coupures. Fonctionne avec UDM, UDM Pro, UDM SE, UDM Pro Max, UCG et UXG. Gratuite, open source, sans compte, sans cloud.

![UDM WAN Speed Monitor 2.0](assets/screenshot-2.0-unifi.png)

## Téléchargement

**[⬇ Dernière version](https://github.com/maxxxxter/udm-wan-speed-monitor/releases/latest)** · **[Sur le Microsoft Store](https://apps.microsoft.com/detail/9NK6ZGQM899R)**

- **Installateur (MSI)**: installe pour ton utilisateur seulement, sans droits administrateur, avec entrée dans le menu Démarrer et désinstallation propre.
- **Portable (ZIP)**: décompresser et lancer. Réglages et historique restent dans le dossier « Daten » à côté de l’EXE, idéal pour une clé USB.
- **EXE seul**: le programme seul, pour les scripts et la mise à jour intégrée.

Les fichiers ne sont pas encore signés, Windows SmartScreen peut donc avertir au premier lancement : clique sur « Informations complémentaires » puis « Exécuter quand même ». Chaque fichier se vérifie avec `SHA256SUMS.txt`.

## Fonctions

- **En direct**: débit descendant, montant et ping pour autant de WAN que tu veux via le flux d’événements de l’UDM, avec interrogation périodique en secours. État active, secours et hors ligne par ligne.
- **Gros consommateurs**: chaque ligne se remplit selon sa part du trafic, devient rouge avec un éclair au-delà de 50 %, des flammes pour le top 3. Le petit coin en bas à droite affiche trois appareils de plus.
- **Test de débit honnête**: le trafic des autres appareils pendant le test est soustrait. Les tests planifiés attendent une ligne calme. Optionnel et expérimental : une règle UniFi freine brièvement les autres appareils.
- **Bufferbloat, gigue, pertes**: note de A+ à F à chaque test, conseiller Smart Queues avec comparaison avant/après et alerte de congestion en direct avec la cause.
- **Coupures et alertes**: notifications Windows en cas de coupure, basculement, nouvelle IP publique ou ligne lente. En option par webhook (ntfy, Discord, Home Assistant) avec test en un clic.
- **Rapports**: rapport d’abonnement selon les critères du régulateur allemand, rapport hebdomadaire, disponibilité en %, carte de chaleur par heure, volume mensuel avec limite.
- **Thèmes**: UniFi (par défaut), Silberpfeil métallique, Neon, Graphite, Clair, Contraste élevé, Terminal, Hacker, Radler Labs. Crée, importe et partage les tiens dans l’éditeur.
- **Plusieurs routeurs et routeur de secours**: routeur principal plus jusqu’à 4 autres dans une fenêtre. Chacun fonctionne en parallèle ou comme routeur de secours qui signale quand il prend le relais, et se désactive sans être supprimé.
- **Cadenas ouvert**: un petit cadenas apparaît quand un appareil envoie beaucoup de trafic non chiffré (HTTP, FTP, Telnet, mail sans TLS) vers internet. L’app ne voit jamais de contenu, seulement ce que signale l’identification du trafic de l’UDM.
- **Et plus**: jusqu’à 4 routeurs, connexion par clé API ou compte en lecture seule, MQTT avec découverte Home Assistant, point d’accès Prometheus, épingle, affichage dans la barre des tâches, mini fenêtre, test DNS, carte à partager, économie d’énergie, mises à jour automatiques, 11 langues, mode portable, mode démo (`--demo`).

![Mini · simple · standard · full](assets/readme-modes.png)

![Gros consommateurs dépliés](assets/screenshot-2.0-grossverbraucher.png)

![Thème Silberpfeil](assets/screenshot-2.0-silberpfeil.png)

![Conseiller bufferbloat](assets/screenshot-2.0-ratgeber.png)

![Cadenas ouvert avec explication](assets/screenshot-2.0-schloss.png)

![Thème Hacker avec pluie de caractères optionnelle](assets/screenshot-2.0-hacker.png)

## Installation

1. Dans UniFi Network, sous *Paramètres › Control Plane › Intégrations*, crée une **clé API**, ou sous *Administrateurs et utilisateurs* un compte **local** avec le rôle **Lecture seule**, sans 2FA.
2. Lance l’app et saisis l’IP du routeur (p. ex. `192.168.1.1`) et la clé ou l’utilisateur et le mot de passe sous *Paramètres › Connexion*.
3. Clique sur **Tester la connexion**, puis **Enregistrer**.

Le mot de passe et la clé API sont chiffrés avec Windows DPAPI et ne sont lisibles que sur ton PC. L’app ne modifie rien sur ton routeur.

## Confidentialité

- Toutes les mesures restent dans un fichier SQLite sur ton PC. Pas de compte, pas de cloud, pas de télémétrie.
- Seuls le ping vers la cible choisie et la vérification des mises à jour sur GitHub (désactivable) partent sur internet.
- Webhook, MQTT, Prometheus et test DNS ne fonctionnent que si tu les actives.
- Les exports de diagnostic et de paramètres ne contiennent jamais ton mot de passe ni ta clé API.
- Les mises à jour ne sont téléchargées qu’après ta confirmation et vérifiées avec les sommes de contrôle.

## Traductions

Chaque langue est un fichier JSON dans [`wanmonitor/locales/`](wanmonitor/locales/). La clé est le texte source allemand, la valeur la traduction ; garde les espaces réservés comme `{name}`. Dépose ton propre fichier dans le dossier de données de l’app, sous `locales/`, et il apparaît dans la liste des langues. Les nouvelles langues sont bienvenues en pull request ; `python -m pytest tests/test_i18n.py` vérifie qu’elles sont complètes.

## Lancer depuis le code source

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m wanmonitor           # ou : python app.py
python -m wanmonitor --demo    # données d’exemple, sans routeur
python -m pytest               # lancer les tests
```

EXE de version : `build_release.ps1`, MSI : `build_msi.ps1`. Une étiquette git `v2.0.10` compile l’EXE dans GitHub Actions et la publie avec les sommes de contrôle.

## Vérifier le téléchargement

Compare la somme SHA256 de ton fichier avec `SHA256SUMS.txt` de la version :

```powershell
Get-FileHash .\udm-wan-speed-monitor-2.0.10.exe -Algorithm SHA256
```

## Projet frère

[NightmareCatcher](https://github.com/maxxxxter/NightmareCatcher) analyse la latence dans tout le réseau domestique, avec des agents sur plusieurs PC et un tableau de bord dans le navigateur. Le Speed Monitor est la fenêtre toujours ouverte ; NightmareCatcher est l’outil pour trouver la cause.

## Licence

**GPL-3.0-or-later**, © [Radler Labs](https://radler-labs.de) (Marc Radler). Par la communauté, pour la communauté : tu peux utiliser, modifier, forker et partager l’app librement. Si tu distribues ta propre version, tu dois aussi publier son code sous GPL et citer l’auteur. Les versions jusqu’à 1.x ont été publiées sous CC BY 4.0 et le restent. Pas un produit officiel Ubiquiti.

---

<p align="center"><sub><a href="https://radler-labs.de">~/radler-labs</a> · // originals come in blue. copies come in green.</sub></p>

<!-- Looking for green? Hope springs eternal. 💙 -->
