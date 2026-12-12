"""Webhook-Empfang nach PROTOKOLL.md §2-§4. Nach aussen geht nie eine Ausnahme, nur ein Status."""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING

from aiohttp import web

from homeassistant.core import HomeAssistant

from .const import MAX_BODY_BYTES, SIGNATUR_KOPF
from .pruefung import Abgelehnt, pruefe_body

if TYPE_CHECKING:
    from .laufzeit import Fahrtenbuch

_LOGGER = logging.getLogger(__name__)


def _antwort(status: int, inhalt: dict) -> web.Response:
    return web.json_response(inhalt, status=status)


async def async_empfangen(
    hass: HomeAssistant, fahrtenbuch: Fahrtenbuch, request: web.Request
) -> web.Response:
    """Prueft und uebernimmt eine Sendung der App."""
    try:
        laenge = getattr(request, "content_length", None)
        if isinstance(laenge, int) and laenge > MAX_BODY_BYTES:
            return _antwort(413, {"ok": False, "error": "body_too_large"})
        try:
            body = await request.read()
        except web.HTTPRequestEntityTooLarge:
            return _antwort(413, {"ok": False, "error": "body_too_large"})
        jetzt_ms = int(time.time() * 1000)
        try:
            sendung = pruefe_body(
                fahrtenbuch.schluessel, body, request.headers.get(SIGNATUR_KOPF), jetzt_ms
            )
        except Abgelehnt as fehler:
            _LOGGER.debug("Sendung abgelehnt: %s (%s)", fehler.grund, fehler.status)
            return _antwort(fehler.status, {"ok": False, "error": fehler.grund})

        spuren_an = await fahrtenbuch.async_sendung_uebernehmen(sendung, jetzt_ms)
        return _antwort(
            200,
            {
                "ok": True,
                "stored": len(sendung.trips),
                "rejected": sendung.rejected,
                "tracks": spuren_an,
                "name": hass.config.location_name,
                "epoch": fahrtenbuch.speicher.epoch,
            },
        )
    except Exception:  # noqa: BLE001 - nie eine Ausnahme nach aussen
        _LOGGER.exception("Fehler beim Empfang einer Fahrtenbuch-Sendung")
        return _antwort(500, {"ok": False, "error": "internal"})
