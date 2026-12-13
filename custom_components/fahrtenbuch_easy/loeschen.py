"""Daten gezielt loeschen: Auswahl pruefen und Treffer finden (ohne Home-Assistant-Abhaengigkeit, ab 0.6.0).

Eine Auswahl verbindet ihre Felder mit UND, Werte innerhalb eines Feldes mit ODER. Ohne jedes Feld wird
nichts geloescht (`AuswahlFehler("leer")`), damit nie versehentlich alles geht; dafuer gibt es den Knopf
"Alle Fahrtdaten loeschen". Stornierte Fahrten gehoeren dazu wie jede andere.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timezone, tzinfo
from typing import Any

from .auswertung import OHNE_FAHRZEUG, _schluessel, fahrzeug_gruppen
from .const import KATEGORIEN


class AuswahlFehler(Exception):
    """Auswahl unbrauchbar; `code` ist der Uebersetzungsschluessel (leer, zeitraum, kategorie, handy)."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass
class Auswahl:
    fahrer: list[str] = field(default_factory=list)
    handys: list[int] = field(default_factory=list)
    fahrzeuge: list[str] = field(default_factory=list)
    von: date | None = None
    bis: date | None = None
    kategorien: list[str] = field(default_factory=list)

    def leer(self) -> bool:
        return not (self.fahrer or self.handys or self.fahrzeuge or self.kategorien) and (
            self.von is None and self.bis is None
        )

    def beschreibung(self) -> str:
        """Kurzer Text fuer die Vorschau, z. B. "Fahrer Anna · 01.01.2026 bis 31.03.2026"."""
        teile = []
        if self.fahrer:
            teile.append(", ".join(self.fahrer))
        if self.handys:
            teile.append(", ".join(f"Handy {n}" for n in self.handys))
        if self.fahrzeuge:
            teile.append(", ".join(self.fahrzeuge))
        if self.von or self.bis:
            von = self.von.strftime("%d.%m.%Y") if self.von else "…"
            bis = self.bis.strftime("%d.%m.%Y") if self.bis else "…"
            teile.append(f"{von} – {bis}")
        if self.kategorien:
            teile.append(", ".join(self.kategorien))
        return " · ".join(teile)


def _liste(wert: Any) -> list[Any]:
    """Ein Wert oder eine Liste; leere Texte und None fallen weg."""
    if wert is None:
        return []
    werte = wert if isinstance(wert, (list, tuple, set)) else [wert]
    ergebnis = []
    for w in werte:
        if isinstance(w, str):
            w = w.strip()
            if not w:
                continue
        elif w is None:
            continue
        ergebnis.append(w)
    return list(dict.fromkeys(ergebnis))


def _datum(wert: Any) -> date | None:
    if wert is None or wert == "":
        return None
    if isinstance(wert, datetime):
        return wert.date()
    if isinstance(wert, date):
        return wert
    if isinstance(wert, str):
        try:
            return date.fromisoformat(wert.strip())
        except ValueError:
            raise AuswahlFehler("zeitraum") from None
    raise AuswahlFehler("zeitraum")


def auswahl_aus(
    fahrer: Any = None,
    handy: Any = None,
    fahrzeug: Any = None,
    von: Any = None,
    bis: Any = None,
    kategorie: Any = None,
) -> Auswahl:
    """Baut und prueft eine Auswahl aus Dienst- oder Formularwerten. Wirft `AuswahlFehler`."""
    handys: list[int] = []
    for h in _liste(handy):
        try:
            nummer = int(h)
        except (TypeError, ValueError):
            raise AuswahlFehler("handy") from None
        if isinstance(h, bool) or isinstance(h, float) and not h.is_integer() or nummer < 1:
            raise AuswahlFehler("handy")
        handys.append(nummer)
    kategorien = [str(k) for k in _liste(kategorie)]
    if any(k not in KATEGORIEN for k in kategorien):
        raise AuswahlFehler("kategorie")
    auswahl = Auswahl(
        fahrer=[str(f) for f in _liste(fahrer)],
        handys=list(dict.fromkeys(handys)),
        fahrzeuge=[str(f) for f in _liste(fahrzeug)],
        von=_datum(von),
        bis=_datum(bis),
        kategorien=kategorien,
    )
    if auswahl.von and auswahl.bis and auswahl.von > auswahl.bis:
        raise AuswahlFehler("zeitraum")
    if auswahl.leer():
        raise AuswahlFehler("leer")
    return auswahl


def _passende_fahrzeuge(fahrten: list[dict[str, Any]], namen: list[str]) -> set[int]:
    """Indizes der Fahrten, deren Fahrzeug (zusammengefasst wie im Dashboard) einem Namen entspricht.

    Ein Name trifft eine Gruppe, wenn er einem ihrer Fahrzeugnamen oder Kennzeichen gleicht (ohne Gross/klein,
    Leer- und Satzzeichen). "Standardfahrzeug" trifft Fahrten ohne Name und Kennzeichen.
    """
    gesucht = {_schluessel(n) for n in namen} - {""}
    standard = _schluessel(OHNE_FAHRZEUG) in gesucht
    treffer: set[int] = set()
    for gruppe in fahrzeug_gruppen(fahrten):
        if gruppe["schluessel"] & gesucht or standard and gruppe["standard"]:
            treffer.update(gruppe["indizes"])
    return treffer


def treffer(fahrten: list[dict[str, Any]], auswahl: Auswahl, zone: tzinfo | None) -> list[dict[str, Any]]:
    """Fahrten (aus `FahrtenSpeicher.alle_fahrten`), die die Auswahl trifft. Tage gelten in `zone`."""
    zone = zone or timezone.utc
    fahrzeug_ok = _passende_fahrzeuge(fahrten, auswahl.fahrzeuge) if auswahl.fahrzeuge else None
    ergebnis = []
    for i, f in enumerate(fahrten):
        if auswahl.fahrer and f.get("fahrer") not in auswahl.fahrer:
            continue
        if auswahl.handys and f.get("handy") not in auswahl.handys:
            continue
        if fahrzeug_ok is not None and i not in fahrzeug_ok:
            continue
        if auswahl.kategorien and f.get("category") not in auswahl.kategorien:
            continue
        if auswahl.von or auswahl.bis:
            tag = datetime.fromtimestamp(f["start"] / 1000, tz=timezone.utc).astimezone(zone).date()
            if auswahl.von and tag < auswahl.von or auswahl.bis and tag > auswahl.bis:
                continue
        ergebnis.append(f)
    return ergebnis


def fahrzeug_namen(fahrten: list[dict[str, Any]]) -> list[str]:
    """Auswahlliste der Fahrzeuge ueber alle Fahrten und Jahre, zusammengefasst wie im Dashboard."""
    return sorted({g["name"] for g in fahrzeug_gruppen(fahrten)}, key=str.casefold)
