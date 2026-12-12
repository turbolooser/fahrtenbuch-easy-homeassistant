"""Sensoren aus der Auswertung der Fahrten."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.const import PERCENTAGE, UnitOfLength
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .auswertung import Auswertung
from .const import DOMAIN, HERSTELLER, NAME
from .laufzeit import Fahrtenbuch


@dataclass(frozen=True, kw_only=True)
class FahrtenbuchSensorBeschreibung(SensorEntityDescription):
    """Sensor mit Wert- und Attribut-Funktion."""

    wert: Callable[[Auswertung], Any]
    attribute: Callable[[Fahrtenbuch], dict[str, Any]] | None = None


def _km(**kwargs: Any) -> dict[str, Any]:
    return {
        "native_unit_of_measurement": UnitOfLength.KILOMETERS,
        "device_class": SensorDeviceClass.DISTANCE,
        "suggested_display_precision": 0,
        **kwargs,
    }


def _letzte_zeit(a: Auswertung) -> datetime | None:
    if a.letzte is None:
        return None
    return datetime.fromtimestamp(a.letzte["ende_ms"] / 1000, tz=timezone.utc)


def _letzte_attribute(fb: Fahrtenbuch) -> dict[str, Any]:
    a = fb.auswertung
    if a.letzte is None:
        return {"letzte_fahrten": []}
    l = a.letzte
    return {
        "von": l["von"],
        "nach": l["nach"],
        "start": l["start"],
        "ende": l["ende"],
        "km": l["km"],
        "kategorie": l["kategorie"],
        "zweck": l["zweck"],
        "fahrzeug": l["fahrzeug"],
        "letzte_fahrten": a.letzte_fahrten,
    }


def _jahr_attribute(fb: Fahrtenbuch) -> dict[str, Any]:
    a = fb.auswertung
    attribute: dict[str, Any] = {
        "fahrzeuge": a.fahrzeuge,
        "km_offen": a.km_jahr_kategorie["open"],
    }
    if fb.orte_an:
        attribute["orte"] = a.orte
    return attribute


SENSOREN: tuple[FahrtenbuchSensorBeschreibung, ...] = (
    FahrtenbuchSensorBeschreibung(
        key="km_jahr", translation_key="km_jahr", icon="mdi:road-variant",
        wert=lambda a: a.km_jahr, attribute=_jahr_attribute, **_km(),
    ),
    FahrtenbuchSensorBeschreibung(
        key="km_jahr_dienstlich", translation_key="km_jahr_dienstlich", icon="mdi:briefcase",
        wert=lambda a: a.km_jahr_kategorie["business"], **_km(),
    ),
    FahrtenbuchSensorBeschreibung(
        key="km_jahr_arbeitsweg", translation_key="km_jahr_arbeitsweg", icon="mdi:office-building",
        wert=lambda a: a.km_jahr_kategorie["commute"], **_km(),
    ),
    FahrtenbuchSensorBeschreibung(
        key="km_jahr_privat", translation_key="km_jahr_privat", icon="mdi:home",
        wert=lambda a: a.km_jahr_kategorie["personal"], **_km(),
    ),
    FahrtenbuchSensorBeschreibung(
        key="km_jahr_offen", translation_key="km_jahr_offen", icon="mdi:help-circle-outline",
        wert=lambda a: a.km_jahr_kategorie["open"], **_km(),
    ),
    FahrtenbuchSensorBeschreibung(
        key="km_monat", translation_key="km_monat", icon="mdi:calendar-month",
        wert=lambda a: a.km_monat, **_km(),
    ),
    FahrtenbuchSensorBeschreibung(
        key="fahrten_jahr", translation_key="fahrten_jahr", icon="mdi:car",
        native_unit_of_measurement="Fahrten", wert=lambda a: a.fahrten_jahr,
    ),
    FahrtenbuchSensorBeschreibung(
        key="anteil_dienstlich", translation_key="anteil_dienstlich", icon="mdi:chart-pie",
        native_unit_of_measurement=PERCENTAGE, suggested_display_precision=0,
        wert=lambda a: a.anteil_dienstlich,
    ),
    FahrtenbuchSensorBeschreibung(
        key="zweck_offen", translation_key="zweck_offen", icon="mdi:help-circle-outline",
        native_unit_of_measurement="Fahrten", wert=lambda a: a.zweck_offen,
        attribute=lambda fb: {"km": fb.auswertung.zweck_offen_km},
    ),
    FahrtenbuchSensorBeschreibung(
        key="arbeitstage_jahr", translation_key="arbeitstage_jahr", icon="mdi:calendar-check",
        native_unit_of_measurement="Tage", wert=lambda a: a.arbeitstage_jahr,
    ),
    FahrtenbuchSensorBeschreibung(
        key="entfernungskilometer_jahr", translation_key="entfernungskilometer_jahr",
        icon="mdi:map-marker-distance", wert=lambda a: a.entfernungskilometer_jahr,
        attribute=lambda fb: {
            "tage_arbeitsweg": fb.auswertung.tage_arbeitsweg,
            "fahrten_arbeitsweg": fb.auswertung.fahrten_arbeitsweg,
            "einfache_entfernung_km": fb.auswertung.einfache_entfernung_km,
            "hinweis": (
                "Grundlage nur als Zahl, keine Steuerberatung"
                if fb.auswertung.fahrten_arbeitsweg
                else "Keine Arbeitswege in diesem Jahr; Grundlage nur als Zahl, keine Steuerberatung"
            ),
        },
        **_km(),
    ),
    FahrtenbuchSensorBeschreibung(
        key="geraete", translation_key="geraete", icon="mdi:cellphone-link",
        native_unit_of_measurement="Geräte", wert=lambda a: a.geraete,
        attribute=lambda fb: {"geraete": fb.auswertung.geraete_liste},
    ),
    FahrtenbuchSensorBeschreibung(
        key="fahrer", translation_key="fahrer", icon="mdi:account-multiple",
        native_unit_of_measurement="Fahrer", wert=lambda a: len(a.fahrer_liste),
        attribute=lambda fb: {
            "filter": fb.auswertung.fahrer_filter,
            "fahrer": fb.auswertung.fahrer_liste,
            "fahrzeuge": fb.auswertung.fahrzeuge_alle,
        },
    ),
    FahrtenbuchSensorBeschreibung(
        key="letzter_empfang", translation_key="letzter_empfang", icon="mdi:cloud-download",
        device_class=SensorDeviceClass.TIMESTAMP,
        wert=lambda a: datetime.fromtimestamp(a.letzter_empfang_ms / 1000, tz=timezone.utc)
        if a.letzter_empfang_ms
        else None,
    ),
    FahrtenbuchSensorBeschreibung(
        key="fahrten_gespeichert", translation_key="fahrten_gespeichert", icon="mdi:database",
        native_unit_of_measurement="Fahrten", wert=lambda a: a.fahrten_gespeichert,
        attribute=lambda fb: {"spuren": fb.auswertung.spuren_gespeichert},
    ),
    FahrtenbuchSensorBeschreibung(
        key="letzte_fahrt", translation_key="letzte_fahrt", icon="mdi:map-marker-path",
        device_class=SensorDeviceClass.TIMESTAMP, wert=_letzte_zeit, attribute=_letzte_attribute,
    ),
)


def geraet(entry_id: str) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, entry_id)},
        name=NAME,
        manufacturer=HERSTELLER,
        model="Fahrtenbuch Easy",
        entry_type=DeviceEntryType.SERVICE,
        configuration_url="https://pillionapps.de/fahrtenbuch/",
    )


async def async_setup_entry(
    hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback
) -> None:
    fahrtenbuch: Fahrtenbuch = entry.runtime_data
    async_add_entities(FahrtenbuchSensor(fahrtenbuch, b) for b in SENSOREN)


class FahrtenbuchSensor(SensorEntity):
    """Ein Wert aus der Auswertung; aktualisiert bei jeder Aenderung des Bestands."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _unrecorded_attributes = frozenset({"letzte_fahrten", "fahrzeuge", "orte", "geraete", "fahrer"})
    entity_description: FahrtenbuchSensorBeschreibung

    def __init__(self, fahrtenbuch: Fahrtenbuch, beschreibung: FahrtenbuchSensorBeschreibung) -> None:
        self._fb = fahrtenbuch
        self.entity_description = beschreibung
        self._attr_unique_id = f"{fahrtenbuch.entry.entry_id}_{beschreibung.key}"
        self._attr_device_info = geraet(fahrtenbuch.entry.entry_id)
        # feste Entitaets-IDs, damit dashboard.yaml ohne Anpassung passt
        self.entity_id = f"sensor.fahrtenbuch_easy_{beschreibung.key}"

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(self.hass, self._fb.signal, self._aktualisiert)
        )

    @callback
    def _aktualisiert(self) -> None:
        self.async_write_ha_state()

    @property
    def available(self) -> bool:
        return self._fb.auswertung_ok

    @property
    def native_value(self) -> Any:
        return self.entity_description.wert(self._fb.auswertung)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.attribute is None:
            return None
        return self.entity_description.attribute(self._fb)
