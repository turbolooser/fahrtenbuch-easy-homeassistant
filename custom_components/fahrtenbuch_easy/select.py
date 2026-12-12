"""Auswahl "Aufbewahrung" (gleich mit dem Options-Dialog)."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import AUFBEWAHRUNG_WAHL, OPT_AUFBEWAHRUNG, STANDARD_AUFBEWAHRUNG
from .einstellungen import EinstellungsEntitaet


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([Aufbewahrung(entry.runtime_data)])


class Aufbewahrung(EinstellungsEntitaet, SelectEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:calendar-clock"
    _attr_options = AUFBEWAHRUNG_WAHL

    def __init__(self, fahrtenbuch) -> None:
        super().__init__(fahrtenbuch, OPT_AUFBEWAHRUNG, "select")

    @property
    def current_option(self) -> str:
        wert = str(self._fb.entry.options.get(OPT_AUFBEWAHRUNG, STANDARD_AUFBEWAHRUNG))
        return wert if wert in AUFBEWAHRUNG_WAHL else STANDARD_AUFBEWAHRUNG

    async def async_select_option(self, option: str) -> None:
        if option in AUFBEWAHRUNG_WAHL:
            self._option_setzen(OPT_AUFBEWAHRUNG, option)
