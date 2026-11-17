import ipaddress
import unittest

from bridge import drawer_pulse, escpos_receipt, validate_config


class BridgeSafetyTests(unittest.TestCase):
    def test_receipt_is_text_only_and_bounded(self):
        data = escpos_receipt({"lines": ["OneCore", "KES 1,000.00"], "cut": True})
        self.assertTrue(data.startswith(b"\x1b@"))
        self.assertTrue(data.endswith(b"\x1dV\x00"))
        sanitized = escpos_receipt({"lines": ["safe\x1b\x70spoof\nnext"]})
        self.assertNotIn(b"\x1b\x70spoof", sanitized)
        with self.assertRaises(ValueError):
            escpos_receipt({"lines": ["x"] * 121})
        with self.assertRaises(ValueError):
            escpos_receipt({"lines": [b"raw bytes"]})

    def test_drawer_pulse_is_fixed_escpos_command(self):
        self.assertEqual(drawer_pulse(), b"\x1b\x70\x00\x19\xfa")

    def test_public_network_printer_is_rejected(self):
        config = {
            "api_base_url": "https://api.onecore.co.ke",
            "organization_id": 1, "device_id": 2, "device_token": "x",
            "bridge_key": "y", "default_printer": "receipt",
            "printers": {"receipt": {"type": "network", "host": "8.8.8.8", "port": 9100}},
        }
        with self.assertRaises(ValueError):
            validate_config(config)

    def test_non_https_api_is_rejected(self):
        config = {
            "api_base_url": "http://api.onecore.co.ke",
            "organization_id": 1, "device_id": 2, "device_token": "x",
            "bridge_key": "y", "default_printer": "office",
            "printers": {"office": {"type": "cups", "queue": "Office"}},
        }
        with self.assertRaises(ValueError):
            validate_config(config)


    def test_ble_profile_requires_valid_gatt_uuids(self):
        config = {
            "api_base_url": "https://api.onecore.co.ke",
            "organization_id": 1, "device_id": 2, "device_token": "x",
            "bridge_key": "y", "default_printer": "receipt",
            "printers": {"receipt": {
                "type": "ble", "address": "AA:BB:CC:DD:EE:FF",
                "service_uuid": "000018f0-0000-1000-8000-00805f9b34fb",
                "characteristic_uuid": "00002af1-0000-1000-8000-00805f9b34fb",
                "chunk_size": 180,
            }},
        }
        validate_config(config)
        config["printers"]["receipt"]["characteristic_uuid"] = "not-a-uuid"
        with self.assertRaises(ValueError):
            validate_config(config)


if __name__ == "__main__":
    unittest.main()
