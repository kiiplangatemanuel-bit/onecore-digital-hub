import os
from pathlib import Path
import subprocess
import sys


def test_invalid_configuration_does_not_echo_secret_values():
    api_root = Path(__file__).resolve().parents[1]
    marker = "onecore-secret-marker-must-not-appear-in-logs"
    env = {
        "PYTHONPATH": str(api_root),
        "APP_ENV": "development",
        "BOOTSTRAP_ADMIN_EMAIL": "admin@example.test",
        "BOOTSTRAP_ADMIN_PASSWORD": marker,
    }
    result = subprocess.run(
        [sys.executable, "-c", "import app.core.config"],
        cwd=api_root,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    output = result.stdout + result.stderr
    assert result.returncode != 0
    assert "BOOTSTRAP_ADMIN_PASSWORD" in output
    assert "Secret values are redacted" in output
    assert marker not in output
    assert "input_value=" not in output
