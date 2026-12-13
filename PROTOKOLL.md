# Fahrtenbuch Easy ↔ Home Assistant: Protokoll v1

Gemeinsame Grundlage für die Integration `fahrtenbuch_easy` (dieser Ordner, später öffentliches Repo
`turbolooser/fahrtenbuch-easy-homeassistant`) und die App (Android `fahrtenbuch/android`, iOS `fahrtenbuch/ios`).
Beschlüsse: ki-os `wissen/app-dev/fahrtenbuch-app-idee.md` (Home-Assistant-Integration, 12.12.2026).
Die Integration nimmt ausschließlich Daten an, die nach diesem Protokoll von der App signiert sind.

## 1. Kopplung per QR-Code (einzige Einstellung)

Die Integration erzeugt beim Einrichten eine Webhook-ID (`secrets.token_hex(16)`) und einen Schlüssel
(32 Zufallsbytes) und zeigt den QR-Code als Bild-Entität „Kopplungscode“. Inhalt (Text):

    FBEASY1:<base64url ohne Padding von UTF-8-JSON>

JSON:

    {"v":1,"name":"<Name der HA-Instanz>","id":"<webhook_id>","key":"<base64 Standard, 32 Bytes>",
     "urls":["<Nabu-Casa-Cloudhook>","<externe URL>/api/webhook/<id>","<interne URL>/api/webhook/<id>"]}

`urls`: nur vorhandene Wege, in dieser Reihenfolge, mindestens einer. Keine Einstellung Heimnetz/unterwegs:
die App probiert die Wege selbst (zuerst den zuletzt erfolgreichen), merkt sich den erfolgreichen und hält
bei keinem erreichbaren Weg alles in der Warteschlange.

## 2. Senden

`POST <url>` mit `Content-Type: application/json` und Kopfzeile

    X-Fahrtenbuch-Signature: sha256=<hex HMAC-SHA256(key, roher Body)>

Body:

    {"v":1,"sent":<epoch ms>,"device":"<Zufalls-ID der Installation>","app":"android 1.2.0",
     "driver":"<Name des Fahrers>","full":false,"trips":[<Fahrt>...],"deleted":["<id>",...],
     "settings":{"tracks":<bool>}}

`settings` ist optional (ab Integration 0.4.0, §4). `driver` ist optional (ab Integration 0.5.0, §2a).

Fahrt:

    {"id":"<stabile ID>","rev":"<Änderungsmarke, z. B. Hash>","start":<ms>,"end":<ms>,"km":<Zahl>,
     "category":"business|commute|personal|open","purpose":"","partner":"","vehicle":"","plate":"","from":"","to":"",
     "cancelled":false,"manual":false,"track":[[lat,lon,ms],...]}

- `track` nur, wenn die letzte Antwort `"tracks":true` meldete (Schalter „Standortverlauf speichern“ in der
  Integration, Standard aus). Sonst weglassen.
- `full:true` (nach dem Koppeln): die Liste ist der vollständige Bestand dieses Geräts; die Integration
  entfernt Fahrten dieses Geräts, die fehlen. Versand in Teilen: höchstens 500 Fahrten je Anfrage, nur die
  letzte Anfrage eines Vollabgleichs trägt `full:true` und zusätzlich `"ids":[alle IDs]`.
- `vehicle`: `""` für das Standardfahrzeug (App-intern `default`), andere Fahrzeug-IDs unverändert.
- Stornierte Fahrten (Finanzamt-Modus) werden mit `cancelled:true` gesendet und nicht mitgezählt.

- `plate` (Kennzeichen, optional, ab 0.5.0): nur, wenn es in der App schon zum Fahrzeug gehört. Die
  Integration fasst Fahrzeuge aller Handys zusammen: gleicher Name (ohne Groß/klein, Leer- und Satzzeichen)
  oder gleiches Kennzeichen = dasselbe Fahrzeug.

### 2a. Mehrere Handys: `driver` (ab Integration 0.5.0)

Mehrere Handys koppeln mit demselben QR-Code; jedes sendet mit eigener `device`-ID. `driver` ist der Name,
unter dem die Fahrten dieses Handys im Dashboard stehen („Wer fährt mit diesem Handy?“ in der App).

- Nur Text zählt. Die Integration entfernt Steuer- und Formatzeichen sowie `<` und `>`, fasst Leerraum
  zusammen, trimmt und kürzt auf 40 Zeichen. Zahl, `null`, Objekt oder fehlendes Feld: der bisher gespeicherte
  Name bleibt (alte Apps ändern nichts). Leerer Text (auch nach dem Bereinigen) entfernt den Namen.
- Ohne Namen heißt ein Handy „Handy <n>“ (Reihenfolge der ersten Sendung). Gleicher Name auf zwei Handys =
  derselbe Fahrer.
- Der Name gilt je Handy für alle seine Fahrten. Ändert die App den Namen, sendet sie einen Vollabgleich
  (`full:true`, §2); die Integration übernimmt den Namen schon aus der ersten Anfrage.
- Die Anfrage wird wegen `driver` nie abgelehnt.

## 3. Prüfung in der Integration (nie Absturz, nie erfundener Wert)

- Signatur falsch/fehlt → 401. Kein JSON, falsches `v` → 400. `|sent - jetzt| > 24 h` → 401.
- Body > 5 MB oder > 500 Fahrten → 413.
- Je Fahrt: `start <= end`, beide zwischen 2000-01-01 und jetzt + 1 Tag, `0 <= km <= 2000`, Texte ≤ 500
  Zeichen, Kategorie bekannt (sonst `open`), Spur ≤ 20.000 Punkte mit gültigen Koordinaten. Ungültige Fahrt
  wird übersprungen und in `rejected` gemeldet, der Rest gespeichert.
- Gleiche `id` + gleiche `rev` → keine Änderung (doppelte Zustellung ist harmlos).

## 4. Antwort

    200 {"ok":true,"stored":<n>,"rejected":[{"id":"…","reason":"…"}],"tracks":<bool>,"name":"<Instanz>",
         "epoch":"<Zufalls-ID des Datenbestands>"}

Die App wertet `tracks`, `name` und `epoch` aus (Anzeige „Gekoppelt mit <name>, zuletzt gesendet <Zeit>“).
`epoch` gibt es ab Integration 0.3.0; fehlt das Feld (ältere Integration), ignoriert die App es.

### Einstellung aus der App: `settings` (ab Integration 0.4.0)

Der Schalter „Standortverlauf speichern“ (Option `spuren`, `switch.fahrtenbuch_easy_spuren`) lässt sich auch
aus der App stellen. Dazu trägt der Body (§2, signiert wie immer) zusätzlich

    "settings":{"tracks":true|false}

- Nur ein echtes Bool zählt. Fehlt `settings`, ist es kein Objekt oder ist `tracks` Text, Zahl oder `null`,
  bleibt der Schalter unverändert; die Anfrage wird nicht abgelehnt.
- Die Integration stellt den Schalter wie die Entität: `false` löscht sofort den gespeicherten Standortverlauf,
  mitgeschickte `track` derselben Anfrage werden verworfen. `true` gilt schon für diese Anfrage: mitgeschickte
  `track` werden gespeichert.
- Fahrten, `deleted`, `full` derselben Anfrage werden normal verarbeitet. Die Antwort meldet in `tracks` den
  Wert danach; die App übernimmt ihn als Stand des Schalters (beide Seiten zeigen denselben Wert).
- Abwärtskompatibel: Alte Apps ohne `settings` ändern nichts. Eine Integration vor 0.4.0 ignoriert das Feld
  und meldet in `tracks` weiter ihren eigenen Wert; die App zeigt dann diesen an.

## 5. Neu senden nach Löschen

In der Integration lassen sich alle Fahrtdaten löschen (Knopf „Alle Fahrtdaten löschen“, Kopplung bleibt).
Die Integration führt dafür eine `epoch` (16 Hex-Zeichen, zufällig, neu bei jedem Löschen, übersteht
Neustarts) und schickt sie in jeder Antwort mit.

- Die App merkt sich die zuletzt erhaltene `epoch` je Kopplung. Weicht eine neue Antwort davon ab, macht die
  App sofort einen Vollabgleich (alle Fahrten, Teile ≤ 500, letzter Teil mit `full:true` und `ids`, §2) und
  merkt sich danach die neue `epoch`.
- Beim ersten Koppeln gibt es noch keine gemerkte `epoch`: die App merkt sich die erste, der Vollabgleich nach
  dem Koppeln (§2) läuft ohnehin.
- Abwärtskompatibel: Alte Apps ohne `epoch` senden nach dem Löschen erst bei neuen oder geänderten Fahrten
  wieder (oder nach erneutem Koppeln); eine alte Integration ohne `epoch` löst nie einen Vollabgleich aus.
- Die Integration bietet keinen Export und keinen Abruf der Fahrten; der Datenweg ist nur App → Home Assistant.

## Testvektor

Gleich in App (iOS `HomeAssistantTests.testSignatureVector`) und Integration:

- Schlüssel: die 32 Bytes `00 01 02 … 1f` (Base64 `AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=`)
- Body (genau diese Bytes, UTF-8, ohne Zeilenumbruch):
  `{"v":1,"sent":1765497600000,"device":"test","app":"ios 1.2.0","full":false,"trips":[],"deleted":[]}`
- Kopfzeile: `X-Fahrtenbuch-Signature: sha256=8473d0a8fbef7b2293145179e1602ab352b77ed13a0cc2fef877349335edb041`

Gegenprobe: `python3 -c 'import hmac,hashlib;print(hmac.new(bytes(range(32)),b"<Body>",hashlib.sha256).hexdigest())'`
