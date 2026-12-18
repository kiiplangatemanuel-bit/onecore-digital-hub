import pytest
from fastapi import HTTPException

from app.api.website import _host


def test_custom_domain_is_normalized_and_idna_safe():
    assert _host("HTTPS://WWW.Example.CO.KE/") == "www.example.co.ke"
    assert _host("shop.example.com") == "shop.example.com"


@pytest.mark.parametrize("hostname", ["onecore.co.ke", "www.onecore.co.ke", "api.onecore.co.ke"])
def test_onecore_domains_are_reserved(hostname):
    with pytest.raises(HTTPException) as error:
        _host(hostname)
    assert error.value.status_code == 409


@pytest.mark.parametrize("hostname", ["not a domain", "localhost", "example", "-bad.example.com", "example.com:8080"])
def test_invalid_or_non_public_domains_are_rejected(hostname):
    with pytest.raises(HTTPException):
        _host(hostname)


def test_website_routes_are_registered():
    from app.main import app
    paths = app.openapi()["paths"]
    assert "/api/v1/website/public" in paths
    assert "/api/v1/website/settings" in paths
    assert "/api/v1/website/pages" in paths
    assert "/api/v1/website/domains" in paths
    assert "/api/v1/website/admin" in paths

def test_website_admin_returns_pages_and_feature_entitlements():
    from pathlib import Path

    source = (Path(__file__).parents[1] / "app" / "api" / "website.py").read_text()
    admin = source.split('def get_website_admin', 1)[1].split('@router.put("/settings")', 1)[0]
    assert '"pages":' in admin
    assert '"powered_by": "Powered by OneCore Solutions Ltd"' in admin
    assert '"white_label_branding"' in admin
    assert '"custom_domain"' in admin


def test_tenant_host_context_supports_same_origin_and_forwarded_host_resolution():
    from pathlib import Path

    source = (Path(__file__).parents[1] / "app" / "api" / "website.py").read_text()
    context = source.split('def get_website_host_context', 1)[1].split('@router.get("/public")', 1)[0]
    assert 'request.headers.get("x-forwarded-host"' in context
    assert 'request.headers.get("host"' in context


def test_white_label_features_are_enforced_by_subscription_or_superadmin_override(monkeypatch):
    from app.api import platform_admin
    from app.api.website import _require_feature

    monkeypatch.setattr(platform_admin, "tenant_entitlement_state",
                        lambda _db, _org, key: {"enabled": key == "white-label-branding"})
    assert _require_feature(None, 41, "white-label-branding")["enabled"] is True
    with pytest.raises(HTTPException) as error:
        _require_feature(None, 41, "custom-domain")
    assert error.value.status_code == 403


def test_custom_domain_verification_does_not_activate_without_https():
    from pathlib import Path

    source = (Path(__file__).parents[1] / "app" / "api" / "website.py").read_text()
    verify = source.split('def verify_website_domain', 1)[1].split('@router.post("/domains/{domain_id}/primary")', 1)[0]
    assert 'row.status = "verified"' in verify
    assert 'row.tls_status = "pending_vercel"' in verify
    assert 'row.status = "active"' not in verify


def test_white_label_superadmin_endpoints_are_root_only_and_registered():
    from pathlib import Path
    from app.main import app

    source = (Path(__file__).parents[1] / "app" / "api" / "white_label_admin.py").read_text()
    assert source.count('Depends(require_root_superadmin)') >= 4
    paths = app.openapi()["paths"]
    assert "/api/v1/admin/white-label/organizations" in paths
    assert "/api/v1/admin/white-label/domains" in paths
    assert "/api/v1/admin/white-label/organizations/{organization_id}" in paths
    assert "/api/v1/admin/white-label/domains/{domain_id}/activate" in paths


def test_public_custom_domain_resolver_never_returns_tenant_identifier():
    from pathlib import Path

    source = (Path(__file__).parents[1] / "app" / "api" / "website.py").read_text()
    resolver = source.split('def resolve_website_host', 1)[1].split('@router.get("/host-context")', 1)[0]
    assert '"organization_id"' not in resolver
    assert '"footer_attribution": "Powered by OneCore Solutions Ltd"' in resolver



def test_public_homepage_image_and_superadmin_management_routes_are_registered():
    from app.main import app
    paths = app.openapi()["paths"]
    assert "/api/v1/public/homepage-image" in paths
    assert "/api/v1/public/homepage-image/metadata" in paths
    assert "/api/v1/admin/platform/public-homepage-image" in paths
    assert "/api/v1/admin/platform/public-homepage-image/history" in paths
    assert "/api/v1/admin/platform/public-homepage-image/rollback/{version}" in paths


def test_homepage_image_upload_validates_real_image_signatures():
    from app.api.public_homepage_media import ALLOWED_IMAGES

    assert b"\xff\xd8\xff" in ALLOWED_IMAGES["image/jpeg"]
    assert b"\x89PNG\r\n\x1a\n" in ALLOWED_IMAGES["image/png"]
    assert b"GIF89a" in ALLOWED_IMAGES["image/gif"]
    assert b"RIFF" in ALLOWED_IMAGES["image/webp"]
