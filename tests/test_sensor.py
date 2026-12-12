"""Sensorwerte und Langzeitstatistik."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest import mock

from homeassistant.util import dt as dt_util

from custom_components.fahrtenbuch_easy.auswertung import auswerten
from custom_components.fahrtenbuch_easy.statistik import metadaten, zeilen

from .hilfe import body, einrichten, fahrt, senden


def _ms(hass, jahr, monat, tag, stunde, minute=0) -> int:
    zone = dt_util.get_time_zone(hass.config.time_zone)
    return int(datetime(jahr, monat, tag, stunde, minute, tzinfo=zone).timestamp() * 1000)


def _fahrten(hass) -> list[dict]:
    return [
        fahrt("a", category="business", km=40, start=_ms(hass, 2026, 6, 15, 8), end=_ms(hass, 2026, 6, 15, 9),
              to="Kunde Nord", vehicle="Firmenwagen"),
        fahrt("b", category="commute", km=12, start=_ms(hass, 2026, 6, 15, 7), end=_ms(hass, 2026, 6, 15, 7, 20),
              to="Büro", vehicle="Firmenwagen"),
        fahrt("c", category="personal", km=8, start=_ms(hass, 2026, 5, 10, 10), end=_ms(hass, 2026, 5, 10, 10, 30),
              to="Supermarkt", vehicle="Kleinwagen"),
        fahrt("d", category="open", km=5, start=_ms(hass, 2026, 3, 1, 12), end=_ms(hass, 2026, 3, 1, 12, 15),
              to="Büro", vehicle=""),
        fahrt("e", category="business", km=100, cancelled=True, start=_ms(hass, 2026, 6, 14, 8),
              end=_ms(hass, 2026, 6, 14, 10)),
        fahrt("f", category="business", km=30, start=_ms(hass, 2025, 12, 20, 8), end=_ms(hass, 2025, 12, 20, 9)),
    ]


async def test_sensorwerte(hass, hass_client_no_auth, freezer):
    freezer.move_to("2026-06-15T18:00:00+00:00")
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    status, antwort = await senden(client, eintrag, body(_fahrten(hass)))
    assert status == 200, antwort
    assert antwort["stored"] == 6
    await hass.async_block_till_done()

    def wert(name):
        return hass.states.get(f"sensor.fahrtenbuch_easy_{name}")

    assert float(wert("km_jahr").state) == 65
    assert float(wert("km_jahr_dienstlich").state) == 40
    assert float(wert("km_jahr_arbeitsweg").state) == 12
    assert float(wert("km_jahr_privat").state) == 8
    assert float(wert("km_jahr_offen").state) == 5
    # Aufteilung summiert sich zu km Jahr (offen gehoert dazu)
    teile = sum(
        float(wert(f"km_jahr_{k}").state) for k in ("dienstlich", "arbeitsweg", "privat", "offen")
    )
    assert abs(teile - float(wert("km_jahr").state)) < 0.2
    assert float(wert("km_monat").state) == 52
    assert int(wert("fahrten_jahr").state) == 4
    assert int(wert("zweck_offen").state) == 1
    assert int(wert("arbeitstage_jahr").state) == 1
    assert float(wert("anteil_dienstlich").state) == 61.5
    assert float(wert("entfernungskilometer_jahr").state) == 12
    steuer = wert("entfernungskilometer_jahr").attributes
    assert steuer["tage_arbeitsweg"] == 1
    assert steuer["fahrten_arbeitsweg"] == 1
    assert steuer["einfache_entfernung_km"] == 12
    assert int(wert("geraete").state) == 1

    letzte = wert("letzte_fahrt")
    assert dt_util.parse_datetime(letzte.state) == datetime.fromtimestamp(
        _ms(hass, 2026, 6, 15, 9) / 1000, tz=timezone.utc
    )
    assert letzte.attributes["nach"] == "Kunde Nord"
    assert letzte.attributes["von"] == "Büro"
    assert letzte.attributes["km"] == 40
    assert len(letzte.attributes["letzte_fahrten"]) == 5

    jahr = wert("km_jahr").attributes
    assert jahr["fahrzeuge"][0] == {"fahrzeug": "Firmenwagen", "km": 52, "fahrten": 2}
    assert {f["fahrzeug"] for f in jahr["fahrzeuge"]} == {"Firmenwagen", "Kleinwagen", "Standardfahrzeug"}
    assert jahr["orte"][0] == {"ort": "Büro", "fahrten": 2, "km": 17}


async def test_ohne_fahrten_keine_erfundenen_werte(hass):
    await einrichten(hass)
    assert hass.states.get("sensor.fahrtenbuch_easy_anteil_dienstlich").state == "unknown"
    assert hass.states.get("sensor.fahrtenbuch_easy_letzte_fahrt").state == "unknown"
    assert float(hass.states.get("sensor.fahrtenbuch_easy_km_jahr").state) == 0
    entfernung = hass.states.get("sensor.fahrtenbuch_easy_entfernungskilometer_jahr")
    assert float(entfernung.state) == 0
    assert entfernung.attributes["einfache_entfernung_km"] == 0
    assert "Keine Arbeitswege" in entfernung.attributes["hinweis"]
    assert hass.states.get("sensor.fahrtenbuch_easy_geraete").state == "0"


async def test_orte_abschaltbar(hass, hass_client_no_auth):
    eintrag = await einrichten(hass, {"orte": False})
    client = await hass_client_no_auth()
    await senden(client, eintrag, body([fahrt("a")]))
    await hass.async_block_till_done()
    assert "orte" not in hass.states.get("sensor.fahrtenbuch_easy_km_jahr").attributes


def test_auswertung_rein():
    jetzt = datetime(2026, 6, 15, 12, tzinfo=timezone.utc)
    ms = int(datetime(2026, 6, 1, 8, tzinfo=timezone.utc).timestamp() * 1000)
    fahrten = [
        {"id": "x", "start": ms, "end": ms + 1000, "km": 10.0, "category": "business", "cancelled": False},
        {"id": "y", "start": ms, "end": ms + 1000, "km": 10.0, "category": "personal", "cancelled": False},
    ]
    a = auswerten(fahrten, jetzt, mit_orten=False)
    assert a.anteil_dienstlich == 50.0
    assert a.orte == []
    assert a.arbeitstage_jahr == 1


def test_statistik_zeilen_kumuliert():
    basis = int(datetime(2026, 1, 1, 0, tzinfo=timezone.utc).timestamp() * 1000)
    fahrten = [
        {"start": basis + 10 * 60_000, "km": 5.0, "category": "business"},
        {"start": basis + 50 * 60_000, "km": 3.0, "category": "commute"},
        {"start": basis + 3 * 3_600_000, "km": 2.0, "category": "business"},
        {"start": basis + 5 * 3_600_000, "km": 99.0, "category": "business", "cancelled": True},
    ]
    gesamt = zeilen(fahrten, None)
    assert [z["sum"] for z in gesamt] == [0.0, 8.0, 10.0]
    assert gesamt[0]["start"] == datetime(2025, 12, 31, 23, tzinfo=timezone.utc)
    assert all(z["start"].minute == 0 and z["start"].tzinfo for z in gesamt)
    dienstlich = zeilen(fahrten, "business")
    assert [z["sum"] for z in dienstlich] == [0.0, 5.0, 7.0]
    # ohne Fahrten: eine Nullzeile, damit die Statistik existiert
    leer = zeilen([], "business", datetime(2026, 3, 5, 10, 30, tzinfo=timezone.utc))
    assert leer == [{"start": datetime(2026, 3, 5, 9, tzinfo=timezone.utc), "state": 0.0, "sum": 0.0}]

    meta = metadaten("km_dienstlich")
    assert meta["statistic_id"] == "fahrtenbuch_easy:km_dienstlich"
    assert meta["source"] == "fahrtenbuch_easy"
    assert meta["has_sum"] is True
    assert meta["unit_of_measurement"] == "km"


async def test_statistik_wird_geschrieben(hass, hass_client_no_auth):
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    instanz = mock.MagicMock()
    with (
        mock.patch(
            "custom_components.fahrtenbuch_easy.statistik.recorder_bereit", return_value=True
        ),
        mock.patch("homeassistant.components.recorder.get_instance", return_value=instanz),
        mock.patch(
            "homeassistant.components.recorder.statistics.async_add_external_statistics"
        ) as hinzu,
    ):
        await senden(client, eintrag, body([fahrt("a", category="business"), fahrt("b", category="personal")]))
        await hass.async_block_till_done()
    instanz.async_clear_statistics.assert_called()
    ids = {aufruf.args[1]["statistic_id"] for aufruf in hinzu.call_args_list}
    assert ids == {
        "fahrtenbuch_easy:km_gesamt",
        "fahrtenbuch_easy:km_dienstlich",
        "fahrtenbuch_easy:km_privat",
        "fahrtenbuch_easy:km_arbeitsweg",
        "fahrtenbuch_easy:km_offen",
    }
