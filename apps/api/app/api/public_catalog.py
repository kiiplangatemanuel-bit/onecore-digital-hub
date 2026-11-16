"""Read-only public product catalogue; deliberately separate from Superadmin APIs."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.platform_catalog_models import PlatformProduct

router = APIRouter(prefix="/api/v1/catalog", tags=["public catalogue"])


def list_public_products(db: Session, limit: int = 100):
    """Return only explicitly published active products and a strict metadata allow-list."""
    rows = (
        db.query(PlatformProduct)
        .filter(
            PlatformProduct.status == "active",
            PlatformProduct.metadata_json["public_listing"].as_boolean().is_(True),
        )
        .order_by(PlatformProduct.name)
        .limit(limit)
        .all()
    )
    public = []
    for row in rows:
        metadata = row.metadata_json if isinstance(row.metadata_json, dict) else {}
        if metadata.get("public_listing") is not True:
            continue
        features = metadata.get("public_features", [])
        if not isinstance(features, list):
            features = []
        public.append({
            "slug": row.product_key,
            "name": row.name,
            "description": str(metadata.get("public_description") or row.description or "")[:2000],
            "category": row.category,
            "version": row.current_version,
            "features": [str(item)[:180] for item in features[:12] if isinstance(item, (str, int, float))],
            "url": str(metadata.get("public_url") or "")[:500],
        })
    return public


@router.get("/products")
def get_public_products(limit: int = Query(default=100, ge=1, le=200), db: Session = Depends(get_db)):
    """Public catalogue. No tenant, subscription, entitlement, internal metadata or cost fields."""
    return list_public_products(db, limit)
