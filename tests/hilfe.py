"""Hilfen der Tests: Eintrag einrichten, Fahrten bauen, signiert senden."""

from __future__ import annotations

import json
import time
from typing import Any

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.fahrtenbuch_easy.config_flow import neue_zugangsdaten
from custom_components.fahrtenbuch_easy.const import (
    CONF_WEBHOOK_ID,
    DOMAIN,
    OPT_AUFBEWAHRUNG,
    OPT_ORTE,
    OPT_SPUREN,
)
from custom_components.fahrtenbuch_easy.kopplung import schluessel
from custom_components.fahrtenbuch_easy.pruefung import signatur

STUNDE_MS = 3_600_000


def jetzt_ms() -> int:
    return int(time.time() * 1000)


def fahrt(kennung: str, **werte: Any) -> dict[str, Any]:
    """Gueltige Fahrt vor zwei Stunden; Felder per Schluesselwort ueberschreiben."""
    ende = werte.pop("end", jetzt_ms() - 2 * STUNDE_MS)
    start = werte.pop("start", ende - 30 * 60_000)
    basis = {
        "id": kennung,
        "rev": "r1",
        "start": start,
        "end": ende,
        "km": 12.5,
        "category": "business",
        "purpose": "Kundentermin",
        "partner": "",
        "vehicle": "Firmenwagen",
        "from": "Büro",
        "to": "Kunde Nord",
        "cancelled": False,
        "manual": False,
    }
    basis.update(werte)
    return basis


def body(trips: list[dict[str, Any]] | None = None, **werte: Any) -> dict[str, Any]:
    daten = {
        "v": 1,
        "sent": jetzt_ms(),
        "device": "geraet-a",
        "app": "android 1.2.0",
        "full": False,
        "trips": trips or [],
        "deleted": [],
    }
    daten.update(werte)
    return daten


async def einrichten(hass, optionen: dict[str, Any] | None = None) -> MockConfigEntry:
    """Eintrag mit festen URLs einrichten (intern und extern)."""
    hass.config.internal_url = "http://192.168.0.10:8123"
    hass.config.external_url = "https://ha.example.org"
    hass.config.location_name = "Testhaus"
    eintrag = MockConfigEntry(
        domain=DOMAIN,
        title="Fahrtenbuch Easy",
        unique_id=DOMAIN,
        data=neue_zugangsdaten(),
        options={OPT_SPUREN: False, OPT_ORTE: True, OPT_AUFBEWAHRUNG: "0", **(optionen or {})},
    )
    eintrag.add_to_hass(hass)
    assert await hass.config_entries.async_setup(eintrag.entry_id)
    await hass.async_block_till_done()
    return eintrag


async def senden(
    client,
    eintrag,
    inhalt: dict[str, Any] | bytes,
    sig: str | None = "auto",
) -> tuple[int, dict[str, Any]]:
    """POST an den Webhook; sig="auto" signiert korrekt, None laesst die Kopfzeile weg."""
    roh = inhalt if isinstance(inhalt, bytes) else json.dumps(inhalt).encode()
    kopf = {"Content-Type": "application/json"}
    if sig == "auto":
        kopf["X-Fahrtenbuch-Signature"] = signatur(schluessel(eintrag), roh)
    elif sig is not None:
        kopf["X-Fahrtenbuch-Signature"] = sig
    antwort = await client.post(f"/api/webhook/{eintrag.data[CONF_WEBHOOK_ID]}", data=roh, headers=kopf)
    try:
        daten = await antwort.json()
    except Exception:  # noqa: BLE001
        daten = {}
    return antwort.status, daten
