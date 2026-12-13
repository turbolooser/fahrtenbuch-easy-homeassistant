"""Fahrtenbuch Easy: nimmt signierte Fahrten der App an und macht daraus Sensoren und Statistik."""

from __future__ import annotations

from datetime import timedelta

from aiohttp import web

from homeassistant.components import webhook
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
import homeassistant.helpers.config_validation as cv
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.typing import ConfigType

from .const import CONF_WEBHOOK_ID, DOMAIN, NAME
from .dashboard import async_dashboard_anlegen, async_dashboard_entfernen
from .kopplung import async_cloudhook_loeschen, async_wege
from .laufzeit import Fahrtenbuch
from .statistik import async_statistik_loeschen
from .store import FahrtenSpeicher
from .empfang import async_empfangen
from .services import async_dienste_anmelden

PLATFORMS = [Platform.SENSOR, Platform.IMAGE, Platform.SWITCH, Platform.SELECT, Platform.BUTTON]

type FahrtenbuchEntry = ConfigEntry[Fahrtenbuch]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Aktionen daten_loeschen und handy_entfernen (ab 0.6.0)."""
    async_dienste_anmelden(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: FahrtenbuchEntry) -> bool:
    fahrtenbuch = Fahrtenbuch(hass, entry)
    await fahrtenbuch.async_start()
    fahrtenbuch.wege = await async_wege(hass, entry)
    entry.runtime_data = fahrtenbuch

    async def _empfang(
        hass: HomeAssistant, webhook_id: str, request: web.Request
    ) -> web.Response:
        return await async_empfangen(hass, fahrtenbuch, request)

    webhook.async_register(
        hass, DOMAIN, NAME, entry.data[CONF_WEBHOOK_ID], _empfang, allowed_methods=["POST"]
    )
    entry.async_on_unload(lambda: webhook.async_unregister(hass, entry.data[CONF_WEBHOOK_ID]))
    entry.async_on_unload(
        async_track_time_interval(hass, fahrtenbuch.async_aufbewahrung_pruefen, timedelta(hours=6))
    )
    entry.async_on_unload(entry.add_update_listener(_optionen_geaendert))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # Dashboard "Fahrtenbuch Easy" in der Seitenleiste; scheitert es, laeuft alles andere weiter
    if async_dashboard_anlegen(hass):
        entry.async_on_unload(lambda: async_dashboard_entfernen(hass))
    return True


async def _optionen_geaendert(hass: HomeAssistant, entry: FahrtenbuchEntry) -> None:
    """Neu laden: Spuren aus loescht gespeicherte Spuren, Aufbewahrung greift sofort."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: FahrtenbuchEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Eintrag geloescht: Daten, Statistik und Cloudhook mit entfernen."""
    await FahrtenSpeicher(hass, entry.entry_id).async_entfernen()
    await async_statistik_loeschen(hass)
    await async_cloudhook_loeschen(hass, entry)
