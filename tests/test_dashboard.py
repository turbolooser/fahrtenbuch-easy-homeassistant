"""Dashboard "Fahrtenbuch Easy" in der Seitenleiste."""

from __future__ import annotations

from pathlib import Path

import yaml
from homeassistant.components.frontend import DATA_PANELS
from homeassistant.setup import async_setup_component

from custom_components.fahrtenbuch_easy.dashboard import DATEI, URL_PFAD, _dashboards

from .hilfe import einrichten

WURZEL = Path(__file__).parent.parent


def test_dashboard_dateien_gleich():
    """Mitgelieferte Datei = dashboard.yaml im Repo (Anleitung Raw-Editor)."""
    assert DATEI.read_text(encoding="utf-8") == (WURZEL / "dashboard.yaml").read_text(encoding="utf-8")
    daten = yaml.safe_load(DATEI.read_text(encoding="utf-8"))
    assert daten["title"] == "Fahrtenbuch Easy"
    assert [v["title"] for v in daten["views"]] == ["Übersicht", "Fahrten", "Fahrzeuge", "Steuer"]


def test_dashboard_entitaeten_existieren_als_ids():
    """Jede im Dashboard genannte Entitaet gehoert zu den Entitaeten der Integration."""
    from custom_components.fahrtenbuch_easy.sensor import SENSOREN

    erlaubt = {f"sensor.fahrtenbuch_easy_{b.key}" for b in SENSOREN}
    erlaubt |= {"image.fahrtenbuch_easy_kopplungscode"}
    erlaubt |= {
        f"fahrtenbuch_easy:{n}" for n in ("km_gesamt", "km_dienstlich", "km_arbeitsweg", "km_privat")
    }
    text = DATEI.read_text(encoding="utf-8")
    import re

    genannt = set(re.findall(r"(?:sensor|image)\.fahrtenbuch_easy_[a-z_]+|fahrtenbuch_easy:[a-z_]+", text))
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
    assert len(konfig["views"]) == 4

    assert await hass.config_entries.async_unload(eintrag.entry_id)
    await hass.async_block_till_done()
    assert URL_PFAD not in hass.data.get(DATA_PANELS, {})
    assert URL_PFAD not in _dashboards(hass)


async def test_ohne_lovelace_laeuft_integration(hass):
    eintrag = await einrichten(hass)
    assert eintrag.runtime_data is not None
    assert hass.states.get("sensor.fahrtenbuch_easy_km_jahr") is not None
