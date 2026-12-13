"""Entkoppeln, Handy entfernen, Daten gezielt loeschen (ab 0.6.0, PROTOKOLL.md §5-§7).

Thomas 13.12.2026: Handy 1 entkoppelt, alle Fahrtdaten geloescht, Handy 2 sendet neu -> der Fahrer von Handy 1
tauchte wieder auf. Hier genau dieser Ablauf, dazu jeder Filter einzeln und kombiniert und die Extremwerte
(leere Auswahl, 0 Treffer, ungueltiges Datum, unbekannter Fahrer). Nie Absturz, nie still alles weg.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from unittest import mock

import pytest

from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ServiceValidationError

from custom_components.fahrtenbuch_easy.const import DOMAIN, MAX_LOESCHLISTE, OPT_SPUREN
from custom_components.fahrtenbuch_easy.loeschen import AuswahlFehler, auswahl_aus

from .hilfe import body, einrichten, fahrt, senden

FILTER = "select.fahrtenbuch_easy_fahrer_filter"
# Bestand im Vorjahr: jedes Datum liegt sicher in der Vergangenheit, egal wann die Tests laufen
J = datetime.now().year - 1
KNOPF = "button.fahrtenbuch_easy_alle_daten_loeschen"


def _ms(tag: date, stunde: int = 12) -> int:
    return int(datetime(tag.year, tag.month, tag.day, stunde, tzinfo=timezone.utc).timestamp() * 1000)


def _sensor(hass, name):
    return hass.states.get(f"sensor.fahrtenbuch_easy_{name}")


def _fahrer(hass) -> list[str]:
    return [f["fahrer"] for f in _sensor(hass, "fahrer").attributes["fahrer"]]


def _ids(eintrag) -> set[str]:
    return {f["id"] for f in eintrag.runtime_data.speicher.alle_fahrten()}


async def _loeschen(hass, **daten):
    return await hass.services.async_call(DOMAIN, "daten_loeschen", daten, blocking=True, return_response=True)


async def _bestand(hass, client, eintrag):
    """Handy 1 (Thomas, Golf B-XY 123), Handy 2 (Anna, Polo + Golf ohne Kennzeichen), Handy 3 (Thomas, ohne Auto)."""
    m, a, d = date(J, 3, 10), date(J, 5, 20), date(J, 8, 1)
    assert (await senden(client, eintrag, body([
        fahrt("t1", start=_ms(m), end=_ms(m, 13), km=10, category="business", vehicle="Golf", plate="B-XY 123",
              track=[[52.5, 13.4, _ms(m)]]),
        fahrt("t2", start=_ms(a), end=_ms(a, 13), km=20, category="personal", vehicle="Familienauto",
              plate="b xy123"),
        fahrt("t3", start=_ms(d), end=_ms(d, 13), km=30, category="commute", vehicle="Golf", plate="B-XY 123"),
    ], device="handy-1", driver="Thomas")))[0] == 200
    assert (await senden(client, eintrag, body([
        fahrt("a1", start=_ms(m), end=_ms(m, 13), km=1, category="personal", vehicle="Polo"),
        fahrt("a2", start=_ms(a), end=_ms(a, 13), km=2, category="business", vehicle="golf"),
        fahrt("a3", start=_ms(d), end=_ms(d, 13), km=3, category="open", vehicle=""),
    ], device="handy-2", driver="Anna")))[0] == 200
    assert (await senden(client, eintrag, body([
        fahrt("z1", start=_ms(a), end=_ms(a, 13), km=4, category="business", vehicle=""),
    ], device="handy-3", driver="Thomas")))[0] == 200
    await hass.async_block_till_done()


# --- Thomas' Ablauf ---------------------------------------------------------------------------------------


@pytest.mark.parametrize("fahrten_loeschen", [False, True])
async def test_thomas_ablauf_entkoppeln_alles_loeschen_neu_senden(hass, hass_client_no_auth, fahrten_loeschen):
    """Handy 1 entkoppeln, alles loeschen, Handy 2 sendet alles neu -> nur der Fahrer von Handy 2."""
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    await senden(client, eintrag, body([fahrt("h1a"), fahrt("h1b")], device="handy-1", driver="Thomas"))
    await senden(client, eintrag, body([fahrt("h2a"), fahrt("h2b")], device="handy-2", driver="Anna"))
    await hass.async_block_till_done()
    assert _fahrer(hass) == ["Thomas", "Anna"]

    status, antwort = await senden(
        client, eintrag, body([], device="handy-1", unpair=True, delete_trips=fahrten_loeschen)
    )
    assert status == 200 and antwort["unpaired"] is True and antwort["stored"] == 0
    await hass.async_block_till_done()
    assert _sensor(hass, "geraete").state == "1"

    await hass.services.async_call("button", "press", {"entity_id": KNOPF}, blocking=True)
    await hass.async_block_till_done()
    assert _fahrer(hass) == []
    assert _sensor(hass, "geraete").state == "0"

    status, antwort = await senden(
        client, eintrag, body([fahrt("h2a"), fahrt("h2b")], device="handy-2", driver="Anna", full=True,
                              ids=["h2a", "h2b"])
    )
    assert status == 200 and antwort["stored"] == 2
    await hass.async_block_till_done()
    assert _fahrer(hass) == ["Anna"]
    assert hass.states.get(FILTER).attributes["options"] == ["alle", "Anna"]
    assert _sensor(hass, "geraete").state == "1"
    assert _ids(eintrag) == {"h2a", "h2b"}


async def test_abmelden_mit_fahrten(hass, hass_client_no_auth):
    eintrag = await einrichten(hass, {OPT_SPUREN: True})
    client = await hass_client_no_auth()
    await _bestand(hass, client, eintrag)
    status, antwort = await senden(client, eintrag, body([], device="handy-2", unpair=True, delete_trips=True))
    assert status == 200 and antwort["unpaired"] is True
    await hass.async_block_till_done()
    assert "handy-2" not in eintrag.runtime_data.speicher.daten["devices"]
    assert not {"a1", "a2", "a3"} & _ids(eintrag)
    assert _fahrer(hass) == ["Thomas"]
    assert _sensor(hass, "fahrten_gespeichert").state == "4"
    assert eintrag.runtime_data.speicher.anzahl_spuren() == 1  # t1 von Handy 1 bleibt
    assert {f["fahrer"] for f in _sensor(hass, "letzte_fahrt").attributes["letzte_fahrten"]} == {"Thomas"}


async def test_abmelden_ohne_fahrten_behaelt_fahrten_und_namen(hass, hass_client_no_auth):
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    await _bestand(hass, client, eintrag)
    await senden(client, eintrag, body([], device="handy-2", unpair=True, delete_trips=False))
    await hass.async_block_till_done()
    # Fahrten bleiben mit Fahrername, kein aktives Geraet mehr
    assert {"a1", "a2", "a3"} <= _ids(eintrag)
    assert "Anna" in _fahrer(hass)
    assert _sensor(hass, "geraete").state == "2"
    liste = _sensor(hass, "geraete").attributes["geraete"]
    assert [g["abgemeldet"] for g in liste] == [False, False, True]
    assert liste[-1]["fahrer"] == "Anna"
    # sendet es wieder, ist es wieder aktiv
    await senden(client, eintrag, body([], device="handy-2", driver="Anna"))
    await hass.async_block_till_done()
    assert _sensor(hass, "geraete").state == "3"
    # abgemeldet und alle Fahrten gezielt geloescht: Geraet und Fahrer verschwinden
    await senden(client, eintrag, body([], device="handy-2", unpair=True))
    response = await _loeschen(hass, fahrer="Anna")
    assert response == {"fahrten": 3, "spuren": 0}
    await hass.async_block_till_done()
    assert "handy-2" not in eintrag.runtime_data.speicher.daten["devices"]
    assert _fahrer(hass) == ["Thomas"]


@pytest.mark.parametrize(
    ("felder", "abgemeldet"),
    [
        ({"unpair": "true", "delete_trips": True}, False),  # nur echtes Bool ist eine Abmeldung
        ({"unpair": 1, "delete_trips": True}, False),
        ({"unpair": None}, False),
        ({"unpair": True, "delete_trips": "yes"}, True),  # delete_trips kein Bool: behalten
        ({"unpair": True, "delete_trips": None}, True),
        ({"unpair": True}, True),
    ],
)
async def test_abmelden_extremwerte(hass, hass_client_no_auth, felder, abgemeldet):
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    await senden(client, eintrag, body([fahrt("a")], driver="Sohn"))
    status, antwort = await senden(client, eintrag, body([fahrt("b")], **felder))
    assert status == 200 and antwort["ok"]
    geraet = eintrag.runtime_data.speicher.daten["devices"]["geraet-a"]
    assert ("abgemeldet" in geraet) is abgemeldet
    assert antwort.get("unpaired", False) is abgemeldet
    # Abmeldung: Fahrten derselben Anfrage zaehlen nicht, behaltene Fahrten bleiben
    assert set(geraet["trips"]) == ({"a"} if abgemeldet else {"a", "b"})


async def test_abmelden_unbekanntes_geraet_und_doppelt(hass, hass_client_no_auth):
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    for _ in range(2):
        status, antwort = await senden(client, eintrag, body([], device="nie-gesehen", unpair=True, delete_trips=True))
        assert status == 200 and antwort["unpaired"] is True
    assert eintrag.runtime_data.speicher.daten["devices"] == {}


async def test_alte_app_ohne_abmeldung_unveraendert(hass, hass_client_no_auth):
    """Alte App: weder unpair noch force noch deleted_in_ha; Antwort wie in 0.5.0."""
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    status, antwort = await senden(client, eintrag, body([fahrt("a")]))
    assert status == 200
    antwort.pop("epoch")
    assert antwort == {"ok": True, "stored": 1, "rejected": [], "tracks": False, "name": "Testhaus"}


# --- Handy-Nummern und Handy entfernen ----------------------------------------------------------------------


async def test_handy_nummern_bleiben_fest(hass, hass_client_no_auth):
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    for name in ("x", "y", "z"):
        await senden(client, eintrag, body([fahrt(f"{name}1")], device=name))
    await hass.async_block_till_done()
    assert _fahrer(hass) == ["Handy 1", "Handy 2", "Handy 3"]

    antwort = await hass.services.async_call(
        DOMAIN, "handy_entfernen", {"handy": 1, "fahrten_loeschen": True}, blocking=True, return_response=True
    )
    assert antwort == {"fahrten": 1}
    await hass.async_block_till_done()
    assert _fahrer(hass) == ["Handy 2", "Handy 3"]
    await senden(client, eintrag, body([fahrt("w1")], device="w"))
    await hass.async_block_till_done()
    assert _fahrer(hass) == ["Handy 2", "Handy 3", "Handy 4"]

    # ohne fahrten_loeschen: Fahrten bleiben unter "Handy 2", Geraet abgemeldet
    await hass.services.async_call(DOMAIN, "handy_entfernen", {"handy": 2}, blocking=True)
    await hass.async_block_till_done()
    assert "y1" in _ids(eintrag)
    assert _sensor(hass, "geraete").state == "2"
    assert "Handy 2" in _fahrer(hass)

    await hass.services.async_call("button", "press", {"entity_id": KNOPF}, blocking=True)
    await senden(client, eintrag, body([fahrt("n1")], device="neu"))
    await hass.async_block_till_done()
    assert _fahrer(hass) == ["Handy 1"]


async def test_handy_entfernen_unbekannt(hass, hass_client_no_auth):
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    await senden(client, eintrag, body([fahrt("a")]))
    for nummer in (7, 0, -1, "abc"):
        with pytest.raises(Exception):
            await hass.services.async_call(DOMAIN, "handy_entfernen", {"handy": nummer}, blocking=True)
    assert _ids(eintrag) == {"a"}


async def test_nummern_fuer_bestand_vor_060(hass):
    """Gespeicherter Bestand ohne `nummer`: Reihenfolge bleibt, kaputte Eintraege fallen weg, kein Absturz."""
    from custom_components.fahrtenbuch_easy.store import FahrtenSpeicher

    speicher = FahrtenSpeicher(hass, "test")
    speicher.daten = {
        "epoch": "0" * 16,
        "devices": {
            "a": {"app": "", "last_seen": 1, "trips": {}},
            "kaputt": "kein objekt",
            "b": {"app": "", "last_seen": 2, "trips": {}, "nummer": True},
            "c": {"app": "", "last_seen": 3, "trips": None},
        },
    }
    speicher._nummern_ergaenzen()
    assert {k: g["nummer"] for k, g in speicher.daten["devices"].items()} == {"a": 1, "b": 2}
    assert speicher.fahrer_namen() == {"a": "Handy 1", "b": "Handy 2"}


# --- Daten gezielt loeschen: Auswahl -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("werte", "code"),
    [
        ({}, "leer"),
        ({"fahrer": [], "fahrzeug": "", "kategorie": None, "von": "", "bis": None}, "leer"),
        ({"fahrer": ["  "]}, "leer"),
        ({"von": "2026-13-01"}, "zeitraum"),
        ({"von": "gestern"}, "zeitraum"),
        ({"bis": 20260101}, "zeitraum"),
        ({"von": "2026-05-01", "bis": "2026-04-30"}, "zeitraum"),
        ({"kategorie": "dienstlich"}, "kategorie"),
        ({"handy": "zwei"}, "handy"),
        ({"handy": 0}, "handy"),
        ({"handy": 1.5}, "handy"),
        ({"handy": True}, "handy"),
    ],
)
def test_auswahl_abgelehnt(werte, code):
    with pytest.raises(AuswahlFehler) as fehler:
        auswahl_aus(**werte)
    assert fehler.value.code == code


def test_auswahl_gueltig():
    a = auswahl_aus(fahrer="Anna", handy=["2", 2.0], von="2026-01-01", bis=date(2026, 1, 1), kategorie=["open"])
    assert a.fahrer == ["Anna"] and a.handys == [2] and a.von == a.bis == date(2026, 1, 1)
    assert "Anna" in a.beschreibung() and "01.01.2026" in a.beschreibung()


@pytest.mark.parametrize(
    ("auswahl", "geloescht"),
    [
        ({"fahrer": "Anna"}, {"a1", "a2", "a3"}),
        # Fahrer auf zwei Handys: beide Handys
        ({"fahrer": "Thomas"}, {"t1", "t2", "t3", "z1"}),
        ({"handy": 3}, {"z1"}),
        # Fahrzeug per Kennzeichen zusammengefasst: Golf + Familienauto (gleiches Kennzeichen) + "golf" von Anna
        ({"fahrzeug": "B-XY 123"}, {"t1", "t2", "t3", "a2"}),
        ({"fahrzeug": "familienauto"}, {"t1", "t2", "t3", "a2"}),
        ({"fahrzeug": "Standardfahrzeug"}, {"a3", "z1"}),
        ({"fahrzeug": ["Polo", "Standardfahrzeug"]}, {"a1", "a3", "z1"}),
        ({"von": "2026-05-01"}, {"t2", "t3", "a2", "a3", "z1"}),
        ({"bis": "2026-03-10"}, {"t1", "a1"}),
        ({"von": "2026-05-20", "bis": "2026-05-20"}, {"t2", "a2", "z1"}),
        ({"kategorie": "business"}, {"t1", "a2", "z1"}),
        ({"kategorie": ["open", "commute"]}, {"t3", "a3"}),
        # kombiniert
        ({"fahrer": "Thomas", "kategorie": "business"}, {"t1", "z1"}),
        ({"fahrer": "Thomas", "fahrzeug": "Golf", "von": "2026-04-01"}, {"t2", "t3"}),
        ({"handy": 1, "fahrzeug": "Golf", "bis": "2026-04-01", "kategorie": "business"}, {"t1"}),
        # 0 Treffer
        ({"fahrer": "Niemand"}, set()),
        ({"fahrer": "Anna", "handy": 1}, set()),
        ({"fahrzeug": "Tesla"}, set()),
        ({"von": "2030-01-01"}, set()),
    ],
)
async def test_filter(hass, hass_client_no_auth, auswahl, geloescht):
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    await _bestand(hass, client, eintrag)
    vorher = _ids(eintrag)
    epoch = eintrag.runtime_data.speicher.epoch
    auswahl = {k: v.replace("2026", str(J)) if k in ("von", "bis") else v for k, v in auswahl.items()}
    antwort = await _loeschen(hass, **auswahl)
    await hass.async_block_till_done()
    assert antwort["fahrten"] == len(geloescht)
    assert _ids(eintrag) == vorher - geloescht
    # gezieltes Loeschen aendert die epoch nie (sonst holte der Vollabgleich alles zurueck)
    assert eintrag.runtime_data.speicher.epoch == epoch
    assert _sensor(hass, "fahrten_gespeichert").state == str(len(vorher - geloescht))


@pytest.mark.parametrize(
    "auswahl",
    [{}, {"fahrer": []}, {"von": "2026-02-30"}, {"von": "2026-05-01", "bis": "2026-01-01"}, {"kategorie": "x"}],
)
async def test_aktion_lehnt_ab_und_loescht_nichts(hass, hass_client_no_auth, auswahl):
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    await _bestand(hass, client, eintrag)
    vorher = _ids(eintrag)
    with pytest.raises(ServiceValidationError):
        await _loeschen(hass, **auswahl)
    assert _ids(eintrag) == vorher


async def test_spuren_statistik_sensoren_neu(hass, hass_client_no_auth):
    eintrag = await einrichten(hass, {OPT_SPUREN: True})
    client = await hass_client_no_auth()
    await _bestand(hass, client, eintrag)
    assert eintrag.runtime_data.speicher.anzahl_spuren() == 1
    instanz = mock.MagicMock()
    with (
        mock.patch("custom_components.fahrtenbuch_easy.statistik.recorder_bereit", return_value=True),
        mock.patch("homeassistant.components.recorder.get_instance", return_value=instanz),
        mock.patch("homeassistant.components.recorder.statistics.async_add_external_statistics") as hinzu,
    ):
        antwort = await _loeschen(hass, fahrer="Thomas")
        await hass.async_block_till_done()
    assert antwort == {"fahrten": 4, "spuren": 1}
    assert eintrag.runtime_data.speicher.anzahl_spuren() == 0
    gesamt = [a.args[2] for a in hinzu.call_args_list if a.args[1]["statistic_id"] == "fahrtenbuch_easy:km_gesamt"]
    assert gesamt and gesamt[-1][-1]["sum"] == 6
    # Thomas bleibt Fahrer (seine Handys sind weiter gekoppelt), mit 0 km
    werte = {f["fahrer"]: f for f in _sensor(hass, "fahrer").attributes["fahrer"]}
    assert werte["Thomas"]["fahrten_jahr"] == 0
    assert _sensor(hass, "geraete").state == "3"


# --- Neu senden nach gezieltem Loeschen (Loesch-Liste, §7) ---------------------------------------------------


async def test_neu_senden_nach_gezieltem_loeschen(hass, hass_client_no_auth):
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    await _bestand(hass, client, eintrag)
    await _loeschen(hass, fahrer="Anna", kategorie=["personal", "open"])
    assert _ids(eintrag) >= {"a2"} and not {"a1", "a3"} & _ids(eintrag)

    # "Alle Fahrten neu senden" (Vollabgleich) einer App ohne Loesch-Liste: a1/a3 kommen nicht zurueck
    alle = [fahrt("a1", km=1), fahrt("a2", km=2), fahrt("a3", km=3)]
    status, antwort = await senden(
        client, eintrag, body(alle, device="handy-2", driver="Anna", full=True, ids=["a1", "a2", "a3"])
    )
    assert status == 200
    assert sorted(antwort["deleted_in_ha"]) == ["a1", "a3"]
    assert {r["id"]: r["reason"] for r in antwort["rejected"]} == {"a1": "deleted_in_ha", "a3": "deleted_in_ha"}
    assert antwort["stored"] == 1
    assert not {"a1", "a3"} & _ids(eintrag)
    # andere Handys bekommen keine fremde Loesch-Liste
    _, antwort = await senden(client, eintrag, body([], device="handy-1", driver="Thomas"))
    assert "deleted_in_ha" not in antwort

    # "Trotzdem senden": force holt a1 zurueck und streicht es von der Liste
    status, antwort = await senden(client, eintrag, body([fahrt("a1", km=1, force=True)], device="handy-2"))
    assert status == 200 and antwort["stored"] == 1 and antwort["rejected"] == []
    assert antwort["deleted_in_ha"] == ["a3"]
    assert "a1" in _ids(eintrag)
    # in der App geloescht: von der Liste, Feld faellt weg (= leer)
    _, antwort = await senden(client, eintrag, body([], device="handy-2", deleted=["a3"]))
    assert "deleted_in_ha" not in antwort
    # force als Text zaehlt nicht
    await _loeschen(hass, handy=2, kategorie="business")
    _, antwort = await senden(client, eintrag, body([fahrt("a2", force="true")], device="handy-2"))
    assert antwort["rejected"] == [{"id": "a2", "reason": "deleted_in_ha"}]


async def test_loeschliste_begrenzt(hass, hass_client_no_auth):
    eintrag = await einrichten(hass)
    speicher = eintrag.runtime_data.speicher
    client = await hass_client_no_auth()
    await senden(client, eintrag, body([fahrt("x")]))
    speicher.daten["devices"]["geraet-a"]["trips"].update(
        {f"f{i}": {**fahrt(f"f{i}"), "category": "open"} for i in range(MAX_LOESCHLISTE + 10)}
    )
    await _loeschen(hass, kategorie="open")
    liste = speicher.loeschliste("geraet-a")
    assert len(liste) == MAX_LOESCHLISTE and liste[-1] == f"f{MAX_LOESCHLISTE + 9}"


# --- Konfigurieren -> Menue ---------------------------------------------------------------------------------


async def _menue(hass, eintrag, schritt):
    ergebnis = await hass.config_entries.options.async_init(eintrag.entry_id)
    assert ergebnis["type"] is FlowResultType.MENU
    return await hass.config_entries.options.async_configure(ergebnis["flow_id"], {"next_step_id": schritt})


async def test_menue_daten_loeschen(hass, hass_client_no_auth):
    eintrag = await einrichten(hass, {OPT_SPUREN: True})
    client = await hass_client_no_auth()
    await _bestand(hass, client, eintrag)
    optionen = dict(eintrag.options)

    ergebnis = await _menue(hass, eintrag, "daten_loeschen")
    assert ergebnis["type"] is FlowResultType.FORM and ergebnis["step_id"] == "daten_loeschen"
    flow = ergebnis["flow_id"]
    # leere Auswahl abgelehnt
    ergebnis = await hass.config_entries.options.async_configure(flow, {})
    assert ergebnis["errors"] == {"base": "auswahl_leer"}
    # 0 Treffer: Hinweis, nichts geloescht
    ergebnis = await hass.config_entries.options.async_configure(flow, {"fahrzeug": ["Polo"], "kategorie": ["commute"]})
    assert ergebnis["errors"] == {"base": "keine_treffer"}
    # ungueltiger Zeitraum
    ergebnis = await hass.config_entries.options.async_configure(flow, {"von": "2026-06-01", "bis": "2026-01-01"})
    assert ergebnis["errors"] == {"base": "auswahl_zeitraum"}
    # Vorschau
    ergebnis = await hass.config_entries.options.async_configure(flow, {"fahrer": ["Thomas"], "handy": ["1"]})
    assert ergebnis["step_id"] == "daten_loeschen_vorschau"
    assert ergebnis["description_placeholders"]["fahrten"] == "3"
    assert ergebnis["description_placeholders"]["spuren"] == "1"
    assert "Thomas" in ergebnis["description_placeholders"]["auswahl"]
    # ohne Haken: nichts passiert
    ergebnis = await hass.config_entries.options.async_configure(flow, {"bestaetigen": False})
    assert ergebnis["errors"] == {"bestaetigen": "nicht_bestaetigt"}
    assert {"t1", "t2", "t3"} <= _ids(eintrag)
    # mit Haken
    ergebnis = await hass.config_entries.options.async_configure(flow, {"bestaetigen": True})
    assert ergebnis["type"] is FlowResultType.ABORT and ergebnis["reason"] == "geloescht"
    assert ergebnis["description_placeholders"] == {"fahrten": "3", "spuren": "1"}
    await hass.async_block_till_done()
    assert not {"t1", "t2", "t3"} & _ids(eintrag)
    assert "z1" in _ids(eintrag)
    assert dict(eintrag.options) == optionen  # Optionen unberuehrt


async def test_menue_auswahllisten(hass, hass_client_no_auth):
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    await _bestand(hass, client, eintrag)
    listen = eintrag.runtime_data.auswahl_listen()
    assert listen["fahrer"] == ["Thomas", "Anna"]
    assert [n for n, _ in listen["handys"]] == [1, 2, 3]
    assert listen["handys"][1][1].startswith("Handy 2 · Anna")
    assert listen["fahrzeuge"] == ["Golf", "Polo", "Standardfahrzeug"]


async def test_menue_handy_entfernen(hass, hass_client_no_auth):
    eintrag = await einrichten(hass)
    ergebnis = await _menue(hass, eintrag, "handy_entfernen")
    assert ergebnis["type"] is FlowResultType.ABORT and ergebnis["reason"] == "keine_handys"

    client = await hass_client_no_auth()
    await _bestand(hass, client, eintrag)
    ergebnis = await _menue(hass, eintrag, "handy_entfernen")
    flow = ergebnis["flow_id"]
    ergebnis = await hass.config_entries.options.async_configure(flow, {"handy": "2", "fahrten_loeschen": True})
    assert ergebnis["errors"] == {"bestaetigen": "nicht_bestaetigt"}
    ergebnis = await hass.config_entries.options.async_configure(
        flow, {"handy": "2", "fahrten_loeschen": True, "bestaetigen": True}
    )
    assert ergebnis["type"] is FlowResultType.ABORT and ergebnis["reason"] == "handy_entfernt"
    assert ergebnis["description_placeholders"] == {"fahrten": "3"}
    await hass.async_block_till_done()
    assert _fahrer(hass) == ["Thomas"]
