"""Dashboard "Fahrtenbuch Easy" in der Seitenleiste."""

from __future__ import annotations

from pathlib import Path

import yaml
from homeassistant.components.frontend import DATA_PANELS
from homeassistant.setup import async_setup_component

from custom_components.fahrtenbuch_easy.dashboard import DATEI, URL_PFAD, _dashboards

from .hilfe import body, einrichten, fahrt, senden

WURZEL = Path(__file__).parent.parent


def test_dashboard_dateien_gleich():
    """Mitgelieferte Datei = dashboard.yaml im Repo (Anleitung Raw-Editor)."""
    assert DATEI.read_text(encoding="utf-8") == (WURZEL / "dashboard.yaml").read_text(encoding="utf-8")
    daten = yaml.safe_load(DATEI.read_text(encoding="utf-8"))
    assert daten["title"] == "Fahrtenbuch Easy"
    assert [v["title"] for v in daten["views"]] == ["Übersicht", "Fahrten", "Fahrzeuge", "Steuer", "Einstellungen"]


def test_dashboard_entitaeten_existieren_als_ids():
    """Jede im Dashboard genannte Entitaet gehoert zu den Entitaeten der Integration."""
    from custom_components.fahrtenbuch_easy.sensor import SENSOREN

    erlaubt = {f"sensor.fahrtenbuch_easy_{b.key}" for b in SENSOREN}
    erlaubt |= {
        "image.fahrtenbuch_easy_kopplungscode",
        "switch.fahrtenbuch_easy_spuren",
        "switch.fahrtenbuch_easy_orte",
        "select.fahrtenbuch_easy_aufbewahrung",
        "select.fahrtenbuch_easy_fahrer_filter",
        "button.fahrtenbuch_easy_alle_daten_loeschen",
    }
    from custom_components.fahrtenbuch_easy.const import STATISTIKEN

    erlaubt |= {f"fahrtenbuch_easy:{n}" for n in STATISTIKEN}
    text = DATEI.read_text(encoding="utf-8")
    import re

    genannt = set(re.findall(r"(?:sensor|image|switch|select|button)\.fahrtenbuch_easy_[a-z_]+|fahrtenbuch_easy:[a-z_]+", text))
    assert genannt
    assert genannt <= erlaubt, genannt - erlaubt


async def test_dashboard_in_seitenleiste(hass):
    assert await async_setup_component(hass, "lovelace", {})
    eintrag = await einrichten(hass)
    panels = hass.data.get(DATA_PANELS, {})
    assert URL_PFAD in panels
    dashboards = _dashboards(hass)
    assert URL_PFAD in dashboards
    konfig = await dashboards[URL_PFAD].async_load(False)
    assert konfig["title"] == "Fahrtenbuch Easy"
    assert len(konfig["views"]) == 5

    assert await hass.config_entries.async_unload(eintrag.entry_id)
    await hass.async_block_till_done()
    assert URL_PFAD not in hass.data.get(DATA_PANELS, {})
    assert URL_PFAD not in _dashboards(hass)


async def test_ohne_lovelace_laeuft_integration(hass):
    eintrag = await einrichten(hass)
    assert eintrag.runtime_data is not None
    assert hass.states.get("sensor.fahrtenbuch_easy_km_jahr") is not None


def _karten(knoten):
    if isinstance(knoten, dict):
        yield knoten
        for wert in knoten.values():
            yield from _karten(wert)
    elif isinstance(knoten, list):
        for wert in knoten:
            yield from _karten(wert)


def test_dashboard_optik():
    """Sections-Ansichten, farbige Kacheln, alle vier Kategorien gestapelt, keine Tabellen."""
    daten = yaml.safe_load(DATEI.read_text(encoding="utf-8"))
    assert all(v.get("type") == "sections" for v in daten["views"])
    karten = list(_karten(daten))
    kacheln = [k for k in karten if k.get("type") == "tile"]
    assert kacheln and all(k.get("color") for k in kacheln)
    graph = [k for k in karten if k.get("type") == "statistics-graph"][0]
    assert graph["chart_type"] == "bar-stack"
    assert [e["entity"] for e in graph["entities"]] == [
        "fahrtenbuch_easy:km_dienstlich",
        "fahrtenbuch_easy:km_arbeitsweg",
        "fahrtenbuch_easy:km_privat",
        "fahrtenbuch_easy:km_offen",
    ]
    assert all("(" not in e["name"] for e in graph["entities"])
    for karte in karten:
        if karte.get("type") == "markdown":
            assert "|:--" not in karte["content"], "keine Markdown-Tabellen"


def _markdown_rendern(hass) -> list[str]:
    from homeassistant.helpers.template import Template

    daten = yaml.safe_load(DATEI.read_text(encoding="utf-8"))
    return [
        str(Template(k["content"], hass).async_render(parse_result=False))
        for k in _karten(daten)
        if k.get("type") == "markdown"
    ]


def _ohne_platzhalter(texte: list[str]) -> None:
    for text in texte:
        for wort in ("unknown", "None", "unavailable", "Unbekannt"):
            assert wort not in text, (wort, text)


async def test_markdown_ohne_daten_ohne_unknown(hass):
    await einrichten(hass)
    texte = _markdown_rendern(hass)
    _ohne_platzhalter(texte)
    assert any("Noch keine Fahrten" in t for t in texte)


async def test_markdown_ohne_sensoren_ohne_unknown(hass):
    """Auch ohne geladene Integration (Zustaende fehlen) kein None/unknown."""
    _ohne_platzhalter(_markdown_rendern(hass))


async def test_markdown_mit_fahrten(hass, hass_client_no_auth):
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    status, _ = await senden(
        client,
        eintrag,
        body(
            [
                fahrt("a", km=4.9, category="business", purpose="Kundentermin"),
                fahrt("b", km=12, category="commute", vehicle="", purpose=""),
                fahrt("c", km=3.25, category="open", to=""),
            ]
        ),
    )
    assert status == 200
    await hass.async_block_till_done()
    texte = _markdown_rendern(hass)
    _ohne_platzhalter(texte)
    alles = "\n".join(texte)
    assert "4,9 km" in alles and "🟢 dienstlich" in alles and "🔵 Arbeitsweg" in alles
    assert "🟠 offen" in alles
    assert "Standardfahrzeug" in alles
    assert "Kunde Nord" in alles


async def test_markdown_mehrere_fahrer(hass, hass_client_no_auth):
    """Mit zwei Fahrern: Fahrer-Chip in der Liste, km je Fahrer am Fahrzeug, Name je Handy; HTML entschaerft."""
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    await senden(client, eintrag, body([fahrt("a", km=4, vehicle="Golf")], device="h1", driver="Thomas"))
    await senden(client, eintrag, body([fahrt("b", km=6, vehicle="golf")], device="h2", driver="<i>Anna</i>"))
    await hass.async_block_till_done()
    texte = _markdown_rendern(hass)
    _ohne_platzhalter(texte)
    alles = "\n".join(texte)
    assert "👤 Thomas" in alles and "👤 iAnna/i" in alles
    assert "👤 Thomas: 4,0 km" in alles and "10,0 km" in alles
    assert "<i>" not in alles
    assert "📱 **Thomas**" in alles


async def test_markdown_ein_fahrer_ohne_chip(hass, hass_client_no_auth):
    eintrag = await einrichten(hass)
    client = await hass_client_no_auth()
    await senden(client, eintrag, body([fahrt("a", km=4)]))
    await hass.async_block_till_done()
    alles = "\n".join(_markdown_rendern(hass))
    assert "👤" not in alles


def test_changelog_zur_version():
    """Jede Version im Manifest hat einen Changelog-Abschnitt (de und en): daraus entsteht das Release."""
    import json

    version = json.loads(
        (WURZEL / "custom_components/fahrtenbuch_easy/manifest.json").read_text(encoding="utf-8")
    )["version"]
    readme = (WURZEL / "README.md").read_text(encoding="utf-8")
    deutsch = readme.split("## Änderungen", 1)[1]
    englisch = readme.split("## Changelog", 1)[1]
    assert f"### {version}" in deutsch.split("\n## ", 1)[0]
    assert f"### {version}" in englisch.split("\n## ", 1)[0]


def test_readme_erst_deutsch_dann_englisch():
    """Deutscher Teil vollstaendig vor dem englischen, ohne englische Badge-Bilder."""
    readme = (WURZEL / "README.md").read_text(encoding="utf-8")
    trenner = "# Fahrtenbuch Easy for Home Assistant (English)"
    assert readme.count(trenner) == 1
    deutsch, englisch = readme.split(trenner)
    assert "my.home-assistant.io/badges/" not in deutsch
    assert "## Änderungen" in deutsch and "## Changelog" in englisch
    for kopf in ("## Installation mit zwei Klicks", "## Einrichten", "## Datenschutz"):
        assert kopf in deutsch


def test_markenbilder_am_richtigen_ort():
    """Marketplace und HA suchen custom_components/<domain>/brand/<bild> (brands-Repo, marketplace-icons.ts)."""
    brand = WURZEL / "custom_components/fahrtenbuch_easy/brand"
    for name, groesse in (("icon.png", 256), ("icon@2x.png", 512)):
        daten = (brand / name).read_bytes()
        assert daten[:8] == b"\x89PNG\r\n\x1a\n"
        breite = int.from_bytes(daten[16:20], "big")
        hoehe = int.from_bytes(daten[20:24], "big")
        assert (breite, hoehe) == (groesse, groesse)


def test_kopplungscode_in_standardgroesse():
    """QR-Code nie ueber die volle Breite (Thomas 14.12.2026: "so einen grossen QR-Code habe ich im Leben noch
    nicht gesehen"): jede Abschnittskarte mit dem Kopplungscode belegt hoechstens die halbe Breite (6 von 12)."""
    konfig = yaml.safe_load(DATEI.read_text(encoding="utf-8"))
    gefunden = 0
    for ansicht in konfig["views"]:
        for abschnitt in ansicht.get("sections", []):
            for karte in abschnitt.get("cards", []):
                if "image.fahrtenbuch_easy_kopplungscode" not in yaml.safe_dump(karte):
                    continue
                gefunden += 1
                spalten = (karte.get("grid_options") or {}).get("columns")
                assert isinstance(spalten, int) and 3 <= spalten <= 6, (karte.get("type"), spalten)
    assert gefunden == 2


def test_versionsstand():
    """Jede Aenderung an der ausgelieferten Integration braucht eine neue Version (sonst kein Update in HA;
    14.12.2026: neues Logo kam ohne Versionssprung nie bei Thomas an). Pflege: tools/versionsstand.py."""
    import json
    import sys

    sys.path.insert(0, str(WURZEL / "tools"))
    import versionsstand

    stand = json.loads((WURZEL / "versionsstand.json").read_text(encoding="utf-8"))
    aktuell = versionsstand.pruefsumme()
    if aktuell != stand["sha256"]:
        assert versionsstand.version() != stand["version"], (
            "custom_components geaendert, Version im Manifest gleich: Version hochzaehlen, Changelog, "
            "dann python3 tools/versionsstand.py schreiben"
        )
        raise AssertionError("neue Version, versionsstand.json fehlt: python3 tools/versionsstand.py schreiben")
    assert versionsstand.version() == stand["version"], "versionsstand.json: python3 tools/versionsstand.py schreiben"
