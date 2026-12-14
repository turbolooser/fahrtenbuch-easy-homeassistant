# Fahrtenbuch Easy ↔ Home Assistant: Protokoll v1 (Stand Integration 0.6.0)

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
`unpair`/`delete_trips` (Abmelden, §6) und je Fahrt `force` (§7) gibt es ab Integration 0.6.0.

Fahrt:

    {"id":"<stabile ID>","rev":"<Änderungsmarke, z. B. Hash>","start":<ms>,"end":<ms>,"km":<Zahl>,
     "category":"business|commute|personal|open","purpose":"","partner":"","vehicle":"","plate":"","from":"","to":"",
     "cancelled":false,"manual":false,"track":[[lat,lon,ms],...]}

- `businessKm` (Mischfahrt, ab App 2.0): nur bei aufgeteilten Geschäftsfahrten, geschäftlicher Teil in km
  (0,1-km-Schritte), der Rest der Fahrt ist privat. Fehlt das Feld, zählt die Fahrt ganz zu ihrer Kategorie; ein
  unbrauchbarer Wert (Text, negativ, größer als `km`) wird ignoriert, die Fahrt nicht abgelehnt.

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
- Ohne Namen heißt ein Handy „Handy <n>“ (Reihenfolge der ersten Sendung). Ab 0.6.0 ist `<n>` fest: entfernt
  die Integration ein Handy, behalten die anderen ihre Nummer; die nächste Nummer ist die höchste vergebene + 1
  (ohne Handys wieder 1). Gleicher Name auf zwei Handys = derselbe Fahrer.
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
         "epoch":"<Zufalls-ID des Datenbestands>","deleted_in_ha":["<id>",...]}

`deleted_in_ha` (ab 0.6.0, §7) steht nur da, wenn die Liste nicht leer ist; fehlt es, ist sie leer.
`rejected[].reason` kann ab 0.6.0 `deleted_in_ha` sein (§7).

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
Ab 0.6.0 entfernt der Knopf auch alle Geräte samt Fahrernamen; ein Handy, das danach sendet, taucht neu auf
(mit `driver` unter seinem Namen, sonst als „Handy <n>“).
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
- Gezieltes Löschen (§7) ändert die `epoch` nicht: sonst holte der Vollabgleich die gelöschten Fahrten zurück.

## 6. Abmelden (ab Integration 0.6.0)

„Von Home Assistant trennen“ in der App fragt vorher: „Fahrten dieses Handys in Home Assistant löschen?“
(Löschen / Behalten / Abbrechen). Danach sendet die App eine Abmelde-Nachricht, signiert wie jede Sendung (§2):

    {"v":1,"sent":<epoch ms>,"device":"<ID>","app":"android 1.2.4","unpair":true,"delete_trips":true|false}

- Nur `"unpair":true` (echtes Bool) ist eine Abmeldung; Fahrten, `deleted`, `full`, `settings` und `driver`
  derselben Anfrage zählen dann nicht. `delete_trips` zählt nur als echtes `true`, alles andere heißt Behalten.
- `delete_trips:true`: Gerät, alle seine Fahrten, Spuren und Statistik-Anteile werden gelöscht; der Fahrer
  verschwindet (außer ein anderes Handy trägt denselben Namen).
- `delete_trips:false`: die Fahrten bleiben unter dem bisherigen Fahrernamen, das Gerät ist kein aktives Gerät
  mehr (zählt nicht bei „Gekoppelte Geräte“, steht in der Liste als abgemeldet). Hat es keine Fahrten, wird es
  ganz entfernt. Sendet es später wieder, ist es wieder aktiv.
- Antwort 200 wie §4 mit `"unpaired":true` und `"stored":0`. Unbekanntes Gerät: trotzdem 200 (Abmelden ist
  wiederholbar). Erst nach dieser Antwort vergisst die App den Webhook. Scheitert das Senden (offline, 4xx,
  5xx), zeigt die App einen Hinweis; Trennen ist trotzdem möglich, die Daten in Home Assistant bleiben.
- Erkennen der Unterstützung: fehlt `unpaired` in der Antwort (Integration vor 0.6.0), hat die Integration die
  Nachricht als leere Sendung genommen und nichts gelöscht; die App sagt das dem Nutzer.
- In Home Assistant gibt es dasselbe ohne App: Aktion `fahrtenbuch_easy.handy_entfernen` (`handy`: Nummer,
  `fahrten_loeschen`: Bool) und Konfigurieren → „Handy entfernen“, für Handys, die nicht mehr senden.
- Abwärtskompatibel: alte Apps senden keine Abmelde-Nachricht; ihr Gerät bleibt, bis es in Home Assistant
  entfernt oder „Alle Fahrtdaten löschen“ gedrückt wird.

## 7. Gezielt gelöschte Fahrten: Lösch-Liste (ab Integration 0.6.0)

In Home Assistant lassen sich Fahrten gezielt löschen (Konfigurieren → „Daten löschen“ oder Aktion
`fahrtenbuch_easy.daten_loeschen` mit `fahrer`, `handy`, `fahrzeug`, `von`, `bis`, `kategorie`; mindestens ein
Feld). Damit die App sie nicht still zurückholt, führt die Integration je Gerät eine Lösch-Liste:

- Jede gezielt gelöschte Fahrt-ID eines aktiven Geräts kommt auf die Liste seines Geräts (höchstens 5.000 IDs
  je Gerät, die ältesten fallen heraus). Jede Antwort an dieses Gerät trägt die ganze Liste als
  `deleted_in_ha`.
- Die App merkt sich die Liste je Kopplung (ersetzt bei jeder Antwort; fehlt das Feld: leer), zeigt diese
  Fahrten als „in Home Assistant gelöscht“ und sendet sie nicht mehr, auch nicht im Vollabgleich (§2, §5).
  Die `ids` eines Vollabgleichs dürfen sie trotzdem enthalten.
- „Trotzdem senden“: die App sendet die Fahrt mit `"force":true`. Die Integration nimmt sie an und streicht sie
  von der Liste.
- Sendet eine App (alt oder ohne `force`) eine Fahrt der Liste, wird sie nicht gespeichert und in `rejected` mit
  `"reason":"deleted_in_ha"` gemeldet; der Rest der Anfrage gilt.
- Steht eine ID in `deleted` (in der App gelöscht), streicht die Integration sie von der Liste.
- „Alle Fahrtdaten löschen“, Abmelden und „Handy entfernen“ leeren die Liste des Geräts mit dem Gerät.

## Testvektor

Gleich in App (iOS `HomeAssistantTests.testSignatureVector`) und Integration:

- Schlüssel: die 32 Bytes `00 01 02 … 1f` (Base64 `AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=`)
- Body (genau diese Bytes, UTF-8, ohne Zeilenumbruch):
  `{"v":1,"sent":1765497600000,"device":"test","app":"ios 1.2.0","full":false,"trips":[],"deleted":[]}`
- Kopfzeile: `X-Fahrtenbuch-Signature: sha256=8473d0a8fbef7b2293145179e1602ab352b77ed13a0cc2fef877349335edb041`

Gegenprobe: `python3 -c 'import hmac,hashlib;print(hmac.new(bytes(range(32)),b"<Body>",hashlib.sha256).hexdigest())'`
