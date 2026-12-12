"""Knopf "Alle Fahrtdaten loeschen": Fahrten, Spuren, Statistik weg, Kopplung bleibt. Kein Export."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .einstellungen import EinstellungsEntitaet


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([AllesLoeschen(entry.runtime_data)])


class AllesLoeschen(EinstellungsEntitaet, ButtonEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:delete-forever"

    def __init__(self, fahrtenbuch) -> None:
        super().__init__(fahrtenbuch, "alle_daten_loeschen", "button")

    async def async_press(self) -> None:
        await self._fb.async_alles_loeschen()
