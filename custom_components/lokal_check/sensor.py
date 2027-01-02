"""Sensoren für Lokal-Check."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .analyzer import Category, Report
from .const import DOMAIN
from .coordinator import LokalCheckConfigEntry, LokalCheckCoordinator
from .network import MIN_CONTACT_BYTES, DeviceResult, NetworkReport, Status
from .network_coordinator import NetworkCoordinator

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class LokalCheckSensorDescription(SensorEntityDescription):
    """Beschreibt einen Sensor."""

    value_fn: Callable[[Report], float | int | None]
    category: Category | None = None


SENSORS = (
    LokalCheckSensorDescription(
        key="score",
        translation_key="score",
        icon="mdi:home-lock",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda report: report.score,
    ),
    LokalCheckSensorDescription(
        key="device_score",
        translation_key="device_score",
        icon="mdi:devices",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda report: report.device_score,
    ),
    LokalCheckSensorDescription(
        key="local",
        translation_key="local",
        icon="mdi:lan-connect",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda report: len(report.of(Category.LOCAL)),
        category=Category.LOCAL,
    ),
    LokalCheckSensorDescription(
        key="cloud",
        translation_key="cloud",
        icon="mdi:cloud-outline",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda report: len(report.of(Category.CLOUD)),
        category=Category.CLOUD,
    ),
    LokalCheckSensorDescription(
        key="unclear",
        translation_key="unclear",
        icon="mdi:cloud-question-outline",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda report: len(report.of(Category.UNCLEAR)),
        category=Category.UNCLEAR,
    ),
)


@dataclass(frozen=True, kw_only=True)
class NetworkSensorDescription(SensorEntityDescription):
    """Beschreibt einen Sensor der Netzwerkbewertung."""

    value_fn: Callable[[NetworkReport], float | int | None]
    devices_fn: Callable[[NetworkReport], list[DeviceResult]] | None = None


def _status_sensor(key: str, icon: str, status: Status) -> NetworkSensorDescription:
    return NetworkSensorDescription(
        key=key,
        translation_key=key,
        icon=icon,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda report: report.count(status),
        devices_fn=lambda report: report.of(status),
    )


NETWORK_SENSORS = (
    NetworkSensorDescription(
        key="net_score",
        translation_key="net_score",
        icon="mdi:shield-home",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda report: report.score,
    ),
    _status_sensor("net_active", "mdi:cloud-upload-outline", Status.ACTIVE),
    _status_sensor("net_trying", "mdi:shield-alert-outline", Status.TRYING),
    _status_sensor("net_quiet", "mdi:shield-check-outline", Status.QUIET),
    _status_sensor("net_idle", "mdi:cloud-off-outline", Status.IDLE),
    _status_sensor("net_unclear", "mdi:help-network-outline", Status.UNCLEAR),
    NetworkSensorDescription(
        key="net_other",
        translation_key="net_other",
        icon="mdi:cellphone-link",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda report: len(report.other),
        devices_fn=lambda report: report.other,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LokalCheckConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Sensoren anlegen."""
    data = entry.runtime_data
    async_add_entities(
        LokalCheckSensor(data.integrations, description) for description in SENSORS
    )
    if data.network:
        async_add_entities(
            NetworkSensor(data.network, description) for description in NETWORK_SENSORS
        )


def _device_info(entry_id: str) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, entry_id)},
        name="Lokal-Check",
        entry_type=DeviceEntryType.SERVICE,
    )


class LokalCheckSensor(CoordinatorEntity[LokalCheckCoordinator], SensorEntity):
    """Ein Ergebniswert."""

    _attr_has_entity_name = True
    # Die Liste kann lang werden und gehört nicht in die Datenbank.
    _unrecorded_attributes = frozenset({"integrations"})

    entity_description: LokalCheckSensorDescription

    def __init__(
        self,
        coordinator: LokalCheckCoordinator,
        description: LokalCheckSensorDescription,
    ) -> None:
        """Initialisieren."""
        super().__init__(coordinator)
        self.entity_description = description
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{description.key}"
        self._attr_device_info = _device_info(entry_id)

    @property
    def native_value(self) -> float | int | None:
        """Aktueller Wert."""
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Liste der Integrationen mit Begründung."""
        category = self.entity_description.category
        if category is None:
            return None
        return {
            "integrations": [
                {
                    "name": rating.info.name,
                    "domain": rating.info.domain,
                    "devices": rating.info.devices,
                    "reason": rating.reason,
                }
                for rating in self.coordinator.data.of(category)
            ]
        }


def _describe_device(device: DeviceResult) -> dict[str, Any]:
    """Eintrag für die Geräteliste, nur mit Angaben, die vorhanden sind."""
    result: dict[str, Any] = {"name": device.name, "network": device.network}
    if device.integration:
        result["integration"] = device.integration
    if device.exceptions:
        result["allowed_exceptions"] = device.exceptions
    if device.attempts:
        result["attempts_24h"] = device.attempts.count
        result["top_destinations"] = device.attempts.destinations
        if device.attempts.last is not None:
            result["last_attempt"] = dt_util.utc_from_timestamp(
                device.attempts.last // 1000
            ).isoformat()
    # Bei gesperrten Geräten zählt UniFi auch erlaubte Ausnahmen mit. Als Zahl
    # daneben sähe das nach Kontakt nach außen aus.
    if device.traffic and device.status in (Status.ACTIVE, Status.IDLE):
        # Sehr kleine Mengen nicht auf 0 runden, das sähe nach "nichts" aus.
        digits = 2 if device.traffic >= MIN_CONTACT_BYTES else 6
        result["traffic_mb_24h"] = round(device.traffic / 1_000_000, digits)
    return result


class NetworkSensor(CoordinatorEntity[NetworkCoordinator], SensorEntity):
    """Ein Wert der Netzwerkbewertung."""

    _attr_has_entity_name = True
    _unrecorded_attributes = frozenset({"devices"})

    entity_description: NetworkSensorDescription

    def __init__(
        self, coordinator: NetworkCoordinator, description: NetworkSensorDescription
    ) -> None:
        """Initialisieren."""
        super().__init__(coordinator)
        self.entity_description = description
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{description.key}"
        self._attr_device_info = _device_info(entry_id)

    @property
    def available(self) -> bool:
        """Erst verfügbar, wenn die erste Abfrage durch ist."""
        return super().available and self.coordinator.data is not None

    @property
    def native_value(self) -> float | int | None:
        """Aktueller Wert."""
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Liste der Geräte."""
        devices_fn = self.entity_description.devices_fn
        if devices_fn is None:
            return None
        report = self.coordinator.data
        result: dict[str, Any] = {
            "devices": [_describe_device(device) for device in devices_fn(report)]
        }
        if self.entity_description.key == "net_trying":
            result["incomplete"] = bool(report.truncated)
        return result
