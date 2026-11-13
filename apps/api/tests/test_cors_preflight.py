from fastapi.testclient import TestClient

from app.main import app


def test_canonical_web_origin_passes_cors_preflight():
    with TestClient(app) as client:
        response = client.options(
            "/api/v1/auth/me",
            headers={
                "Origin": "https://onecore.co.ke",
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "authorization,x-organization-id",
            },
        )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "https://onecore.co.ke"
    assert "authorization" in response.headers["access-control-allow-headers"].lower()
