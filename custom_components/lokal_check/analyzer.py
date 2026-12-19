"""Bewertungslogik ohne Home-Assistant-Importe, damit sie einzeln testbar ist."""

from __future__ import annotations

from collections.abc import Collection, Iterable
from dataclasses import dataclass, field
from enum import StrEnum


class Category(StrEnum):
    """Einstufung einer Integration."""

    LOCAL = "local"
    CLOUD = "cloud"
    UNCLEAR = "unclear"
    EXCLUDED = "excluded"


# Teile von Home Assistant selbst. Sie laufen immer lokal und würden den Score
# nur schönen.
INTERNAL_DOMAINS = frozenset(
    {
        "bluetooth",
        "go2rtc",
        "hassio",
        "homeassistant",
        "local_calendar",
        "local_ip",
        "local_todo",
        "lokal_check",
        "otbr",
        "proximity",
        "spook",
        "sun",
        "systemmonitor",
        "thread",
        "uptime",
        "voice_support",
        "workday",
    }
)

# Integrationen, bei denen die iot_class allein in die Irre führt.
# Wert = Schlüssel in REASONS.
CHECK_DOMAINS = {
    "cast": "check_cast",
    "ha_mcp_tools": "check_ai",
    "mcp": "check_ai",
    "mcp_server": "check_ai",
    "mobile_app": "check_push",
}

REASONS = {
    "de": {
        "override_local": "Von dir als lokal eingestuft",
        "override_cloud": "Von dir als Cloud eingestuft",
        "override_ignored": "Von dir ausgenommen",
        "local_push": "Gerät meldet sich direkt im lokalen Netz",
        "local_polling": "Wird direkt im lokalen Netz abgefragt",
        "cloud_push": "Daten kommen über einen Internetdienst",
        "cloud_polling": "Wird über einen Internetdienst abgefragt",
        "assumed_state": "Zustand wird nur angenommen, Verbindungsweg unbekannt",
        "no_class": "Die Integration macht keine Angabe",
        "system_cloud": (
            "Funktion von Home Assistant mit Internetzugriff, "
            "je nach deinen Einstellungen"
        ),
        "check_cast": "Steuerung lokal, die Geräte nutzen aber Google-Dienste",
        "check_ai": "Läuft lokal, ein KI-Dienst dahinter kann in der Cloud sein",
        "check_push": "App lokal, Push-Nachrichten laufen über Internetdienste",
        "not_device": "Helfer oder interne Funktion",
    },
    "en": {
        "override_local": "Marked as local by you",
        "override_cloud": "Marked as cloud by you",
        "override_ignored": "Ignored by you",
        "local_push": "Device reports directly on the local network",
        "local_polling": "Polled directly on the local network",
        "cloud_push": "Data arrives through an internet service",
        "cloud_polling": "Polled through an internet service",
        "assumed_state": "State is only assumed, connection unknown",
        "no_class": "The integration does not say",
        "system_cloud": (
            "Home Assistant feature with internet access, depending on your settings"
        ),
        "check_cast": "Controlled locally, but the devices use Google services",
        "check_ai": "Runs locally, but the AI service behind it may be in the cloud",
        "check_push": "App is local, push messages go through internet services",
        "not_device": "Helper or internal feature",
    },
}


@dataclass(frozen=True, slots=True)
class IntegrationInfo:
    """Was über eine eingerichtete Integration bekannt ist."""

    domain: str
    name: str
    iot_class: str | None
    integration_type: str
    devices: int = 0


@dataclass(frozen=True, slots=True)
class Overrides:
    """Korrekturen des Benutzers."""

    local: Collection[str] = ()
    cloud: Collection[str] = ()
    ignored: Collection[str] = ()


@dataclass(frozen=True, slots=True)
class Rating:
    """Ergebnis für eine Integration."""

    info: IntegrationInfo
    category: Category
    reason: str


@dataclass(frozen=True, slots=True)
class Report:
    """Gesamtergebnis."""

    ratings: list[Rating] = field(default_factory=list)

    def of(self, category: Category) -> list[Rating]:
        """Alle Integrationen einer Einstufung, die mit den meisten Geräten zuerst."""
        return sorted(
            (r for r in self.ratings if r.category is category),
            key=lambda r: (-r.info.devices, r.info.name.casefold()),
        )

    def devices(self, category: Category) -> int:
        """Anzahl der Geräte einer Einstufung."""
        return sum(r.info.devices for r in self.ratings if r.category is category)

    @property
    def score(self) -> float | None:
        """Anteil lokaler Integrationen in Prozent, ohne die ungeklärten."""
        return _percent(len(self.of(Category.LOCAL)), len(self.of(Category.CLOUD)))

    @property
    def device_score(self) -> float | None:
        """Anteil lokal angebundener Geräte in Prozent, ohne die ungeklärten."""
        return _percent(self.devices(Category.LOCAL), self.devices(Category.CLOUD))


def _percent(local: int, cloud: int) -> float | None:
    total = local + cloud
    return round(100 * local / total, 1) if total else None


def classify(info: IntegrationInfo, overrides: Overrides) -> tuple[Category, str]:
    """Einstufung und Schlüssel der Begründung."""
    domain = info.domain
    iot_class = info.iot_class or ""

    if domain in overrides.ignored:
        return Category.EXCLUDED, "override_ignored"
    if domain in overrides.local:
        return Category.LOCAL, "override_local"
    if domain in overrides.cloud:
        return Category.CLOUD, "override_cloud"

    if domain in CHECK_DOMAINS:
        return Category.UNCLEAR, CHECK_DOMAINS[domain]
    if domain in INTERNAL_DOMAINS or info.integration_type in ("helper", "hardware"):
        return Category.EXCLUDED, "not_device"

    if iot_class in ("cloud_push", "cloud_polling"):
        if info.integration_type == "system":
            return Category.UNCLEAR, "system_cloud"
        return Category.CLOUD, iot_class

    if info.integration_type == "system" or iot_class == "calculated":
        return Category.EXCLUDED, "not_device"
    if iot_class in ("local_push", "local_polling"):
        return Category.LOCAL, iot_class
    if iot_class == "assumed_state":
        return Category.UNCLEAR, "assumed_state"
    return Category.UNCLEAR, "no_class"


def analyze(
    infos: Iterable[IntegrationInfo], overrides: Overrides, language: str = "en"
) -> Report:
    """Alle Integrationen bewerten."""
    texts = REASONS["de" if language.lower().startswith("de") else "en"]
    ratings = []
    for info in infos:
        category, reason = classify(info, overrides)
        ratings.append(Rating(info, category, texts[reason]))
    return Report(ratings)
