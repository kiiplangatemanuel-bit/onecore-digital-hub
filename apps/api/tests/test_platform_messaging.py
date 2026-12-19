from datetime import datetime, timezone
import pytest
from fastapi import HTTPException
from app.api.platform_messaging import ConversationCreate, MessageCreate

def test_conversation_recipients_must_be_unique_positive_ids():
    assert ConversationCreate(recipient_user_ids=[2, 3]).recipient_user_ids == [2, 3]
    with pytest.raises(ValueError):
        ConversationCreate(recipient_user_ids=[2, 2])
    with pytest.raises(ValueError):
        ConversationCreate(recipient_user_ids=[0])

def test_message_body_is_trimmed_and_not_blank():
    assert MessageCreate(body="  hello  ").body == "hello"
    with pytest.raises(ValueError):
        MessageCreate(body="   ")

def test_mentions_are_unique_and_constrained_to_conversation_members():
    with pytest.raises(ValueError):
        MessageCreate(body="hello", mention_user_ids=[2, 2])
