"""Beschreibt den Aufbau von Daten, ohne ihre Inhalte preiszugeben.

Ohne Home-Assistant-Importe, damit es einzeln testbar ist.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
import re
from typing import Any

MAX_DEPTH = 4

# Nur diese Felder dürfen mit Werten erscheinen. Sie enthalten feste Begriffe
# wie "BLOCK" oder "tcp" und nichts, was ein Gerät oder eine Person verrät.
SAFE_FIELDS = frozenset(
    {
        "action",
        "blocked",
        "direction",
        "enabled",
        "internet_access_enabled",
        "is_wired",
        "logging",
        "matching_target",
        "matching_target_type",
        "network_isolation_enabled",
        "predefined",
        "purpose",
        "risk",
        "zone_key",
    }
)
_SAFE_VALUE = re.compile(r"[A-Za-z_-]{1,24}")
_FIELD_NAME = re.compile(r"[A-Za-z_][A-Za-z_0-9]{0,47}")
_LOOKS_LIKE_ID = re.compile(r"[0-9a-fA-F_]{12,}")


def _safe_key(key: object) -> str:
    """Feldname, oder ein Platzhalter, falls der Name selbst Daten enthält."""
    if (
        isinstance(key, str)
        and _FIELD_NAME.fullmatch(key)
        and not _LOOKS_LIKE_ID.fullmatch(key)
    ):
        return key
    return "<schluessel>"


def describe(values: Iterable[Any], field: str = "", depth: int = 0) -> dict[str, Any]:
    """Typen, Feldnamen und Anzahlen einer Reihe gleichartiger Werte."""
    values = list(values)
    result: dict[str, Any] = {
        "count": len(values),
        "types": sorted({type(value).__name__ for value in values}),
    }

    scalars = [v for v in values if isinstance(v, (str, int, float, bool))]
    if scalars:
        result["distinct"] = len(set(scalars))
    if field in SAFE_FIELDS:
        safe = Counter(
            str(v)
            for v in scalars
            if isinstance(v, bool) or (isinstance(v, str) and _SAFE_VALUE.fullmatch(v))
        )
        if safe:
            result["values"] = dict(safe.most_common(12))

    if depth >= MAX_DEPTH:
        return result

    children: dict[str, list[Any]] = {}
    for value in values:
        if isinstance(value, dict):
            for key, child in value.items():
                children.setdefault(_safe_key(key), []).append(child)
    if children:
        result["fields"] = {
            key: describe(items, key, depth + 1)
            for key, items in sorted(children.items())
        }

    items = [item for value in values if isinstance(value, list) for item in value]
    if items:
        result["items"] = describe(items, field, depth + 1)
    return result


def describe_error(err: BaseException) -> dict[str, Any]:
    """Fehlerart und HTTP-Status. Der Text kann die Adresse des Routers enthalten."""
    status = re.search(r"received ([1-5]\d\d)\b", str(err))
    return {
        "ok": False,
        "error": type(err).__name__,
        "status": int(status.group(1)) if status else None,
    }
