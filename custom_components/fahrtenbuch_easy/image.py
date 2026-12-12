"""Bild-Entitaet "Kopplungscode": QR-Code nach PROTOKOLL.md §1 zum Scannen in der App."""

from __future__ import annotations

from typing import Any

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import CONF_KEY, CONF_WEBHOOK_ID
from .kopplung import qr_png, qr_text
from .laufzeit import Fahrtenbuch
from .sensor import geraet


async def async_setup_entry(
    hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([Kopplungscode(hass, entry.runtime_data)])


class Kopplungscode(ImageEntity):
    """PNG des QR-Codes; ohne erreichbaren Weg nicht verfuegbar (nie ein Code ohne URL)."""

    _attr_has_entity_name = True
    _attr_translation_key = "kopplungscode"
    _attr_content_type = "image/png"
    _attr_icon = "mdi:qrcode"

    def __init__(self, hass: HomeAssistant, fahrtenbuch: Fahrtenbuch) -> None:
        super().__init__(hass)
        self._fb = fahrtenbuch
        self._attr_unique_id = f"{fahrtenbuch.entry.entry_id}_kopplungscode"
        self._attr_device_info = geraet(fahrtenbuch.entry.entry_id)
        self._attr_image_last_updated = dt_util.utcnow()
        self.entity_id = "image.fahrtenbuch_easy_kopplungscode"
        self._png: bytes | None = None

    @property
    def available(self) -> bool:
        return bool(self._fb.wege)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        # nur die Zahl der Wege, nie Schluessel oder Webhook-ID
        return {"wege": len(self._fb.wege)}

    def text(self) -> str | None:
        if not self._fb.wege:
            return None
        daten = self._fb.entry.data
        return qr_text(
            self.hass.config.location_name or "Home Assistant",
            daten[CONF_WEBHOOK_ID],
            daten[CONF_KEY],
            self._fb.wege,
        )

    async def async_image(self) -> bytes | None:
        text = self.text()
        if text is None:
            return None
        if self._png is None:
            self._png = await self.hass.async_add_executor_job(qr_png, text)
        return self._png
