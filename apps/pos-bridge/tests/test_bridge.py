import importlib.util
from pathlib import Path

import pytest

BRIDGE_PATH = Path(__file__).parents[1] / "bridge.py"
SPEC = importlib.util.spec_from_file_location("onecore_pos_bridge", BRIDGE_PATH)
bridge = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(bridge)


def _config(tmp_path):
    return {
        "state_db": str(tmp_path / "commands.sqlite3"),
        "device_id": 7,
        "default_printer": "receipt",
        "printers": {"receipt": {"type": "cups", "queue": "test"}},
    }


def _command(attempt=1):
    return {
        "id": 101,
        "delivery_attempt": attempt,
        "peripheral_type": "receipt_printer",
        "command": "print_receipt",
        "payload": {"lines": ["OneCore test receipt"]},
    }


def test_lost_ack_replays_ack_without_reprinting(monkeypatch, tmp_path):
    prints = []
    acknowledgements = []
    monkeypatch.setattr(bridge, "print_to_device", lambda config, name, data: prints.append((name, data)))

    def api_request(config, method, path, body=None):
        if method == "POST":
            acknowledgements.append(body)
            if len(acknowledgements) == 1:
                raise RuntimeError("simulated lost acknowledgement")
        return []

    monkeypatch.setattr(bridge, "api_request", api_request)
    config = _config(tmp_path)
    with pytest.raises(RuntimeError, match="lost acknowledgement"):
        bridge.process_remote_command(config, _command(1))
    bridge.process_remote_command(config, _command(2))
    assert len(prints) == 1
    assert [x["delivery_attempt"] for x in acknowledgements] == [1, 2]
    assert acknowledgements[1]["status"] == "completed"


def test_interrupted_execution_fails_closed_without_duplicate_device_action(monkeypatch, tmp_path):
    prints = []
    acknowledgements = []
    monkeypatch.setattr(bridge, "print_to_device", lambda *args: prints.append(args))
    monkeypatch.setattr(bridge, "api_request", lambda config, method, path, body=None: acknowledgements.append(body) or {})
    config = _config(tmp_path)
    bridge._receipt_put(config, 101, "executing", {"status": "executing"})
    bridge.process_remote_command(config, _command(2))
    assert prints == []
    assert acknowledgements[0]["status"] == "failed"
    assert "outcome unknown" in acknowledgements[0]["result"]["error"]
    assert acknowledgements[0]["delivery_attempt"] == 2

def test_windows_printer_uses_raw_spooler_queue(monkeypatch):
    import sys
    from types import SimpleNamespace

    calls = []
    fake = SimpleNamespace(
        OpenPrinter=lambda queue: calls.append(("open", queue)) or "handle",
        StartDocPrinter=lambda handle, level, doc: calls.append(("doc", doc)) or 1,
        StartPagePrinter=lambda handle: calls.append(("start_page", handle)),
        WritePrinter=lambda handle, data: calls.append(("write", data)),
        EndPagePrinter=lambda handle: calls.append(("end_page", handle)),
        EndDocPrinter=lambda handle: calls.append(("end_doc", handle)),
        ClosePrinter=lambda handle: calls.append(("close", handle)),
    )
    monkeypatch.setitem(sys.modules, "win32print", fake)
    bridge._print_windows("POS Receipt", b"receipt-bytes")
    assert ("open", "POS Receipt") in calls
    assert ("write", b"receipt-bytes") in calls
    assert ("close", "handle") in calls


def test_windows_printer_profile_requires_queue_name():
    config = {
        "api_base_url": "https://api.onecore.co.ke",
        "organization_id": "1", "device_id": 7, "device_token": "token",
        "bridge_key": "x" * 40, "default_printer": "receipt",
        "printers": {"receipt": {"type": "windows", "queue": "POS Receipt", "transport": "usb"}},
    }
    bridge.validate_config(config)
    config["printers"]["receipt"].pop("queue")
    with pytest.raises(ValueError, match="Windows printer requires"):
        bridge.validate_config(config)


def test_windows_discovery_is_explicitly_platform_gated(monkeypatch):
    monkeypatch.setattr(bridge.os, "name", "posix")
    with pytest.raises(RuntimeError, match="only on Windows"):
        bridge.discover_windows_devices()
