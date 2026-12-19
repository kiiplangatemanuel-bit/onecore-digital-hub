"""Permission-checked messaging for authenticated OneCore platform staff."""
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.models import AuditEvent, User
from app.core.platform_messaging_models import PlatformConversation, PlatformConversationMember, PlatformMessage, PlatformMessageMention
from app.core.security import current_user, require_platform_permission

router = APIRouter(prefix="/api/v1/platform/messages", tags=["platform staff messaging"])

class ConversationCreate(BaseModel):
    recipient_user_ids: list[int] = Field(min_length=1, max_length=49)
    title: str = Field(default="", max_length=180)
    @field_validator("recipient_user_ids")
    @classmethod
    def unique_recipients(cls, value):
        if any(item <= 0 for item in value) or len(set(value)) != len(value):
            raise ValueError("Recipients must be unique positive user IDs")
        return value

class MessageCreate(BaseModel):
    body: str = Field(min_length=1, max_length=10000)
    mention_user_ids: list[int] = Field(default_factory=list, max_length=49)
    @field_validator("body")
    @classmethod
    def non_blank(cls, value):
        if not value.strip():
            raise ValueError("Message cannot be blank")
        return value.strip()
    @model_validator(mode="after")
    def unique_mentions(self):
        if len(set(self.mention_user_ids)) != len(self.mention_user_ids):
            raise ValueError("Mention IDs must be unique")
        return self

def _staff_user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if not user or not user.is_active or user.platform_role in {"", "customer", None}:
        raise HTTPException(404, "OneCore staff member not found")
    return user

def _member(db: Session, conversation_id: int, user_id: int):
    return db.query(PlatformConversationMember).filter_by(
        conversation_id=conversation_id, user_id=user_id
    ).first()


def _after_read_cursor(created_at: datetime, read_at: datetime | None) -> bool:
    if read_at is None:
        return True
    # SQLite test databases return naive datetimes; PostgreSQL returns aware ones.
    if created_at.tzinfo is None and read_at.tzinfo is not None:
        read_at = read_at.replace(tzinfo=None)
    elif created_at.tzinfo is not None and read_at.tzinfo is None:
        read_at = read_at.replace(tzinfo=created_at.tzinfo)
    return created_at > read_at

def _conversation_out(db: Session, row: PlatformConversation, user_id: int):
    own = _member(db, row.id, user_id)
    member_ids = [item[0] for item in db.query(PlatformConversationMember.user_id).filter_by(conversation_id=row.id).all()]
    people = db.query(User).filter(User.id.in_(member_ids)).all() if member_ids else []
    last = db.query(PlatformMessage).filter_by(conversation_id=row.id).order_by(
        PlatformMessage.created_at.desc(), PlatformMessage.id.desc()
    ).first()
    unread = db.query(func.count(PlatformMessage.id)).filter(
        PlatformMessage.conversation_id == row.id,
        PlatformMessage.sender_user_id != user_id,
        PlatformMessage.created_at > (own.last_read_at if own and own.last_read_at else datetime.min.replace(tzinfo=timezone.utc)),
    ).scalar() or 0
    return {
        "id": row.id, "title": row.title, "is_group": row.is_group,
        "members": [{"id": person.id, "full_name": person.full_name, "platform_role": person.platform_role} for person in people],
        "last_message": {"body": last.body, "sender_user_id": last.sender_user_id, "created_at": last.created_at.isoformat()} if last else None,
        "unread_count": unread, "updated_at": row.updated_at.isoformat(),
    }

@router.get("/staff")
def staff_directory(user: User = Depends(require_platform_permission("messages.read")), db: Session = Depends(get_db)):
    rows = db.query(User).filter(User.is_active.is_(True), User.platform_role.notin_(["customer", ""])).order_by(User.full_name, User.id).all()
    return [{"id": row.id, "full_name": row.full_name, "email": row.email, "platform_role": row.platform_role} for row in rows]

@router.get("/conversations")
def list_conversations(user: User = Depends(require_platform_permission("messages.read")), db: Session = Depends(get_db)):
    memberships = db.query(PlatformConversationMember).filter_by(user_id=user.id).all()
    rows = []
    for member in memberships:
        conversation = db.get(PlatformConversation, member.conversation_id)
        if conversation:
            rows.append(_conversation_out(db, conversation, user.id))
    return sorted(rows, key=lambda item: item["updated_at"], reverse=True)

@router.post("/conversations", status_code=201)
def create_conversation(payload: ConversationCreate, user: User = Depends(require_platform_permission("messages.send")), db: Session = Depends(get_db)):
    recipient_ids = set(payload.recipient_user_ids)
    if user.id in recipient_ids:
        raise HTTPException(422, "Do not add yourself as a recipient")
    staff = db.query(User).filter(User.id.in_(recipient_ids), User.is_active.is_(True), User.platform_role.notin_(["customer", ""])).all()
    if {row.id for row in staff} != recipient_ids:
        raise HTTPException(404, "One or more OneCore staff recipients were not found")
    names = [item.full_name.strip() or item.email for item in staff]\n    default_title = ", ".join(names[:3]) + (f" +{len(names) - 3}" if len(names) > 3 else "")\n    row = PlatformConversation(created_by_user_id=user.id, title=payload.title.strip() or default_title, is_group=len(recipient_ids) > 1)
    db.add(row); db.flush()
    db.add(PlatformConversationMember(conversation_id=row.id, user_id=user.id))
    for recipient_id in sorted(recipient_ids):
        db.add(PlatformConversationMember(conversation_id=row.id, user_id=recipient_id))
    db.add(AuditEvent(actor_user_id=user.id, action="platform.message.conversation_created", resource_type="platform_conversation", resource_id=str(row.id), detail=f"recipient_count={len(recipient_ids)}"))
    db.commit(); db.refresh(row)
    return _conversation_out(db, row, user.id)

@router.get("/conversations/{conversation_id}/messages")
def read_messages(conversation_id: int, user: User = Depends(require_platform_permission("messages.read")), db: Session = Depends(get_db)):
    if not _member(db, conversation_id, user.id):
        raise HTTPException(404, "Conversation not found")
    rows = db.query(PlatformMessage).filter_by(conversation_id=conversation_id).order_by(PlatformMessage.created_at, PlatformMessage.id).limit(500).all()
    result = []
    for row in rows:
        mentions = db.query(PlatformMessageMention.mentioned_user_id).filter_by(message_id=row.id).all()
        result.append({"id": row.id, "sender_user_id": row.sender_user_id, "body": row.body, "mention_user_ids": [item[0] for item in mentions], "created_at": row.created_at.isoformat()})
    return result

@router.post("/conversations/{conversation_id}/messages", status_code=201)
def send_message(conversation_id: int, payload: MessageCreate, user: User = Depends(require_platform_permission("messages.send")), db: Session = Depends(get_db)):
    if not _member(db, conversation_id, user.id):
        raise HTTPException(404, "Conversation not found")
    member_ids = {item.user_id for item in db.query(PlatformConversationMember).filter_by(conversation_id=conversation_id).all()}
    mention_ids = set(payload.mention_user_ids)
    if not mention_ids.issubset(member_ids - {user.id}):
        raise HTTPException(422, "Mentions must target staff in this conversation")
    row = PlatformMessage(conversation_id=conversation_id, sender_user_id=user.id, body=payload.body)
    db.add(row); db.flush()
    for mentioned_id in sorted(mention_ids):
        db.add(PlatformMessageMention(message_id=row.id, mentioned_user_id=mentioned_id))
    conversation = db.get(PlatformConversation, conversation_id)
    conversation.updated_at = datetime.now(timezone.utc)
    db.add(AuditEvent(actor_user_id=user.id, action="platform.message.sent", resource_type="platform_message", resource_id=str(row.id), detail=f"conversation_id={conversation_id};mentions={len(mention_ids)}"))
    db.commit(); db.refresh(row)
    return {"id": row.id, "conversation_id": conversation_id, "sender_user_id": user.id, "body": row.body, "mention_user_ids": sorted(mention_ids), "created_at": row.created_at.isoformat()}

@router.post("/conversations/{conversation_id}/read")
def mark_read(conversation_id: int, user: User = Depends(require_platform_permission("messages.read")), db: Session = Depends(get_db)):
    member = _member(db, conversation_id, user.id)
    if not member:
        raise HTTPException(404, "Conversation not found")
    member.last_read_at = datetime.now(timezone.utc)
    db.add(AuditEvent(actor_user_id=user.id, action="platform.message.conversation_read", resource_type="platform_conversation", resource_id=str(conversation_id)))
    db.commit()
    return {"conversation_id": conversation_id, "read_at": member.last_read_at.isoformat()}

@router.get("/notifications")
def message_notifications(user: User = Depends(require_platform_permission("messages.read")), db: Session = Depends(get_db)):
    memberships = db.query(PlatformConversationMember).filter_by(user_id=user.id).all()
    conversation_ids = [item.conversation_id for item in memberships]
    if not conversation_ids:
        return {"unread_count": 0, "mentions": []}
    unread_count = 0
    for membership in memberships:
        unread_count += db.query(func.count(PlatformMessage.id)).filter(
            PlatformMessage.conversation_id == membership.conversation_id,
            PlatformMessage.sender_user_id != user.id,
            PlatformMessage.created_at > (membership.last_read_at if membership.last_read_at else datetime.min.replace(tzinfo=timezone.utc)),
        ).scalar() or 0
    read_cursors = {item.conversation_id: item.last_read_at for item in memberships}
    mentions = db.query(PlatformMessageMention, PlatformMessage).join(
        PlatformMessage, PlatformMessage.id == PlatformMessageMention.message_id
    ).filter(
        PlatformMessageMention.mentioned_user_id == user.id,
        PlatformMessage.conversation_id.in_(conversation_ids),
    ).order_by(PlatformMessage.created_at.desc()).limit(100).all()
    unread_mentions = [
        (mention, message) for mention, message in mentions
        if _after_read_cursor(message.created_at, read_cursors.get(message.conversation_id))
    ][:20]
    return {"unread_count": unread_count, "mentions": [
        {"message_id": mention.id, "conversation_id": message.conversation_id, "body": message.body,
         "sender_user_id": message.sender_user_id, "created_at": message.created_at.isoformat()}
        for mention, message in unread_mentions
    ]}
