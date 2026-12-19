import pytest
from pydantic import ValidationError

from app.api.public_site_admin import (
    PUBLIC_CONTACT_CONFIG_KEY,
    PublicContactProfileIn,
    _public_contact_profile,
    save_admin_contact_profile,
)
from app.core.platform_catalog_models import PlatformGlobalConfig
from app.main import app


class _Query:
    def __init__(self, row):
        self.row = row

    def filter_by(self, **filters):
        assert filters == {"config_key": PUBLIC_CONTACT_CONFIG_KEY, "is_current": True}
        return self

    def first(self):
        return self.row


class _DB:
    def __init__(self, row):
        self.row = row

    def query(self, _model):
        return _Query(self.row)


class _SaveQuery:
    def __init__(self, db):
        self.db = db
        self.filters = {}

    def filter_by(self, **filters):
        self.filters = filters
        return self

    def order_by(self, *_args):
        return self

    def with_for_update(self):
        return self

    def first(self):
        if self.filters.get("is_current") is True:
            return self.db.row if self.db.row and self.db.row.is_current else None
        return self.db.row

    def update(self, values):
        if self.db.row and values.get("is_current") is False:
            self.db.row.is_current = False


class _SaveDB:
    def __init__(self):
        self.row = None
        self.added = []

    def query(self, _model):
        return _SaveQuery(self)

    def add(self, row):
        self.added.append(row)
        if isinstance(row, PlatformGlobalConfig):
            self.row = row

    def commit(self):
        pass

    def refresh(self, _row):
        pass


def test_public_contact_profile_routes_are_registered():
    paths = app.openapi()["paths"]
    assert "/api/v1/public-site/profile" in paths
    assert "/api/v1/admin/public-site/profile" in paths
    assert {"get", "put"}.issubset(paths["/api/v1/admin/public-site/profile"])


def test_contact_profile_validates_emails_and_multiple_offices():
    profile = PublicContactProfileIn(
        phone="+254 700 000 000",
        email="hello@onecore.co.ke",
        offices=[
            {"name": "Head office", "address": "OneCore House, Main Street", "city": "Nairobi"},
            {"name": "Regional office", "address": "Suite 2, Market Road", "city": "Nakuru"},
        ],
    )
    assert profile.email == "hello@onecore.co.ke"
    assert len(profile.offices) == 2
    with pytest.raises(ValidationError):
        PublicContactProfileIn(email="not-an-email")


def test_public_contact_profile_is_empty_until_an_admin_configures_it():
    profile = _public_contact_profile(_DB(None))
    assert profile["phone"] == ""
    assert profile["email"] is None
    assert profile["offices"] == []
    assert profile["copyright_year_mode"] == "automatic"
    assert profile["copyright_text"] == "All rights reserved."


def test_public_contact_profile_returns_only_public_fields():
    row = type("Config", (), {
        "value": {
            "phone": "+254700000000",
            "email": "hello@onecore.co.ke",
            "offices": [{
                "name": "Head office",
                "address": "OneCore House, Main Street",
                "city": "Nairobi",
                "country": "Kenya",
            }],
            "reason": "internal admin reason",
        },
    })()
    profile = _public_contact_profile(_DB(row))
    assert profile["phone"] == "+254700000000"
    assert profile["email"] == "hello@onecore.co.ke"
    assert "reason" not in profile


def test_admin_contact_profile_save_is_versioned_and_audited():
    db = _SaveDB()
    result = save_admin_contact_profile(
        PublicContactProfileIn(
            phone="+254700000000",
            email="hello@onecore.co.ke",
            reason="Set up public contact details",
        ),
        type("User", (), {"id": 7})(),
        db,
    )

    assert result == {
        "profile": {
            "phone": "+254700000000",
            "alternate_phone": "",
            "whatsapp": "",
            "email": "hello@onecore.co.ke",
            "whatsapp_url": None,
            "facebook_url": None,
            "x_url": None,
            "tiktok_url": None,
            "website_url": None,
            "map_url": None,
            "postal_address": "",
            "copyright_text": "All rights reserved.",
            "copyright_year_mode": "automatic",
            "copyright_year": None,
            "powered_by_text": "Powered by OneCore",
            "offices": [],
        },
        "version": 1,
    }
    assert db.row.config_key == PUBLIC_CONTACT_CONFIG_KEY
    assert db.row.version == 1
    assert db.row.reason == "Set up public contact details"
    assert any(getattr(row, "action", "") == "public_site.contact_profile.updated" for row in db.added)
