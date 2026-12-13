"""Einstellungen: Schalter/Auswahl synchron mit den Optionen, Loeschen mit neuer epoch, kein Export."""

from __future__ import annotations

from unittest import mock

from custom_components.fahrtenbuch_easy.const import (
    CONF_KEY,
    CONF_WEBHOOK_ID,
    DOMAIN,
    OPT_AUFBEWAHRUNG,
    OPT_ORTE,
    OPT_SPUREN,
)

from .hilfe import STUNDE_MS, body, einrichten, fahrt, jetzt_ms, senden


async def test_schalter_aendern_optionen_und_umgekehrt(hass):
    eintrag = await einrichten(hass)
    assert hass.states.get("switch.fahrtenbuch_easy_spuren").state == "off"
    assert hass.states.get("switch.fahrtenbuch_easy_orte").state == "on"
    assert hass.states.get("select.fahrtenbuch_easy_aufbewahrung").state == "0"

    # Entitaet -> Optionen
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": "switch.fahrtenbuch_easy_spuren"}, blocking=True
    )
    await hass.async_block_till_done()
    assert eintrag.options[OPT_SPUREN] is True
    assert eintrag.runtime_data.spuren_an is True
    assert hass.states.get("switch.fahrtenbuch_easy_spuren").state == "on"

    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": "select.fahrtenbuch_easy_aufbewahrung", "option": "3"},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert eintrag.options[OPT_AUFBEWAHRUNG] == "3"
    assert hass.states.get("select.fahrtenbuch_easy_aufbewahrung").state == "3"

    # Options-Dialog -> Entitaeten
    ergebnis = await hass.config_entries.options.async_init(eintrag.entry_id)
    ergebnis = await hass.config_entries.options.async_configure(
        ergebnis["flow_id"], {"next_step_id": "einstellungen"}
    )
    await hass.config_entries.options.async_configure(
        ergebnis["flow_id"], {OPT_SPUREN: False, OPT_ORTE: False, OPT_AUFBEWAHRUNG: "10"}
    )
    await hass.async_block_till_done()
    assert hass.states.get("switch.fahrtenbuch_easy_spuren").state == "off"
    assert hass.states.get("switch.fahrtenbuch_easy_orte").state == "off"
    assert hass.states.get("select.fahrtenbuch_easy_aufbewahrung").state == "10"


async def test_alles_loeschen(hass, hass_client_no_auth):
    eintrag = await einrichten(hass, {OPT_SPUREN: True})
    daten_vorher = dict(eintrag.data)
    client = await hass_client_no_auth()
    spur = [[52.5, 13.4, jetzt_ms() - 3 * STUNDE_MS]]
    status, antwort = await senden(client, eintrag, body([fahrt("a", track=spur), fahrt("b")]))
    assert status == 200
    epoch_alt = antwort["epoch"]
    await hass.async_block_till_done()
    assert hass.states.get("sensor.fahrtenbuch_easy_fahrten_gespeichert").state == "2"
    assert hass.states.get("sensor.fahrtenbuch_easy_fahrten_gespeichert").attributes["spuren"] == 1

    instanz = mock.MagicMock()
    with (
        mock.patch(
            "custom_components.fahrtenbuch_easy.statistik.recorder_bereit", return_value=True
        ),
        mock.patch("homeassistant.components.recorder.get_instance", return_value=instanz),
        mock.patch("homeassistant.components.recorder.statistics.async_add_external_statistics"),
    ):
        await hass.services.async_call(
            "button",
            "press",
            {"entity_id": "button.fahrtenbuch_easy_alle_daten_loeschen"},
            blocking=True,
        )
        await hass.async_block_till_done()
    # Langzeitstatistik der eigenen IDs geleert
    geleert = instanz.async_clear_statistics.call_args.args[0]
    assert "fahrtenbuch_easy:km_gesamt" in geleert and "fahrtenbuch_easy:km_offen" in geleert

    fb = eintrag.runtime_data
    assert fb.speicher.alle_fahrten() == []
    assert fb.speicher.anzahl_spuren() == 0
    assert hass.states.get("sensor.fahrtenbuch_easy_fahrten_gespeichert").state == "0"
    assert float(hass.states.get("sensor.fahrtenbuch_easy_km_jahr").state) == 0
    # Kopplung bleibt (gleiche Zugangsdaten); Geraete und Fahrer sind weg (ab 0.6.0), bis ein Handy sendet
    assert eintrag.data[CONF_KEY] == daten_vorher[CONF_KEY]
    assert eintrag.data[CONF_WEBHOOK_ID] == daten_vorher[CONF_WEBHOOK_ID]
    assert hass.states.get("sensor.fahrtenbuch_easy_geraete").state == "0"

    # neue epoch in der naechsten Antwort, danach nimmt der Webhook wieder an
    status, antwort = await senden(client, eintrag, body([fahrt("c")], full=True, ids=["c"]))
    assert status == 200
    assert antwort["epoch"] != epoch_alt
    assert [f["id"] for f in fb.speicher.alle_fahrten()] == ["c"]


async def test_epoch_ueberlebt_neustart(hass, hass_client_no_auth):
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    _, erste = await senden(client, eintrag, body([fahrt("a")]))
    assert await hass.config_entries.async_reload(eintrag.entry_id)
    await hass.async_block_till_done()
    _, zweite = await senden(client, eintrag, body([fahrt("b")]))
    assert erste["epoch"] == zweite["epoch"]


async def test_geraeteliste_ohne_geraete_id(hass, hass_client_no_auth):
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    await senden(client, eintrag, body([fahrt("a")], device="zufalls-id-123"))
    await hass.async_block_till_done()
    zustand = hass.states.get("sensor.fahrtenbuch_easy_geraete")
    assert zustand.attributes["geraete"][0]["geraet"] == "Gerät 1"
    assert zustand.attributes["geraete"][0]["app"] == "android 1.2.0"
    assert zustand.attributes["geraete"][0]["fahrten"] == 1
    assert "zufalls-id-123" not in str(zustand.attributes)
    assert hass.states.get("sensor.fahrtenbuch_easy_letzter_empfang").state not in ("unknown", "")


async def test_kein_export(hass, hass_client_no_auth):
    """Kein Export: kein eigener HTTP-Weg, keine Aktion liefert Fahrten, der Webhook liefert keine Daten aus."""
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    await senden(client, eintrag, body([fahrt("a")]))
    wege = [
        getattr(r.resource, "canonical", "") for r in hass.http.app.router.routes() if r.resource
    ]
    assert not [w for w in wege if "fahrtenbuch" in w.lower()]
    # ab 0.6.0 nur Loesch-Aktionen; ihre Antwort sind Zahlen, nie Fahrtdaten
    assert set(hass.services.async_services().get(DOMAIN, {})) == {"daten_loeschen", "handy_entfernen"}
    antwort = await hass.services.async_call(
        DOMAIN, "daten_loeschen", {"fahrer": "Niemand"}, blocking=True, return_response=True
    )
    assert antwort == {"fahrten": 0, "spuren": 0}
    antwort = await client.get(f"/api/webhook/{eintrag.data[CONF_WEBHOOK_ID]}")
    assert antwort.status in (200, 405)
    assert "Kundentermin" not in await antwort.text()


async def test_geraet_sendet_nach_loeschen_wieder(hass, hass_client_no_auth):
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    await senden(client, eintrag, body([fahrt("a")]))
    await hass.services.async_call(
        "button", "press", {"entity_id": "button.fahrtenbuch_easy_alle_daten_loeschen"}, blocking=True
    )
    status, _ = await senden(client, eintrag, body([fahrt("a")], full=True, ids=["a"]))
    assert status == 200
    await hass.async_block_till_done()
    assert hass.states.get("sensor.fahrtenbuch_easy_geraete").state == "1"
