"""Netzwerkbewertung ohne Home-Assistant-Importe, damit sie einzeln testbar ist.

Beantwortet je Gerät drei Fragen: Darf es ins Internet? Versucht es das trotz
Sperre? Hatte es Verkehr?
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
import ipaddress
from typing import Any

type Raw = Mapping[str, Any]


class Access(StrEnum):
    """Was die Firewall einem Gerät erlaubt."""

    ALLOWED = "allowed"
    BLOCKED = "blocked"
    UNCLEAR = "unclear"


class Status(StrEnum):
    """Ergebnis für ein Gerät."""

    ACTIVE = "active"  # erlaubt, mit Verkehr
    IDLE = "idle"  # erlaubt, ohne Verkehr
    TRYING = "trying"  # gesperrt, versucht es
    QUIET = "quiet"  # gesperrt, ruhig
    UNCLEAR = "unclear"


@dataclass(frozen=True, slots=True)
class Attempts:
    """Blockierte Verbindungen eines Geräts ins Internet."""

    count: int
    destinations: list[dict[str, Any]]


@dataclass(frozen=True, slots=True)
class DeviceResult:
    """Bewertung eines Geräts."""

    mac: str
    name: str
    network: str
    integration: str | None
    counted: bool
    status: Status
    exceptions: list[str]
    attempts: Attempts | None = None
    traffic: int | None = None


@dataclass(frozen=True, slots=True)
class NetworkReport:
    """Gesamtergebnis. Ohne Verkehrs- oder Sperrdaten bleiben Werte offen."""

    devices: list[DeviceResult] = field(default_factory=list)
    has_attempts: bool = True
    has_traffic: bool = True
    truncated: bool = False
    flow_stats: dict[str, int | None] = field(default_factory=dict)

    def of(self, status: Status) -> list[DeviceResult]:
        """Gezählte Geräte mit diesem Status."""
        return [d for d in self.devices if d.counted and d.status is status]

    @property
    def other(self) -> list[DeviceResult]:
        """Geräte, die nicht in den Score eingehen."""
        return [d for d in self.devices if not d.counted]

    def count(self, status: Status) -> int | None:
        """Anzahl, oder None, wenn die nötigen Daten fehlen."""
        if status in (Status.TRYING, Status.QUIET) and not self.has_attempts:
            return None
        if status is Status.QUIET and self.truncated:
            # Ein Versuch könnte in den fehlenden Einträgen stecken.
            return None
        if status in (Status.ACTIVE, Status.IDLE) and not self.has_traffic:
            return None
        return len(self.of(status))

    @property
    def score(self) -> float | None:
        """Anteil der gezählten Geräte ohne Kontakt nach außen in Prozent."""
        if not self.has_traffic:
            return None
        known = [
            d for d in self.devices if d.counted and d.status is not Status.UNCLEAR
        ]
        if not known:
            return None
        active = sum(d.status is Status.ACTIVE for d in known)
        return round(100 * (len(known) - active) / len(known), 1)


def _upper(value: Any) -> str:
    return str(value or "").upper()


def _ip_matches(entry: str, address: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Passt die Adresse zu einer IP, einem Netz oder einem Bereich?"""
    if "-" in entry:
        first, _, last = entry.partition("-")
        low = ipaddress.ip_address(first.strip())
        high = ipaddress.ip_address(last.strip())
        return low.version == address.version and int(low) <= int(address) <= int(high)
    return address in ipaddress.ip_network(entry.strip(), strict=False)


def _addresses(client: Raw, version: int) -> list[Any]:
    """Adressen eines Geräts, mit denen es ins Internet könnte."""
    raw = [client.get("ip") or client.get("last_ip")]
    if version == 6:
        raw = [*(client.get("ipv6_addresses") or []), *(client.get("last_ipv6") or [])]
    result = []
    for value in raw:
        try:
            address = ipaddress.ip_address(value)
        except ValueError:
            continue
        if address.version == version and not address.is_link_local:
            result.append(address)
    return result


def _source_matches(source: Raw, client: Raw, version: int) -> bool | None:
    """True/False, oder None, wenn die Regel nicht auswertbar ist."""
    target = _upper(source.get("matching_target")) or "ANY"
    if target == "ANY":
        return True
    if target == "CLIENT" and source.get("client_macs"):
        macs = {str(mac).lower() for mac in source["client_macs"]}
        return str(client["mac"]).lower() in macs
    if target == "NETWORK" and source.get("network_ids"):
        found = client.get("network_id") in source["network_ids"]
        return found != bool(source.get("match_opposite_networks"))
    if target == "IP" and source.get("ips"):
        addresses = _addresses(client, version)
        if not addresses:
            return None
        try:
            found = any(
                _ip_matches(str(entry), address)
                for entry in source["ips"]
                for address in addresses
            )
        except (TypeError, ValueError):
            return None
        return found != bool(source.get("match_opposite_ips"))
    return None


def _applies_to_new_connections(policy: Raw) -> bool:
    """Regeln nur für Antworten erlauben oder sperren keine neuen Verbindungen."""
    kind = _upper(policy.get("connection_state_type")) or "ALL"
    if kind == "CUSTOM":
        return "NEW" in {_upper(s) for s in policy.get("connection_states") or []}
    return kind == "ALL"


def _covers_everything(policy: Raw) -> bool:
    """Gilt die Regel für alle Ziele, Ports, Protokolle und Zeiten?"""
    source, destination = policy.get("source") or {}, policy.get("destination") or {}
    return (
        (_upper(destination.get("matching_target")) or "ANY") == "ANY"
        and (_upper(destination.get("port_matching_type")) or "ANY") == "ANY"
        and (_upper(source.get("port_matching_type")) or "ANY") == "ANY"
        and (_upper(policy.get("protocol")) or "ALL") in ("ALL", "TCP_UDP")
        and not policy.get("match_opposite_protocol")
        and (_upper((policy.get("schedule") or {}).get("mode")) or "ALWAYS") == "ALWAYS"
    )


def _walk_policies(
    client: Raw, policies: Iterable[Raw], source_zone: str, external: str, version: int
) -> tuple[Access, list[str]]:
    """Erste vollständig passende Regel entscheidet, wie in der Firewall."""
    exceptions: list[str] = []
    relevant = (
        policy
        for policy in policies
        if policy.get("enabled")
        and (policy.get("source") or {}).get("zone_id") == source_zone
        and (policy.get("destination") or {}).get("zone_id") == external
        and (_upper(policy.get("ip_version")) or "BOTH") in ("BOTH", f"IPV{version}")
        and _applies_to_new_connections(policy)
    )
    for policy in sorted(relevant, key=lambda p: p.get("index", 0)):
        matches = _source_matches(policy["source"], client, version)
        if matches is False:
            continue
        allows = _upper(policy.get("action")) == "ALLOW"
        if not _covers_everything(policy):
            if allows and matches:
                exceptions.append(str(policy.get("name") or ""))
            continue
        if matches is None:
            return Access.UNCLEAR, exceptions
        return (Access.ALLOWED if allows else Access.BLOCKED), exceptions
    return Access.UNCLEAR, exceptions


def internet_access(
    client: Raw, networks: Iterable[Raw], zones: Iterable[Raw], policies: Iterable[Raw]
) -> tuple[Access, list[str]]:
    """Darf das Gerät ins Internet, und welche Ausnahmen gelten trotz Sperre?"""
    if client.get("blocked"):
        return Access.BLOCKED, []
    network = next(
        (n for n in networks if n.get("_id") == client.get("network_id")), None
    )
    if network is None:
        return Access.UNCLEAR, []
    if network.get("internet_access_enabled") is False:
        return Access.BLOCKED, []

    source_zone = network.get("firewall_zone_id")
    external = next((z["_id"] for z in zones if z.get("zone_key") == "external"), None)
    if not source_zone or not external:
        return Access.UNCLEAR, []

    policies = list(policies)
    results = [_walk_policies(client, policies, source_zone, external, 4)]
    if _addresses(client, 6):
        results.append(_walk_policies(client, policies, source_zone, external, 6))

    found = {access for access, _ in results}
    exceptions = list(dict.fromkeys(name for _, names in results for name in names))
    if Access.ALLOWED in found:
        return Access.ALLOWED, []
    if Access.UNCLEAR in found:
        return Access.UNCLEAR, exceptions
    return Access.BLOCKED, exceptions


def _is_internet(value: Any) -> bool:
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return False
    return address.is_global and not address.is_multicast


def collect_attempts(flows: Iterable[Raw]) -> dict[str, Attempts]:
    """Blockierte Verbindungen ins Internet je MAC-Adresse.

    Sperren im eigenen Netz zählen nicht, das ist kein Kontakt nach außen.
    """
    totals: Counter[str] = Counter()
    targets: dict[str, Counter[tuple[str, int | None, str | None]]] = {}
    for flow in flows:
        source, destination = flow.get("source") or {}, flow.get("destination") or {}
        mac = str(source.get("mac") or "").lower()
        if (
            not mac
            or flow.get("action") != "blocked"
            or not _is_internet(destination.get("ip"))
        ):
            continue
        count = flow.get("count") or 1
        totals[mac] += count
        key = (destination["ip"], destination.get("port"), destination.get("region"))
        targets.setdefault(mac, Counter())[key] += count
    return {
        mac: Attempts(
            total,
            [
                {"ip": ip, "port": port, "country": region, "count": count}
                for (ip, port, region), count in targets[mac].most_common(3)
            ],
        )
        for mac, total in totals.items()
    }


def collect_traffic(usage: Iterable[Raw]) -> dict[str, int]:
    """Datenmenge in Bytes je MAC-Adresse."""
    result: dict[str, int] = {}
    for item in usage:
        mac = str((item.get("client") or {}).get("mac") or "").lower()
        if mac:
            result[mac] = sum(
                app.get("total_bytes")
                or (app.get("bytes_received") or 0) + (app.get("bytes_transmitted") or 0)
                for app in item.get("usage_by_app") or []
            )
    return result


def _name(client: Raw) -> str:
    if name := client.get("name") or client.get("hostname"):
        return str(name)
    return f"{client.get('oui') or 'Unbekannt'} ({str(client['mac'])[-5:]})"


def evaluate(
    *,
    clients: Iterable[Raw],
    networks: Collection[Raw],
    zones: Collection[Raw],
    policies: Collection[Raw],
    flows: Collection[Raw] | None,
    usage: Collection[Raw] | None,
    known: Mapping[str, str],
    include: Collection[str] = (),
    exclude: Collection[str] = (),
    truncated: bool = False,
    flow_stats: dict[str, int | None] | None = None,
) -> NetworkReport:
    """Alle Geräte bewerten.

    Gezählt wird, was Home Assistant kennt (known: MAC -> Integration) oder was
    in einem eigenen VLAN steckt. So bleiben Handys und PCs im Hauptnetz außen vor.
    """
    attempts = collect_attempts(flows or [])
    traffic = collect_traffic(usage or [])
    network_by_id = {n.get("_id"): n for n in networks}

    devices = []
    for client in clients:
        mac = str(client.get("mac") or "").lower()
        if not mac:
            continue
        network = network_by_id.get(client.get("network_id")) or {}
        access, exceptions = internet_access(client, networks, zones, policies)
        tried, used = attempts.get(mac), traffic.get(mac, 0)
        status = {
            Access.UNCLEAR: Status.UNCLEAR,
            Access.ALLOWED: Status.ACTIVE if used else Status.IDLE,
            Access.BLOCKED: Status.TRYING if tried else Status.QUIET,
        }[access]
        counted = mac in include or (
            mac not in exclude
            and not client.get("is_guest")
            and (mac in known or bool(network.get("vlan_enabled")))
        )
        devices.append(
            DeviceResult(
                mac=mac,
                name=_name(client),
                network=str(network.get("name") or client.get("network") or ""),
                integration=known.get(mac),
                counted=counted,
                status=status,
                exceptions=exceptions,
                attempts=tried,
                traffic=used if usage is not None else None,
            )
        )
    devices.sort(
        key=lambda d: (
            -(d.attempts.count if d.attempts else 0),
            -(d.traffic or 0),
            d.name.casefold(),
        )
    )
    return NetworkReport(
        devices, flows is not None, usage is not None, truncated, flow_stats or {}
    )
