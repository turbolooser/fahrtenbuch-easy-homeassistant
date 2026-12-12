"""Webhook nach PROTOKOLL.md §2-§4: happy path und Extremwerte."""

from __future__ import annotations

import json

from custom_components.fahrtenbuch_easy.const import OPT_SPUREN

from .hilfe import STUNDE_MS, body, einrichten, fahrt, jetzt_ms, senden


def _fahrten(eintrag, geraet="geraet-a") -> dict:
    return eintrag.runtime_data.speicher.daten["devices"].get(geraet, {}).get("trips", {})


async def test_happy_path(hass, hass_client_no_auth):
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    status, antwort = await senden(client, eintrag, body([fahrt("a"), fahrt("b"), fahrt("c")]))
    assert status == 200
    epoch = antwort.pop("epoch")
    assert isinstance(epoch, str) and len(epoch) == 16
    assert antwort == {"ok": True, "stored": 3, "rejected": [], "tracks": False, "name": "Testhaus"}
    assert set(_fahrten(eintrag)) == {"a", "b", "c"}
    await hass.async_block_till_done()
    assert float(hass.states.get("sensor.fahrtenbuch_easy_km_jahr").state) >= 0


async def test_signatur_falsch_oder_fehlend(hass, hass_client_no_auth):
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    status, _ = await senden(client, eintrag, body([fahrt("a")]), sig="sha256=" + "0" * 64)
    assert status == 401
    status, _ = await senden(client, eintrag, body([fahrt("a")]), sig=None)
    assert status == 401
    status, _ = await senden(client, eintrag, body([fahrt("a")]), sig="md5=abc")
    assert status == 401
    assert _fahrten(eintrag) == {}


async def test_signatur_grossbuchstaben(hass, hass_client_no_auth):
    from custom_components.fahrtenbuch_easy.kopplung import schluessel
    from custom_components.fahrtenbuch_easy.pruefung import signatur

    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    roh = json.dumps(body([fahrt("a")])).encode()
    sig = signatur(schluessel(eintrag), roh)
    status, _ = await senden(client, eintrag, roh, sig="sha256=" + sig[7:].upper())
    assert status == 200


async def test_kaputtes_json_und_version(hass, hass_client_no_auth):
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    status, _ = await senden(client, eintrag, b"{kein json")
    assert status == 400
    status, _ = await senden(client, eintrag, b"[1,2,3]")
    assert status == 400
    status, _ = await senden(client, eintrag, body([fahrt("a")], v=2))
    assert status == 400
    status, _ = await senden(client, eintrag, body([fahrt("a")], v=True))
    assert status == 400
    status, _ = await senden(client, eintrag, body([fahrt("a")], device=""))
    assert status == 400
    status, _ = await senden(client, eintrag, body([fahrt("a")], sent="gestern"))
    assert status == 400
    assert _fahrten(eintrag) == {}


async def test_sent_zu_alt_oder_zukunft(hass, hass_client_no_auth):
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    status, _ = await senden(client, eintrag, body([fahrt("a")], sent=jetzt_ms() - 25 * STUNDE_MS))
    assert status == 401
    status, _ = await senden(client, eintrag, body([fahrt("a")], sent=jetzt_ms() + 25 * STUNDE_MS))
    assert status == 401
    status, _ = await senden(client, eintrag, body([fahrt("a")], sent=jetzt_ms() - 23 * STUNDE_MS))
    assert status == 200


async def test_zu_viele_fahrten(hass, hass_client_no_auth):
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    status, _ = await senden(client, eintrag, body([fahrt(f"f{i}") for i in range(501)]))
    assert status == 413
    status, antwort = await senden(client, eintrag, body([fahrt(f"f{i}") for i in range(500)]))
    assert status == 200
    assert antwort["stored"] == 500


async def test_body_zu_gross(hass, hass_client_no_auth):
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    riesig = body([fahrt("a")], app="x" * (5 * 1024 * 1024 + 10))
    status, _ = await senden(client, eintrag, riesig)
    assert status == 413


async def test_ungueltige_fahrten_einzeln_abgelehnt(hass, hass_client_no_auth):
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    jetzt = jetzt_ms()
    trips = [
        fahrt("gut"),
        fahrt("start_nach_ende", start=jetzt - STUNDE_MS, end=jetzt - 2 * STUNDE_MS),
        fahrt("km_negativ", km=-1),
        fahrt("km_riesig", km=2000.1),
        fahrt("km_text", km="12"),
        fahrt("text_lang", purpose="x" * 501),
        fahrt("zukunft", start=jetzt, end=jetzt + 2 * 24 * STUNDE_MS),
        fahrt("vor_2000", start=900_000_000_000, end=900_000_100_000),
        fahrt("spur_kaputt", track=[[91.0, 10.0, jetzt]]),
        {"id": "", "start": 1},
        "keine fahrt",
        fahrt("grenze", km=2000, purpose="x" * 500),
    ]
    status, antwort = await senden(client, eintrag, body(trips))
    assert status == 200
    assert antwort["stored"] == 2
    gruende = {r["id"]: r["reason"] for r in antwort["rejected"]}
    assert gruende["start_nach_ende"] == "start_after_end"
    assert gruende["km_negativ"] == "bad_km"
    assert gruende["km_riesig"] == "bad_km"
    assert gruende["km_text"] == "bad_km"
    assert gruende["text_lang"] == "purpose_too_long"
    assert gruende["zukunft"] == "time_out_of_range"
    assert gruende["vor_2000"] == "time_out_of_range"
    assert gruende["spur_kaputt"] == "bad_track"
    assert len(antwort["rejected"]) == 10
    assert set(_fahrten(eintrag)) == {"gut", "grenze"}


async def test_unbekannte_kategorie_wird_offen(hass, hass_client_no_auth):
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    status, _ = await senden(client, eintrag, body([fahrt("a", category="urlaub")]))
    assert status == 200
    assert _fahrten(eintrag)["a"]["category"] == "open"
    await hass.async_block_till_done()
    assert hass.states.get("sensor.fahrtenbuch_easy_zweck_offen").state == "1"


async def test_doppelte_zustellung(hass, hass_client_no_auth):
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    await senden(client, eintrag, body([fahrt("a", km=10)]))
    # gleiche id + rev: keine Aenderung, auch wenn der Inhalt abweicht
    status, antwort = await senden(client, eintrag, body([fahrt("a", km=99)]))
    assert status == 200 and antwort["stored"] == 1
    assert _fahrten(eintrag)["a"]["km"] == 10
    # neue rev: Aenderung
    await senden(client, eintrag, body([fahrt("a", km=20, rev="r2")]))
    assert _fahrten(eintrag)["a"]["km"] == 20


async def test_full_entfernt_fehlende(hass, hass_client_no_auth):
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    await senden(client, eintrag, body([fahrt("a"), fahrt("b"), fahrt("c")]))
    await senden(client, eintrag, body([fahrt("x")], device="geraet-b"))
    # Vollabgleich in zwei Teilen: erst ohne full, dann full mit allen IDs
    await senden(client, eintrag, body([fahrt("a")]))
    status, _ = await senden(client, eintrag, body([fahrt("d")], full=True, ids=["a", "d"]))
    assert status == 200
    assert set(_fahrten(eintrag)) == {"a", "d"}
    # anderes Geraet bleibt unberuehrt
    assert set(_fahrten(eintrag, "geraet-b")) == {"x"}
    # full ohne ids: die Liste ist der Bestand
    await senden(client, eintrag, body([fahrt("d")], full=True))
    assert set(_fahrten(eintrag)) == {"d"}


async def test_geloeschte(hass, hass_client_no_auth):
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    await senden(client, eintrag, body([fahrt("a"), fahrt("b")]))
    await senden(client, eintrag, body([], deleted=["a", "gibt_es_nicht"]))
    assert set(_fahrten(eintrag)) == {"b"}


async def test_storno_nicht_gezaehlt(hass, hass_client_no_auth):
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    await senden(
        client, eintrag, body([fahrt("a", km=10), fahrt("b", km=50, cancelled=True)])
    )
    await hass.async_block_till_done()
    a = eintrag.runtime_data.auswertung
    assert a.fahrten_gesamt == 1
    assert "b" in _fahrten(eintrag)  # gespeichert, aber nicht gezaehlt


async def test_spur_nur_bei_schalter_an(hass, hass_client_no_auth):
    jetzt = jetzt_ms()
    spur = [[52.5, 13.4, jetzt - 3 * STUNDE_MS], [52.51, 13.41, jetzt - 3 * STUNDE_MS + 60_000]]
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    status, antwort = await senden(client, eintrag, body([fahrt("a", track=spur)]))
    assert status == 200 and antwort["tracks"] is False
    assert eintrag.runtime_data.speicher.anzahl_spuren() == 0
    assert "track" not in _fahrten(eintrag)["a"]

    hass.config_entries.async_update_entry(eintrag, options={**eintrag.options, OPT_SPUREN: True})
    await hass.async_block_till_done()
    status, antwort = await senden(client, eintrag, body([fahrt("b", track=spur)]))
    assert antwort["tracks"] is True
    assert eintrag.runtime_data.speicher.spur("geraet-a", "b") == spur

    # Schalter aus: gespeicherte Spuren werden geloescht
    hass.config_entries.async_update_entry(eintrag, options={**eintrag.options, OPT_SPUREN: False})
    await hass.async_block_till_done()
    assert eintrag.runtime_data.speicher.anzahl_spuren() == 0


async def test_spur_zu_lang(hass, hass_client_no_auth):
    eintrag = await einrichten(hass, {OPT_SPUREN: True})
    client = await hass_client_no_auth()
    jetzt = jetzt_ms()
    spur = [[50.0, 8.0, jetzt]] * 20_001
    status, antwort = await senden(client, eintrag, body([fahrt("a", track=spur)]))
    assert status == 200
    assert antwort["rejected"] == [{"id": "a", "reason": "bad_track"}]


async def test_aufbewahrung_loescht_altes(hass, hass_client_no_auth):
    eintrag = await einrichten(hass, {"aufbewahrung": "1"})
    client = await hass_client_no_auth()
    jetzt = jetzt_ms()
    alt = jetzt - 400 * 24 * STUNDE_MS
    await senden(
        client, eintrag, body([fahrt("alt", start=alt - STUNDE_MS, end=alt), fahrt("neu")])
    )
    assert set(_fahrten(eintrag)) == {"neu"}


async def test_aufbewahrung_unbegrenzt_behaelt(hass, hass_client_no_auth):
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    alt = jetzt_ms() - 4000 * 24 * STUNDE_MS
    await senden(client, eintrag, body([fahrt("alt", start=alt - STUNDE_MS, end=alt)]))
    assert set(_fahrten(eintrag)) == {"alt"}


async def test_daten_ueberleben_neustart(hass, hass_client_no_auth):
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    await senden(client, eintrag, body([fahrt("a"), fahrt("b")]))
    assert await hass.config_entries.async_reload(eintrag.entry_id)
    await hass.async_block_till_done()
    assert set(_fahrten(eintrag)) == {"a", "b"}
