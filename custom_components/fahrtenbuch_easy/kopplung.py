"""Kopplungscode nach PROTOKOLL.md §1: Wege zur Instanz sammeln, QR-Text bauen, PNG erzeugen."""

from __future__ import annotations

import base64
import io
import json
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.network import NoURLAvailableError, get_url

from .const import CONF_CLOUDHOOK_URL, CONF_KEY, CONF_WEBHOOK_ID, PROTOKOLL_VERSION, QR_PRAEFIX

_LOGGER = logging.getLogger(__name__)


def cloud_aktiv(hass: HomeAssistant) -> bool:
    """Nabu Casa eingeloggt mit aktivem Abo? Fehler zaehlen als nein."""
    if "cloud" not in hass.config.components:
        return False
    try:
        from homeassistant.components import cloud

        return bool(cloud.async_active_subscription(hass))
    except Exception:  # noqa: BLE001
        return False


async def async_cloudhook(hass: HomeAssistant, entry: ConfigEntry) -> str | None:
    """Vorhandenen Cloudhook nehmen oder neu anlegen; ohne Cloud oder bei Fehler None."""
    if not cloud_aktiv(hass):
        return None
    vorhanden = entry.data.get(CONF_CLOUDHOOK_URL)
    if vorhanden:
        return vorhanden
    try:
        from homeassistant.components import cloud

        url = await cloud.async_create_cloudhook(hass, entry.data[CONF_WEBHOOK_ID])
    except Exception:  # noqa: BLE001
        _LOGGER.warning("Nabu-Casa-Cloudhook konnte nicht angelegt werden")
        return None
    hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_CLOUDHOOK_URL: url})
    return url


async def async_cloudhook_loeschen(hass: HomeAssistant, entry: ConfigEntry) -> None:
    if not entry.data.get(CONF_CLOUDHOOK_URL) or "cloud" not in hass.config.components:
        return
    try:
        from homeassistant.components import cloud

        await cloud.async_delete_cloudhook(hass, entry.data[CONF_WEBHOOK_ID])
    except Exception:  # noqa: BLE001
        _LOGGER.debug("Cloudhook liess sich nicht loeschen")


def _url(hass: HomeAssistant, **kwargs) -> str | None:
    try:
        return get_url(hass, allow_cloud=False, **kwargs)
    except NoURLAvailableError:
        return None
    except Exception:  # noqa: BLE001
        return None


async def async_wege(hass: HomeAssistant, entry: ConfigEntry) -> list[str]:
    """URLs in Protokoll-Reihenfolge: Cloudhook, extern, intern; nur vorhandene, ohne Doppel."""
    pfad = f"/api/webhook/{entry.data[CONF_WEBHOOK_ID]}"
    wege: list[str] = []
    cloudhook = await async_cloudhook(hass, entry)
    if cloudhook:
        wege.append(cloudhook)
    extern = _url(hass, allow_internal=False, prefer_external=True)
    if extern:
        wege.append(extern.rstrip("/") + pfad)
    intern = _url(hass, allow_external=False)
    if intern:
        wege.append(intern.rstrip("/") + pfad)
    return list(dict.fromkeys(wege))


def qr_text(name: str, webhook_id: str, key: str, wege: list[str]) -> str:
    """`FBEASY1:<base64url ohne Padding von UTF-8-JSON>`."""
    inhalt = {"v": PROTOKOLL_VERSION, "name": name, "id": webhook_id, "key": key, "urls": wege}
    roh = json.dumps(inhalt, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return QR_PRAEFIX + base64.urlsafe_b64encode(roh).decode("ascii").rstrip("=")


def qr_lesen(text: str) -> dict:
    """Gegenstueck zu `qr_text` (fuer Tests und Diagnose)."""
    if not text.startswith(QR_PRAEFIX):
        raise ValueError("kein Fahrtenbuch-Kopplungscode")
    teil = text[len(QR_PRAEFIX) :]
    teil += "=" * (-len(teil) % 4)
    return json.loads(base64.urlsafe_b64decode(teil).decode("utf-8"))


def qr_png(text: str) -> bytes:
    """QR-Code als PNG (segno, Fehlerkorrektur M)."""
    import segno

    puffer = io.BytesIO()
    segno.make(text, error="m", micro=False).save(puffer, kind="png", scale=8, border=4)
    return puffer.getvalue()


def schluessel(entry: ConfigEntry) -> bytes:
    return base64.b64decode(entry.data[CONF_KEY])
