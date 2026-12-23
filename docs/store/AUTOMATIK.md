# Store-Updates automatisch einreichen

Ab der Einrichtung reicht der GitHub-Build bei jedem Tag `v*` das neue MSIX selbst im Partner Center ein
(Job `store` in `.github/workflows/build.yml`). Microsoft prüft es wie eine Einreichung von Hand. Texte,
Bilder, Altersfreigabe und Preis übernimmt der Store aus der zuletzt veröffentlichten Fassung.

Werkzeug: Microsoft Store Developer CLI (`msstore`, Aktion `microsoft/microsoft-store-apppublisher`).
Quelle: https://learn.microsoft.com/windows/apps/publish/msstore-dev-cli/github-actions

## Einmal einrichten (Marc)

1. Partner Center öffnen: https://partner.microsoft.com/dashboard
2. Zahnrad oben rechts › **Kontoeinstellungen** › **Benutzerverwaltung** › Reiter **Microsoft Entra-Anwendungen**.
   - Fehlt ein Entra-Mandant, bietet Partner Center an, einen neuen anzulegen (kostenlos). Du musst dort globaler Administrator sein.
3. **Microsoft Entra-Anwendung hinzufügen** › **Microsoft Entra-Anwendung erstellen**
   - Anzeigename: `udm-wan-store-ci`, Antwort-URL: `https://localhost`, **Weiter**.
4. Als Rolle **Manager** wählen, dann **Erstellen**.
5. Auf den Namen der Anwendung klicken. Dort stehen **Mandanten-ID** und **Client-ID**.
6. **Neuen Schlüssel hinzufügen**. Den Schlüssel sofort kopieren, er wird nur einmal angezeigt.
7. Die drei Werte in `B:\AI\ki-stack\keys\EINGANG.txt` hinter die vorbereiteten Zeilen einfügen:
   - `projekte/udm-wan-speed-monitor/STORE_TENANT_ID=`
   - `projekte/udm-wan-speed-monitor/STORE_CLIENT_ID=`
   - `projekte/udm-wan-speed-monitor/STORE_CLIENT_SECRET=`

Den Rest übernimmt Claude:
- GitHub-Umgebung `store` anlegen, Bereitstellung nur für Tags `v*`.
- Die Werte aus dem Tresor dort als **Umgebungs-Secrets** ablegen (nicht als Repository-Secrets), dazu `STORE_SELLER_ID` (98174030).
- Variablen `STORE_PRODUCT_ID=9NK6ZGQM899R` und `STORE_AUTO_SUBMIT=true` setzen.

Empfohlen (Marc, einmal): Unter GitHub › Settings › Rules das Regelwerk für Tags so einstellen, dass nur du
Tags `v*` anlegen darfst. Der Job prüft zusätzlich, dass der Tag auf einem Commit von `main` liegt.

## Ablauf bei jedem Release

1. Tag `v*` setzen. Der Build legt das GitHub-Release an und baut das MSIX.
2. Job `store` prüft: Tag liegt auf `main`, Prüfsumme des msstore-Werkzeugs, Paketname und Herausgeber
   passen zum Store-Produkt, Paketversion passt zum Tag (`v2.0.10` › `2.0.10.0`). Erst dann reicht er ein.
3. Status im Partner Center oder im Job-Log (`msstore submission status`).

## Ausschalten und Grenzen

- Ausschalten: Variable `STORE_AUTO_SUBMIT` löschen oder auf `false` setzen. Dann wieder von Hand einreichen.
- Der Schlüssel läuft nach der in Partner Center gewählten Frist ab. Dann einen neuen anlegen (Schritt 6) und eintragen.
- `msstore publish` verwirft einen offenen Entwurf im Partner Center und baut die neue Einreichung aus der
  letzten veröffentlichten Fassung. Änderungen am Store-Eintrag deshalb erst nach der Freigabe von Hand machen.
- „Neuigkeiten“ im Store bleiben bei der automatischen Einreichung beim letzten Text.
- Das Client-Secret wird dem Werkzeug als Kommandozeilen-Argument übergeben (auf dem kurzlebigen GitHub-Rechner,
  im Log maskiert). Eine Anmeldung ohne Secret (föderiert über OIDC) wäre möglich, ist aber aufwendiger einzurichten.
- Neue msstore-Version: `MSSTORE_VERSION` und `MSSTORE_SHA256` im Job gemeinsam anheben.
