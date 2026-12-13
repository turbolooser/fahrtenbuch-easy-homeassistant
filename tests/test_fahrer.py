"""Mehrere Handys: Fahrername (`driver`), Fahrer-Filter, Fahrzeuge ueber alle Handys (ab 0.5.0).

Extremwerte: driver leer, fehlend, zu lang, Zahl, null, Steuerzeichen, HTML; zwei Handys mit gleichem Namen;
Handy ohne Fahrten; Filter auf einen Fahrer, den es nicht mehr gibt. Nie Absturz, nie erfundener Wert.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from custom_components.fahrtenbuch_easy.auswertung import fahrer_uebersicht, fahrzeuge_gemeinsam
from custom_components.fahrtenbuch_easy.pruefung import bereinige_fahrer

from .hilfe import body, einrichten, fahrt, senden

FILTER = "select.fahrtenbuch_easy_fahrer_filter"


def _sensor(hass, name):
    return hass.states.get(f"sensor.fahrtenbuch_easy_{name}")


@pytest.mark.parametrize(
    ("roh", "erwartet"),
    [
        (None, None),
        (42, None),
        (4.2, None),
        (True, None),
        ({"name": "x"}, None),
        (["x"], None),
        ("", ""),
        ("   ", ""),
        ("\u0000\u0007​", ""),
        ("  Thomas  ", "Thomas"),
        ("Anna\nMaria\t B.", "Anna Maria B."),
        ("<script>alert(1)</script>", "scriptalert(1)/script"),
        ("<b>Sohn</b>", "bSohn/b"),
        ("Zoë 🚗", "Zoë 🚗"),
        ("x" * 41, "x" * 40),
        ("a" * 39 + " b", "a" * 39),
        ("x" * 100_000, "x" * 40),
        ("alle", "alle (Name)"),
        ("Alle", "Alle"),
    ],
)
def test_fahrer_bereinigen(roh, erwartet):
    assert bereinige_fahrer(roh) == erwartet


async def _zwei_handys(hass, client, eintrag):
    status, _ = await senden(
        client, eintrag,
        body([fahrt("a1", km=10, category="business", vehicle="Golf"),
              fahrt("a2", km=5, category="personal", vehicle="golf ")],
             device="handy-a", driver="Thomas"),
    )
    assert status == 200
    status, _ = await senden(
        client, eintrag,
        body([fahrt("b1", km=20, category="commute", vehicle="GOLF"),
              fahrt("b2", km=7, category="personal", vehicle="Polo")],
             device="handy-b", driver="Anna"),
    )
    assert status == 200
    await hass.async_block_till_done()


async def test_fahrer_und_filter(hass, hass_client_no_auth):
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    await _zwei_handys(hass, client, eintrag)

    fahrer = _sensor(hass, "fahrer")
    assert fahrer.state == "2"
    assert fahrer.attributes["filter"] == "alle"
    assert [f["fahrer"] for f in fahrer.attributes["fahrer"]] == ["Thomas", "Anna"]
    assert hass.states.get(FILTER).attributes["options"] == ["alle", "Thomas", "Anna"]
    assert hass.states.get(FILTER).state == "alle"
    assert float(_sensor(hass, "km_jahr").state) == 42
    liste = _sensor(hass, "letzte_fahrt").attributes["letzte_fahrten"]
    assert {f["fahrer"] for f in liste} == {"Thomas", "Anna"}

    # gleiche Fahrzeuge ueber beide Handys: Golf/golf/GOLF = ein Fahrzeug, km je Fahrer
    golf = next(f for f in fahrer.attributes["fahrzeuge"] if f["fahrzeug"].lower() == "golf")
    assert golf["km"] == 35 and golf["fahrten"] == 3
    assert golf["fahrer"] == [{"fahrer": "Anna", "km": 20}, {"fahrer": "Thomas", "km": 15}]
    assert len(fahrer.attributes["fahrzeuge"]) == 2

    # Filter auf Anna: Kennzahlen, Liste, Steuer folgen
    await hass.services.async_call("select", "select_option", {"entity_id": FILTER, "option": "Anna"}, blocking=True)
    await hass.async_block_till_done()
    assert hass.states.get(FILTER).state == "Anna"
    assert float(_sensor(hass, "km_jahr").state) == 27
    assert float(_sensor(hass, "km_jahr_dienstlich").state) == 0
    assert float(_sensor(hass, "km_jahr_arbeitsweg").state) == 20
    assert float(_sensor(hass, "entfernungskilometer_jahr").state) == 20
    assert int(_sensor(hass, "fahrten_jahr").state) == 2
    assert {f["fahrer"] for f in _sensor(hass, "letzte_fahrt").attributes["letzte_fahrten"]} == {"Anna"}
    # Fahrzeuge und Fahrerliste bleiben ueber alle
    assert len(_sensor(hass, "fahrer").attributes["fahrzeuge"]) == 2
    assert _sensor(hass, "fahrer").attributes["filter"] == "Anna"

    # unbekannte Option: nichts aendert sich, kein Absturz
    with pytest.raises(Exception):
        await hass.services.async_call(
            "select", "select_option", {"entity_id": FILTER, "option": "Niemand"}, blocking=True
        )
    assert hass.states.get(FILTER).state == "Anna"

    # Filter ueberlebt Neuladen
    assert await hass.config_entries.async_reload(eintrag.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(FILTER).state == "Anna"
    assert float(_sensor(hass, "km_jahr").state) == 27


async def test_filter_auf_geloeschten_fahrer(hass, hass_client_no_auth):
    """Anna benennt sich um: Filter "Anna" gibt es nicht mehr -> zurueck auf alle, keine Phantomwerte."""
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    await _zwei_handys(hass, client, eintrag)
    await hass.services.async_call("select", "select_option", {"entity_id": FILTER, "option": "Anna"}, blocking=True)
    await hass.async_block_till_done()

    status, _ = await senden(client, eintrag, body([], device="handy-b", driver="Anna-Lena"))
    assert status == 200
    await hass.async_block_till_done()
    assert hass.states.get(FILTER).state == "alle"
    assert hass.states.get(FILTER).attributes["options"] == ["alle", "Thomas", "Anna-Lena"]
    assert float(_sensor(hass, "km_jahr").state) == 42
    assert {f["fahrer"] for f in _sensor(hass, "letzte_fahrt").attributes["letzte_fahrten"]} == {
        "Thomas", "Anna-Lena"
    }

    # alle Daten geloescht: Fahrer weg (ab 0.6.0), Werte 0, kein erfundener Anteil
    await hass.services.async_call("select", "select_option", {"entity_id": FILTER, "option": "Thomas"}, blocking=True)
    await hass.services.async_call(
        "button", "press", {"entity_id": "button.fahrtenbuch_easy_alle_daten_loeschen"}, blocking=True
    )
    await hass.async_block_till_done()
    assert float(_sensor(hass, "km_jahr").state) == 0
    assert _sensor(hass, "anteil_dienstlich").state == "unknown"
    assert _sensor(hass, "fahrer").attributes["fahrer"] == []
    assert hass.states.get(FILTER).state == "alle"


async def test_zwei_handys_gleicher_name(hass, hass_client_no_auth):
    """Gleicher Name auf zwei Handys = ein Fahrer; der Filter zeigt beide Handys zusammen."""
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    await senden(client, eintrag, body([fahrt("a", km=3)], device="handy-a", driver="Thomas"))
    await senden(client, eintrag, body([fahrt("b", km=4)], device="handy-b", driver=" Thomas "))
    await hass.async_block_till_done()
    assert _sensor(hass, "fahrer").state == "1"
    assert hass.states.get(FILTER).attributes["options"] == ["alle", "Thomas"]
    assert _sensor(hass, "fahrer").attributes["fahrer"] == [{"fahrer": "Thomas", "fahrten_jahr": 2, "km_jahr": 7}]
    assert _sensor(hass, "geraete").state == "2"


async def test_ohne_namen_und_ohne_fahrten(hass, hass_client_no_auth):
    """Alte App ohne driver: "Handy <n>"; Handy ohne Fahrten erscheint mit 0, nicht mit erfundenen km."""
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    await senden(client, eintrag, body([fahrt("a", km=3)], device="alt"))
    await senden(client, eintrag, body([], device="leer", driver=12345))
    await hass.async_block_till_done()
    attr = _sensor(hass, "fahrer").attributes
    assert attr["fahrer"] == [
        {"fahrer": "Handy 1", "fahrten_jahr": 1, "km_jahr": 3},
        {"fahrer": "Handy 2", "fahrten_jahr": 0, "km_jahr": 0},
    ]
    geraete = _sensor(hass, "geraete").attributes["geraete"]
    assert {g["fahrer"] for g in geraete} == {"Handy 1", "Handy 2"}

    # Filter auf das leere Handy: alles 0, keine Fahrten
    await hass.services.async_call("select", "select_option", {"entity_id": FILTER, "option": "Handy 2"}, blocking=True)
    await hass.async_block_till_done()
    assert float(_sensor(hass, "km_jahr").state) == 0
    assert _sensor(hass, "letzte_fahrt").state == "unknown"
    assert _sensor(hass, "anteil_dienstlich").state == "unknown"


async def test_driver_fehlt_behaelt_namen_leer_entfernt(hass, hass_client_no_auth):
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    await senden(client, eintrag, body([fahrt("a")], driver="Sohn"))
    await senden(client, eintrag, body([fahrt("b")]))  # ohne driver
    await senden(client, eintrag, body([], driver=None))
    await hass.async_block_till_done()
    assert [f["fahrer"] for f in _sensor(hass, "fahrer").attributes["fahrer"]] == ["Sohn"]
    status, antwort = await senden(client, eintrag, body([], driver="\u0000 <> \t"))
    assert status == 200 and antwort["ok"]
    await hass.async_block_till_done()
    assert [f["fahrer"] for f in _sensor(hass, "fahrer").attributes["fahrer"]] == ["Handy 1"]
    status, _ = await senden(client, eintrag, body([], driver="x" * 5000))
    assert status == 200
    await hass.async_block_till_done()
    assert [f["fahrer"] for f in _sensor(hass, "fahrer").attributes["fahrer"]] == ["x" * 40]


def test_fahrzeuge_nach_kennzeichen():
    """Verschiedene Namen, gleiches Kennzeichen = ein Fahrzeug; ohne Name und Kennzeichen: Standardfahrzeug."""
    jetzt = datetime(2026, 6, 15, 12, tzinfo=timezone.utc)
    ms = int(datetime(2026, 6, 1, 8, tzinfo=timezone.utc).timestamp() * 1000)
    basis = {"start": ms, "end": ms + 1000, "category": "business", "cancelled": False}
    fahrten = [
        {**basis, "km": 10.0, "vehicle": "Familienauto", "plate": "B-XY 123", "fahrer": "Thomas"},
        {**basis, "km": 5.0, "vehicle": "Golf", "plate": "b xy123", "fahrer": "Anna"},
        {**basis, "km": 2.0, "vehicle": "Golf", "plate": "", "fahrer": "Sohn"},
        {**basis, "km": 1.0, "vehicle": "", "plate": "", "fahrer": "Sohn"},
        {**basis, "km": 99.0, "vehicle": "Golf", "plate": "", "fahrer": "Sohn", "cancelled": True},
        {**basis, "km": 50.0, "vehicle": "Golf", "fahrer": "Sohn",
         "start": ms - 365 * 86_400_000, "end": ms - 365 * 86_400_000 + 1},
    ]
    fz = fahrzeuge_gemeinsam(fahrten, jetzt)
    assert len(fz) == 2
    assert fz[0]["km"] == 17 and fz[0]["fahrten"] == 3
    assert fz[0]["kennzeichen"] in ("B-XY 123", "b xy123")
    assert {p["fahrer"]: p["km"] for p in fz[0]["fahrer"]} == {"Thomas": 10, "Anna": 5, "Sohn": 2}
    assert fz[1] == {"fahrzeug": "Standardfahrzeug", "kennzeichen": "", "km": 1, "fahrten": 1,
                     "fahrer": [{"fahrer": "Sohn", "km": 1}]}
    assert fahrzeuge_gemeinsam([], jetzt) == []
    assert fahrer_uebersicht([], ["A"], jetzt) == [{"fahrer": "A", "fahrten_jahr": 0, "km_jahr": 0}]


async def test_statistik_folgt_filter(hass, hass_client_no_auth):
    from unittest import mock

    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    await _zwei_handys(hass, client, eintrag)
    instanz = mock.MagicMock()
    with (
        mock.patch("custom_components.fahrtenbuch_easy.statistik.recorder_bereit", return_value=True),
        mock.patch("homeassistant.components.recorder.get_instance", return_value=instanz),
        mock.patch("homeassistant.components.recorder.statistics.async_add_external_statistics") as hinzu,
    ):
        await hass.services.async_call(
            "select", "select_option", {"entity_id": FILTER, "option": "Thomas"}, blocking=True
        )
        await hass.async_block_till_done()
    gesamt = [a.args[2] for a in hinzu.call_args_list if a.args[1]["statistic_id"] == "fahrtenbuch_easy:km_gesamt"]
    assert gesamt and gesamt[-1][-1]["sum"] == 15
