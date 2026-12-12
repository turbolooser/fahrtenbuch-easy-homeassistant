"""Auswahl "Aufbewahrung" (gleich mit dem Options-Dialog) und Fahrer-Filter des Dashboards."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import AUFBEWAHRUNG_WAHL, FILTER_ALLE, OPT_AUFBEWAHRUNG, STANDARD_AUFBEWAHRUNG
from .einstellungen import EinstellungsEntitaet


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([Aufbewahrung(entry.runtime_data), FahrerFilter(entry.runtime_data)])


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


class FahrerFilter(EinstellungsEntitaet, SelectEntity):
    """Fahrer-Filter: "alle" oder ein Fahrername; Optionen kommen aus den gekoppelten Handys.

    Der Wert steht im Speicher der Integration (nicht in den Optionen), damit ein Wechsel nicht neu laedt.
    """

    _attr_icon = "mdi:account-filter"

    def __init__(self, fahrtenbuch) -> None:
        super().__init__(fahrtenbuch, "fahrer_filter", "select")

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(self.hass, self._fb.signal, self._aktualisiert))

    @callback
    def _aktualisiert(self) -> None:
        self.async_write_ha_state()

    @property
    def options(self) -> list[str]:
        return self._fb.filter_optionen

    @property
    def current_option(self) -> str:
        wahl = self._fb.auswertung.fahrer_filter
        return wahl if wahl in self._fb.filter_optionen else FILTER_ALLE

    async def async_select_option(self, option: str) -> None:
        await self._fb.async_filter_setzen(option)
