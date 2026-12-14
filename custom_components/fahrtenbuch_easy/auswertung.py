"""Auswertung der Fahrten fuer die Sensoren (ohne Home-Assistant-Abhaengigkeit).

Stornierte Fahrten zaehlen nirgends mit. Zeitraeume (Jahr, Monat, Tag) gelten in der Zeitzone der Instanz.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timezone, tzinfo
from typing import Any

ANZAHL_LETZTE = 50
ANZAHL_ORTE = 10
OHNE_FAHRZEUG = "Standardfahrzeug"


@dataclass
class Auswertung:
    """Ergebnis einer Auswertung; Werte None = keine Daten (nie erfunden)."""

    km_jahr: float = 0.0
    km_jahr_kategorie: dict[str, float] = field(
        default_factory=lambda: {"business": 0.0, "commute": 0.0, "personal": 0.0, "open": 0.0}
    )
    km_monat: float = 0.0
    fahrten_jahr: int = 0
    zweck_offen: int = 0
    zweck_offen_km: float = 0.0
    arbeitstage_jahr: int = 0
    anteil_dienstlich: float | None = None
    letzte: dict[str, Any] | None = None
    letzte_fahrten: list[dict[str, Any]] = field(default_factory=list)
    fahrzeuge: list[dict[str, Any]] = field(default_factory=list)
    orte: list[dict[str, Any]] = field(default_factory=list)
    fahrten_gesamt: int = 0
    geraete: int = 0
    # Speicherstand (aus dem Speicher, nicht aus den Fahrten)
    geraete_liste: list[dict[str, Any]] = field(default_factory=list)
    letzter_empfang_ms: int | None = None
    fahrten_gespeichert: int = 0
    spuren_gespeichert: int = 0
    # Grundlage Pendlerpauschale (nur Zahlen, keine Steuerberatung)
    tage_arbeitsweg: int = 0
    fahrten_arbeitsweg: int = 0
    einfache_entfernung_km: float = 0.0
    entfernungskilometer_jahr: float = 0.0
    # Mehrere Handys (ab 0.5.0): immer ueber alle Fahrer, unabhaengig vom Filter
    fahrer_filter: str = "alle"
    fahrer_liste: list[dict[str, Any]] = field(default_factory=list)
    fahrzeuge_alle: list[dict[str, Any]] = field(default_factory=list)


def _lokal(ms: int, zone: tzinfo) -> datetime:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).astimezone(zone)


def _kurz(fahrt: dict[str, Any], zone: tzinfo) -> dict[str, Any]:
    return {
        "start": _lokal(fahrt["start"], zone).isoformat(timespec="minutes"),
        "ende": _lokal(fahrt["end"], zone).isoformat(timespec="minutes"),
        "von": fahrt.get("from", ""),
        "nach": fahrt.get("to", ""),
        "km": round(fahrt["km"], 1),
        "kategorie": fahrt["category"],
        "zweck": fahrt.get("purpose", ""),
        "fahrzeug": fahrt.get("vehicle", ""),
        "fahrer": fahrt.get("fahrer", ""),
    }


def auswerten(fahrten: list[dict[str, Any]], jetzt: datetime, mit_orten: bool) -> Auswertung:
    """Rechnet alle Sensorwerte aus der Fahrtenliste; `jetzt` traegt die Zeitzone der Instanz."""
    zone = jetzt.tzinfo or timezone.utc
    a = Auswertung()
    gueltig = [f for f in fahrten if not f.get("cancelled")]
    a.fahrten_gesamt = len(gueltig)
    arbeitstage: set[date] = set()
    tage_arbeitsweg: set[date] = set()
    fahrzeuge: dict[str, dict[str, float]] = defaultdict(lambda: {"km": 0.0, "fahrten": 0})
    orte: Counter[str] = Counter()
    orte_km: dict[str, float] = defaultdict(float)

    for fahrt in gueltig:
        if fahrt["category"] == "open":
            a.zweck_offen += 1
            a.zweck_offen_km += fahrt["km"]
        beginn = _lokal(fahrt["start"], zone)
        if beginn.year != jetzt.year:
            continue
        a.km_jahr += fahrt["km"]
        geschaeftlich = fahrt.get("businessKm")
        if fahrt["category"] == "business" and geschaeftlich is not None:
            # Mischfahrt: geschaeftlicher Teil zu business, Rest zu personal (Summe = km der Fahrt)
            a.km_jahr_kategorie["business"] += geschaeftlich
            a.km_jahr_kategorie["personal"] += fahrt["km"] - geschaeftlich
        else:
            a.km_jahr_kategorie[fahrt["category"]] += fahrt["km"]
        a.fahrten_jahr += 1
        if beginn.month == jetzt.month:
            a.km_monat += fahrt["km"]
        if fahrt["category"] in ("business", "commute"):
            arbeitstage.add(beginn.date())
        if fahrt["category"] == "commute":
            tage_arbeitsweg.add(beginn.date())
            a.fahrten_arbeitsweg += 1
        name = fahrt.get("vehicle") or OHNE_FAHRZEUG
        fahrzeuge[name]["km"] += fahrt["km"]
        fahrzeuge[name]["fahrten"] += 1
        if mit_orten and fahrt.get("to"):
            orte[fahrt["to"]] += 1
            orte_km[fahrt["to"]] += fahrt["km"]

    a.arbeitstage_jahr = len(arbeitstage)
    a.tage_arbeitsweg = len(tage_arbeitsweg)
    if a.fahrten_arbeitsweg:
        # Mittel je einfacher Fahrt; Entfernungskilometer = Tage mit Arbeitsweg x einfache Entfernung
        einfach = a.km_jahr_kategorie["commute"] / a.fahrten_arbeitsweg
        a.einfache_entfernung_km = round(einfach, 1)
        a.entfernungskilometer_jahr = round(einfach * a.tage_arbeitsweg, 0)
    if a.km_jahr > 0:
        a.anteil_dienstlich = round(a.km_jahr_kategorie["business"] / a.km_jahr * 100, 1)
    a.km_jahr = round(a.km_jahr, 1)
    a.km_monat = round(a.km_monat, 1)
    a.zweck_offen_km = round(a.zweck_offen_km, 1)
    a.km_jahr_kategorie = {k: round(v, 1) for k, v in a.km_jahr_kategorie.items()}

    nach_ende = sorted(gueltig, key=lambda f: (f["end"], f["start"]), reverse=True)
    if nach_ende:
        a.letzte = {**_kurz(nach_ende[0], zone), "ende_ms": nach_ende[0]["end"]}
    a.letzte_fahrten = [_kurz(f, zone) for f in nach_ende[:ANZAHL_LETZTE]]
    a.fahrzeuge = [
        {"fahrzeug": name, "km": round(werte["km"], 1), "fahrten": int(werte["fahrten"])}
        for name, werte in sorted(fahrzeuge.items(), key=lambda x: -x[1]["km"])
    ]
    if mit_orten:
        a.orte = [
            {"ort": ort, "fahrten": anzahl, "km": round(orte_km[ort], 1)}
            for ort, anzahl in orte.most_common(ANZAHL_ORTE)
        ]
    return a


def _schluessel(text: Any) -> str:
    """Vergleichsform fuer Fahrzeugname und Kennzeichen: ohne Gross/klein, Leer- und Bindestriche."""
    if not isinstance(text, str):
        return ""
    return "".join(z for z in text.casefold() if z.isalnum())


def fahrzeug_gruppen(fahrten: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Fasst die Fahrzeuge der Fahrten zusammen, in Reihenfolge des ersten Auftretens.

    Dasselbe Fahrzeug: gleicher Name (ohne Gross/klein und Leerzeichen) oder gleiches Kennzeichen
    (`plate`, falls die App es sendet). Fahrten ohne Name und Kennzeichen: "Standardfahrzeug".
    Je Gruppe: Anzeigename (haeufigster Name, sonst Kennzeichen), Kennzeichen, Vergleichsschluessel,
    `standard` (Fahrten ohne Name und Kennzeichen) und die Indizes der Fahrten.
    """
    eltern: dict[str, str] = {}

    def wurzel(k: str) -> str:
        while eltern.setdefault(k, k) != k:
            eltern[k] = eltern[eltern[k]]
            k = eltern[k]
        return k

    def verbinden(a: str, b: str) -> None:
        eltern[wurzel(a)] = wurzel(b)

    schluessel_je_fahrt: list[str] = []
    for f in fahrten:
        name, kennz = _schluessel(f.get("vehicle")), _schluessel(f.get("plate"))
        knoten = [k for k in (f"n:{name}" if name else "", f"p:{kennz}" if kennz else "") if k]
        if not knoten:
            knoten = ["n:"]
        for k in knoten[1:]:
            verbinden(knoten[0], k)
        wurzel(knoten[0])
        schluessel_je_fahrt.append(knoten[0])

    gruppen: dict[str, dict[str, Any]] = {}
    for i, (f, k) in enumerate(zip(fahrten, schluessel_je_fahrt)):
        g = gruppen.setdefault(
            wurzel(k),
            {"namen": Counter(), "kennzeichen": Counter(), "schluessel": set(), "standard": False, "indizes": []},
        )
        if f.get("vehicle"):
            g["namen"][f["vehicle"]] += 1
            g["schluessel"].add(_schluessel(f["vehicle"]))
        if f.get("plate"):
            g["kennzeichen"][f["plate"]] += 1
            g["schluessel"].add(_schluessel(f["plate"]))
        if k == "n:":
            g["standard"] = True
        g["indizes"].append(i)

    ergebnis = []
    for g in gruppen.values():
        if g["namen"]:
            name = g["namen"].most_common(1)[0][0]
        elif g["kennzeichen"]:
            name = g["kennzeichen"].most_common(1)[0][0]
        else:
            name = OHNE_FAHRZEUG
        g["schluessel"].discard("")
        ergebnis.append(
            {
                "name": name,
                "kennzeichen": g["kennzeichen"].most_common(1)[0][0] if g["kennzeichen"] else "",
                "schluessel": g["schluessel"],
                "standard": g["standard"],
                "indizes": g["indizes"],
            }
        )
    return ergebnis


def fahrzeuge_gemeinsam(fahrten: list[dict[str, Any]], jetzt: datetime) -> list[dict[str, Any]]:
    """Fahrzeuge des laufenden Jahres ueber alle Handys zusammengefasst (`fahrzeug_gruppen`), mit km je
    Fahrer. Stornierte Fahrten zaehlen nicht."""
    zone = jetzt.tzinfo or timezone.utc
    jahr = [
        f for f in fahrten
        if not f.get("cancelled") and _lokal(f["start"], zone).year == jetzt.year
    ]
    ergebnis = []
    for g in fahrzeug_gruppen(jahr):
        km = 0.0
        fahrer: dict[str, float] = defaultdict(float)
        for i in g["indizes"]:
            km += jahr[i]["km"]
            fahrer[jahr[i].get("fahrer", "")] += jahr[i]["km"]
        ergebnis.append(
            {
                "fahrzeug": g["name"],
                "kennzeichen": g["kennzeichen"],
                "km": round(km, 1),
                "fahrten": len(g["indizes"]),
                "fahrer": [
                    {"fahrer": name, "km": round(wert, 1)}
                    for name, wert in sorted(fahrer.items(), key=lambda x: (-x[1], x[0]))
                ],
            }
        )
    # wie bisher: nach km absteigend (sorted ist stabil, gleiche km in Reihenfolge des Auftretens)
    ergebnis.sort(key=lambda e: -e["km"])
    return ergebnis


def fahrer_uebersicht(
    fahrten: list[dict[str, Any]], namen: list[str], jetzt: datetime
) -> list[dict[str, Any]]:
    """Je Fahrer (auch ohne Fahrten): Fahrten und km im laufenden Jahr, ohne Stornos."""
    zone = jetzt.tzinfo or timezone.utc
    werte = {n: {"fahrer": n, "fahrten_jahr": 0, "km_jahr": 0.0} for n in namen}
    for f in fahrten:
        if f.get("cancelled") or f.get("fahrer") not in werte:
            continue
        if _lokal(f["start"], zone).year != jetzt.year:
            continue
        werte[f["fahrer"]]["fahrten_jahr"] += 1
        werte[f["fahrer"]]["km_jahr"] += f["km"]
    return [{**w, "km_jahr": round(w["km_jahr"], 1)} for w in werte.values()]


def stundensummen(
    fahrten: list[dict[str, Any]], kategorie: str | None
) -> dict[int, float]:
    """km je UTC-Stunde (Sekunden seit Epoche, auf volle Stunde) nach Fahrtbeginn, ohne Stornos."""
    ergebnis: dict[int, float] = defaultdict(float)
    for fahrt in fahrten:
        if fahrt.get("cancelled"):
            continue
        if kategorie is not None and fahrt["category"] != kategorie:
            continue
        stunde = (fahrt["start"] // 1000) // 3600 * 3600
        ergebnis[stunde] += fahrt["km"]
    return dict(ergebnis)
