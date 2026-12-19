import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.database import Base
from app.core.models import User
from app.core.platform_catalog_models import PlatformGlobalConfig
from app.api.platform_admin import (
    GlobalConfigIn, list_global_config, global_config_history,
    set_global_config, rollback_global_config,
)


def _db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[User.__table__, PlatformGlobalConfig.__table__])
    return engine


def test_encrypted_ceo_signing_key_is_hidden_from_global_config_reads():
    engine = _db()
    with Session(engine) as db:
        user = User(email="root-signing@example.test", full_name="Root", password_hash="unused",
                    platform_role="root_superadmin")
        db.add(user)
        db.flush()
        db.add_all([
            PlatformGlobalConfig(config_key="onecore_document_signing_key", version=1,
                value={"private_key_encrypted": "ciphertext", "key_id": "key-1"},
                reason="test signing key", is_current=True, created_by_user_id=user.id),
            PlatformGlobalConfig(config_key="onecore_public_site_appearance", version=1,
                value={"theme": "OneCore"}, reason="test appearance", is_current=True,
                created_by_user_id=user.id),
        ])
        db.commit()

        listed = list_global_config(user, db)
        assert all(item["config_key"] != "onecore_document_signing_key" for item in listed)
        assert any(item["config_key"] == "onecore_public_site_appearance" for item in listed)

        with pytest.raises(HTTPException) as history:
            global_config_history("onecore_document_signing_key", user, db)
        assert history.value.status_code == 404

        payload = GlobalConfigIn(value={"private_key_encrypted": "attacker-value"}, reason="attempt")
        with pytest.raises(HTTPException) as write:
            set_global_config("onecore_document_signing_key", payload, user, db)
        assert write.value.status_code == 403

        with pytest.raises(HTTPException) as rollback:
            rollback_global_config("onecore_document_signing_key", 1, payload, user, db)
        assert rollback.value.status_code == 403
    engine.dispose()
