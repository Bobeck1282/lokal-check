"""Tests der Netzwerkbewertung."""

import importlib.util
import json
from pathlib import Path
import sys
import unittest

PATH = Path(__file__).parent.parent / "custom_components" / "lokal_check" / "network.py"
spec = importlib.util.spec_from_file_location("lc_network", PATH)
n = importlib.util.module_from_spec(spec)
sys.modules["lc_network"] = n
spec.loader.exec_module(n)

A, S = n.Access, n.Status

NETWORKS = [
    {"_id": "main", "name": "Haus", "firewall_zone_id": "z_int"},
    {"_id": "iot", "name": "IoT", "firewall_zone_id": "z_iot", "vlan_enabled": True},
]
ZONES = [
    {"_id": "z_int", "zone_key": "internal"},
    {"_id": "z_iot", "zone_key": None},
    {"_id": "z_ext", "zone_key": "external"},
]


def policy(action, index, src="z_iot", dst="z_ext", source=None, dest=None, **extra):
    return {
        "name": f"regel-{index}",
        "enabled": True,
        "action": action,
        "index": index,
        "protocol": "all",
        "ip_version": "BOTH",
        "connection_state_type": "ALL",
        "schedule": {"mode": "ALWAYS"},
        "source": {"zone_id": src, "matching_target": "ANY", **(source or {})},
        "destination": {"zone_id": dst, "matching_target": "ANY", **(dest or {})},
        **extra,
    }


CAMERAS = policy(
    "ALLOW", 1, source={"matching_target": "CLIENT", "client_macs": ["AA:00:00:00:00:01"]}
)
NTP = policy(
    "ALLOW", 2, protocol="udp", dest={"port_matching_type": "SPECIFIC", "port": "123"}
)
BLOCK_IOT = policy("BLOCK", 3)
ALLOW_MAIN = policy("ALLOW", 99, src="z_int")
POLICIES = [ALLOW_MAIN, BLOCK_IOT, NTP, CAMERAS]


def client(mac, network="iot", ip="10.0.2.5", **extra):
    return {"mac": mac, "network_id": network, "ip": ip, "name": mac, **extra}


CAMERA = client("aa:00:00:00:00:01")
PLUG = client("aa:00:00:00:00:02")
PHONE = client("aa:00:00:00:00:03", "main", "10.0.1.5")


class AccessTest(unittest.TestCase):
    def access(self, item, policies=POLICIES, networks=NETWORKS):
        return n.internet_access(item, networks, ZONES, policies)

    def test_block_with_exceptions(self):
        self.assertEqual(self.access(CAMERA), (A.ALLOWED, []))
        self.assertEqual(self.access(PLUG), (A.BLOCKED, ["regel-2"]))
        self.assertEqual(self.access(PHONE), (A.ALLOWED, []))

    def test_order_decides_not_position_in_list(self):
        late = {**CAMERAS, "index": 50}
        self.assertEqual(self.access(CAMERA, [late, BLOCK_IOT])[0], A.BLOCKED)

    def test_disabled_and_reply_rules_are_skipped(self):
        off = {**BLOCK_IOT, "enabled": False}
        reply = policy("ALLOW", 1, connection_state_type="RESPOND_ONLY")
        custom = policy(
            "ALLOW", 2, connection_state_type="CUSTOM", connection_states=["ESTABLISHED"]
        )
        self.assertEqual(self.access(PLUG, [off])[0], A.UNCLEAR)
        self.assertEqual(self.access(PLUG, [reply, custom, BLOCK_IOT])[0], A.BLOCKED)

    def test_other_zone_pairs_do_not_matter(self):
        to_gateway = policy("ALLOW", 1, dst="z_gateway")
        self.assertEqual(self.access(PLUG, [to_gateway, BLOCK_IOT])[0], A.BLOCKED)

    def test_ip_rules(self):
        for entry, expected in (
            ("10.0.2.0/24", A.BLOCKED),
            ("10.0.2.5", A.BLOCKED),
            ("10.0.2.1-10.0.2.9", A.BLOCKED),
            ("10.0.3.0/24", A.ALLOWED),
            ("kaputt", A.UNCLEAR),
        ):
            block = policy("BLOCK", 1, source={"matching_target": "IP", "ips": [entry]})
            with self.subTest(entry):
                result = self.access(PLUG, [block, policy("ALLOW", 9)])
                self.assertEqual(result[0], expected)

    def test_unknown_rule_type_is_unclear_not_guessed(self):
        strange = policy("BLOCK", 1, source={"matching_target": "ZAUBER"})
        self.assertEqual(
            self.access(PLUG, [strange, policy("ALLOW", 9)])[0], A.UNCLEAR
        )

    def test_ipv6_gap_is_found(self):
        v4_only = {**BLOCK_IOT, "ip_version": "IPV4"}
        rules = [v4_only, policy("ALLOW", 9)]
        v6 = client("aa:00:00:00:00:09", ipv6_addresses=["2001:4860::5"])
        local_v6 = client("aa:00:00:00:00:09", ipv6_addresses=["fe80::1"])
        self.assertEqual(self.access(v6, rules)[0], A.ALLOWED)
        self.assertEqual(self.access(local_v6, rules)[0], A.BLOCKED)

    def test_switches_outside_the_firewall(self):
        self.assertEqual(self.access({**PHONE, "blocked": True})[0], A.BLOCKED)
        offline = [{**NETWORKS[0], "internet_access_enabled": False}]
        self.assertEqual(self.access(PHONE, networks=offline)[0], A.BLOCKED)


def flow(mac, ip, count=1, action="blocked"):
    return {
        "action": action,
        "count": count,
        "source": {"mac": mac},
        "destination": {"ip": ip, "port": 443, "region": "US"},
    }


class EvaluateTest(unittest.TestCase):
    def evaluate(self, **changes):
        args = {
            "clients": [CAMERA, PLUG, PHONE],
            "networks": NETWORKS,
            "zones": ZONES,
            "policies": POLICIES,
            "flows": [],
            "usage": [],
            "known": {},
            **changes,
        }
        return n.evaluate(**args)

    def test_local_blocks_are_no_contact_attempts(self):
        flows = [flow(PLUG["mac"], "10.0.2.1"), flow(PLUG["mac"], "224.0.0.251")]
        self.assertEqual(self.evaluate(flows=flows).count(S.TRYING), 0)

    def test_attempts_are_summed(self):
        flows = [flow(PLUG["mac"], "8.8.8.8", 3), flow(PLUG["mac"], "1.1.1.1", 5)]
        result = self.evaluate(flows=flows).of(S.TRYING)
        self.assertEqual(result[0].attempts.count, 8)
        self.assertEqual(result[0].attempts.destinations[0]["ip"], "1.1.1.1")

    def test_traffic_of_blocked_device_is_no_contact(self):
        usage = [
            {"client": {"mac": d["mac"]}, "usage_by_app": [{"total_bytes": 50_000}]}
            for d in (CAMERA, PLUG)
        ]
        report = self.evaluate(usage=usage)
        self.assertEqual([d.mac for d in report.of(S.ACTIVE)], [CAMERA["mac"]])
        self.assertEqual([d.mac for d in report.of(S.QUIET)], [PLUG["mac"]])
        self.assertEqual(report.score, 50.0)

    def test_tiny_traffic_is_no_contact(self):
        for size, expected in ((0, S.IDLE), (152, S.IDLE), (9_999, S.IDLE), (10_000, S.ACTIVE)):
            # Die Menge zählt je Gerät, nicht je Anwendung.
            parts = [{"total_bytes": size // 2}, {"total_bytes": size - size // 2}]
            usage = [{"client": {"mac": CAMERA["mac"]}, "usage_by_app": parts}]
            with self.subTest(size):
                report = self.evaluate(usage=usage)
                found = next(d for d in report.devices if d.mac == CAMERA["mac"])
                self.assertEqual((found.status, found.traffic), (expected, size))
                self.assertEqual(report.score, 50.0 if expected is S.ACTIVE else 100.0)

    def test_who_counts(self):
        mac = PHONE["mac"]
        self.assertEqual([d.mac for d in self.evaluate().other], [mac])
        self.assertEqual(self.evaluate(known={mac: "shelly"}).other, [])
        self.assertEqual(self.evaluate(include=[mac]).other, [])
        excluded = self.evaluate(exclude=[CAMERA["mac"]]).other
        self.assertEqual({d.mac for d in excluded}, {mac, CAMERA["mac"]})

    def test_truncated_flows_leave_quiet_open(self):
        report = self.evaluate(flows=[flow(PLUG["mac"], "8.8.8.8")], truncated=True)
        self.assertEqual(report.count(S.TRYING), 1)
        self.assertIsNone(report.count(S.QUIET))
        self.assertIsNotNone(report.score)

    def test_missing_data_is_not_reported_as_zero(self):
        report = self.evaluate(flows=None, usage=None)
        self.assertIsNone(report.count(S.TRYING))
        self.assertIsNone(report.count(S.QUIET))
        self.assertIsNone(report.count(S.ACTIVE))
        self.assertIsNone(report.score)

    def test_quiet_stays_open_until_a_full_day_was_seen(self):
        report = self.evaluate(flows=[flow(PLUG["mac"], "8.8.8.8")], full_day=False)
        self.assertEqual(report.count(S.TRYING), 1)
        self.assertIsNone(report.count(S.QUIET))


HOUR = 60 * 60 * 1000
START = 1_800_000_000_000


class FlowMemoryTest(unittest.TestCase):
    def item(self, name, time, count=1, ip="8.8.8.8"):
        return {**flow(PLUG["mac"], ip, count), "id": name, "time": time}

    def total(self, memory):
        found = n.collect_attempts(memory.flows.values())
        return sum(attempts.count for attempts in found.values())

    def test_attempt_survives_until_24_hours_are_over(self):
        memory = n.FlowMemory()
        memory.add([self.item("a", START)], START)
        for hour in range(1, 24):
            memory.add([], START + hour * HOUR)
            self.assertEqual(self.total(memory), 1)
        memory.add([], START + 24 * HOUR)
        self.assertEqual(self.total(memory), 0)

    def test_last_attempt_is_the_newest_entry(self):
        memory = n.FlowMemory()
        items = [("a", START - HOUR), ("b", START - 5), ("c", START - 2 * HOUR)]
        memory.add([self.item(*item) for item in items], START)
        found = n.collect_attempts(memory.flows.values())
        self.assertEqual([a.last for a in found.values()], [START - 5])

    def test_last_attempt_stays_open_without_a_time(self):
        found = n.collect_attempts([flow(PLUG["mac"], "8.8.8.8")])
        self.assertEqual([a.last for a in found.values()], [None])

    def test_same_entry_counts_once_with_its_latest_count(self):
        memory = n.FlowMemory()
        memory.add([self.item("a", START, 2)], START)
        memory.add([self.item("a", START, 5), self.item("b", START)], START + HOUR)
        self.assertEqual(self.total(memory), 6)

    def test_local_blocks_are_not_stored(self):
        memory = n.FlowMemory()
        memory.add([self.item("a", START, ip="10.0.2.1")], START)
        self.assertEqual(memory.flows, {})

    def test_full_day_needs_24_hours_without_gap(self):
        memory = n.FlowMemory()
        for hour in range(24):
            memory.add([], START + hour * HOUR)
            self.assertFalse(memory.full_day)
        memory.add([], START + 24 * HOUR)
        self.assertTrue(memory.full_day)
        memory.add([], START + 28 * HOUR)
        self.assertTrue(memory.full_day)
        memory.add([], START + 34 * HOUR)
        self.assertFalse(memory.full_day)

    def test_truncated_answer_restarts_the_observation(self):
        memory = n.FlowMemory()
        for hour in range(25):
            memory.add([], START + hour * HOUR)
        memory.add([], START + 25 * HOUR, truncated=True)
        self.assertFalse(memory.full_day)

    def test_survives_saving_and_loading(self):
        memory = n.FlowMemory()
        memory.add([self.item("a", START)], START)
        again = n.FlowMemory.from_dict(json.loads(json.dumps(memory.as_dict())))
        self.assertEqual(again, memory)
        self.assertEqual(n.FlowMemory.from_dict(None), n.FlowMemory())


if __name__ == "__main__":
    unittest.main()
