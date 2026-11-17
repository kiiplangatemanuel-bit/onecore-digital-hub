from pathlib import Path
import subprocess
import sys


def test_invalid_configuration_does_not_echo_secret_values():
    api_root = Path(__file__).resolve().parents[1]
    marker = "short-secret"
    env = {
        "PYTHONPATH": str(api_root),
        "APP_ENV": "production",
        "SECRET_KEY": marker,
        "DEBUG": "false",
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
    assert "SECRET_KEY must be a unique random value" in output
    assert "Secret values are redacted" in output
    assert marker not in output
    assert "input_value=" not in output
