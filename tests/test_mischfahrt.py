"""Mischfahrt (App 2.0): businessKm pruefen und in den Summen je Kategorie aufteilen (PROTOKOLL.md §2)."""

from __future__ import annotations

import math
from datetime import datetime, timezone

from custom_components.fahrtenbuch_easy.auswertung import auswerten
from custom_components.fahrtenbuch_easy.pruefung import pruefe_fahrt

JETZT = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)
JETZT_MS = int(JETZT.timestamp() * 1000)


def _roh(**werte):
    basis = {
        "id": "a", "rev": "r1", "start": JETZT_MS - 3_600_000, "end": JETZT_MS - 1_800_000, "km": 12.3,
        "category": "business", "purpose": "Angebot", "partner": "Firma X", "vehicle": "", "from": "", "to": "",
        "cancelled": False, "manual": False,
    }
    basis.update(werte)
    return basis


def test_business_km_wird_uebernommen():
    fahrt, grund = pruefe_fahrt(_roh(businessKm=4.0), JETZT_MS)
    assert grund == ""
    assert fahrt["businessKm"] == 4.0


def test_ohne_feld_wie_bisher():
    fahrt, _ = pruefe_fahrt(_roh(), JETZT_MS)
    assert "businessKm" not in fahrt


def test_unbrauchbare_werte_ignoriert_nicht_abgelehnt():
    for schlecht in ("4", -0.1, math.nan, math.inf, 99.0, True, None, [1]):
        fahrt, grund = pruefe_fahrt(_roh(businessKm=schlecht), JETZT_MS)
        assert grund == "", schlecht
        assert "businessKm" not in fahrt, schlecht
    # nur bei business
    fahrt, _ = pruefe_fahrt(_roh(category="personal", businessKm=4.0), JETZT_MS)
    assert "businessKm" not in fahrt


def test_rundung_hundert_prozent_begrenzt_auf_km():
    # App rundet 12,25 km auf 12,3 (Zehntel); die Integration begrenzt auf km
    fahrt, _ = pruefe_fahrt(_roh(km=12.25, businessKm=12.3), JETZT_MS)
    assert fahrt["businessKm"] == 12.25


def test_summen_teilen_die_fahrt():
    gemischt, _ = pruefe_fahrt(_roh(businessKm=4.0), JETZT_MS)
    privat, _ = pruefe_fahrt(_roh(id="b", category="personal", km=8.0), JETZT_MS)
    ganz, _ = pruefe_fahrt(_roh(id="c", km=10.0), JETZT_MS)
    a = auswerten([gemischt, privat, ganz], JETZT, mit_orten=False)
    assert a.km_jahr_kategorie["business"] == 14.0
    assert a.km_jahr_kategorie["personal"] == 16.3
    assert a.km_jahr == 30.3
    assert a.anteil_dienstlich == round(14.0 / 30.3 * 100, 1)
    # 0 % und 100 %
    null, _ = pruefe_fahrt(_roh(businessKm=0), JETZT_MS)
    voll, _ = pruefe_fahrt(_roh(id="d", businessKm=12.3), JETZT_MS)
    b = auswerten([null, voll], JETZT, mit_orten=False)
    assert b.km_jahr_kategorie == {"business": 12.3, "commute": 0.0, "personal": 12.3, "open": 0.0}
