"""Langzeitstatistik der Kilometer als externe Statistik (`fahrtenbuch_easy:km_*`).

Stuendliche, kumulierte Summen nach Fahrtbeginn. Bei jeder Aenderung wird die ganze Reihe rueckwirkend neu
geschrieben (erst geleert, dann neu importiert), damit nachtraeglich geaenderte oder geloeschte Fahrten
stimmen. Fehler im Recorder brechen nie den Empfang ab.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from homeassistant.core import HomeAssistant

from .auswertung import stundensummen
from .const import DOMAIN, STATISTIKEN

_LOGGER = logging.getLogger(__name__)

NAMEN = {
    "km_gesamt": "Fahrtenbuch km gesamt",
    "km_dienstlich": "Fahrtenbuch km dienstlich",
    "km_arbeitsweg": "Fahrtenbuch km Arbeitsweg",
    "km_privat": "Fahrtenbuch km privat",
    "km_offen": "Fahrtenbuch km offen",
}


def statistik_ids() -> list[str]:
    return [f"{DOMAIN}:{name}" for name in STATISTIKEN]


def metadaten(name: str) -> dict[str, Any]:
    """StatisticMetaData passend zur installierten HA-Version (Felder nur, wenn bekannt)."""
    from homeassistant.components.recorder.models import StatisticMetaData

    felder: set[str] = set(getattr(StatisticMetaData, "__annotations__", {}))
    felder |= set(getattr(StatisticMetaData, "__required_keys__", set()))
    felder |= set(getattr(StatisticMetaData, "__optional_keys__", set()))
    meta: dict[str, Any] = {
        "has_sum": True,
        "name": NAMEN[name],
        "source": DOMAIN,
        "statistic_id": f"{DOMAIN}:{name}",
        "unit_of_measurement": "km",
    }
    if "has_mean" in felder:
        meta["has_mean"] = False
    if "mean_type" in felder:
        try:
            from homeassistant.components.recorder.models import StatisticMeanType

            meta["mean_type"] = StatisticMeanType.NONE
        except ImportError:  # pragma: no cover - aeltere Versionen
            pass
    if "unit_class" in felder:
        meta["unit_class"] = "distance"
    return meta


def zeilen(
    fahrten: list[dict[str, Any]], kategorie: str | None, jetzt: datetime | None = None
) -> list[dict[str, Any]]:
    """StatisticData-Zeilen: Nullzeile eine Stunde vor der ersten Fahrt, dann kumulierte Summen.

    Ohne Fahrten eine Nullzeile zur letzten vollen Stunde, damit die Statistik existiert (Karte zeigt
    sonst "Keine Statistik gefunden").
    """
    summen = stundensummen(fahrten, kategorie)
    if not summen:
        jetzt = jetzt or datetime.now(timezone.utc)
        stunde = int(jetzt.timestamp()) // 3600 * 3600 - 3600
        return [{"start": datetime.fromtimestamp(stunde, tz=timezone.utc), "state": 0.0, "sum": 0.0}]
    stunden = sorted(summen)
    ergebnis: list[dict[str, Any]] = [
        {
            "start": datetime.fromtimestamp(stunden[0] - 3600, tz=timezone.utc),
            "state": 0.0,
            "sum": 0.0,
        }
    ]
    laufend = 0.0
    for stunde in stunden:
        laufend += summen[stunde]
        ergebnis.append(
            {
                "start": datetime.fromtimestamp(stunde, tz=timezone.utc),
                "state": round(laufend, 3),
                "sum": round(laufend, 3),
            }
        )
    return ergebnis


def recorder_bereit(hass: HomeAssistant) -> bool:
    return "recorder" in hass.config.components


async def async_statistik_schreiben(hass: HomeAssistant, fahrten: list[dict[str, Any]]) -> None:
    """Schreibt alle vier Reihen neu. Ohne Recorder: nichts."""
    if not recorder_bereit(hass):
        return
    try:
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.statistics import (
            async_add_external_statistics,
        )

        get_instance(hass).async_clear_statistics(statistik_ids())
        for name, kategorie in STATISTIKEN.items():
            async_add_external_statistics(hass, metadaten(name), zeilen(fahrten, kategorie))
    except Exception:  # noqa: BLE001 - Statistik darf den Empfang nie stoeren
        _LOGGER.exception("Langzeitstatistik konnte nicht geschrieben werden")


async def async_statistik_loeschen(hass: HomeAssistant) -> None:
    if not recorder_bereit(hass):
        return
    try:
        from homeassistant.components.recorder import get_instance

        get_instance(hass).async_clear_statistics(statistik_ids())
    except Exception:  # noqa: BLE001
        _LOGGER.exception("Langzeitstatistik konnte nicht geloescht werden")
