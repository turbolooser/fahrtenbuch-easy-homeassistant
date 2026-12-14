"""Pruefung eingehender Daten nach PROTOKOLL.md §3 (ohne Home-Assistant-Abhaengigkeit).

Grundsatz: nie Absturz, nie erfundener Wert. Eine ungueltige Fahrt wird uebersprungen und mit Grund
gemeldet, der Rest gilt.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import math
import unicodedata
from dataclasses import dataclass, field
from typing import Any

from .const import (
    FRUEHESTER_ZEITPUNKT_MS,
    KATEGORIEN,
    FILTER_ALLE,
    MAX_BODY_BYTES,
    MAX_FAHRER,
    MAX_FAHRTEN,
    MAX_ID,
    MAX_KM,
    MAX_SPURPUNKTE,
    MAX_TEXT,
    MAX_ZEIT_ABWEICHUNG_MS,
    MAX_ZUKUNFT_MS,
    PROTOKOLL_VERSION,
    TEXTFELDER,
)


class Abgelehnt(Exception):
    """Ganze Anfrage abgelehnt; `status` ist der HTTP-Status der Antwort."""

    def __init__(self, status: int, grund: str) -> None:
        super().__init__(grund)
        self.status = status
        self.grund = grund


@dataclass
class Sendung:
    """Gepruefter Body einer Anfrage."""

    device: str
    app: str
    full: bool
    trips: list[dict[str, Any]] = field(default_factory=list)
    rejected: list[dict[str, str]] = field(default_factory=list)
    deleted: list[str] = field(default_factory=list)
    ids: list[str] | None = None
    # Wunsch der App fuer den Schalter "Standortverlauf speichern" (settings.tracks); None = keiner
    tracks: bool | None = None
    # Fahrername (PROTOKOLL.md §2, ab 0.5.0): None = nicht gesendet (unveraendert), "" = kein Name
    driver: str | None = None
    # Abmelde-Nachricht (PROTOKOLL.md §6, ab 0.6.0): nur echtes `true` zaehlt
    unpair: bool = False
    delete_trips: bool = False


def signatur(key: bytes, body: bytes) -> str:
    """Kopfzeilenwert `sha256=<hex>` fuer einen Body."""
    return "sha256=" + hmac.new(key, body, hashlib.sha256).hexdigest()


def signatur_gueltig(key: bytes, body: bytes, kopf: str | None) -> bool:
    """Vergleicht die Signatur zeitkonstant; fehlt sie oder ist sie kaputt: ungueltig."""
    if not kopf or not isinstance(kopf, str):
        return False
    kopf = kopf.strip()
    if not kopf.lower().startswith("sha256="):
        return False
    erwartet = signatur(key, body)
    return hmac.compare_digest(erwartet.encode(), ("sha256=" + kopf[7:].lower()).encode())


def _ist_zahl(wert: Any) -> bool:
    return isinstance(wert, (int, float)) and not isinstance(wert, bool) and math.isfinite(wert)


def _kurzer_text(wert: Any, laenge: int) -> bool:
    return isinstance(wert, str) and len(wert) <= laenge


def _einstellung_spuren(daten: dict[str, Any]) -> bool | None:
    """`settings.tracks` nur als echtes Bool; alles andere (fehlt, Text, Zahl, null) ist kein Wunsch."""
    einstellungen = daten.get("settings")
    if not isinstance(einstellungen, dict):
        return None
    wert = einstellungen.get("tracks")
    return wert if isinstance(wert, bool) else None


def bereinige_fahrer(wert: Any) -> str | None:
    """Fahrername der App: nur Text; Steuer-/Formatzeichen und spitze Klammern raus, Leerraum
    zusammengefasst, getrimmt, hoechstens MAX_FAHRER Zeichen. Kein Text (fehlt, Zahl, null) -> None."""
    if not isinstance(wert, str):
        return None
    zeichen = []
    for z in wert[: MAX_FAHRER * 20]:
        if z in "<>":
            continue
        if z.isspace():
            zeichen.append(" ")
        elif not unicodedata.category(z).startswith("C"):
            zeichen.append(z)
    name = " ".join("".join(zeichen).split())[:MAX_FAHRER].strip()
    if name == FILTER_ALLE:
        name = f"{name} (Name)"
    return name


def pruefe_body(key: bytes, body: bytes, kopf: str | None, jetzt_ms: int) -> Sendung:
    """Prueft eine Anfrage vollstaendig. Wirft `Abgelehnt` mit 401/400/413."""
    if len(body) > MAX_BODY_BYTES:
        raise Abgelehnt(413, "body_too_large")
    if not signatur_gueltig(key, body, kopf):
        raise Abgelehnt(401, "bad_signature")
    try:
        daten = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise Abgelehnt(400, "invalid_json") from None
    if not isinstance(daten, dict):
        raise Abgelehnt(400, "invalid_json")
    if daten.get("v") != PROTOKOLL_VERSION or isinstance(daten.get("v"), bool):
        raise Abgelehnt(400, "bad_version")
    sent = daten.get("sent")
    if not _ist_zahl(sent):
        raise Abgelehnt(400, "bad_sent")
    if abs(sent - jetzt_ms) > MAX_ZEIT_ABWEICHUNG_MS:
        raise Abgelehnt(401, "stale")
    device = daten.get("device")
    if not isinstance(device, str) or not device or len(device) > MAX_ID:
        raise Abgelehnt(400, "bad_device")
    app = daten.get("app", "")
    if not isinstance(app, str):
        app = ""
    full = daten.get("full", False)
    if not isinstance(full, bool):
        raise Abgelehnt(400, "bad_full")
    trips = daten.get("trips", [])
    if not isinstance(trips, list):
        raise Abgelehnt(400, "bad_trips")
    if len(trips) > MAX_FAHRTEN:
        raise Abgelehnt(413, "too_many_trips")
    deleted = daten.get("deleted", [])
    if not isinstance(deleted, list) or not all(isinstance(x, str) for x in deleted):
        raise Abgelehnt(400, "bad_deleted")
    ids = daten.get("ids")
    if ids is not None and (not isinstance(ids, list) or not all(isinstance(x, str) for x in ids)):
        raise Abgelehnt(400, "bad_ids")

    sendung = Sendung(
        device=device, app=app[:MAX_TEXT], full=full, deleted=deleted, ids=ids, tracks=_einstellung_spuren(daten),
        driver=bereinige_fahrer(daten.get("driver")),
        unpair=daten.get("unpair") is True,
        delete_trips=daten.get("delete_trips") is True,
    )
    if sendung.unpair:
        # Abmelden: Fahrten derselben Anfrage zaehlen nicht (PROTOKOLL.md §6)
        return sendung
    for roh in trips:
        fahrt, grund = pruefe_fahrt(roh, jetzt_ms)
        if fahrt is None:
            kennung = roh.get("id") if isinstance(roh, dict) and isinstance(roh.get("id"), str) else ""
            sendung.rejected.append({"id": kennung[:MAX_ID], "reason": grund})
        else:
            sendung.trips.append(fahrt)
    return sendung


def pruefe_fahrt(roh: Any, jetzt_ms: int) -> tuple[dict[str, Any] | None, str]:
    """Prueft eine Fahrt. Rueckgabe (bereinigte Fahrt, "") oder (None, Grund)."""
    if not isinstance(roh, dict):
        return None, "not_an_object"
    kennung = roh.get("id")
    if not isinstance(kennung, str) or not kennung or len(kennung) > MAX_ID:
        return None, "bad_id"
    rev = roh.get("rev", "")
    if not _kurzer_text(rev, MAX_ID):
        return None, "bad_rev"
    start, ende = roh.get("start"), roh.get("end")
    if not _ist_zahl(start) or not _ist_zahl(ende):
        return None, "bad_time"
    spaetestens = jetzt_ms + MAX_ZUKUNFT_MS
    if not (FRUEHESTER_ZEITPUNKT_MS <= start <= spaetestens) or not (
        FRUEHESTER_ZEITPUNKT_MS <= ende <= spaetestens
    ):
        return None, "time_out_of_range"
    if start > ende:
        return None, "start_after_end"
    km = roh.get("km")
    if not _ist_zahl(km) or not 0 <= km <= MAX_KM:
        return None, "bad_km"
    kategorie = roh.get("category")
    if kategorie not in KATEGORIEN:
        kategorie = "open"
    fahrt: dict[str, Any] = {
        "id": kennung,
        "rev": rev,
        "start": int(start),
        "end": int(ende),
        "km": float(km),
        "category": kategorie,
    }
    # Mischfahrt (PROTOKOLL.md §2): geschaeftlicher Teil in km, nur bei business. Fehlt, Text, NaN, negativ oder
    # groesser als km (+0,05 Rundung) → nicht aufgeteilt (die Fahrt zaehlt ganz), nie abgelehnt, nie erfunden.
    geschaeftlich = roh.get("businessKm")
    if kategorie == "business" and _ist_zahl(geschaeftlich) and 0 <= geschaeftlich <= km + 0.05:
        fahrt["businessKm"] = float(min(geschaeftlich, km))
    for name in TEXTFELDER:
        wert = roh.get(name, "")
        if wert is None:
            wert = ""
        if not isinstance(wert, str):
            return None, f"bad_{name}"
        if len(wert) > MAX_TEXT:
            return None, f"{name}_too_long"
        fahrt[name] = wert
    for name in ("cancelled", "manual"):
        wert = roh.get(name, False)
        if wert is None:
            wert = False
        if not isinstance(wert, bool):
            return None, f"bad_{name}"
        fahrt[name] = wert
    if roh.get("force") is True:
        # "trotzdem senden": Fahrt steht auf der Loesch-Liste und soll zurueck (PROTOKOLL.md §7)
        fahrt["force"] = True
    if "track" in roh and roh["track"] is not None:
        spur = pruefe_spur(roh["track"])
        if spur is None:
            return None, "bad_track"
        fahrt["track"] = spur
    return fahrt, ""


def pruefe_spur(spur: Any) -> list[list[float]] | None:
    """Spur: hoechstens 20.000 Punkte [lat, lon, ms] mit gueltigen Koordinaten, sonst None."""
    if not isinstance(spur, list) or len(spur) > MAX_SPURPUNKTE:
        return None
    ergebnis: list[list[float]] = []
    for punkt in spur:
        if not isinstance(punkt, list) or len(punkt) != 3:
            return None
        lat, lon, zeit = punkt
        if not (_ist_zahl(lat) and _ist_zahl(lon) and _ist_zahl(zeit)):
            return None
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            return None
        ergebnis.append([float(lat), float(lon), int(zeit)])
    return ergebnis
