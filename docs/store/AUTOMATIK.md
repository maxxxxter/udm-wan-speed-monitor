# Store-Updates automatisch einreichen: einmalige Einrichtung

Für Marc. Danach reicht GitHub bei jedem Release (Tag `v*`) das neue MSIX selbst im Partner Center ein.
Ohne diese Einrichtung passiert nichts: Der Job `store` wird übersprungen, und die Einreichung läuft wie bisher
von Hand (`EINREICHEN.md`).

Dauer: etwa 10 Minuten. Du brauchst den Partner-Center-Login.

## 0. Prüfen, ob dein Konto das kann

Partner Center › Zahnrad oben rechts › **Kontoeinstellungen** › links **Benutzerverwaltung**
(User management) › Reiter **Microsoft Entra-Anwendungen**.

Fehlt der Reiter oder ist er gesperrt, bietet dein Einzelkonto die Schnittstelle nicht an. Dann hier aufhören und
Claude Bescheid geben; es bleibt bei der Einreichung von Hand.

## 1. Mandanten verknüpfen (falls noch keiner da ist)

Kontoeinstellungen › **Mandanten** (Tenants) › **Neuen Microsoft Entra-Mandanten erstellen**
(oder einen vorhandenen verknüpfen). Domainname frei wählen, z. B. `radlerlabs`. Neues Admin-Konto anlegen und
das Kennwort in den Tresor legen.

## 2. Anwendung anlegen

Benutzerverwaltung › Microsoft Entra-Anwendungen › **Neue Microsoft Entra-Anwendung erstellen**
(Create Azure AD application):

- Name: `GitHub Store-Upload`
- Rolle: **Manager** (sonst darf sie nicht einreichen)
- Speichern.

## 3. Schlüssel erzeugen

Die neue Anwendung anklicken › **Neuen Schlüssel hinzufügen** (Add new key). Angezeigt werden jetzt drei Werte.
Der Schlüssel erscheint **nur einmal**, also sofort kopieren:

| Wert im Partner Center | GitHub-Secret |
|---|---|
| Mandanten-ID (Tenant ID) | `PARTNER_CENTER_TENANT_ID` |
| Client-ID (Application ID) | `PARTNER_CENTER_CLIENT_ID` |
| Schlüssel (Key) | `PARTNER_CENTER_CLIENT_SECRET` |
| Verkäufer-ID (Seller ID) | `PARTNER_CENTER_SELLER_ID` = `98174030` |

Den Schlüssel zusätzlich in den Tresor legen. Er läuft nach der gewählten Zeit ab (höchstens 2 Jahre);
dann hier einen neuen erzeugen und das Secret ersetzen.

## 4. Secrets in GitHub eintragen

github.com/maxxxxter/udm-wan-speed-monitor › **Settings** › **Secrets and variables** › **Actions** ›
**New repository secret**: die vier Werte aus der Tabelle, Name genau so.

Den **Schlüssel** bitte immer selbst hier eintragen und nie in einen Chat kopieren. Die drei IDs sind nicht geheim;
die kann auch Claude eintragen, wenn du sie schickst.

## 5. Optional: erst als Entwurf

Wer vor dem Abschicken noch einmal schauen will: unter **Variables** die Variable `STORE_NO_COMMIT` = `true`
anlegen. Dann legt GitHub die Einreichung nur als Entwurf an, und du klickst im Partner Center auf
**An den Store senden**. Ohne die Variable wird sofort eingereicht.

## Was automatisch passiert

1. Tag `v*` wird gesetzt (wie bisher nur mit deinem „ja“).
2. Der Build erzeugt das MSIX und das GitHub-Release.
3. Der Job `store` lädt das MSIX hoch, ersetzt das alte Paket und reicht ein.
4. Microsoft prüft (meist Stunden bis 1 Tag), danach bekommen die Nutzer das Update automatisch.

Texte, Bilder und „Neuigkeiten“ im Store bleiben dabei, wie sie sind. Sollen die „Neuigkeiten“ für eine Version neu
lauten, die Variable aus Schritt 5 setzen und sie im Entwurf eintragen.
