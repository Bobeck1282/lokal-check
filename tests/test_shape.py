"""Die Diagnose darf Feldnamen zeigen, aber keine privaten Werte."""

import importlib.util
import json
from pathlib import Path
import unittest

PATH = Path(__file__).parent.parent / "custom_components" / "lokal_check" / "shape.py"
spec = importlib.util.spec_from_file_location("shape", PATH)
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)

SECRETS = [
    "aa:bb:cc:dd:ee:ff",
    "192.168.1.50",
    "Kamera Kinderzimmer",
    "geheimes-passwort",
    "cloud.hersteller.example",
    "65a1b2c3d4e5f60718293a4b",
]


class ShapeTest(unittest.TestCase):
    def test_no_private_values(self):
        mac, ip, name, password, domain, ident = SECRETS
        data = [
            {
                "_id": ident,
                "action": "blocked",
                "source": {"mac": mac, "ip": ip, "client_name": name},
                "destination": {"domains": [domain], "port": 443},
                "x_password": password,
                # Werte als Schlüssel und in sonst erlaubten Feldern
                mac: 1,
                ip: 1,
                ident: 1,
                "risk": ip,
                "zone_key": ident,
            }
        ]
        text = json.dumps(s.describe(data))
        for secret in SECRETS:
            self.assertNotIn(secret, text)
        self.assertNotIn("443", text)

    def test_structure_is_visible(self):
        result = s.describe(
            [
                {"action": "blocked", "source": {"mac": "a"}},
                {"action": "blocked", "source": {"mac": "b"}},
                {"action": "allowed", "source": {"mac": "b"}},
            ]
        )
        fields = result["fields"]
        self.assertEqual(result["count"], 3)
        self.assertEqual(fields["action"]["values"], {"blocked": 2, "allowed": 1})
        self.assertEqual(fields["source"]["fields"]["mac"]["distinct"], 2)

    def test_empty(self):
        self.assertEqual(s.describe([]), {"count": 0, "types": []})

    def test_error_hides_address(self):
        result = s.describe_error(
            RuntimeError("Call https://192.168.1.1:443/x received 404 Not Found")
        )
        self.assertEqual(
            result, {"ok": False, "error": "RuntimeError", "status": 404}
        )
        self.assertIsNone(s.describe_error(TimeoutError())["status"])


if __name__ == "__main__":
    unittest.main()
