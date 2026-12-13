"""Aktionen `fahrtenbuch_easy.daten_loeschen` und `fahrtenbuch_easy.handy_entfernen` (ab 0.6.0)."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
import homeassistant.helpers.config_validation as cv

from .const import DIENST_DATEN_LOESCHEN, DIENST_HANDY_ENTFERNEN, DOMAIN
from .loeschen import AuswahlFehler, auswahl_aus

# Pruefung der Werte in `auswahl_aus`, damit jede Absage einen uebersetzten Grund hat
_TEXTE = vol.All(cv.ensure_list, [vol.Any(str, int, float)])
SCHEMA_DATEN_LOESCHEN = vol.Schema(
    {
        vol.Optional("fahrer"): _TEXTE,
        vol.Optional("handy"): _TEXTE,
        vol.Optional("fahrzeug"): _TEXTE,
        vol.Optional("von"): vol.Any(None, cv.string),
        vol.Optional("bis"): vol.Any(None, cv.string),
        vol.Optional("kategorie"): _TEXTE,
    }
)
SCHEMA_HANDY_ENTFERNEN = vol.Schema(
    {
        vol.Required("handy"): vol.All(vol.Coerce(int), vol.Range(min=1)),
        vol.Optional("fahrten_loeschen", default=False): cv.boolean,
    }
)


def _fahrtenbuch(hass: HomeAssistant):
    for eintrag in hass.config_entries.async_entries(DOMAIN):
        if eintrag.state is ConfigEntryState.LOADED:
            return eintrag.runtime_data
    raise ServiceValidationError(translation_domain=DOMAIN, translation_key="nicht_bereit")


async def _daten_loeschen(call: ServiceCall) -> ServiceResponse:
    fb = _fahrtenbuch(call.hass)
    try:
        auswahl = auswahl_aus(**{k: call.data.get(k) for k in ("fahrer", "handy", "fahrzeug", "von", "bis", "kategorie")})
    except AuswahlFehler as fehler:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key=f"auswahl_{fehler.code}"
        ) from None
    fahrten, spuren = await fb.async_daten_loeschen(auswahl)
    return {"fahrten": fahrten, "spuren": spuren}


async def _handy_entfernen(call: ServiceCall) -> ServiceResponse:
    fb = _fahrtenbuch(call.hass)
    geloescht = await fb.async_handy_entfernen(call.data["handy"], call.data["fahrten_loeschen"])
    if geloescht is None:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="handy_unbekannt",
            translation_placeholders={"handy": str(call.data["handy"])},
        )
    return {"fahrten": geloescht}


def async_dienste_anmelden(hass: HomeAssistant) -> None:
    hass.services.async_register(
        DOMAIN, DIENST_DATEN_LOESCHEN, _daten_loeschen,
        schema=SCHEMA_DATEN_LOESCHEN, supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, DIENST_HANDY_ENTFERNEN, _handy_entfernen,
        schema=SCHEMA_HANDY_ENTFERNEN, supports_response=SupportsResponse.OPTIONAL,
    )
