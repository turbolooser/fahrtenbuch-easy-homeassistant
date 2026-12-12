"""Laufzeitobjekt eines Konfigurationseintrags: Speicher, Optionen, Auswertung, Benachrichtigung."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.util import dt as dt_util

from .auswertung import Auswertung, auswerten
from .const import (
    OPT_AUFBEWAHRUNG,
    OPT_ORTE,
    OPT_SPUREN,
    SIGNAL_AKTUALISIERT,
    STANDARD_AUFBEWAHRUNG,
    STANDARD_ORTE,
    STANDARD_SPUREN,
)
from .kopplung import schluessel
from .pruefung import Sendung
from .statistik import async_statistik_schreiben
from .store import FahrtenSpeicher

_LOGGER = logging.getLogger(__name__)


class Fahrtenbuch:
    """Alles, was ein Eintrag zur Laufzeit braucht."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.schluessel = schluessel(entry)
        self.speicher = FahrtenSpeicher(hass, entry.entry_id)
        self.auswertung = Auswertung()
        self.auswertung_ok = True
        self.wege: list[str] = []
        self.signal = SIGNAL_AKTUALISIERT.format(entry.entry_id)

    @property
    def spuren_an(self) -> bool:
        return bool(self.entry.options.get(OPT_SPUREN, STANDARD_SPUREN))

    @property
    def orte_an(self) -> bool:
        return bool(self.entry.options.get(OPT_ORTE, STANDARD_ORTE))

    @property
    def aufbewahrung_jahre(self) -> int:
        try:
            return int(self.entry.options.get(OPT_AUFBEWAHRUNG, STANDARD_AUFBEWAHRUNG))
        except (TypeError, ValueError):
            return 0

    async def async_start(self) -> None:
        """Laden, Optionen anwenden (Spuren aus = loeschen, Aufbewahrung), auswerten."""
        await self.speicher.async_laden()
        geaendert = False
        if not self.spuren_an:
            geaendert |= self.speicher.spuren_loeschen()
        geaendert |= self.speicher.aufbewahrung_anwenden(self.aufbewahrung_jahre, dt_util.now())
        if geaendert:
            await self.speicher.async_speichern()
        self._auswerten()
        await async_statistik_schreiben(self.hass, self.speicher.alle_fahrten())

    async def async_sendung_uebernehmen(self, sendung: Sendung, jetzt_ms: int) -> bool:
        """Uebernimmt eine Sendung. Rueckgabe: ist der Standortverlauf danach an (Antwort `tracks`)?

        `settings.tracks` der App (PROTOKOLL.md §4) stellt den Schalter wie die Entitaet: beim Ausschalten
        wird der gespeicherte Verlauf sofort geloescht und mitgeschickte Spuren verworfen, beim Einschalten
        gelten mitgeschickte Spuren schon fuer diese Anfrage.
        """
        spuren_an = self.spuren_an
        umschalten = sendung.tracks is not None and sendung.tracks != spuren_an
        if umschalten:
            spuren_an = bool(sendung.tracks)
        geaendert = False
        if umschalten and not spuren_an:
            geaendert |= self.speicher.spuren_loeschen()
        geaendert |= self.speicher.uebernehmen(sendung, jetzt_ms, spuren_an)
        geaendert |= self.speicher.aufbewahrung_anwenden(self.aufbewahrung_jahre, dt_util.now())
        # auch ohne Aenderung speichern: "zuletzt gesehen" des Geraets
        await self.speicher.async_speichern()
        if geaendert:
            await self.async_neu_auswerten()
        if umschalten:
            # erst nach dem Speichern: der Update-Listener laedt den Eintrag neu und liest den Speicher
            self.hass.config_entries.async_update_entry(
                self.entry, options={**self.entry.options, OPT_SPUREN: spuren_an}
            )
        return spuren_an

    async def async_aufbewahrung_pruefen(self, *_: Any) -> None:
        """Taeglich: Altes nach der Aufbewahrungsfrist loeschen."""
        if self.speicher.aufbewahrung_anwenden(self.aufbewahrung_jahre, dt_util.now()):
            await self.speicher.async_speichern()
            await self.async_neu_auswerten()
        else:
            self._auswerten()  # Jahres-/Monatswechsel

    async def async_alles_loeschen(self) -> None:
        """Knopf "Alle Fahrtdaten loeschen": Fahrten, Spuren und Langzeitstatistik weg, Kopplung bleibt.

        Die neue epoch in der naechsten Antwort veranlasst die App zum Vollabgleich (PROTOKOLL.md §5).
        """
        self.speicher.alles_loeschen()
        await self.speicher.async_speichern()
        await self.async_neu_auswerten()

    async def async_neu_auswerten(self) -> None:
        self._auswerten()
        await async_statistik_schreiben(self.hass, self.speicher.alle_fahrten())

    def _auswerten(self) -> None:
        try:
            self.auswertung = auswerten(self.speicher.alle_fahrten(), dt_util.now(), self.orte_an)
            self.auswertung.geraete = len(self.speicher.daten.get("devices", {}))
            liste = self.speicher.geraete()
            zone = dt_util.get_default_time_zone()
            self.auswertung.geraete_liste = [
                {
                    "geraet": f"Gerät {nummer}",
                    "app": g["app"],
                    "zuletzt": dt_util.utc_from_timestamp(g["last_seen"] / 1000)
                    .astimezone(zone)
                    .isoformat(timespec="minutes")
                    if g["last_seen"]
                    else "",
                    "fahrten": g["fahrten"],
                }
                for nummer, g in enumerate(liste, 1)
            ]
            zuletzt = max((g["last_seen"] for g in liste), default=0)
            self.auswertung.letzter_empfang_ms = zuletzt or None
            self.auswertung.fahrten_gespeichert = self.speicher.anzahl_fahrten()
            self.auswertung.spuren_gespeichert = self.speicher.anzahl_spuren()
            self.auswertung_ok = True
        except Exception:  # noqa: BLE001 - lieber keine Werte als ein Absturz
            _LOGGER.exception("Auswertung fehlgeschlagen")
            self.auswertung = Auswertung()
            self.auswertung_ok = False
        async_dispatcher_send(self.hass, self.signal)
