"""Root-superadmin management and public delivery for the OneCore homepage hero image."""
import hashlib
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import AuditEvent, User
from app.core.platform_catalog_models import PlatformGlobalConfig
from app.core.security import require_platform_permission
from app.core.config import settings
from app.api.platform_commerce import _s3, _scan

router = APIRouter(tags=["public homepage media"])
CONFIG_KEY = "public_homepage_hero_image"
MAX_IMAGE_BYTES = 12 * 1024 * 1024
ALLOWED_IMAGES = {
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/png": (b"\x89PNG\r\n\x1a\n",),
    "image/gif": (b"GIF87a", b"GIF89a"),
    "image/webp": (b"RIFF",),
}


def _current(db: Session):
    return db.query(PlatformGlobalConfig).filter_by(config_key=CONFIG_KEY, is_current=True).first()


def _image_config(row):
    if not row or not isinstance(row.value, dict) or not row.value.get("object_key"):
        return None
    return {
        "version": row.version,
        "filename": row.value.get("filename", "homepage image"),
        "content_type": row.value.get("content_type", "image/jpeg"),
        "sha256": row.value.get("sha256", ""),
        "published_at": row.created_at.isoformat() if row.created_at else None,
        "url": "/api/v1/public/homepage-image?v=" + str(row.version),
    }


@router.get("/api/v1/public/homepage-image/metadata")
def get_public_homepage_image_metadata(db: Session = Depends(get_db), response: Response | None = None):
    if response is not None:
        response.headers["Cache-Control"] = "no-store, max-age=0"
        response.headers["Pragma"] = "no-cache"
    row = _current(db)
    return _image_config(row) or {"published": False, "url": None, "version": None}


@router.get("/api/v1/public/homepage-image")
def get_public_homepage_image(db: Session = Depends(get_db)):
    row = _current(db)
    if not row or not isinstance(row.value, dict) or not row.value.get("object_key"):
        raise HTTPException(404, "No homepage image has been published")
    try:
        result = _s3().get_object(Bucket=settings.s3_bucket, Key=row.value["object_key"])
        body = result["Body"].read(MAX_IMAGE_BYTES + 1)
    except Exception:
        raise HTTPException(503, "The published homepage image is temporarily unavailable")
    if not body or len(body) > MAX_IMAGE_BYTES:
        raise HTTPException(502, "The published homepage image could not be read safely")
    content_type = row.value.get("content_type", "image/jpeg")
    if content_type not in ALLOWED_IMAGES:
        raise HTTPException(502, "The published homepage image has an unsupported type")
    return Response(content=body, media_type=content_type, headers={
        "Cache-Control": "no-store, max-age=0",
        "ETag": '"' + str(row.value.get("sha256", row.version)) + '"',
        "X-Content-Type-Options": "nosniff",
    })


@router.get("/api/v1/admin/platform/public-homepage-image")
def get_homepage_image_admin(user: User = Depends(require_platform_permission("global_config.read")), db: Session = Depends(get_db)):
    row = _current(db)
    return _image_config(row) or {"published": False, "url": None, "version": None}


@router.get("/api/v1/admin/platform/public-homepage-image/history")
def get_homepage_image_history(user: User = Depends(require_platform_permission("global_config.read")), db: Session = Depends(get_db)):
    rows = db.query(PlatformGlobalConfig).filter_by(config_key=CONFIG_KEY).order_by(PlatformGlobalConfig.version.desc()).limit(30).all()
    return [_image_config(row) | {"is_current": row.is_current, "reason": row.reason}
            for row in rows if isinstance(row.value, dict) and row.value.get("object_key")]


@router.post("/api/v1/admin/platform/public-homepage-image", status_code=201)
async def publish_homepage_image(file: UploadFile = File(...), user: User = Depends(require_platform_permission("global_config.manage")), db: Session = Depends(get_db)):
    filename = (file.filename or "homepage-image").replace("\\", "/").split("/")[-1].strip()
    if not filename or len(filename) > 180 or any(ord(char) < 32 for char in filename):
        raise HTTPException(422, "Invalid image filename")
    content_type = (file.content_type or "").lower().strip()
    if content_type not in ALLOWED_IMAGES:
        raise HTTPException(415, "Upload a JPEG, PNG, GIF or WebP image")
    data = await file.read(MAX_IMAGE_BYTES + 1)
    if not data or len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "Image must be between 1 byte and 12 MB")
    if not any(data.startswith(signature) for signature in ALLOWED_IMAGES[content_type]):
        raise HTTPException(415, "The image content does not match its declared file type")
    if content_type == "image/webp" and (len(data) < 12 or data[8:12] != b"WEBP"):
        raise HTTPException(415, "Invalid WebP image")
    _scan(data)
    digest = hashlib.sha256(data).hexdigest()
    key = f"platform/public-homepage/hero/{uuid.uuid4().hex}"
    client = _s3()
    try:
        client.put_object(Bucket=settings.s3_bucket, Key=key, Body=data, ContentType=content_type,
                          Metadata={"sha256": digest, "purpose": "public-homepage-hero"})
    except Exception:
        raise HTTPException(502, "Object storage rejected the homepage image")
    latest = db.query(PlatformGlobalConfig).filter_by(config_key=CONFIG_KEY).order_by(PlatformGlobalConfig.version.desc()).first()
    version = (latest.version if latest else 0) + 1
    row = PlatformGlobalConfig(config_key=CONFIG_KEY, version=version,
        value={"object_key": key, "filename": filename, "content_type": content_type, "sha256": digest},
        reason="Superadmin published public homepage hero image", is_current=True, created_by_user_id=user.id)
    db.query(PlatformGlobalConfig).filter_by(config_key=CONFIG_KEY, is_current=True).update({"is_current": False})
    db.add(row)
    db.flush()
    db.add(AuditEvent(actor_user_id=user.id, organization_id=None,
        action="platform.homepage_hero_image.published", resource_type="public_homepage_hero_image",
        resource_id=str(row.id), detail=f"version={version};filename={filename};sha256={digest}"))
    try:
        db.commit()
        db.refresh(row)
    except Exception:
        db.rollback()
        try:
            client.delete_object(Bucket=settings.s3_bucket, Key=key)
        except Exception:
            pass
        raise
    return _image_config(row)


@router.post("/api/v1/admin/platform/public-homepage-image/rollback/{version}")
def rollback_homepage_image(version: int, user: User = Depends(require_platform_permission("global_config.manage")), db: Session = Depends(get_db)):
    source = db.query(PlatformGlobalConfig).filter_by(config_key=CONFIG_KEY, version=version).first()
    if not source or not isinstance(source.value, dict) or not source.value.get("object_key"):
        raise HTTPException(404, "Homepage image version not found")
    latest = db.query(PlatformGlobalConfig).filter_by(config_key=CONFIG_KEY).order_by(PlatformGlobalConfig.version.desc()).first()
    next_version = (latest.version if latest else 0) + 1
    db.query(PlatformGlobalConfig).filter_by(config_key=CONFIG_KEY, is_current=True).update({"is_current": False})
    row = PlatformGlobalConfig(config_key=CONFIG_KEY, version=next_version, value=dict(source.value),
        reason=f"Superadmin restored homepage image version {version}", is_current=True, created_by_user_id=user.id)
    db.add(row)
    db.flush()
    db.add(AuditEvent(actor_user_id=user.id, organization_id=None,
        action="platform.homepage_hero_image.restored", resource_type="public_homepage_hero_image",
        resource_id=str(row.id), detail=f"source_version={version};published_version={next_version}"))
    db.commit()
    db.refresh(row)
    return _image_config(row)
