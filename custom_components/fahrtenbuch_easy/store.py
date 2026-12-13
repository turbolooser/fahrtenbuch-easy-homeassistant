"""Speicher der Fahrten in der eigenen Home-Assistant-Instanz (helpers.storage.Store).

Aufbau: Fahrten je Geraet (ohne Spur) in `fahrtenbuch_easy.<entry_id>`, Spuren getrennt in
`fahrtenbuch_easy.<entry_id>.spuren`, damit die Fahrtenliste klein bleibt. Spuren werden nur gespeichert,
wenn der Schalter "Spuren speichern" an ist.

Je Geraet (ab 0.6.0): feste `nummer` ("Handy <n>", bleibt beim Entfernen anderer Handys), `abgemeldet`
(ms; Handy getrennt, Fahrten behalten, kein aktives Geraet) und `geloescht` (in HA gezielt geloeschte
Fahrt-IDs, PROTOKOLL.md §7). Ein Geraet ohne Fahrten, das abgemeldet ist, gibt es nicht: es wird entfernt.
"""

from __future__ import annotations

import secrets
from datetime import datetime
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN, FILTER_ALLE, MAX_LOESCHLISTE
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
        self._nummern_ergaenzen()
        spuren = await self._spur_store.async_load()
        if isinstance(spuren, dict):
            self.spuren = {k: v for k, v in spuren.items() if isinstance(v, dict)}

    async def async_speichern(self) -> None:
        await self._store.async_save(self.daten)
        await self._spur_store.async_save(self.spuren)

    async def async_entfernen(self) -> None:
        await self._store.async_remove()
        await self._spur_store.async_remove()

    def _nummern_ergaenzen(self) -> None:
        """Bestand vor 0.6.0: Nummern in der bisherigen Reihenfolge vergeben (Anzeige bleibt gleich)."""
        for device, geraet in list(self.daten["devices"].items()):
            if not isinstance(geraet, dict) or not isinstance(geraet.get("trips"), dict):
                del self.daten["devices"][device]
        for geraet in self.daten["devices"].values():
            nummer = geraet.get("nummer")
            if not isinstance(nummer, int) or isinstance(nummer, bool) or nummer < 1:
                geraet["nummer"] = self._naechste_nummer()

    def _naechste_nummer(self) -> int:
        """Kleinste freie Zahl ueber der hoechsten vergebenen; ohne Geraete wieder 1."""
        vergeben = [
            g["nummer"] for g in self.daten["devices"].values()
            if isinstance(g.get("nummer"), int) and not isinstance(g.get("nummer"), bool)
        ]
        return max(vergeben, default=0) + 1

    def _geraet(self, device: str) -> dict[str, Any]:
        geraete = self.daten["devices"]
        if device not in geraete or not isinstance(geraete[device].get("trips"), dict):
            geraete.pop(device, None)
            geraete[device] = {"app": "", "last_seen": 0, "trips": {}, "nummer": self._naechste_nummer()}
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
        if geraet.pop("abgemeldet", None) is not None:
            geaendert = True  # abgemeldetes Handy sendet wieder: wieder aktiv
        loeschliste: list[str] = geraet.get("geloescht") or []
        # Fahrername: fehlt das Feld, bleibt der bisherige; "" entfernt ihn (Anzeige "Handy <n>")
        if sendung.driver is not None and geraet.get("driver", "") != sendung.driver:
            geraet["driver"] = sendung.driver
            geaendert = True

        abgewiesen: set[str] = set()
        for fahrt in sendung.trips:
            spur = fahrt.pop("track", None)
            if fahrt.pop("force", False):
                # "trotzdem senden": von der Loesch-Liste nehmen und normal uebernehmen
                if fahrt["id"] in loeschliste:
                    loeschliste.remove(fahrt["id"])
            elif fahrt["id"] in loeschliste:
                # in HA gezielt geloescht: nicht still zurueckholen (PROTOKOLL.md §7)
                sendung.rejected.append({"id": fahrt["id"], "reason": "deleted_in_ha"})
                abgewiesen.add(fahrt["id"])
                continue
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

        if abgewiesen:
            sendung.trips = [f for f in sendung.trips if f["id"] not in abgewiesen]

        for kennung in sendung.deleted:
            if fahrten.pop(kennung, None) is not None:
                geaendert = True
            spuren.pop(kennung, None)
            if kennung in loeschliste:
                loeschliste.remove(kennung)
        if loeschliste:
            geraet["geloescht"] = loeschliste
        else:
            geraet.pop("geloescht", None)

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

    def loeschliste(self, device: str) -> list[str]:
        """In HA gezielt geloeschte Fahrt-IDs dieses Geraets (Antwort `deleted_in_ha`, PROTOKOLL.md §7)."""
        geraet = self.daten["devices"].get(device)
        liste = geraet.get("geloescht") if isinstance(geraet, dict) else None
        return list(liste) if isinstance(liste, list) else []

    def abmelden(self, device: str, fahrten_loeschen: bool, jetzt_ms: int) -> int:
        """Handy getrennt (Abmelde-Nachricht oder "Handy entfernen"). Rueckgabe: Zahl geloeschter Fahrten.

        Mit `fahrten_loeschen` verschwinden Geraet, Fahrten und Spuren. Sonst bleiben die Fahrten mit dem
        Fahrernamen des Handys, das Geraet gilt als abgemeldet (kein aktives Geraet mehr); ohne Fahrten wird
        es ganz entfernt. Unbekanntes Geraet: nichts.
        """
        geraet = self.daten["devices"].get(device)
        if geraet is None:
            return 0
        anzahl = len(geraet.get("trips", {}))
        if fahrten_loeschen or not anzahl:
            del self.daten["devices"][device]
            self.spuren.pop(device, None)
            return anzahl if fahrten_loeschen else 0
        geraet["abgemeldet"] = jetzt_ms
        geraet.pop("geloescht", None)
        return 0

    def geraet_nach_nummer(self, nummer: int) -> str | None:
        for device, geraet in self.daten["devices"].items():
            if geraet.get("nummer") == nummer:
                return device
        return None

    def gezielt_loeschen(self, treffer: list[tuple[str, str]]) -> tuple[int, int]:
        """Loescht die Fahrten (Geraete-ID, Fahrt-ID) samt Spur und merkt sie je Geraet in der Loesch-Liste.

        Abgemeldete Handys ohne verbleibende Fahrten verschwinden (mit ihrem Fahrer). Aktive Handys bleiben:
        sie senden weiter und brauchen die Loesch-Liste. Rueckgabe: (Fahrten, davon mit Spur).
        """
        fahrten = spuren = 0
        neu_geloescht: dict[str, list[str]] = {}
        for device, kennung in treffer:
            geraet = self.daten["devices"].get(device)
            if geraet is None or geraet.get("trips", {}).pop(kennung, None) is None:
                continue
            fahrten += 1
            if self.spuren.get(device, {}).pop(kennung, None) is not None:
                spuren += 1
            if geraet.get("abgemeldet") is None:
                neu_geloescht.setdefault(device, []).append(kennung)
        for device, kennungen in neu_geloescht.items():
            dazu = set(kennungen)
            liste = [k for k in self.loeschliste(device) if k not in dazu] + kennungen
            self.daten["devices"][device]["geloescht"] = liste[-MAX_LOESCHLISTE:]
        for device in list(self.daten["devices"]):
            geraet = self.daten["devices"][device]
            if geraet.get("abgemeldet") is not None and not geraet.get("trips"):
                del self.daten["devices"][device]
            if not self.spuren.get(device):
                self.spuren.pop(device, None)
        return fahrten, spuren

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
        """Alle Fahrten, Spuren und Geraete loeschen, neue epoch. Die Kopplung (Schluessel) bleibt.

        Mit den Geraeten verschwinden ihre Fahrer (ab 0.6.0); ein Handy, das wieder sendet, taucht neu auf.
        """
        self.daten["devices"] = {}
        self.spuren = {}
        self.daten["epoch"] = neue_epoch()

    def anzahl_fahrten(self) -> int:
        return sum(len(g.get("trips", {})) for g in self.daten["devices"].values())

    def fahrer_namen(self) -> dict[str, str]:
        """Anzeigename je Geraete-ID: gesendeter Fahrername, sonst "Handy <n>" (feste Nummer der Kopplung).

        Gleiche Namen auf zwei Handys sind derselbe Fahrer (eine Person, zwei Handys). Abgemeldete Handys
        stehen hier, solange sie Fahrten haben: der Name haftet an diesen Fahrten.
        """
        namen: dict[str, str] = {}
        for device, geraet in self.daten["devices"].items():
            name = geraet.get("driver")
            namen[device] = name if isinstance(name, str) and name else f"Handy {geraet.get('nummer', '?')}"
        return namen

    def geraete(self) -> list[dict[str, Any]]:
        """Geraete ohne ihre Zufalls-ID: Nummer, Fahrer, App-Version, zuletzt empfangen (ms), Zahl der
        Fahrten, abgemeldet; aktive zuerst, dann nach letztem Empfang."""
        namen = self.fahrer_namen()
        return [
            {
                "nummer": g.get("nummer"),
                "fahrer": namen[device],
                "app": g.get("app", ""),
                "last_seen": g.get("last_seen", 0),
                "fahrten": len(g.get("trips", {})),
                "abgemeldet": g.get("abgemeldet") is not None,
            }
            for device, g in sorted(
                self.daten["devices"].items(),
                key=lambda x: (x[1].get("abgemeldet") is not None, -x[1].get("last_seen", 0)),
            )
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
                ergebnis.append(
                    {**fahrt, "device": device, "fahrer": namen[device], "handy": geraet.get("nummer")}
                )
        return ergebnis

    def spur(self, device: str, kennung: str) -> list | None:
        return self.spuren.get(device, {}).get(kennung)

    def anzahl_spuren(self) -> int:
        return sum(len(v) for v in self.spuren.values())
