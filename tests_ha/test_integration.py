"""Einrichtung, Optionen, Sensoren und Ausfall von UniFi."""

from types import SimpleNamespace

from homeassistant.config_entries import ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.lokal_check.const import DOMAIN
from custom_components.lokal_check.diagnostics import (
    async_get_config_entry_diagnostics,
)

PLUG, PHONE = "aa:00:00:00:00:02", "aa:00:00:00:00:03"


def rule(action, index, source):
    return {
        "name": f"rule-{index}",
        "enabled": True,
        "action": action,
        "index": index,
        "source": {"zone_id": source},
        "destination": {"zone_id": "z_ext"},
    }


class FakeApi:
    """Antwortet wie ein Gateway mit zonenbasierter Firewall."""

    fail = False
    phone_bytes = 5_250_000

    async def request(self, request):
        if self.fail:
            raise TimeoutError
        path = request.path
        if path == "/stat/sta":
            data = [
                {"mac": PLUG, "network_id": "iot", "ip": "10.0.2.5", "name": "Plug"},
                {"mac": PHONE, "network_id": "main", "ip": "10.0.1.5", "oui": "Acme"},
            ]
        elif path == "/rest/networkconf":
            data = [
                {"_id": "main", "name": "Main", "firewall_zone_id": "z_int"},
                {
                    "_id": "iot",
                    "name": "IoT",
                    "firewall_zone_id": "z_iot",
                    "vlan_enabled": True,
                },
            ]
        elif path == "/firewall/zone":
            data = [{"_id": "z_ext", "zone_key": "external"}]
        elif path == "/firewall-policies":
            data = [rule("BLOCK", 1, "z_iot"), rule("ALLOW", 2, "z_int")]
        elif path == "/traffic-flows":
            flow = {
                "id": "f1",
                "time": int(dt_util.utcnow().timestamp() * 1000) - 1000,
                "action": "blocked",
                "direction": "outgoing",
                "count": 3,
                "source": {"mac": PLUG},
                "destination": {"ip": "8.8.8.8", "port": 443, "region": "US"},
            }
            data = [{"data": [flow], "total_element_count": 1, "has_next": False}]
        else:
            usage = {"client": {"mac": PHONE}, "usage_by_app": [{"total_bytes": self.phone_bytes}]}
            data = [{"client_usage_by_app": [usage]}]
        return {"data": data}


async def setup(hass, **options):
    entry = MockConfigEntry(domain=DOMAIN, title="Lokal-Check", options=options)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    return entry


@pytest.fixture
def unifi(hass):
    api = FakeApi()
    entry = MockConfigEntry(domain="unifi", state=ConfigEntryState.LOADED)
    entry.runtime_data = SimpleNamespace(api=api)
    entry.add_to_hass(hass)
    return api


async def test_config_flow(hass):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done(wait_background_tasks=True)

    second = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    assert second["type"] is FlowResultType.ABORT
    assert second["reason"] == "single_instance_allowed"


async def test_without_unifi(hass):
    MockConfigEntry(domain="met").add_to_hass(hass)
    MockConfigEntry(domain="wled").add_to_hass(hass)
    entry = await setup(hass)
    assert hass.states.get("sensor.lokal_check_local_score").state == "50.0"
    assert hass.states.get("sensor.lokal_check_network_score") is None

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostics["network"] is None

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_options(hass):
    MockConfigEntry(domain="wled").add_to_hass(hass)
    entry = await setup(hass)

    form = await hass.config_entries.options.async_init(entry.entry_id)
    assert form["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(
        form["flow_id"], {"force_local": ["wled"], "force_cloud": ["wled"]}
    )
    assert result["errors"] == {"base": "duplicate"}

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"force_local": [], "force_cloud": ["wled"]}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get("sensor.lokal_check_cloud_integrations").state == "1"


async def test_network(hass, unifi, hass_storage):
    entry = await setup(hass)
    trying = hass.states.get("sensor.lokal_check_blocked_devices_with_attempts")
    assert trying.state == "1"
    assert trying.attributes["incomplete"] is False
    assert trying.attributes["devices"][0]["attempts_24h"] == 3
    last = dt_util.parse_datetime(trying.attributes["devices"][0]["last_attempt"])
    assert 0 <= (dt_util.utcnow() - last).total_seconds() < 60
    # Noch keine vollen 24 Stunden beobachtet.
    quiet = hass.states.get("sensor.lokal_check_blocked_devices_without_attempts")
    assert quiet.state == "unknown"
    other = hass.states.get("sensor.lokal_check_devices_not_counted")
    assert other.attributes["devices"][0]["name"] == "Acme (…00:03)"
    assert other.attributes["devices"][0]["traffic_mb_24h"] == 5.25

    # Die Diagnose darf keine Adressen oder Namen enthalten.
    text = str(await async_get_config_entry_diagnostics(hass, entry))
    for secret in (PLUG, PHONE, "8.8.8.8", "10.0.2.5", "Plug", "rule-1"):
        assert secret not in text

    key = f"{DOMAIN}.{entry.entry_id}"
    assert key in hass_storage
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert key not in hass_storage


async def test_tiny_traffic_is_contact_and_not_rounded_to_zero(hass, unifi):
    unifi.phone_bytes = 304
    await setup(hass, net_include=[PHONE])
    contact = hass.states.get("sensor.lokal_check_devices_with_outside_contact")
    assert contact.state == "1"
    assert contact.attributes["devices"][0]["traffic_mb_24h"] == 0.000304
    assert hass.states.get("sensor.lokal_check_network_score").state == "50.0"
    idle = hass.states.get("sensor.lokal_check_allowed_devices_without_traffic")
    assert idle.state == "0"


async def test_unifi_failure_keeps_rest_running(hass, unifi):
    MockConfigEntry(domain="wled").add_to_hass(hass)
    unifi.fail = True
    entry = await setup(hass)
    assert hass.states.get("sensor.lokal_check_network_score").state == "unavailable"
    assert hass.states.get("sensor.lokal_check_local_integrations").state != "unavailable"
    error = entry.runtime_data.network.last_exception
    assert str(error) == "UniFi query failed: TimeoutError"

    unifi.fail = False
    await entry.runtime_data.network.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("sensor.lokal_check_network_score").state == "100.0"
