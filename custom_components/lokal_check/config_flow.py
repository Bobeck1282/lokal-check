"""Einrichtung und Optionen für Lokal-Check."""

from __future__ import annotations

from typing import Any

import probatio

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .const import (
    CONF_FORCE_CLOUD,
    CONF_FORCE_LOCAL,
    CONF_IGNORED,
    CONF_NET_EXCLUDE,
    CONF_NET_INCLUDE,
    DOMAIN,
)
from .coordinator import async_collect

OPTION_KEYS = (CONF_FORCE_LOCAL, CONF_FORCE_CLOUD, CONF_IGNORED)
NETWORK_KEYS = (CONF_NET_INCLUDE, CONF_NET_EXCLUDE)


def _multi_select(names: dict[str, str]) -> SelectSelector:
    """Mehrfachauswahl, nach Namen sortiert."""
    return SelectSelector(
        SelectSelectorConfig(
            options=[
                SelectOptionDict(value=value, label=f"{name} ({value})")
                for value, name in sorted(
                    names.items(), key=lambda item: item[1].casefold()
                )
            ],
            multiple=True,
            mode=SelectSelectorMode.DROPDOWN,
        )
    )


class LokalCheckConfigFlow(ConfigFlow, domain=DOMAIN):
    """Einrichtung über die Oberfläche."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Nur bestätigen, es gibt nichts einzugeben."""
        if user_input is not None:
            return self.async_create_entry(title="Lokal-Check", data={})
        return self.async_show_form(step_id="user")

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> LokalCheckOptionsFlow:
        """Optionen öffnen."""
        return LokalCheckOptionsFlow()


class LokalCheckOptionsFlow(OptionsFlowWithReload):
    """Einstufungen korrigieren."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Korrekturen abfragen."""
        errors: dict[str, str] = {}
        # Felder, die gerade nicht angezeigt werden, behalten ihren Wert.
        values = {**self.config_entry.options, **(user_input or {})}
        if user_input is not None:
            chosen = [
                (keys, item)
                for keys in (OPTION_KEYS, NETWORK_KEYS)
                for key in keys
                for item in values.get(key, [])
            ]
            if len(chosen) == len(set(chosen)):
                return self.async_create_entry(data=values)
            errors["base"] = "duplicate"

        names = {
            info.domain: info.name
            for info in await async_collect(self.hass)
            if info.domain != DOMAIN
        }
        # Gespeicherte Einträge entfernter Integrationen wählbar lassen, sonst
        # lehnt das Formular sie ab.
        for key in OPTION_KEYS:
            for domain in values.get(key, []):
                names.setdefault(domain, domain)

        fields = dict.fromkeys(OPTION_KEYS, _multi_select(names))

        network = (
            self.config_entry.runtime_data.network
            if self.config_entry.state is ConfigEntryState.LOADED
            else None
        )
        if network and network.data:
            devices = {device.mac: device.name for device in network.data.devices}
            for key in NETWORK_KEYS:
                for mac in values.get(key, []):
                    devices.setdefault(mac, mac)
            fields |= dict.fromkeys(NETWORK_KEYS, _multi_select(devices))

        schema = probatio.Schema(
            {
                probatio.Optional(key, default=[]): selector
                for key, selector in fields.items()
            }
        )
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(schema, values),
            errors=errors,
        )
