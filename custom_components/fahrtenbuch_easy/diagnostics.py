"""Diagnose ohne Schluessel, Webhook-ID, URLs und Fahrtinhalte."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from .laufzeit import Fahrtenbuch


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry) -> dict[str, Any]:
    fb: Fahrtenbuch = entry.runtime_data
    geraete = fb.speicher.daten.get("devices", {})
    return {
        "optionen": dict(entry.options),
        "wege": len(fb.wege),
        "cloudhook": bool(entry.data.get("cloudhook_url")),
        "geraete": [
            {
                "nummer": g.get("nummer"),
                "app": g.get("app", ""),
                "fahrten": len(g.get("trips", {})),
                "zuletzt": g.get("last_seen"),
                "abgemeldet": g.get("abgemeldet") is not None,
                "loeschliste": len(g.get("geloescht") or []),
            }
            for g in geraete.values()
        ],
        "spuren": fb.speicher.anzahl_spuren(),
        "auswertung_ok": fb.auswertung_ok,
        "fahrten_gesamt": fb.auswertung.fahrten_gesamt,
    }
