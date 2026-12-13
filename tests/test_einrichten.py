"""Einrichten, Optionen, Kopplungscode."""

from __future__ import annotations

import base64
from unittest import mock

from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType

from custom_components.fahrtenbuch_easy.const import (
    CONF_KEY,
    CONF_WEBHOOK_ID,
    DOMAIN,
    OPT_AUFBEWAHRUNG,
    OPT_ORTE,
    OPT_SPUREN,
)
from custom_components.fahrtenbuch_easy.kopplung import qr_lesen, qr_png, qr_text

from .hilfe import einrichten


async def test_einrichten_ohne_eingaben(hass):
    hass.config.internal_url = "http://192.168.0.10:8123"
    ergebnis = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert ergebnis["type"] is FlowResultType.FORM
    ergebnis = await hass.config_entries.flow.async_configure(ergebnis["flow_id"], {})
    assert ergebnis["type"] is FlowResultType.CREATE_ENTRY
    daten = ergebnis["data"]
    assert len(daten[CONF_WEBHOOK_ID]) == 32
    int(daten[CONF_WEBHOOK_ID], 16)
    assert len(base64.b64decode(daten[CONF_KEY])) == 32
    assert ergebnis["options"] == {OPT_SPUREN: False, OPT_ORTE: True, OPT_AUFBEWAHRUNG: "0"}
    await hass.async_block_till_done()

    # nur ein Eintrag je Instanz
    zweiter = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert zweiter["type"] is FlowResultType.ABORT


async def test_optionen(hass):
    eintrag = await einrichten(hass)
    ergebnis = await hass.config_entries.options.async_init(eintrag.entry_id)
    assert ergebnis["type"] is FlowResultType.MENU
    assert ergebnis["menu_options"] == ["einstellungen", "daten_loeschen", "handy_entfernen"]
    ergebnis = await hass.config_entries.options.async_configure(
        ergebnis["flow_id"], {"next_step_id": "einstellungen"}
    )
    assert ergebnis["type"] is FlowResultType.FORM
    ergebnis = await hass.config_entries.options.async_configure(
        ergebnis["flow_id"], {OPT_SPUREN: True, OPT_ORTE: False, OPT_AUFBEWAHRUNG: "3"}
    )
    assert ergebnis["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert eintrag.options == {OPT_SPUREN: True, OPT_ORTE: False, OPT_AUFBEWAHRUNG: "3"}
    assert eintrag.runtime_data.spuren_an is True
    assert eintrag.runtime_data.aufbewahrung_jahre == 3


async def test_kopplungscode_dekodierbar(hass, hass_client):
    eintrag = await einrichten(hass)
    fb = eintrag.runtime_data
    assert fb.wege == [
        f"https://ha.example.org/api/webhook/{eintrag.data[CONF_WEBHOOK_ID]}",
        f"http://192.168.0.10:8123/api/webhook/{eintrag.data[CONF_WEBHOOK_ID]}",
    ]
    text = qr_text("Testhaus", eintrag.data[CONF_WEBHOOK_ID], eintrag.data[CONF_KEY], fb.wege)
    assert text.startswith("FBEASY1:")
    assert "=" not in text
    inhalt = qr_lesen(text)
    assert inhalt == {
        "v": 1,
        "name": "Testhaus",
        "id": eintrag.data[CONF_WEBHOOK_ID],
        "key": eintrag.data[CONF_KEY],
        "urls": fb.wege,
    }
    assert qr_png(text)[:8] == b"\x89PNG\r\n\x1a\n"

    zustand = hass.states.get("image.fahrtenbuch_easy_kopplungscode")
    assert zustand is not None
    assert zustand.attributes["wege"] == 2
    # Schluessel und Webhook-ID stehen nie in den Attributen
    assert eintrag.data[CONF_KEY] not in str(zustand.attributes)
    assert eintrag.data[CONF_WEBHOOK_ID] not in str(zustand.attributes)

    client = await hass_client()
    antwort = await client.get("/api/image_proxy/image.fahrtenbuch_easy_kopplungscode")
    assert antwort.status == 200
    assert (await antwort.read())[:8] == b"\x89PNG\r\n\x1a\n"


async def test_ohne_weg_kein_code(hass):
    async def keine_wege(hass, entry):
        return []

    with mock.patch("custom_components.fahrtenbuch_easy.async_wege", new=keine_wege):
        await einrichten(hass)
    zustand = hass.states.get("image.fahrtenbuch_easy_kopplungscode")
    assert zustand.state == "unavailable"


async def test_entfernen_raeumt_auf(hass):
    eintrag = await einrichten(hass)
    assert await hass.config_entries.async_remove(eintrag.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.fahrtenbuch_easy_km_jahr") is None
