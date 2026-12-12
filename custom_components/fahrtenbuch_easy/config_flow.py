"""Einrichten ohne Eingaben (Webhook-ID + Schluessel werden erzeugt) und Optionen."""

from __future__ import annotations

import base64
import secrets
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .const import (
    AUFBEWAHRUNG_WAHL,
    CONF_KEY,
    CONF_WEBHOOK_ID,
    DOMAIN,
    NAME,
    OPT_AUFBEWAHRUNG,
    OPT_ORTE,
    OPT_SPUREN,
    STANDARD_AUFBEWAHRUNG,
    STANDARD_ORTE,
    STANDARD_SPUREN,
)


def neue_zugangsdaten() -> dict[str, str]:
    """Webhook-ID (16 Byte hex) und Schluessel (32 Zufallsbytes, base64 Standard)."""
    return {
        CONF_WEBHOOK_ID: secrets.token_hex(16),
        CONF_KEY: base64.b64encode(secrets.token_bytes(32)).decode("ascii"),
    }


class FahrtenbuchConfigFlow(ConfigFlow, domain=DOMAIN):
    """Ein Eintrag je Instanz; keine Eingaben noetig."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        if user_input is None:
            return self.async_show_form(step_id="user", data_schema=vol.Schema({}))
        return self.async_create_entry(
            title=NAME,
            data=neue_zugangsdaten(),
            options={
                OPT_SPUREN: STANDARD_SPUREN,
                OPT_ORTE: STANDARD_ORTE,
                OPT_AUFBEWAHRUNG: STANDARD_AUFBEWAHRUNG,
            },
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return FahrtenbuchOptionsFlow()


class FahrtenbuchOptionsFlow(OptionsFlow):
    """Schalter: Spuren speichern, Orte-Rangliste, Aufbewahrung."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        optionen = self.config_entry.options
        schema = vol.Schema(
            {
                vol.Required(
                    OPT_SPUREN, default=bool(optionen.get(OPT_SPUREN, STANDARD_SPUREN))
                ): bool,
                vol.Required(OPT_ORTE, default=bool(optionen.get(OPT_ORTE, STANDARD_ORTE))): bool,
                vol.Required(
                    OPT_AUFBEWAHRUNG,
                    default=str(optionen.get(OPT_AUFBEWAHRUNG, STANDARD_AUFBEWAHRUNG)),
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=AUFBEWAHRUNG_WAHL,
                        translation_key=OPT_AUFBEWAHRUNG,
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
