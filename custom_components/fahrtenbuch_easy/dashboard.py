"""Dashboard "Fahrtenbuch" in der Seitenleiste, automatisch beim Einrichten.

Inhalt ist die mitgelieferte `dashboard.yaml` (YAML-Dashboard, nur lesend). Die Lovelace-Interna
unterscheiden sich je HA-Version: alles versionsrobust und mit Fehlerfang; scheitert es, laeuft die
Integration trotzdem und das README beschreibt den Weg ueber den Raw-Konfigurationseditor.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

URL_PFAD = "fahrtenbuch-easy"
TITEL = "Fahrtenbuch Easy"
ICON = "mdi:car"
DATEI = Path(__file__).parent / "dashboard.yaml"


def _dashboards(hass: HomeAssistant) -> dict[str | None, Any] | None:
    """Die Dashboard-Tabelle der Lovelace-Komponente (Dataclass neuer, dict aelter)."""
    daten = hass.data.get("lovelace")
    if daten is None:
        return None
    dashboards = getattr(daten, "dashboards", None)
    if dashboards is None and isinstance(daten, dict):
        dashboards = daten.get("dashboards")
    return dashboards if isinstance(dashboards, dict) else None


def async_dashboard_anlegen(hass: HomeAssistant) -> bool:
    """Registriert Dashboard und Panel. Rueckgabe: angelegt (dann beim Entladen wieder entfernen)."""
    try:
        if "lovelace" not in hass.config.components:
            _LOGGER.info("Lovelace nicht geladen: kein automatisches Dashboard")
            return False
        dashboards = _dashboards(hass)
        if dashboards is None:
            _LOGGER.warning("Lovelace-Dashboards nicht gefunden: Dashboard bitte von Hand anlegen")
            return False
        if URL_PFAD in dashboards:
            _LOGGER.warning("Dashboard-Pfad %s ist schon belegt: kein automatisches Dashboard", URL_PFAD)
            return False

        from homeassistant.components import frontend
        from homeassistant.components.lovelace.dashboard import LovelaceYAML

        konfig = {
            "mode": "yaml",
            "filename": str(DATEI),
            "title": TITEL,
            "icon": ICON,
            "show_in_sidebar": True,
            "require_admin": False,
        }
        dashboards[URL_PFAD] = LovelaceYAML(hass, URL_PFAD, konfig)
        try:
            frontend.async_register_built_in_panel(
                hass,
                "lovelace",
                frontend_url_path=URL_PFAD,
                sidebar_title=TITEL,
                sidebar_icon=ICON,
                require_admin=False,
                config={"mode": "yaml"},
            )
        except Exception:
            dashboards.pop(URL_PFAD, None)
            raise
        return True
    except Exception:  # noqa: BLE001 - Dashboard ist Zugabe, nie Grund fuer einen Abbruch
        _LOGGER.warning("Dashboard konnte nicht angelegt werden", exc_info=True)
        return False


def async_dashboard_entfernen(hass: HomeAssistant) -> None:
    try:
        from homeassistant.components import frontend

        frontend.async_remove_panel(hass, URL_PFAD)
    except Exception:  # noqa: BLE001
        _LOGGER.debug("Panel liess sich nicht entfernen", exc_info=True)
    try:
        dashboards = _dashboards(hass)
        if dashboards is not None:
            dashboards.pop(URL_PFAD, None)
    except Exception:  # noqa: BLE001
        _LOGGER.debug("Dashboard liess sich nicht austragen", exc_info=True)
