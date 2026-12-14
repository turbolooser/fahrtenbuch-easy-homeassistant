# Fahrtenbuch Easy für Home Assistant

[![Im Marketplace öffnen](https://img.shields.io/badge/Im%20Marketplace-%C3%B6ffnen-41BDF5?style=for-the-badge&logo=homeassistant&logoColor=white)](https://my.home-assistant.io/redirect/hacs_repository/?owner=turbolooser&repository=fahrtenbuch-easy-homeassistant&category=integration) [![Integration hinzufügen](https://img.shields.io/badge/Integration-hinzuf%C3%BCgen-41BDF5?style=for-the-badge&logo=homeassistant&logoColor=white)](https://my.home-assistant.io/redirect/config_flow_start/?domain=fahrtenbuch_easy)

Diese Integration holt die Fahrten der App **Fahrtenbuch Easy** (iOS und Android) in die **eigene**
Home-Assistant-Instanz: Sensoren (km im Jahr und Monat, Anteil dienstlich, offene Zwecke, Arbeitstage,
letzte Fahrt), Langzeitstatistik der Kilometer und ein fertiges Dashboard „Fahrtenbuch Easy“ in der Seitenleiste
mit den Reitern Übersicht, Fahrten, Fahrzeuge, Steuer und Einstellungen.

**In der App enthalten.** Die Kopplung steht in Fahrtenbuch Easy ab Version 1.2.0 unter Einstellungen → Verbindungen → Home Assistant.

**Funktioniert nur mit der App Fahrtenbuch Easy.** Die Integration nimmt ausschließlich Daten an, die von
der App mit dem gemeinsamen Schlüssel signiert sind. Infoseite der App: https://pillionapps.de/fahrtenbuch/

## Installation mit zwei Klicks

**1. In Home Assistant öffnen und herunterladen** (öffnet das Repository direkt im Marketplace deiner Instanz; dort „Herunterladen“, danach Home Assistant neu starten):

[![Im Marketplace deiner Home-Assistant-Instanz öffnen](https://img.shields.io/badge/Im%20Marketplace-%C3%B6ffnen-41BDF5?style=for-the-badge&logo=homeassistant&logoColor=white)](https://my.home-assistant.io/redirect/hacs_repository/?owner=turbolooser&repository=fahrtenbuch-easy-homeassistant&category=integration)

**2. Nach dem Neustart: Integration hinzufügen** (keine Eingaben nötig, danach erscheint „Fahrtenbuch Easy“ in der Seitenleiste mit dem Kopplungscode):

[![Integration Fahrtenbuch Easy hinzufügen](https://img.shields.io/badge/Integration-hinzuf%C3%BCgen-41BDF5?style=for-the-badge&logo=homeassistant&logoColor=white)](https://my.home-assistant.io/redirect/config_flow_start/?domain=fahrtenbuch_easy)

Die Knöpfe nutzen [My Home Assistant](https://my.home-assistant.io/): Beim ersten Mal fragt die Seite einmal nach der Adresse deiner Instanz. Ein Klick allein kann nicht installieren, weil Home Assistant nach dem Herunterladen einen Neustart braucht.

## Installation von Hand (Marketplace, früher HACS)

Voraussetzung: Home Assistant 2026.10 oder neuer.

Ab Home Assistant 2026.11 ist der Marketplace (früher HACS) eingebaut:

1. Einstellungen → **Marketplace** → drei Punkte oben rechts → **Benutzerdefinierte Repositories**.
2. Repository `https://github.com/turbolooser/fahrtenbuch-easy-homeassistant`, Typ **Integration**, hinzufügen.
3. „Fahrtenbuch Easy“ suchen, herunterladen, Home Assistant neu starten.

Mit einer älteren Home-Assistant-Version und HACS gilt derselbe Weg über HACS → Benutzerdefinierte
Repositories. Ohne Marketplace: den Ordner `custom_components/fahrtenbuch_easy` nach `<config>/custom_components/` kopieren und
neu starten.

## Einrichten

1. Einstellungen → Geräte & Dienste → **Integration hinzufügen** → „Fahrtenbuch Easy“. Eingaben sind nicht
   nötig: die Integration erzeugt eine Webhook-Adresse und einen Schlüssel.
2. In der Seitenleiste erscheint das Dashboard **Fahrtenbuch Easy**. Solange kein Gerät gekoppelt ist, zeigt
   es oben den **Kopplungscode** (Bild-Entität `image.fahrtenbuch_easy_kopplungscode`) als QR-Code.
3. In der App unter Einstellungen → Home Assistant den QR-Code scannen. Fertig: die App sendet alle Fahrten
   und danach jede neue oder geänderte Fahrt.

Der QR-Code enthält alle erreichbaren Wege zur Instanz: Nabu-Casa-Cloudhook (wenn Home Assistant Cloud aktiv
ist), die externe und die interne URL. Die App probiert sie selbst durch; ist keiner erreichbar, wartet sie
und sendet später. Ohne externe URL oder Cloud kommen Fahrten nur im Heimnetz an.

**Optionen** (Integration → Konfigurieren):

- **Standortverlauf speichern** (Standard aus): die App sendet zusätzlich die GPS-Punkte jeder Fahrt. Beim
  Ausschalten werden der gespeicherte Standortverlauf gelöscht.
- **Orte-Rangliste** (Standard an): häufigste Ziele des Jahres als Attribut `orte` am Sensor „km Jahr“.
- **Aufbewahrung**: unbegrenzt, 1, 3 oder 10 Jahre; ältere Fahrten werden automatisch gelöscht.

## Mehrere Handys

Eine Home-Assistant-Instanz nimmt Fahrten von beliebig vielen Handys an, zum Beispiel von dir, deiner
Partnerin und deinem Sohn, auch mit demselben Auto.

1. Auf jedem Handy in der App unter Einstellungen → Verbindungen → Home Assistant **denselben QR-Code**
   scannen (Dashboard → Einstellungen → „Weiteres Handy koppeln“).
2. In der App den **Namen** eintragen („Wer fährt mit diesem Handy?“). Er steht danach an jeder Fahrt dieses
   Handys. Ohne Namen heißt ein Handy „Handy 1“, „Handy 2“ … Wird der Name geändert, sendet die App alle
   Fahrten neu und alle tragen den neuen Namen.
3. Im Dashboard erscheint ab zwei Fahrern die Auswahl **Fahrer** (`select.fahrtenbuch_easy_fahrer_filter`,
   „Alle“ oder ein Name). Kennzahlen, Kilometer je Monat, Aufteilung, Fahrtenliste und Steuer zeigen dann nur
   diesen Fahrer. Der Reiter **Fahrzeuge** zeigt immer alle Handys zusammen: gleicher Fahrzeugname (Groß- und
   Kleinschreibung egal) oder gleiches Kennzeichen ist dasselbe Fahrzeug, mit km je Fahrer.

Hinweis: Die Langzeitstatistik (`fahrtenbuch_easy:km_*`) folgt der Auswahl; nach „Alle“ zeigt sie wieder alle
Fahrten. Zwei Handys mit gleichem Namen gelten als ein Fahrer.

## Entitäten

| Entität | Inhalt |
|:--|:--|
| `sensor.fahrtenbuch_easy_km_jahr` | km im laufenden Jahr; Attribute `fahrzeuge`, `orte`, `km_offen` |
| `sensor.fahrtenbuch_easy_km_jahr_dienstlich` / `_arbeitsweg` / `_privat` / `_offen` | km im Jahr je Kategorie (zusammen = km Jahr) |
| `sensor.fahrtenbuch_easy_km_monat` | km im laufenden Monat |
| `sensor.fahrtenbuch_easy_fahrten_jahr` | Zahl der Fahrten im Jahr |
| `sensor.fahrtenbuch_easy_anteil_dienstlich` | Anteil dienstlicher km im Jahr (%) |
| `sensor.fahrtenbuch_easy_zweck_offen` | Fahrten ohne zugeordnete Kategorie |
| `sensor.fahrtenbuch_easy_arbeitstage_jahr` | Tage mit Arbeitsweg- oder Dienstfahrt im Jahr |
| `sensor.fahrtenbuch_easy_entfernungskilometer_jahr` | Tage mit Arbeitsweg × mittlere einfache Entfernung (Grundlage Pendlerpauschale, keine Steuerberatung) |
| `sensor.fahrtenbuch_easy_geraete` | Zahl der gekoppelten Geräte; Attribut `geraete` (Fahrer, App-Version, letzter Empfang, Fahrten) |
| `sensor.fahrtenbuch_easy_fahrer` | Zahl der Fahrer; Attribute `filter`, `fahrer` (Fahrten und km im Jahr je Fahrer), `fahrzeuge` (alle Handys zusammen, km je Fahrer) |
| `select.fahrtenbuch_easy_fahrer_filter` | Fahrer-Filter des Dashboards („Alle“ oder ein Name) |
| `sensor.fahrtenbuch_easy_letzte_fahrt` | Ende der letzten Fahrt; Attribute von, nach, km, `letzte_fahrten` (letzte 50) |
| `image.fahrtenbuch_easy_kopplungscode` | QR-Code zum Koppeln |

Langzeitstatistik (für die Statistik-Karte): `fahrtenbuch_easy:km_gesamt`, `fahrtenbuch_easy:km_dienstlich`,
`fahrtenbuch_easy:km_arbeitsweg`, `fahrtenbuch_easy:km_privat`, `fahrtenbuch_easy:km_offen`. Stornierte Fahrten zählen nirgends mit.

## Dashboard

Die Integration legt beim Einrichten das Dashboard **Fahrtenbuch Easy** (Seitenleiste, Pfad
`/fahrtenbuch-easy`) selbst an und entfernt es beim Entladen wieder. Es ist ein YAML-Dashboard und lässt
sich darum nicht in der Oberfläche bearbeiten. Wer es anpassen will oder wenn es nicht erscheint (zum
Beispiel, weil der Pfad schon belegt ist):

1. Einstellungen → Dashboards → **Dashboard hinzufügen** → „Neues Dashboard von Grund auf“.
2. Dashboard öffnen → Stift → drei Punkte → **Raw-Konfigurationseditor**.
3. Den Inhalt von [`dashboard.yaml`](dashboard.yaml) einfügen (alles ersetzen) und speichern.

## Einstellungen

Im Dashboard unter **Einstellungen** (oder Einstellungen → Geräte & Dienste → Fahrtenbuch Easy):

- **Gekoppelte Geräte**: Fahrername, App-Version, letzter Empfang und Zahl der Fahrten je Gerät; dazu der Kopplungscode für
  ein weiteres Gerät.
- **Standortverlauf speichern**, **Orte-Rangliste**, **Aufbewahrung**: dieselben Optionen wie unter „Konfigurieren“,
  als Schalter und Auswahl (`switch.fahrtenbuch_easy_spuren`, `switch.fahrtenbuch_easy_orte`,
  `select.fahrtenbuch_easy_aufbewahrung`).
- **Alle Fahrtdaten löschen** (`button.fahrtenbuch_easy_alle_daten_loeschen`, mit Rückfrage): löscht alle
  Fahrten, Spuren, gekoppelten Handys samt Fahrernamen und die Kilometer-Statistik dieser Integration. Die
  Kopplung (QR-Code) bleibt; jede App sendet danach von selbst alle Fahrten neu und taucht wieder auf.
- Einen Export gibt es bewusst nicht.

## Daten gezielt löschen und Handys entfernen

Einstellungen → Geräte & Dienste → Fahrtenbuch Easy → **Konfigurieren** öffnet ein Menü:

- **Einstellungen**: Standortverlauf, Orte-Rangliste, Aufbewahrung.
- **Daten löschen**: Auswahl nach Fahrer, Handy, Fahrzeug (zusammengefasst wie im Reiter Fahrzeuge, auch
  „Standardfahrzeug“), Zeitraum von/bis und Kategorie, beliebig kombiniert (alle Felder müssen passen,
  mindestens eines ist Pflicht). Danach eine Vorschau „Es werden N Fahrten (davon M mit Standortverlauf)
  gelöscht“ mit Pflicht-Haken. Statistik und Sensoren werden neu berechnet. Die Apps senden diese Fahrten nicht
  erneut (außer „Trotzdem senden“ in der App).
- **Handy entfernen**: für Handys, die nicht mehr senden; wahlweise mit ihren Fahrten. Ohne Fahrten
  verschwindet der Fahrer aus Filter und Dashboard.

Dasselbe als Aktionen für Automationen und Skripte:

```yaml
action: fahrtenbuch_easy.daten_loeschen
data:
  fahrer: Anna            # auch Liste; Name wie im Fahrer-Filter
  fahrzeug: B-XY 123      # Name oder Kennzeichen, auch Liste
  von: "2026-01-01"       # Fahrtbeginn ab (einschließlich)
  bis: "2026-03-31"       # Fahrtbeginn bis (einschließlich)
  kategorie: [personal]   # business, commute, personal, open
  # handy: 2              # Nummer aus der Geräteliste („Gerät 2“)
```

Ohne Feld lehnt die Aktion ab, damit nie versehentlich alles gelöscht wird. Antwort: `fahrten`, `spuren`.
`fahrtenbuch_easy.handy_entfernen` nimmt `handy` (Nummer) und `fahrten_loeschen` (Standard `false`).

Trennt man in der App (ab der App-Version mit Abmelden) die Verbindung, fragt sie, ob die Fahrten dieses
Handys in Home Assistant gelöscht werden sollen, und meldet das Handy hier ab.

## Änderungen

### 0.6.3

- Mischfahrten (ab App 2.0): eine aufgeteilte Geschäftsfahrt zählt mit ihrem geschäftlichen Teil als geschäftlich,
  der Rest als privat (Feld `businessKm`). Ein unbrauchbarer Wert wird ignoriert, die Fahrt zählt dann ganz.

### 0.6.2

- Neues Logo „Auto-Schleife“ als Markenbild (seit 14.12.2026 im Repo, kam ohne Versionssprung nicht als
  Update an). Ein Test verhindert künftig Änderungen ohne neue Version.

### 0.6.1

- Der Kopplungscode (QR-Code) im Dashboard hat jetzt Standardgröße (halbe Abschnittsbreite, etwa 200 Pixel)
  statt der vollen Bildschirmbreite.

### 0.6.0

- **Daten gezielt löschen** (Konfigurieren → Daten löschen, Aktion `fahrtenbuch_easy.daten_loeschen`): nach
  Fahrer, Handy, Fahrzeug, Zeitraum und Kategorie, mit Vorschau und Pflicht-Haken.
- **Handy entfernen** (Konfigurieren → Handy entfernen, Aktion `fahrtenbuch_easy.handy_entfernen`).
- **Abmelden aus der App**: trennt die App, wird das Handy entfernt, auf Wunsch mit seinen Fahrten.
- **Alle Fahrtdaten löschen** entfernt jetzt auch die Handys und ihre Fahrer; wer danach sendet, erscheint neu.
  Vorher blieb der Fahrer eines getrennten Handys stehen.
- „Handy 1“, „Handy 2“ … behalten ihre Nummer, wenn ein anderes Handy entfernt wird.
- Übersetzungen neu: Spanisch, Französisch, Italienisch, Portugiesisch (Brasilien).

### 0.5.0

- **Mehrere Handys mit Namen**: jedes Handy sendet den Namen des Fahrers mit (App: „Wer fährt mit diesem
  Handy?“). Jede Fahrt zeigt im Dashboard, wer gefahren ist.
- Neue Auswahl **Fahrer** im Dashboard: Kennzahlen, Monatsdiagramm, Aufteilung, Fahrtenliste und Steuer
  zeigen „Alle“ oder einen Fahrer.
- Reiter **Fahrzeuge**: dasselbe Auto von mehreren Handys wird zusammengefasst (gleicher Name oder gleiches
  Kennzeichen), mit km je Fahrer.
- Reiter **Einstellungen**: gekoppelte Handys mit Fahrernamen; neuer Sensor „Fahrer“.
- Ältere Apps ohne Namen funktionieren unverändert („Handy 1“, „Handy 2“ …).

### 0.4.1

- Anleitung: Kopplung ist Teil der App ab Version 1.2.0.

### 0.4.0

- **Standortverlauf speichern** lässt sich jetzt auch in der App umschalten; App und Home Assistant zeigen denselben
  Wert. Ausschalten (egal wo) löscht den gespeicherten Standortverlauf. Ältere Apps funktionieren unverändert.

### 0.3.1

- „Spuren“ heißt jetzt **Standortverlauf** (Schalter „Standortverlauf speichern“); Entitäten und Einstellungen bleiben unverändert.

### 0.3.0

- Neuer Reiter **Einstellungen** im Dashboard: gekoppelte Geräte mit App-Version und letztem Empfang,
  gespeicherte Fahrten und Spuren, Kopplungscode, Schalter „Spuren speichern“ und „Orte-Rangliste“ sowie die
  Auswahl „Aufbewahrung“ als Entitäten (gleich mit dem Options-Dialog).
- Knopf **Alle Fahrtdaten löschen** (mit Rückfrage): löscht Fahrten, Spuren und die Kilometer-Statistik, die
  Kopplung bleibt. Die App sendet danach von selbst alles neu (Protokoll: Feld `epoch` in der Antwort).
- Bewusst kein Export: die Fahrten bleiben in Home Assistant.

### 0.2.0

- Dashboard neu gestaltet: responsive Abschnitte statt fester Spalten, farbige Kacheln, Überschriften mit
  Symbol; Fahrten, Fahrzeuge und Ziele als Liste statt Tabelle, gut lesbar auf Handy und Rechner.
- Einheitliche Farben je Kategorie: dienstlich grün, Arbeitsweg blau, privat grau, offen orange.
- „Kilometer je Monat“ zeigt alle vier Kategorien gestapelt; neue Statistik `fahrtenbuch_easy:km_offen` und
  neuer Sensor „km Jahr offen“, die Aufteilung ergibt zusammen die km des Jahres.
- Statistiken gibt es auch ohne Fahrten (kein „Keine Statistik gefunden“ mehr).
- Entfernungskilometer zeigen 0 statt „Unbekannt“, wenn es noch keinen Arbeitsweg gibt.
- Fahrten ohne Fahrzeug heißen „Standardfahrzeug“; deutsche Zahlen mit Komma.
- Neues Symbol (Logo der App) im Ordner `brand/`; deutsche Knöpfe im deutschen Teil dieser Anleitung.

### 0.1.1

- Spiegel ins öffentliche Repository, Knöpfe für die Installation.

### 0.1.0

- Erste Version: Kopplung per QR-Code, signierter Webhook, Sensoren, Langzeitstatistik, Dashboard.

## Datenschutz

Die Fahrten bleiben in deiner eigenen Home-Assistant-Instanz. Es gibt keinen Server des Herstellers dazwischen;
die App sendet direkt an deine Instanz (bei Home Assistant Cloud über deren Weiterleitung). Der Schlüssel
steht nur im Konfigurationseintrag und im QR-Code; wer den QR-Code sieht, kann Fahrten einspielen. Neu
koppeln: Integration löschen und neu hinzufügen.

## Testen ohne App

`tools/test_sender.py` (nur Python-Standardbibliothek) erzeugt rund 600 Beispielfahrten über 12 Monate und
sendet sie signiert: `python3 tools/test_sender.py 'FBEASY1:…'` (Text des QR-Codes), ohne Netz:
`python3 tools/test_sender.py --dry-run`. Das Protokoll steht in [`PROTOKOLL.md`](PROTOKOLL.md).

---

# Fahrtenbuch Easy for Home Assistant (English)

This integration brings the trips of the **Fahrtenbuch Easy** app (iOS and Android) into **your own** Home
Assistant instance: sensors (km per year and month, business share, open purposes, work days, last trip),
long-term statistics of the kilometres and a ready-made dashboard.

**Included in the app.** Pairing is available in Fahrtenbuch Easy from version 1.2.0 under Settings → Connections → Home Assistant.

**Works only with the Fahrtenbuch Easy app.** The integration accepts only data signed by the app with the
shared key. App page: https://pillionapps.de/fahrtenbuch/

## Install in two clicks

Requirement: Home Assistant 2026.10 or newer.

**1. Open in Home Assistant and download** (opens the repository in your instance's Marketplace; click “Download”, then restart Home Assistant):

[![Open in your Home Assistant Marketplace](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=turbolooser&repository=fahrtenbuch-easy-homeassistant&category=integration)

**2. After the restart: add the integration** (no input needed; “Fahrtenbuch Easy” then appears in the sidebar with the pairing code):

[![Add the Fahrtenbuch Easy integration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=fahrtenbuch_easy)

## Manual installation (Marketplace, formerly HACS)

1. From Home Assistant 2026.11: Settings → **Marketplace** → three dots top right → **Custom repositories**
   (older versions: the same in HACS).
2. Add `https://github.com/turbolooser/fahrtenbuch-easy-homeassistant` with type **Integration**.
3. Search for “Fahrtenbuch Easy”, download, restart Home Assistant.

## Setup

1. Settings → Devices & services → **Add integration** → “Fahrtenbuch Easy”. No input needed.
2. The image entity **Pairing code** (`image.fahrtenbuch_easy_kopplungscode`) shows a QR code.
   The dashboard **Fahrtenbuch Easy** appears in the sidebar and shows the code until a device is paired.
3. Scan it in the app under Settings → Home Assistant. The app then sends all trips and every new or changed
   trip afterwards.

The QR code contains every available route to your instance (Home Assistant Cloud webhook, external and
internal URL); the app tries them itself and queues trips while none is reachable.

**Options:** store tracks (off by default; turning it off deletes stored tracks), place ranking (on by
default), retention (unlimited, 1, 3 or 10 years).

## Several phones

One Home Assistant instance accepts trips from any number of phones (for example you, your partner and your
son), also with the same car.

1. On every phone, scan **the same QR code** in the app under Settings → Connections → Home Assistant
   (dashboard → Settings → “Weiteres Handy koppeln”).
2. Enter the **name** in the app (“Who drives with this phone?”). It is shown at every trip of that phone.
   Without a name a phone is called “Handy 1”, “Handy 2” … When the name changes, the app resends all trips.
3. With two or more drivers the dashboard shows the select **Driver** (`select.fahrtenbuch_easy_fahrer_filter`,
   “All” or one name). Key figures, kilometres per month, split, trip list and tax then show only that driver.
   The **Vehicles** tab always combines all phones: the same vehicle name (case-insensitive) or the same licence
   plate is the same vehicle, with km per driver.

Note: the long-term statistics (`fahrtenbuch_easy:km_*`) follow the selection. Two phones with the same name
count as one driver.

## Dashboard

The integration adds the dashboard **Fahrtenbuch Easy** to the sidebar (tabs Overview, Trips, Vehicles,
Tax, Settings). To customise it, create a new dashboard from scratch, open the raw configuration editor and paste
[`dashboard.yaml`](dashboard.yaml).

## Privacy

Your trips stay in your own Home Assistant instance. There is no vendor server in between; the app sends
directly to your instance (through Home Assistant Cloud forwarding if you use it). Anyone who sees the QR
code can submit trips; to re-pair, delete and re-add the integration.

## Settings

In the dashboard tab **Settings**: paired devices (app version, last receipt, trips), the pairing code, the
options as entities (`switch.fahrtenbuch_easy_spuren`, `switch.fahrtenbuch_easy_orte`,
`select.fahrtenbuch_easy_aufbewahrung`) and **Delete all trip data**
(`button.fahrtenbuch_easy_alle_daten_loeschen`, with confirmation; removes trips, tracks, paired phones and
their driver names; the pairing stays and every app resends everything and reappears). There is deliberately
no export.

## Delete data selectively and remove phones

Settings → Devices & services → Fahrtenbuch Easy → **Configure** opens a menu: **Settings**; **Delete data**
(by driver, phone, vehicle, period and category, combinable, at least one field; then a preview “N trips (M
with location history) will be deleted” with a required checkbox); **Remove phone** (for phones that no
longer send, optionally with their trips). The same as actions:

```yaml
action: fahrtenbuch_easy.daten_loeschen
data:
  fahrer: Anna
  fahrzeug: B-XY 123
  von: "2026-01-01"
  bis: "2026-03-31"
  kategorie: [personal]
```

Without any field the action is rejected. `fahrtenbuch_easy.handy_entfernen` takes `handy` (number) and
`fahrten_loeschen`. Apps do not resend selectively deleted trips (unless “Send anyway”). When you disconnect in
the app, it asks whether to delete this phone's trips in Home Assistant and unregisters the phone.

## Changelog

### 0.6.3

- Mixed trips (app 2.0 and later): a split business trip counts its business part as business and the rest as
  private (field `businessKm`). An unusable value is ignored and the whole trip counts as before.

### 0.6.2

- New logo (“Auto-Schleife”) as brand image (in the repository since 14 Dec 2026, but it never arrived as
  an update without a version bump). A test now blocks changes without a new version.

### 0.6.1

- The pairing code (QR code) on the dashboard now has a standard size (half a section, about 200 pixels)
  instead of the full screen width.

### 0.6.0

- **Delete data selectively** (Configure → Delete data, action `fahrtenbuch_easy.daten_loeschen`) by driver,
  phone, vehicle, period and category, with preview and required confirmation.
- **Remove phone** (Configure → Remove phone, action `fahrtenbuch_easy.handy_entfernen`).
- **Unpair from the app**: disconnecting removes the phone, optionally with its trips.
- **Delete all trip data** now also removes the phones and their drivers; whoever sends afterwards reappears.
  Before, the driver of a disconnected phone stayed.
- “Handy 1”, “Handy 2” … keep their number when another phone is removed.
- New translations: Spanish, French, Italian, Portuguese (Brazil).

### 0.5.0

- **Several phones with names**: every phone sends the driver's name (app: “Who drives with this phone?”).
  Every trip in the dashboard shows who drove.
- New **Driver** select in the dashboard: key figures, monthly chart, split, trip list and tax show “All” or
  one driver.
- **Vehicles** tab: the same car from several phones is combined (same name or same licence plate), with km
  per driver.
- **Settings** tab: paired phones with driver names; new sensor “Drivers”.
- Older apps without a name keep working (“Handy 1”, “Handy 2” …).

### 0.4.1

- Instructions: pairing is part of the app from version 1.2.0.

### 0.4.0

- **Store location history** can now also be switched in the app; the app and Home Assistant show the same value.
  Switching it off (on either side) deletes the stored location history. Older apps keep working unchanged.

### 0.3.1

- “Tracks” is now called **location history** (switch “Store location history”); entities and settings are unchanged.

### 0.3.0

- New **Settings** tab in the dashboard: paired devices with app version and last receipt, stored trips and
  tracks, pairing code, the switches “Store tracks” and “Place ranking” and the “Retention” select as entities
  (in sync with the options dialog).
- Button **Delete all trip data** (with confirmation): deletes trips, tracks and the kilometre statistics; the
  pairing stays. The app then resends everything by itself (protocol: `epoch` field in the response).
- Deliberately no export: trips stay in Home Assistant.

### 0.2.0

- Redesigned dashboard: responsive sections instead of fixed columns, coloured tiles, headings with icons;
  trips, vehicles and destinations as lists instead of tables, readable on phone and desktop.
- Consistent category colours: business green, commute blue, private grey, open orange.
- “Kilometres per month” shows all four categories stacked; new statistic `fahrtenbuch_easy:km_offen` and new
  sensor “km year open”, so the split adds up to the year's km.
- Statistics exist even without trips (no more “No statistics found”).
- Commuting distance shows 0 instead of “Unknown” while no commute is recorded.
- Trips without a vehicle are listed as “Standardfahrzeug” (default vehicle); German number format.
- New icon (the app logo) in the `brand/` folder; German buttons in the German part of this guide.

### 0.1.1

- Mirror to the public repository, installation buttons.

### 0.1.0

- First version: QR pairing, signed webhook, sensors, long-term statistics, dashboard.

## License

MIT, see [LICENSE](LICENSE).
