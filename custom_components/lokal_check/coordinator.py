"""Sammelt die eingerichteten Integrationen und lässt sie bewerten."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import logging

from homeassistant.config_entries import SOURCE_IGNORE, ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.loader import Integration, async_get_integrations

from .analyzer import IntegrationInfo, Overrides, Report, analyze
from .const import (
    CONF_FORCE_CLOUD,
    CONF_FORCE_LOCAL,
    CONF_IGNORED,
    DOMAIN,
    UPDATE_INTERVAL,
)
from .network_coordinator import NetworkCoordinator

_LOGGER = logging.getLogger(__name__)

type LokalCheckConfigEntry = ConfigEntry[LokalCheckData]


@dataclass(slots=True)
class LokalCheckData:
    """Laufzeitdaten. Ohne UniFi gibt es keine Netzwerkbewertung."""

    integrations: LokalCheckCoordinator
    network: NetworkCoordinator | None


def _active_entries(hass: HomeAssistant) -> list[ConfigEntry]:
    """Einträge, die weder deaktiviert noch ignoriert sind."""
    return [
        entry
        for entry in hass.config_entries.async_entries()
        if entry.disabled_by is None and entry.source != SOURCE_IGNORE
    ]


async def async_collect(hass: HomeAssistant) -> list[IntegrationInfo]:
    """Manifest-Daten und Geräteanzahl je Integration lesen."""
    domain_by_entry = {entry.entry_id: entry.domain for entry in _active_entries(hass)}

    device_registry = dr.async_get(hass)

    # Router wie UniFi legen für jeden Netzwerk-Client ein Gerät an, auch für
    # Handys und Cloud-Geräte. Als angebunden zählt ein Gerät deshalb nur, wenn
    # es mehr als einen Netzwerk-Tracker hat.
    used = {
        entity.device_id
        for entity in er.async_get(hass).entities.values()
        if entity.device_id
        and entity.disabled_by is None
        and entity.domain != "device_tracker"
    }
    used |= {
        child.parent_device_id
        for child in device_registry.child_devices
        if child.id in used
    }

    devices: Counter[str] = Counter()
    for device in device_registry.devices:
        if device.disabled_by or device.entry_type is dr.DeviceEntryType.SERVICE:
            continue
        if device.id not in used:
            continue
        if domain := domain_by_entry.get(device.config_entry_id):
            devices[domain] += 1

    domains = set(domain_by_entry.values())
    infos = []
    for domain, integration in (await async_get_integrations(hass, domains)).items():
        if isinstance(integration, Integration):
            infos.append(
                IntegrationInfo(
                    domain=domain,
                    name=integration.name,
                    iot_class=integration.iot_class,
                    integration_type=integration.integration_type,
                    devices=devices[domain],
                )
            )
        else:
            _LOGGER.debug("Manifest von %s nicht lesbar: %s", domain, integration)
            infos.append(IntegrationInfo(domain, domain, None, "hub", devices[domain]))
    return infos


class LokalCheckCoordinator(DataUpdateCoordinator[Report]):
    """Hält das aktuelle Ergebnis."""

    config_entry: LokalCheckConfigEntry

    def __init__(self, hass: HomeAssistant, entry: LokalCheckConfigEntry) -> None:
        """Initialisieren."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )

    async def _async_update_data(self) -> Report:
        options = self.config_entry.options
        return analyze(
            await async_collect(self.hass),
            Overrides(
                local=options.get(CONF_FORCE_LOCAL, []),
                cloud=options.get(CONF_FORCE_CLOUD, []),
                ignored=options.get(CONF_IGNORED, []),
            ),
            self.hass.config.language,
        )
