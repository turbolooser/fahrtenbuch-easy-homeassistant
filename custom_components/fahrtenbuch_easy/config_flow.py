"""Einrichten ohne Eingaben (Webhook-ID + Schluessel werden erzeugt) und Optionen.

Optionen ab 0.6.0 als Menue: Einstellungen, Daten loeschen (Auswahl -> Vorschau mit Pflicht-Haken),
Handy entfernen.
"""

from __future__ import annotations

import base64
import secrets
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    DateSelector,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .const import (
    AUFBEWAHRUNG_WAHL,
    CONF_KEY,
    CONF_WEBHOOK_ID,
    DOMAIN,
    KATEGORIEN,
    NAME,
    OPT_AUFBEWAHRUNG,
    OPT_ORTE,
    OPT_SPUREN,
    STANDARD_AUFBEWAHRUNG,
    STANDARD_ORTE,
    STANDARD_SPUREN,
)
from .loeschen import Auswahl, AuswahlFehler, auswahl_aus

AUSWAHL_FELDER = ("fahrer", "handy", "fahrzeug", "von", "bis", "kategorie")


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
    """Menue: Einstellungen (Schalter, Aufbewahrung), Daten loeschen, Handy entfernen."""

    def __init__(self) -> None:
        self._auswahl: Auswahl | None = None
        self._eingabe: dict[str, Any] = {}

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if self.config_entry.state is not ConfigEntryState.LOADED:
            # ohne laufende Integration gibt es keine Daten zum Loeschen
            return await self.async_step_einstellungen()
        return self.async_show_menu(
            step_id="init", menu_options=["einstellungen", "daten_loeschen", "handy_entfernen"]
        )

    async def async_step_einstellungen(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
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
        return self.async_show_form(step_id="einstellungen", data_schema=schema)

    def _unveraendert(self, grund: str, platzhalter: dict[str, str]) -> ConfigFlowResult:
        """Loeschen fertig oder abgebrochen: Optionen bleiben, Meldung mit Ergebnis."""
        return self.async_abort(reason=grund, description_placeholders=platzhalter)

    async def async_step_daten_loeschen(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Schritt 1: Auswahl nach Fahrer, Handy, Fahrzeug, Zeitraum, Kategorie (kombinierbar)."""
        fb = self.config_entry.runtime_data
        fehler: dict[str, str] = {}
        if user_input is not None:
            self._eingabe = user_input
            try:
                self._auswahl = auswahl_aus(**{k: user_input.get(k) for k in AUSWAHL_FELDER})
            except AuswahlFehler as f:
                fehler["base"] = f"auswahl_{f.code}"
            else:
                if fb.vorschau(self._auswahl)[0] == 0:
                    fehler["base"] = "keine_treffer"
                else:
                    return await self.async_step_daten_loeschen_vorschau()
        listen = fb.auswahl_listen()

        def mehrfach(optionen: list, **extra: Any) -> SelectSelector:
            return SelectSelector(
                SelectSelectorConfig(options=optionen, multiple=True, mode=SelectSelectorMode.DROPDOWN, **extra)
            )

        # fruehere Eingabe nur vorschlagen: ein `default` kaeme beim Leeren eines Feldes wieder zurueck
        vorher = self._eingabe

        def feld(name: str) -> vol.Optional:
            return vol.Optional(name, description={"suggested_value": vorher.get(name)})

        schema = vol.Schema(
            {
                feld("fahrer"): mehrfach(listen["fahrer"]),
                feld("handy"): mehrfach(
                    [SelectOptionDict(value=str(n), label=text) for n, text in listen["handys"]]
                ),
                feld("fahrzeug"): mehrfach(listen["fahrzeuge"]),
                feld("von"): DateSelector(),
                feld("bis"): DateSelector(),
                feld("kategorie"): mehrfach(list(KATEGORIEN), translation_key="kategorie"),
            }
        )
        return self.async_show_form(step_id="daten_loeschen", data_schema=schema, errors=fehler)

    async def async_step_daten_loeschen_vorschau(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Schritt 2: "Es werden N Fahrten (davon M mit Spur) geloescht" mit Pflicht-Haken."""
        fb = self.config_entry.runtime_data
        assert self._auswahl is not None
        fehler: dict[str, str] = {}
        if user_input is not None:
            if user_input.get("bestaetigen") is True:
                fahrten, spuren = await fb.async_daten_loeschen(self._auswahl)
                return self._unveraendert(
                    "geloescht", {"fahrten": str(fahrten), "spuren": str(spuren)}
                )
            fehler["bestaetigen"] = "nicht_bestaetigt"
        fahrten, spuren = fb.vorschau(self._auswahl)
        return self.async_show_form(
            step_id="daten_loeschen_vorschau",
            data_schema=vol.Schema({vol.Required("bestaetigen", default=False): bool}),
            errors=fehler,
            description_placeholders={
                "fahrten": str(fahrten),
                "spuren": str(spuren),
                "auswahl": self._auswahl.beschreibung(),
            },
        )

    async def async_step_handy_entfernen(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handy, das nicht mehr sendet, entfernen; seine Fahrten wahlweise mit."""
        fb = self.config_entry.runtime_data
        handys = fb.auswahl_listen()["handys"]
        if not handys:
            return self._unveraendert("keine_handys", {})
        fehler: dict[str, str] = {}
        if user_input is not None:
            if user_input.get("bestaetigen") is not True:
                fehler["bestaetigen"] = "nicht_bestaetigt"
            else:
                fahrten = await fb.async_handy_entfernen(
                    int(user_input["handy"]), bool(user_input.get("fahrten_loeschen"))
                )
                if fahrten is None:
                    fehler["base"] = "handy_unbekannt"
                else:
                    return self._unveraendert("handy_entfernt", {"fahrten": str(fahrten)})
        schema = vol.Schema(
            {
                vol.Required("handy"): SelectSelector(
                    SelectSelectorConfig(
                        options=[SelectOptionDict(value=str(n), label=text) for n, text in handys],
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Required("fahrten_loeschen", default=False): bool,
                vol.Required("bestaetigen", default=False): bool,
            }
        )
        return self.async_show_form(step_id="handy_entfernen", data_schema=schema, errors=fehler)
