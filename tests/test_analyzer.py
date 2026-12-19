"""Tests der Bewertungslogik. Start: python -m unittest discover tests"""

import importlib.util
import json
from pathlib import Path
import sys
import unittest

BASE = Path(__file__).parent.parent / "custom_components" / "lokal_check"
spec = importlib.util.spec_from_file_location("analyzer", BASE / "analyzer.py")
a = importlib.util.module_from_spec(spec)
sys.modules["analyzer"] = a
spec.loader.exec_module(a)

C = a.Category


def info(domain, iot_class, kind="hub", devices=0):
    return a.IntegrationInfo(domain, domain.title(), iot_class, kind, devices)


class ClassifyTest(unittest.TestCase):
    def check(self, item, expected, **overrides):
        self.assertIs(a.classify(item, a.Overrides(**overrides))[0], expected)

    def test_iot_classes(self):
        self.check(info("shelly", "local_push"), C.LOCAL)
        self.check(info("wled", "local_polling"), C.LOCAL)
        self.check(info("home_connect", "cloud_push"), C.CLOUD)
        self.check(info("tibber", "cloud_polling"), C.CLOUD)
        self.check(info("x", "assumed_state"), C.UNCLEAR)
        self.check(info("x", None), C.UNCLEAR)

    # Werte aus den echten Manifesten von Home Assistant 2026.12.2
    def test_real_manifests(self):
        self.check(info("cast", "local_polling"), C.UNCLEAR)
        self.check(info("cloud", "cloud_push", "system"), C.UNCLEAR)
        self.check(info("marketplace", "cloud_polling", "system"), C.UNCLEAR)
        self.check(info("analytics", "cloud_push", "system"), C.UNCLEAR)
        self.check(info("hassio", "local_polling"), C.EXCLUDED)
        self.check(info("neonplan3d", "calculated", "service"), C.EXCLUDED)

    def test_helpers_never_count(self):
        self.check(info("template", "local_push", "helper"), C.EXCLUDED)

    def test_overrides_win(self):
        self.check(info("shelly", "local_push"), C.CLOUD, cloud=["shelly"])
        self.check(info("tibber", "cloud_polling"), C.LOCAL, local=["tibber"])
        self.check(info("cast", "local_polling"), C.LOCAL, local=["cast"])
        self.check(info("tibber", "cloud_polling"), C.EXCLUDED, ignored=["tibber"])


class ReportTest(unittest.TestCase):
    def test_scores_ignore_unclear(self):
        report = a.analyze(
            [
                info("shelly", "local_push", devices=12),
                info("wled", "local_push", devices=10),
                info("tibber", "cloud_polling", devices=1),
                info("cast", "local_polling", devices=5),
                info("template", "local_push", "helper", devices=3),
            ],
            a.Overrides(),
        )
        self.assertEqual(report.score, 66.7)
        self.assertEqual(report.device_score, 95.7)
        self.assertEqual([r.info.domain for r in report.of(C.LOCAL)], ["shelly", "wled"])

    def test_empty(self):
        report = a.analyze([], a.Overrides())
        self.assertIsNone(report.score)
        self.assertIsNone(report.device_score)

    def test_language(self):
        item = [info("tibber", "cloud_polling")]
        de = a.analyze(item, a.Overrides(), "de").ratings[0].reason
        fr = a.analyze(item, a.Overrides(), "fr").ratings[0].reason
        self.assertEqual(de, a.REASONS["de"]["cloud_polling"])
        self.assertEqual(fr, a.REASONS["en"]["cloud_polling"])


class FilesTest(unittest.TestCase):
    def test_reason_texts_complete(self):
        self.assertEqual(a.REASONS["de"].keys(), a.REASONS["en"].keys())
        self.assertLessEqual(set(a.CHECK_DOMAINS.values()), a.REASONS["de"].keys())

    def test_translations_match(self):
        def keys(node, path=""):
            if not isinstance(node, dict):
                return {path}
            return set().union(*(keys(v, f"{path}.{k}") for k, v in node.items()))

        de, en = (
            json.loads((BASE / "translations" / f"{lang}.json").read_text("utf-8"))
            for lang in ("de", "en")
        )
        self.assertEqual(keys(de), keys(en))


if __name__ == "__main__":
    unittest.main()
