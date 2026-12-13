"""Laufzeitobjekt eines Konfigurationseintrags: Speicher, Optionen, Auswertung, Benachrichtigung."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.util import dt as dt_util

from .auswertung import Auswertung, auswerten, fahrer_uebersicht, fahrzeuge_gemeinsam
from .const import (
    FILTER_ALLE,
    OPT_AUFBEWAHRUNG,
    OPT_ORTE,
    OPT_SPUREN,
    SIGNAL_AKTUALISIERT,
    STANDARD_AUFBEWAHRUNG,
    STANDARD_ORTE,
    STANDARD_SPUREN,
)
from .kopplung import schluessel
from .loeschen import Auswahl, fahrzeug_namen, treffer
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
        # Fahrten, die der Fahrer-Filter durchlaesst (Grundlage von Sensoren und Statistik)
        self.gefiltert: list[dict[str, Any]] = []
        self.fahrer: list[str] = []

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
        await async_statistik_schreiben(self.hass, self.gefiltert)

    @property
    def filter_optionen(self) -> list[str]:
        return [FILTER_ALLE, *self.fahrer]

    async def async_filter_setzen(self, option: str) -> None:
        """Fahrer-Filter des Dashboards: Kennzahlen, Statistik, Liste zeigen nur diesen Fahrer."""
        if option not in self.filter_optionen or option == self.speicher.fahrer_filter:
            return
        self.speicher.fahrer_filter = option
        await self.speicher.async_speichern()
        await self.async_neu_auswerten()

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
        """Knopf "Alle Fahrtdaten loeschen": Fahrten, Spuren, Geraete (mit ihren Fahrern) und
        Langzeitstatistik weg, Kopplung bleibt.

        Die neue epoch in der naechsten Antwort veranlasst die App zum Vollabgleich (PROTOKOLL.md §5).
        """
        self.speicher.alles_loeschen()
        await self.speicher.async_speichern()
        await self.async_neu_auswerten()

    async def async_abmelden(self, device: str, fahrten_loeschen: bool, jetzt_ms: int) -> int:
        """Abmelde-Nachricht der App (PROTOKOLL.md §6): Geraet weg, mit `delete_trips` auch seine Fahrten."""
        anzahl = self.speicher.abmelden(device, fahrten_loeschen, jetzt_ms)
        await self.speicher.async_speichern()
        await self.async_neu_auswerten()
        return anzahl

    async def async_handy_entfernen(self, nummer: int, fahrten_loeschen: bool) -> int | None:
        """Aktion/Menue "Handy entfernen" fuer Handys, die nicht mehr senden. None = unbekannte Nummer."""
        device = self.speicher.geraet_nach_nummer(nummer)
        if device is None:
            return None
        return await self.async_abmelden(device, fahrten_loeschen, int(dt_util.utcnow().timestamp() * 1000))

    def auswahl_treffer(self, auswahl: Auswahl) -> list[dict[str, Any]]:
        return treffer(self.speicher.alle_fahrten(), auswahl, dt_util.get_default_time_zone())

    def vorschau(self, auswahl: Auswahl) -> tuple[int, int]:
        """(Fahrten, davon mit Spur), die `async_daten_loeschen` mit dieser Auswahl loeschen wuerde."""
        gefunden = self.auswahl_treffer(auswahl)
        spuren = sum(1 for f in gefunden if self.speicher.spur(f["device"], f["id"]) is not None)
        return len(gefunden), spuren

    async def async_daten_loeschen(self, auswahl: Auswahl) -> tuple[int, int]:
        """Aktion/Menue "Daten loeschen": Treffer samt Spur weg, Statistik und Sensoren neu, epoch bleibt.

        Die geloeschten IDs landen in der Loesch-Liste des Handys (PROTOKOLL.md §7). Ohne Treffer: nichts.
        """
        gefunden = self.auswahl_treffer(auswahl)
        if not gefunden:
            return 0, 0
        ergebnis = self.speicher.gezielt_loeschen([(f["device"], f["id"]) for f in gefunden])
        await self.speicher.async_speichern()
        await self.async_neu_auswerten()
        return ergebnis

    def auswahl_listen(self) -> dict[str, list]:
        """Auswahllisten fuer das Menue "Daten loeschen": Fahrer, Handys (Nummer, Anzeige), Fahrzeuge."""
        return {
            "fahrer": list(self.fahrer),
            "handys": [
                (g["nummer"], f"Handy {g['nummer']} · {g['fahrer']}"
                 + (f" · {g['app']}" if g["app"] else "") + (" · abgemeldet" if g["abgemeldet"] else ""))
                for g in sorted(self.speicher.geraete(), key=lambda g: g["nummer"] or 0)
            ],
            "fahrzeuge": fahrzeug_namen(self.speicher.alle_fahrten()),
        }

    async def async_neu_auswerten(self) -> None:
        self._auswerten()
        await async_statistik_schreiben(self.hass, self.gefiltert)

    def _auswerten(self) -> None:
        try:
            jetzt = dt_util.now()
            alle = self.speicher.alle_fahrten()
            # Fahrer in Kopplungsreihenfolge, gleiche Namen einmal
            self.fahrer = list(dict.fromkeys(self.speicher.fahrer_namen().values()))
            wahl = self.speicher.fahrer_filter
            if wahl != FILTER_ALLE and wahl not in self.fahrer:
                # Fahrer gibt es nicht mehr (umbenannt, Daten geloescht): zurueck auf alle, nichts erfinden
                wahl = FILTER_ALLE
                self.speicher.fahrer_filter = FILTER_ALLE
            self.gefiltert = alle if wahl == FILTER_ALLE else [f for f in alle if f.get("fahrer") == wahl]
            self.auswertung = auswerten(self.gefiltert, jetzt, self.orte_an)
            self.auswertung.fahrer_filter = wahl
            self.auswertung.fahrer_liste = fahrer_uebersicht(alle, self.fahrer, jetzt)
            self.auswertung.fahrzeuge_alle = fahrzeuge_gemeinsam(alle, jetzt)
            liste = self.speicher.geraete()
            # gezaehlt werden nur aktive Handys; abgemeldete stehen mit ihren Fahrten in der Liste
            self.auswertung.geraete = sum(1 for g in liste if not g["abgemeldet"])
            zone = dt_util.get_default_time_zone()
            self.auswertung.geraete_liste = [
                {
                    "geraet": f"Gerät {g['nummer']}",
                    "fahrer": g["fahrer"],
                    "app": g["app"],
                    "zuletzt": dt_util.utc_from_timestamp(g["last_seen"] / 1000)
                    .astimezone(zone)
                    .isoformat(timespec="minutes")
                    if g["last_seen"]
                    else "",
                    "fahrten": g["fahrten"],
                    "abgemeldet": g["abgemeldet"],
                }
                for g in liste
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
            self.gefiltert = []
        async_dispatcher_send(self.hass, self.signal)
