"""Lokal-Check: Wie lokal läuft dein Home Assistant?"""

from __future__ import annotations

from homeassistant.config_entries import (
    SIGNAL_CONFIG_ENTRY_CHANGED,
    ConfigEntry,
    ConfigEntryChange,
)
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import DOMAIN, UNIFI_DOMAIN
from .coordinator import LokalCheckConfigEntry, LokalCheckCoordinator, LokalCheckData
from .network_coordinator import NetworkCoordinator, flow_store

PLATFORMS = [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: LokalCheckConfigEntry) -> bool:
    """Integration einrichten."""
    coordinator = LokalCheckCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()

    network = None
    if hass.config_entries.async_entries(
        UNIFI_DOMAIN, include_ignore=False, include_disabled=False
    ):
        network = NetworkCoordinator(hass, entry)
    entry.runtime_data = LokalCheckData(coordinator, network)

    @callback
    def _entry_changed(change: ConfigEntryChange, changed: ConfigEntry) -> None:
        """Neu bewerten, wenn eine andere Integration dazukommt oder wegfällt."""
        if changed.domain != DOMAIN:
            entry.async_create_task(hass, coordinator.async_request_refresh())
        if network and changed.domain == UNIFI_DOMAIN:
            entry.async_create_task(hass, network.async_request_refresh())

    entry.async_on_unload(
        async_dispatcher_connect(hass, SIGNAL_CONFIG_ENTRY_CHANGED, _entry_changed)
    )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    if network:
        # Im Hintergrund, damit ein langsames Gateway den Start nicht aufhält.
        entry.async_create_background_task(
            hass, network.async_refresh(), f"{DOMAIN}_network_first_refresh"
        )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: LokalCheckConfigEntry) -> bool:
    """Integration entladen."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: LokalCheckConfigEntry) -> None:
    """Gemerkte Versuche löschen."""
    await flow_store(hass, entry.entry_id).async_remove()
