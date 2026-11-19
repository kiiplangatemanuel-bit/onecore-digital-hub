from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.api.ai_routes import (
    _public_visitor_hash,
    _release_public_ai_message,
    _reserve_public_ai_message,
    _public_ai_messages_remaining,
)


def _session():
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(text("""
            CREATE TABLE public_ai_visitors (
                visitor_hash VARCHAR(64) PRIMARY KEY,
                messages_used INTEGER NOT NULL,
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL
            )
        """))
    return engine


def test_public_ai_guest_allowance_is_two_messages_per_visitor():
    engine = _session()
    visitor_a = _public_visitor_hash("visitor-a")
    visitor_b = _public_visitor_hash("visitor-b")
    with Session(engine) as db:
        assert _public_ai_messages_remaining(db, "visitor-a") == 2
        assert _reserve_public_ai_message(db, visitor_a) == 1
        assert _public_ai_messages_remaining(db, "visitor-a") == 1
        assert _reserve_public_ai_message(db, visitor_a) == 2
        assert _public_ai_messages_remaining(db, "visitor-a") == 0
        assert _reserve_public_ai_message(db, visitor_a) is None
        assert _reserve_public_ai_message(db, visitor_b) == 1


def test_failed_provider_reservation_can_be_released_without_consuming_allowance():
    engine = _session()
    visitor_hash = _public_visitor_hash("provider-failure")
    with Session(engine) as db:
        assert _reserve_public_ai_message(db, visitor_hash) == 1
        _release_public_ai_message(db, visitor_hash)
        assert _public_ai_messages_remaining(db, "provider-failure") == 2
        assert _reserve_public_ai_message(db, visitor_hash) == 1
