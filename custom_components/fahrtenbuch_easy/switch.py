"""Schalter "Spuren speichern" und "Orte-Rangliste" (gleich mit dem Options-Dialog)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import OPT_ORTE, OPT_SPUREN, STANDARD_ORTE, STANDARD_SPUREN
from .einstellungen import EinstellungsEntitaet

SCHALTER = {
    OPT_SPUREN: ("mdi:map-marker-path", STANDARD_SPUREN),
    OPT_ORTE: ("mdi:map-marker-star", STANDARD_ORTE),
}


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities(OptionsSchalter(entry.runtime_data, name) for name in SCHALTER)


class OptionsSchalter(EinstellungsEntitaet, SwitchEntity):
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, fahrtenbuch, schluessel: str) -> None:
        super().__init__(fahrtenbuch, schluessel, "switch")
        self._schluessel = schluessel
        self._attr_icon, self._standard = SCHALTER[schluessel]

    @property
    def is_on(self) -> bool:
        return bool(self._fb.entry.options.get(self._schluessel, self._standard))

    async def async_turn_on(self, **kwargs: Any) -> None:
        self._option_setzen(self._schluessel, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        self._option_setzen(self._schluessel, False)
