"""Gemeinsame Basis der Einstellungs-Entitaeten (Schalter, Auswahl, Knopf)."""

from __future__ import annotations

from typing import Any

from homeassistant.helpers.entity import Entity

from .laufzeit import Fahrtenbuch
from .sensor import geraet


class EinstellungsEntitaet(Entity):
    """Entitaet am Geraet "Fahrtenbuch Easy" mit fester ID; Optionen sind die einzige Quelle."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, fahrtenbuch: Fahrtenbuch, schluessel: str, plattform: str) -> None:
        self._fb = fahrtenbuch
        self._attr_translation_key = schluessel
        self._attr_unique_id = f"{fahrtenbuch.entry.entry_id}_{schluessel}"
        self._attr_device_info = geraet(fahrtenbuch.entry.entry_id)
        self.entity_id = f"{plattform}.fahrtenbuch_easy_{schluessel}"

    def _option_setzen(self, schluessel: str, wert: Any) -> None:
        """Wie der Options-Dialog: Optionen aendern, der Update-Listener laedt den Eintrag neu."""
        entry = self._fb.entry
        if entry.options.get(schluessel) == wert:
            return
        self.hass.config_entries.async_update_entry(entry, options={**entry.options, schluessel: wert})
