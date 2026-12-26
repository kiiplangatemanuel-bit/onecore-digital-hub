from pathlib import Path


def test_compose_starts_private_clamav_before_api():
    compose = Path(__file__).parents[1].joinpath("docker-compose.yml").read_text()
    clamav_service = compose.split("  clamav:\n", 1)[1].split("\nvolumes:", 1)[0]
    api_service = compose.split("  api:\n", 1)[1].split("\n  crm-scheduler:", 1)[0]

    # The scanner must be part of the default Compose stack, not hidden behind
    # an opt-in profile that ordinary "docker compose up" omits.
    assert "profiles:" not in clamav_service
    assert "condition: service_healthy" in api_service
    assert "clamav:" in api_service
    assert "CLAMAV_HOST: ${CLAMAV_HOST:-clamav}" in api_service
    assert "SUPPORT_ATTACHMENT_SCANNING_ENABLED: ${SUPPORT_ATTACHMENT_SCANNING_ENABLED:-true}" in api_service
    # Never publish the ClamAV daemon port on the host.
    assert 'ports:' not in clamav_service
