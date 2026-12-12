"""Speicher der Fahrten in der eigenen Home-Assistant-Instanz (helpers.storage.Store).

Aufbau: Fahrten je Geraet (ohne Spur) in `fahrtenbuch_easy.<entry_id>`, Spuren getrennt in
`fahrtenbuch_easy.<entry_id>.spuren`, damit die Fahrtenliste klein bleibt. Spuren werden nur gespeichert,
wenn der Schalter "Spuren speichern" an ist.
"""

from __future__ import annotations

import secrets
from datetime import datetime
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN, FILTER_ALLE
from .pruefung import Sendung

SPEICHER_VERSION = 1


def neue_epoch() -> str:
    """Zufalls-ID des Datenbestands; neu bei jedem Loeschen (PROTOKOLL.md §5)."""
    return secrets.token_hex(8)


def _leer() -> dict[str, Any]:
    return {"devices": {}, "epoch": neue_epoch()}


class FahrtenSpeicher:
    """Haelt alle Fahrten der Instanz und schreibt sie in den HA-Speicher."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self._store: Store[dict[str, Any]] = Store(hass, SPEICHER_VERSION, f"{DOMAIN}.{entry_id}")
        self._spur_store: Store[dict[str, Any]] = Store(
            hass, SPEICHER_VERSION, f"{DOMAIN}.{entry_id}.spuren"
        )
        self.daten: dict[str, Any] = _leer()
        self.spuren: dict[str, dict[str, list]] = {}

    async def async_laden(self) -> None:
        daten = await self._store.async_load()
        if isinstance(daten, dict) and isinstance(daten.get("devices"), dict):
            self.daten = daten
        if not isinstance(self.daten.get("epoch"), str) or not self.daten["epoch"]:
            self.daten["epoch"] = neue_epoch()
        spuren = await self._spur_store.async_load()
        if isinstance(spuren, dict):
            self.spuren = {k: v for k, v in spuren.items() if isinstance(v, dict)}

    async def async_speichern(self) -> None:
        await self._store.async_save(self.daten)
        await self._spur_store.async_save(self.spuren)

    async def async_entfernen(self) -> None:
        await self._store.async_remove()
        await self._spur_store.async_remove()

    def _geraet(self, device: str) -> dict[str, Any]:
        geraete = self.daten["devices"]
        if device not in geraete or not isinstance(geraete[device].get("trips"), dict):
            geraete[device] = {"app": "", "last_seen": 0, "trips": {}}
        return geraete[device]

    def uebernehmen(self, sendung: Sendung, jetzt_ms: int, spuren_an: bool) -> bool:
        """Uebernimmt eine gepruefte Sendung. Rueckgabe: hat sich am Bestand etwas geaendert?"""
        neu = sendung.device not in self.daten["devices"]
        geraet = self._geraet(sendung.device)
        alte_app = geraet.get("app", "")
        geraet["app"] = sendung.app
        geraet["last_seen"] = jetzt_ms
        fahrten: dict[str, Any] = geraet["trips"]
        spuren = self.spuren.setdefault(sendung.device, {})
        # neues Handy oder neue App-Version: Geraeteliste und Fahrer-Filter neu auswerten
        geaendert = neu or alte_app != sendung.app
        # Fahrername: fehlt das Feld, bleibt der bisherige; "" entfernt ihn (Anzeige "Handy <n>")
        if sendung.driver is not None and geraet.get("driver", "") != sendung.driver:
            geraet["driver"] = sendung.driver
            geaendert = True

        for fahrt in sendung.trips:
            spur = fahrt.pop("track", None)
            alt = fahrten.get(fahrt["id"])
            if alt is not None and alt.get("rev") == fahrt["rev"] and fahrt["rev"] != "":
                # doppelte Zustellung: keine Aenderung; eine nachgelieferte Spur wird trotzdem genommen
                if spuren_an and spur is not None and fahrt["id"] not in spuren:
                    spuren[fahrt["id"]] = spur
                    geaendert = True
                continue
            fahrten[fahrt["id"]] = fahrt
            geaendert = True
            if spuren_an and spur is not None:
                spuren[fahrt["id"]] = spur
            elif spur is None:
                spuren.pop(fahrt["id"], None)

        for kennung in sendung.deleted:
            if fahrten.pop(kennung, None) is not None:
                geaendert = True
            spuren.pop(kennung, None)

        if sendung.full:
            behalten = set(sendung.ids) if sendung.ids is not None else set()
            behalten.update(f["id"] for f in sendung.trips)
            for kennung in list(fahrten):
                if kennung not in behalten:
                    del fahrten[kennung]
                    spuren.pop(kennung, None)
                    geaendert = True
            for kennung in list(spuren):
                if kennung not in fahrten:
                    del spuren[kennung]

        if not spuren:
            self.spuren.pop(sendung.device, None)
        return geaendert

    def aufbewahrung_anwenden(self, jahre: int, jetzt: datetime) -> bool:
        """Loescht Fahrten, die vor mehr als `jahre` Jahren endeten (0 = unbegrenzt)."""
        if jahre <= 0:
            return False
        try:
            grenze = jetzt.replace(year=jetzt.year - jahre)
        except ValueError:  # 29. Februar
            grenze = jetzt.replace(year=jetzt.year - jahre, day=28)
        grenze_ms = int(grenze.timestamp() * 1000)
        geaendert = False
        for device, geraet in self.daten["devices"].items():
            fahrten = geraet.get("trips", {})
            for kennung in [k for k, f in fahrten.items() if f.get("end", 0) < grenze_ms]:
                del fahrten[kennung]
                self.spuren.get(device, {}).pop(kennung, None)
                geaendert = True
        return geaendert

    @property
    def epoch(self) -> str:
        return self.daten["epoch"]

    def alles_loeschen(self) -> None:
        """Alle Fahrten und Spuren aller Geraete loeschen, neue epoch. Kopplung und Geraeteliste bleiben."""
        for geraet in self.daten["devices"].values():
            geraet["trips"] = {}
        self.spuren = {}
        self.daten["epoch"] = neue_epoch()

    def anzahl_fahrten(self) -> int:
        return sum(len(g.get("trips", {})) for g in self.daten["devices"].values())

    def fahrer_namen(self) -> dict[str, str]:
        """Anzeigename je Geraete-ID: gesendeter Fahrername, sonst "Handy <n>" (n = Reihenfolge der Kopplung).

        Gleiche Namen auf zwei Handys sind derselbe Fahrer (eine Person, zwei Handys).
        """
        namen: dict[str, str] = {}
        for nummer, (device, geraet) in enumerate(self.daten["devices"].items(), 1):
            name = geraet.get("driver") if isinstance(geraet, dict) else None
            namen[device] = name if isinstance(name, str) and name else f"Handy {nummer}"
        return namen

    def geraete(self) -> list[dict[str, Any]]:
        """Geraete ohne ihre Zufalls-ID: Fahrer, App-Version, zuletzt empfangen (ms), Zahl der Fahrten."""
        namen = self.fahrer_namen()
        return [
            {
                "fahrer": namen[device],
                "app": g.get("app", ""),
                "last_seen": g.get("last_seen", 0),
                "fahrten": len(g.get("trips", {})),
            }
            for device, g in sorted(self.daten["devices"].items(), key=lambda x: -x[1].get("last_seen", 0))
        ]

    @property
    def fahrer_filter(self) -> str:
        """Gewaehlter Fahrer-Filter (Name oder FILTER_ALLE); uebersteht Neustarts."""
        wert = self.daten.get("filter")
        return wert if isinstance(wert, str) and wert else FILTER_ALLE

    @fahrer_filter.setter
    def fahrer_filter(self, wert: str) -> None:
        self.daten["filter"] = wert

    def spuren_loeschen(self) -> bool:
        """Schalter "Spuren speichern" aus: alle gespeicherten Spuren entfernen."""
        if not self.spuren:
            return False
        self.spuren = {}
        return True

    def alle_fahrten(self) -> list[dict[str, Any]]:
        """Alle Fahrten aller Geraete (Kopien ohne Spur), mit Geraete-ID und Fahrername."""
        namen = self.fahrer_namen()
        ergebnis = []
        for device, geraet in self.daten["devices"].items():
            for fahrt in geraet.get("trips", {}).values():
                ergebnis.append({**fahrt, "device": device, "fahrer": namen[device]})
        return ergebnis

    def spur(self, device: str, kennung: str) -> list | None:
        return self.spuren.get(device, {}).get(kennung)

    def anzahl_spuren(self) -> int:
        return sum(len(v) for v in self.spuren.values())
