"""Diagnose: Welche Netzwerkdaten liefert UniFi?

Nutzt die offene Verbindung der UniFi-Integration und liest nur. Das Ergebnis
enthält Feldnamen und Anzahlen, aber keine Adressen, Namen oder Zugangsdaten.
"""

from __future__ import annotations

import asyncio
from typing import Any

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .analyzer import Category
from .coordinator import LokalCheckConfigEntry
from .network import NetworkReport, Status
from .shape import describe, describe_error

TIMEOUT = 15


def _probes() -> dict[str, tuple[str, str, str, dict[str, Any] | None]]:
    """Abfragen als Name: (API-Version, Methode, Pfad, Filter).

    Die POST-Abfragen sind Suchen, ihr Inhalt ist nur der Suchfilter.
    """
    end = int(dt_util.utcnow().timestamp() * 1000)
    start = end - 24 * 60 * 60 * 1000
    flow_filter = {
        "timestampFrom": start,
        "timestampTo": end,
        "pageNumber": 0,
        "pageSize": 100,
    }
    return {
        "clients": ("v1", "get", "/stat/sta", None),
        "networks": ("v1", "get", "/rest/networkconf", None),
        "firewall_zones": ("v2", "get", "/firewall/zone", None),
        "firewall_policies": ("v2", "get", "/firewall-policies", None),
        "flows_blocked": (
            "v2",
            "post",
            "/traffic-flows",
            {**flow_filter, "action": ["blocked"]},
        ),
        "flows_any": ("v2", "post", "/traffic-flows", flow_filter),
        "flow_statistics": (
            "v2",
            "get",
            "/traffic-flow-latest-statistics?period=DAY&top=30",
            None,
        ),
        "client_traffic": (
            "v2",
            "get",
            f"/traffic?start={start}&end={end}&includeUnidentified=true",
            None,
        ),
    }


async def _probe_unifi(api: Any) -> dict[str, Any]:
    """Alle Abfragen nacheinander ausführen, um das Gateway nicht zu belasten."""
    from aiounifi.errors import LoginRequired  # noqa: PLC0415
    from aiounifi.models.api import ApiRequest, ApiRequestV2  # noqa: PLC0415

    results: dict[str, Any] = {}
    for name, (version, method, path, data) in _probes().items():
        request_class = ApiRequestV2 if version == "v2" else ApiRequest
        try:
            async with asyncio.timeout(TIMEOUT):
                response = await api.request(
                    request_class(method=method, path=path, data=data)
                )
            results[name] = {"ok": True, **describe(response.get("data", []))}
        except LoginRequired as err:
            # Nicht weiter probieren, sonst meldet sich die Bibliothek mehrfach an.
            results[name] = describe_error(err)
            break
        except Exception as err:  # noqa: BLE001
            results[name] = describe_error(err)
    return results


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: LokalCheckConfigEntry
) -> dict[str, Any]:
    """Diagnose erstellen."""
    report = entry.runtime_data.integrations.data
    network = entry.runtime_data.network
    unifi = []
    for unifi_entry in hass.config_entries.async_entries("unifi"):
        if unifi_entry.state is not ConfigEntryState.LOADED:
            unifi.append({"state": unifi_entry.state.value})
            continue
        try:
            api = unifi_entry.runtime_data.api
            unifi.append({"state": "loaded", "probes": await _probe_unifi(api)})
        except (AttributeError, ImportError) as err:
            # Die Interna der UniFi-Integration haben sich geändert.
            unifi.append({"state": "loaded", **describe_error(err)})

    return {
        "score": report.score,
        "device_score": report.device_score,
        "integrations": {
            category.value: len(report.of(category)) for category in Category
        },
        "network": _describe_network(network.data) if network and network.data else None,
        "unifi": unifi,
    }


def _describe_network(report: NetworkReport) -> dict[str, Any]:
    """Nur Anzahlen, keine Geräte."""
    return {
        "score": report.score,
        "has_attempts": report.has_attempts,
        "has_traffic": report.has_traffic,
        "truncated": report.truncated,
        "full_day": report.full_day,
        "flows": report.flow_stats,
        "counted": {status.value: len(report.of(status)) for status in Status},
        "not_counted": len(report.other),
        "with_traffic": {
            status.value: sum(
                bool(device.traffic)
                for device in report.devices
                if device.status is status
            )
            for status in Status
        },
    }
