#!/usr/bin/env python3
"""Testsender fuer die Integration Fahrtenbuch Easy (nur Python-Standardbibliothek).

Nimmt den Text des Kopplungscodes (`FBEASY1:...`, z. B. aus einem QR-Scanner), erzeugt rund 600
realistische Beispielfahrten ueber die letzten 12 Monate und sendet sie signiert nach PROTOKOLL.md als
Vollabgleich in Teilen von hoechstens 500 Fahrten an die erste erreichbare URL.

    python3 test_sender.py 'FBEASY1:eyJ2Ijox...'
    python3 test_sender.py --dry-run            # ohne Netz, mit Beispiel-Kopplungscode
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import random
import secrets
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta

PRAEFIX = "FBEASY1:"
TEIL = 500

ORTE = {
    "zuhause": "Zuhause",
    "buero": "Büro",
    "kunden": ["Kunde Nord", "Kunde Süd", "Kunde West", "Lieferant Ost", "Messe", "Werkstatt Partner"],
    "privat": ["Supermarkt", "Sportverein", "Baumarkt", "Freunde", "Arzt", "Badesee"],
}
ZWECKE = ["Kundentermin", "Lieferung", "Besprechung", "Wartung", "Schulung", "Projekt"]


def kopplung_lesen(text: str) -> dict:
    if not text.startswith(PRAEFIX):
        raise SystemExit("Kein Fahrtenbuch-Kopplungscode (muss mit FBEASY1: beginnen).")
    teil = text[len(PRAEFIX) :]
    teil += "=" * (-len(teil) % 4)
    daten = json.loads(base64.urlsafe_b64decode(teil).decode("utf-8"))
    if daten.get("v") != 1 or not daten.get("urls") or not daten.get("key"):
        raise SystemExit("Kopplungscode unvollstaendig (v, key oder urls fehlt).")
    return daten


def beispiel_kopplung() -> str:
    inhalt = {
        "v": 1,
        "name": "Beispiel",
        "id": secrets.token_hex(16),
        "key": base64.b64encode(secrets.token_bytes(32)).decode(),
        "urls": ["http://homeassistant.local:8123/api/webhook/beispiel"],
    }
    roh = json.dumps(inhalt, separators=(",", ":")).encode()
    return PRAEFIX + base64.urlsafe_b64encode(roh).decode().rstrip("=")


def _ms(zeitpunkt: datetime) -> int:
    return int(zeitpunkt.timestamp() * 1000)


def fahrten_erzeugen(anzahl: int, zufall: random.Random) -> list[dict]:
    """Werktags Arbeitsweg hin/zurueck, dazwischen Dienstfahrten, abends/am Wochenende privat."""
    jetzt = datetime.now().astimezone()
    tag = (jetzt - timedelta(days=365)).replace(hour=0, minute=0, second=0, microsecond=0)
    fahrten: list[dict] = []
    fahrzeuge = ["Firmenwagen", "Privatwagen"]
    while tag < jetzt:
        werktag = tag.weekday() < 5
        plan: list[tuple[str, str, str, float, int]] = []
        if werktag and zufall.random() < 0.8:
            weg = round(zufall.uniform(14, 18), 1)
            plan.append(("commute", ORTE["zuhause"], ORTE["buero"], weg, 7))
            if zufall.random() < 0.4:
                ziel = zufall.choice(ORTE["kunden"])
                plan.append(("business", ORTE["buero"], ziel, round(zufall.uniform(8, 160), 1), 10))
            plan.append(("commute", ORTE["buero"], ORTE["zuhause"], weg, 17))
        if zufall.random() < (0.25 if werktag else 0.6):
            ziel = zufall.choice(ORTE["privat"])
            plan.append(("personal", ORTE["zuhause"], ziel, round(zufall.uniform(2, 40), 1), 19 if werktag else 11))
        for kategorie, von, nach, km, stunde in plan:
            start = tag + timedelta(hours=stunde, minutes=zufall.randint(0, 50))
            dauer = timedelta(minutes=max(5, int(km * zufall.uniform(0.9, 1.6))))
            if start + dauer > jetzt:
                continue
            if zufall.random() < 0.05:
                kategorie = "open"
            fahrt = {
                "id": str(uuid.UUID(int=zufall.getrandbits(128))),
                "rev": "",
                "start": _ms(start),
                "end": _ms(start + dauer),
                "km": km,
                "category": kategorie,
                "purpose": zufall.choice(ZWECKE) if kategorie == "business" else "",
                "partner": nach if kategorie == "business" else "",
                "vehicle": fahrzeuge[0] if kategorie in ("business", "commute") else zufall.choice(fahrzeuge),
                "from": von,
                "to": nach,
                "cancelled": zufall.random() < 0.01,
                "manual": zufall.random() < 0.03,
            }
            fahrt["rev"] = hashlib.sha256(json.dumps(fahrt, sort_keys=True).encode()).hexdigest()[:16]
            fahrten.append(fahrt)
        tag += timedelta(days=1)
    if len(fahrten) > anzahl:  # gleichmaessig ueber das Jahr ausduennen
        fahrten = sorted(zufall.sample(fahrten, anzahl), key=lambda f: f["start"])
    return fahrten


def teile_bauen(fahrten: list[dict], geraet: str) -> list[dict]:
    """Vollabgleich: Teile <= 500, nur der letzte traegt full:true und alle IDs."""
    teile = []
    for i in range(0, max(len(fahrten), 1), TEIL):
        stueck = fahrten[i : i + TEIL]
        letzter = i + TEIL >= len(fahrten)
        body = {
            "v": 1,
            "sent": 0,
            "device": geraet,
            "app": "testsender 1.0",
            "full": letzter,
            "trips": stueck,
            "deleted": [],
        }
        if letzter:
            body["ids"] = [f["id"] for f in fahrten]
        teile.append(body)
    return teile


def signieren(schluessel: bytes, roh: bytes) -> str:
    return "sha256=" + hmac.new(schluessel, roh, hashlib.sha256).hexdigest()


def senden(url: str, schluessel: bytes, body: dict) -> tuple[int, str]:
    body["sent"] = int(time.time() * 1000)
    roh = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    anfrage = urllib.request.Request(
        url,
        data=roh,
        method="POST",
        headers={"Content-Type": "application/json", "X-Fahrtenbuch-Signature": signieren(schluessel, roh)},
    )
    try:
        with urllib.request.urlopen(anfrage, timeout=30) as antwort:
            return antwort.status, antwort.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as fehler:
        return fehler.code, fehler.read().decode("utf-8", "replace")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("kopplungscode", nargs="?", help="Text des QR-Codes (FBEASY1:...)")
    parser.add_argument("--anzahl", type=int, default=600, help="Zahl der Fahrten (Standard 600)")
    parser.add_argument("--geraet", default="testsender", help="Geraete-ID (Standard testsender)")
    parser.add_argument("--seed", type=int, default=42, help="Zufallsstart (gleiche Fahrten je Lauf)")
    parser.add_argument("--dry-run", action="store_true", help="nichts senden, nur erzeugen und pruefen")
    args = parser.parse_args()

    if args.kopplungscode is None:
        if not args.dry_run:
            parser.error("Kopplungscode fehlt (oder --dry-run).")
        args.kopplungscode = beispiel_kopplung()
    kopplung = kopplung_lesen(args.kopplungscode)
    schluessel = base64.b64decode(kopplung["key"])
    if len(schluessel) != 32:
        raise SystemExit("Schluessel hat nicht 32 Bytes.")

    fahrten = fahrten_erzeugen(args.anzahl, random.Random(args.seed))
    teile = teile_bauen(fahrten, args.geraet)
    km = sum(f["km"] for f in fahrten if not f["cancelled"])
    print(f"{len(fahrten)} Fahrten, {km:.0f} km, {len(teile)} Teil(e), Ziel: {kopplung.get('name', '?')}")

    if args.dry_run:
        for body in teile:
            assert len(body["trips"]) <= TEIL
            roh = json.dumps(body).encode()
            assert hmac.compare_digest(signieren(schluessel, roh), signieren(schluessel, roh))
            for fahrt in body["trips"]:
                assert fahrt["start"] <= fahrt["end"] and 0 <= fahrt["km"] <= 2000
        assert teile[-1]["full"] and len(teile[-1]["ids"]) == len(fahrten)
        assert not any(t["full"] for t in teile[:-1])
        print("Trockenlauf: Teile, Signatur und Grenzen in Ordnung, nichts gesendet.")
        print("Beispiel:", json.dumps(fahrten[0], ensure_ascii=False) if fahrten else "-")
        return 0

    for url in kopplung["urls"]:
        print(f"Versuche {url} ...")
        try:
            for nummer, body in enumerate(teile, 1):
                status, text = senden(url, schluessel, body)
                print(f"  Teil {nummer}/{len(teile)}: HTTP {status} {text}")
                if status != 200:
                    return 1
            return 0
        except (urllib.error.URLError, OSError) as fehler:
            print(f"  nicht erreichbar: {fehler}")
    print("Keine URL erreichbar.")
    return 2


if __name__ == "__main__":
    sys.exit(main())
