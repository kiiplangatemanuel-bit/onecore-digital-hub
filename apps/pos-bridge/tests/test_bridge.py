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