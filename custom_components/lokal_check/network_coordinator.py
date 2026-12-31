"""Holt die Netzwerkdaten über die offene Verbindung der UniFi-Integration.

Liest nur. Die beiden POST-Abfragen sind Suchen mit einem Filter als Inhalt.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import (
    CONF_NET_EXCLUDE,
    CONF_NET_INCLUDE,
    DOMAIN,
    NETWORK_UPDATE_INTERVAL,
    UNIFI_DOMAIN,
)
from .network import DAY_MS, FlowMemory, NetworkReport, evaluate

_LOGGER = logging.getLogger(__name__)

REQUEST_TIMEOUT = 15
PAGE_SIZE = 100
MAX_PAGES = 100
FLOWS_TIMEOUT = 90
STORAGE_VERSION = 1

# Diese Integrationen verraten nicht, dass ein Gerät zum Smart Home gehört.
_NOT_SMART_HOME = {UNIFI_DOMAIN, DOMAIN, "mobile_app"}


def flow_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """Speicher für die Versuche der letzten 24 Stunden."""
    return Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}", private=True)


@callback
def known_devices(hass: HomeAssistant) -> dict[str, str]:
    """MAC-Adressen der Geräte, die Home Assistant kennt, mit ihrer Integration."""
    domains = {e.entry_id: e.domain for e in hass.config_entries.async_entries()}
    result: dict[str, str] = {}
    for device in dr.async_get(hass).devices:
        domain = domains.get(device.config_entry_id)
        if domain is None or domain in _NOT_SMART_HOME or device.disabled_by:
            continue
        for kind, value in device.connections:
            if kind == dr.CONNECTION_NETWORK_MAC:
                result.setdefault(value.lower(), domain)
    return result


class NetworkCoordinator(DataUpdateCoordinator[NetworkReport]):
    """Hält die Netzwerkbewertung. Fällt sie aus, läuft der Rest weiter."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialisieren."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_network",
            update_interval=NETWORK_UPDATE_INTERVAL,
        )
        self._store = flow_store(hass, entry.entry_id)
        self._memory: FlowMemory | None = None

    async def _async_update_data(self) -> NetworkReport:
        entry = next(
            (
                e
                for e in self.hass.config_entries.async_entries(UNIFI_DOMAIN)
                if e.state is ConfigEntryState.LOADED
            ),
            None,
        )
        if entry is None:
            raise UpdateFailed(
                translation_domain=DOMAIN, translation_key="unifi_not_connected"
            )
        try:
            api = entry.runtime_data.api
            # Ohne diese vier Angaben ist keine Aussage möglich.
            clients = await self._get(api, "v1", "/stat/sta")
            networks = await self._get(api, "v1", "/rest/networkconf")
            zones = await self._get(api, "v2", "/firewall/zone")
            policies = await self._get(api, "v2", "/firewall-policies")
        except Exception as err:
            # Nur die Fehlerart nennen, der Text enthält die Adresse des Routers.
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="unifi_query_failed",
                translation_placeholders={"error": type(err).__name__},
            ) from err

        flows, truncated, stats = await self._optional(self._flows(api)) or (
            None,
            False,
            {},
        )
        usage = await self._optional(self._usage(api))

        if self._memory is None:
            self._memory = FlowMemory.from_dict(await self._store.async_load())
        memory = self._memory
        if flows is not None:
            now = int(dt_util.utcnow().timestamp() * 1000)
            memory.add(flows, now, truncated)
            await self._store.async_save(memory.as_dict())
            flows = list(memory.flows.values())
            stats["remembered"] = len(flows)

        options = self.config_entry.options
        return evaluate(
            clients=clients,
            networks=networks,
            zones=zones,
            policies=policies,
            flows=flows,
            usage=usage,
            known=known_devices(self.hass),
            include=options.get(CONF_NET_INCLUDE, []),
            exclude=options.get(CONF_NET_EXCLUDE, []),
            truncated=truncated,
            flow_stats=stats,
            full_day=memory.full_day,
        )

    async def _get(
        self, api: Any, version: str, path: str, search: dict[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        """Eine Abfrage ausführen."""
        from aiounifi.models.api import ApiRequest, ApiRequestV2  # noqa: PLC0415

        request_class = ApiRequestV2 if version == "v2" else ApiRequest
        request = request_class(
            method="post" if search is not None else "get", path=path, data=search
        )
        async with asyncio.timeout(REQUEST_TIMEOUT):
            return (await api.request(request)).get("data", [])

    async def _optional(self, query: Any) -> Any:
        """Abfrage über einen inoffiziellen Weg. Sie darf ausfallen."""
        try:
            return await query
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Optional UniFi data missing: %s", type(err).__name__)
            return None

    async def _flows(
        self, api: Any
    ) -> tuple[list[dict[str, Any]], bool, dict[str, int | None]]:
        """Blockierte Verbindungen, soweit das Gateway sie noch kennt."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + FLOWS_TIMEOUT
        complete = False
        total = None
        end = int(dt_util.utcnow().timestamp() * 1000)
        flows: list[dict[str, Any]] = []
        for page in range(MAX_PAGES):
            search = {
                "timestampFrom": end - DAY_MS,
                "timestampTo": end,
                "pageNumber": page,
                "pageSize": PAGE_SIZE,
                "action": ["blocked"],
                "direction": ["outgoing"],
            }
            answer = (await self._get(api, "v2", "/traffic-flows", search))[0]
            flows.extend(answer["data"])
            total = answer.get("total_element_count")
            if not answer.get("has_next"):
                complete = True
                break
            if loop.time() > deadline:
                break
        stats = {
            "read": len(flows),
            "total": total,
            "outgoing": sum(flow.get("direction") == "outgoing" for flow in flows),
        }
        return flows, not complete, stats

    async def _usage(self, api: Any) -> list[dict[str, Any]]:
        """Datenmengen der letzten 24 Stunden."""
        end = int(dt_util.utcnow().timestamp() * 1000)
        path = f"/traffic?start={end - DAY_MS}&end={end}&includeUnidentified=true"
        return (await self._get(api, "v2", path))[0]["client_usage_by_app"]
