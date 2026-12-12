"""Schalter "Standortverlauf speichern" aus der App (settings.tracks, PROTOKOLL.md §4): Extremwerte."""

from __future__ import annotations

import pytest

from custom_components.fahrtenbuch_easy.const import OPT_SPUREN

from .hilfe import STUNDE_MS, body, einrichten, fahrt, jetzt_ms, senden

SCHALTER = "switch.fahrtenbuch_easy_spuren"


def _spur() -> list[list[float]]:
    jetzt = jetzt_ms()
    return [[52.5, 13.4, jetzt - 3 * STUNDE_MS], [52.51, 13.41, jetzt - 3 * STUNDE_MS + 60_000]]


def _fahrten(eintrag) -> dict:
    return eintrag.runtime_data.speicher.daten["devices"].get("geraet-a", {}).get("trips", {})


async def test_einschalten_aus_der_app(hass, hass_client_no_auth):
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    spur = _spur()
    status, antwort = await senden(
        client, eintrag, body([fahrt("a", track=spur)], settings={"tracks": True})
    )
    assert status == 200 and antwort["ok"] is True
    assert antwort["tracks"] is True and antwort["stored"] == 1
    await hass.async_block_till_done()
    assert eintrag.options[OPT_SPUREN] is True
    assert hass.states.get(SCHALTER).state == "on"
    # Spur derselben Anfrage gespeichert, auch nach dem Neuladen des Eintrags
    assert eintrag.runtime_data.speicher.spur("geraet-a", "a") == spur
    assert set(_fahrten(eintrag)) == {"a"}

    # naechste Anfrage ohne settings: bleibt an
    status, antwort = await senden(client, eintrag, body([fahrt("b", track=spur)]))
    assert status == 200 and antwort["tracks"] is True
    assert eintrag.runtime_data.speicher.spur("geraet-a", "b") == spur


async def test_ausschalten_aus_der_app_loescht_verlauf(hass, hass_client_no_auth):
    eintrag = await einrichten(hass, {OPT_SPUREN: True})
    client = await hass_client_no_auth()
    spur = _spur()
    status, _ = await senden(client, eintrag, body([fahrt("a", track=spur)]))
    assert status == 200 and eintrag.runtime_data.speicher.anzahl_spuren() == 1

    # Ausschalten, zugleich neue Fahrt mit Spur: Fahrt ja, Spur nein, alter Verlauf weg
    status, antwort = await senden(
        client, eintrag, body([fahrt("b", track=spur)], settings={"tracks": False})
    )
    assert status == 200 and antwort["tracks"] is False and antwort["stored"] == 1
    await hass.async_block_till_done()
    assert eintrag.options[OPT_SPUREN] is False
    assert hass.states.get(SCHALTER).state == "off"
    fb = eintrag.runtime_data
    assert fb.speicher.anzahl_spuren() == 0
    assert set(_fahrten(eintrag)) == {"a", "b"}
    assert all("track" not in f for f in _fahrten(eintrag).values())
    assert hass.states.get("sensor.fahrtenbuch_easy_fahrten_gespeichert").attributes["spuren"] == 0


@pytest.mark.parametrize("ausgangswert", [False, True])
async def test_gleicher_wert_aendert_nichts(hass, hass_client_no_auth, ausgangswert):
    eintrag = await einrichten(hass, {OPT_SPUREN: ausgangswert})
    client = await hass_client_no_auth()
    fb_vorher = eintrag.runtime_data
    status, antwort = await senden(client, eintrag, body([fahrt("a")], settings={"tracks": ausgangswert}))
    await hass.async_block_till_done()
    assert status == 200 and antwort["tracks"] is ausgangswert
    assert eintrag.options[OPT_SPUREN] is ausgangswert
    assert eintrag.runtime_data is fb_vorher  # kein Neuladen


@pytest.mark.parametrize(
    "einstellungen",
    [
        {"tracks": "true"},
        {"tracks": "false"},
        {"tracks": None},
        {"tracks": 1},
        {"tracks": 0},
        {"tracks": 1.0},
        {"tracks": []},
        {"tracks": {}},
        {},
        {"andere": True},
        None,
        "tracks",
        ["tracks", True],
        True,
        0,
    ],
)
@pytest.mark.parametrize("ausgangswert", [False, True])
async def test_ungueltige_werte_aendern_nichts(hass, hass_client_no_auth, einstellungen, ausgangswert):
    eintrag = await einrichten(hass, {OPT_SPUREN: ausgangswert})
    client = await hass_client_no_auth()
    spur = _spur()
    if ausgangswert:
        await senden(client, eintrag, body([fahrt("alt", track=spur)]))
    status, antwort = await senden(
        client, eintrag, body([fahrt("a", track=spur), fahrt("b")], settings=einstellungen)
    )
    await hass.async_block_till_done()
    assert status == 200 and antwort["ok"] is True
    assert antwort["tracks"] is ausgangswert and antwort["stored"] == 2
    assert eintrag.options[OPT_SPUREN] is ausgangswert
    assert hass.states.get(SCHALTER).state == ("on" if ausgangswert else "off")
    assert {"a", "b"} <= set(_fahrten(eintrag))
    assert eintrag.runtime_data.speicher.anzahl_spuren() == (2 if ausgangswert else 0)


async def test_alte_app_ohne_feld(hass, hass_client_no_auth):
    eintrag = await einrichten(hass, {OPT_SPUREN: True})
    client = await hass_client_no_auth()
    inhalt = body([fahrt("a", track=_spur())])
    assert "settings" not in inhalt
    status, antwort = await senden(client, eintrag, inhalt)
    assert status == 200 and antwort["tracks"] is True
    assert eintrag.options[OPT_SPUREN] is True
    assert eintrag.runtime_data.speicher.anzahl_spuren() == 1


async def test_settings_ohne_signatur_abgelehnt(hass, hass_client_no_auth):
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    status, antwort = await senden(
        client, eintrag, body([], settings={"tracks": True}), sig="sha256=" + "0" * 64
    )
    assert status == 401 and antwort["error"] == "bad_signature"
    await hass.async_block_till_done()
    assert eintrag.options[OPT_SPUREN] is False


async def test_settings_ohne_fahrten_und_mit_ungueltiger_fahrt(hass, hass_client_no_auth):
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    status, antwort = await senden(
        client, eintrag, body([fahrt("x", km=-1)], settings={"tracks": True})
    )
    assert status == 200
    assert antwort["rejected"] == [{"id": "x", "reason": "bad_km"}] and antwort["tracks"] is True
    await hass.async_block_till_done()
    assert eintrag.options[OPT_SPUREN] is True
    assert hass.states.get(SCHALTER).state == "on"

    # hin und zurueck in Folge: Antwort folgt jedes Mal
    for wert in (False, True, False):
        status, antwort = await senden(client, eintrag, body([], settings={"tracks": wert}))
        await hass.async_block_till_done()
        assert status == 200 and antwort["tracks"] is wert
        assert hass.states.get(SCHALTER).state == ("on" if wert else "off")


async def test_schalter_in_ha_meldet_die_antwort(hass, hass_client_no_auth):
    """Umgekehrt: in HA umgeschaltet, die naechste Antwort an die App traegt den neuen Wert."""
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    await hass.services.async_call("switch", "turn_on", {"entity_id": SCHALTER}, blocking=True)
    await hass.async_block_till_done()
    status, antwort = await senden(client, eintrag, body([]))
    assert status == 200 and antwort["tracks"] is True
