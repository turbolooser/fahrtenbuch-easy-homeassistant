"""Konstanten der Integration Fahrtenbuch Easy (Protokoll v1, siehe PROTOKOLL.md)."""

from __future__ import annotations

DOMAIN = "fahrtenbuch_easy"
NAME = "Fahrtenbuch Easy"
HERSTELLER = "Pillion"

# Daten des Konfigurationseintrags
CONF_WEBHOOK_ID = "webhook_id"
CONF_KEY = "key"
CONF_CLOUDHOOK_URL = "cloudhook_url"

# Optionen
OPT_SPUREN = "spuren"
OPT_ORTE = "orte"
OPT_AUFBEWAHRUNG = "aufbewahrung"
STANDARD_SPUREN = False
STANDARD_ORTE = True
STANDARD_AUFBEWAHRUNG = "0"  # 0 = unbegrenzt, sonst Jahre
AUFBEWAHRUNG_WAHL = ["0", "1", "3", "10"]

# Protokoll
PROTOKOLL_VERSION = 1
QR_PRAEFIX = "FBEASY1:"
SIGNATUR_KOPF = "X-Fahrtenbuch-Signature"
MAX_BODY_BYTES = 5 * 1024 * 1024
MAX_FAHRTEN = 500
MAX_ZEIT_ABWEICHUNG_MS = 24 * 60 * 60 * 1000
FRUEHESTER_ZEITPUNKT_MS = 946_684_800_000  # 2000-01-01T00:00:00Z
MAX_ZUKUNFT_MS = 24 * 60 * 60 * 1000
MAX_KM = 2000
MAX_TEXT = 500
MAX_ID = 200
MAX_SPURPUNKTE = 20_000
MAX_FAHRER = 40  # Zeichen des Fahrernamens (Feld `driver`, ab 0.5.0)
MAX_LOESCHLISTE = 5000  # gemerkte in HA geloeschte Fahrt-IDs je Geraet (PROTOKOLL.md §7, ab 0.6.0)
FILTER_ALLE = "alle"  # Option des Fahrer-Filters fuer alle Fahrer

KATEGORIEN = ("business", "commute", "personal", "open")
TEXTFELDER = ("purpose", "partner", "vehicle", "plate", "from", "to")

# Langzeitstatistik (externe Statistik, Quelle = DOMAIN)
STATISTIKEN = {
    "km_gesamt": None,
    "km_dienstlich": "business",
    "km_arbeitsweg": "commute",
    "km_privat": "personal",
    "km_offen": "open",
}

# Aktionen (ab 0.6.0)
DIENST_DATEN_LOESCHEN = "daten_loeschen"
DIENST_HANDY_ENTFERNEN = "handy_entfernen"

SIGNAL_AKTUALISIERT = f"{DOMAIN}_aktualisiert_{{}}"
