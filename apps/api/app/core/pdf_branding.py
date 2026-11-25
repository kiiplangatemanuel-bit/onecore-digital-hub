"""Central PDF branding policy for tenant and platform documents.

Tenant documents load only tenant-owned, malware-scanned logo objects from private
storage. Platform/Superadmin documents use the OneCore identity and never render
a tenant logo or the tenant attribution footer.
"""
from io import BytesIO

import boto3
from botocore.config import Config
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader

from app.core.config import settings
from app.core.integration_registry_models import OrganizationBrandProfile
from app.core.models import Organization, Record
from app.core.platform_commerce_models import ManagedFile

ORGANIZATION_PDF_FOOTER = "Powered by OneCore Technologies Ltd"
PLATFORM_PDF_BRAND = "OneCore Technologies Ltd"


def _clean_text(value, limit=160):
    return str(value or "").encode("latin-1", "replace").decode("latin-1")[:limit]


def _private_object_client():
    if not (settings.integration_object_storage_enabled and settings.s3_bucket
            and settings.s3_access_key_id and settings.s3_secret_access_key):
        return None
    return boto3.client(
        "s3", endpoint_url=settings.s3_endpoint_url or None,
        aws_access_key_id=settings.s3_access_key_id,
        aws_secret_access_key=settings.s3_secret_access_key,
        region_name=settings.s3_region or "us-east-1",
        config=Config(signature_version="s3v4"),
    )


def organization_pdf_page(db, organization_id: int):
    """Build a per-document page callback from this tenant's persisted brand profile.

    Only an internal managed-file reference is accepted for PDF logos. External URLs
    are intentionally ignored to prevent cross-tenant references and SSRF.
    """
    organization = db.query(Organization).filter_by(id=organization_id, is_active=True).first()
    profile = db.query(OrganizationBrandProfile).filter_by(organization_id=organization_id).first()
    identity_row = db.query(Record).filter_by(
        organization_id=organization_id, module_key="document_center",
        record_type="company_identity",
    ).first()
    identity = identity_row.data if identity_row and isinstance(identity_row.data, dict) else {}
    display_name = (identity.get("trading_name") or identity.get("legal_name")
                    or (profile.display_name.strip() if profile and profile.display_name else "")
                    or (organization.name if organization else "Organisation"))
    logo_bytes = None
    logo_ref = profile.logo_url if profile else ""
    if isinstance(logo_ref, str) and logo_ref.startswith("managed-file:"):
        try:
            file_id = int(logo_ref.partition(":")[2])
        except (TypeError, ValueError):
            file_id = 0
        managed = db.query(ManagedFile).filter_by(
            id=file_id, organization_id=organization_id, is_folder=False,
            deleted_at=None, scan_status="clean", content_type="image/png",
            classification="restricted",
        ).first() if file_id > 0 else None
        client = _private_object_client()
        if (managed is not None and managed.object_key.startswith(f"organizations/{organization_id}/brand/")
                and client is not None):
            try:
                result = client.get_object(Bucket=settings.s3_bucket, Key=managed.object_key)
                logo_bytes = result["Body"].read(2 * 1024 * 1024 + 1)
                if (len(logo_bytes) > 2 * 1024 * 1024
                        or not logo_bytes.startswith(b"\x89PNG\r\n\x1a\n")):
                    logo_bytes = None
            except Exception:
                # A missing private logo must not prevent a document download.
                logo_bytes = None

    contact = " | ".join(x for x in (
        _clean_text(identity.get("address_line1"), 90),
        _clean_text(identity.get("address_line2"), 90),
        _clean_text(identity.get("city"), 60),
        _clean_text(identity.get("postal_code"), 24),
        _clean_text(identity.get("country"), 40),
        _clean_text("Reg: " + identity.get("registration_number", "") if identity.get("registration_number") else "", 60),
        _clean_text("KRA PIN: " + identity.get("tax_pin", "") if identity.get("tax_pin") else "", 60),
        _clean_text(identity.get("contact_email") or (profile.support_email if profile else ""), 90),
        _clean_text(identity.get("contact_phone") or (profile.support_phone if profile else ""), 40),
        _clean_text(identity.get("website_url") or (profile.website_url if profile else ""), 90),
    ) if x)
    def draw(pdf_canvas, document):
        pdf_canvas.saveState()
        page_width, page_height = getattr(document, 'pagesize', A4) if document is not None else A4
        if logo_bytes:
            try:
                pdf_canvas.drawImage(
                    ImageReader(BytesIO(logo_bytes)), 18 * mm, page_height - 21 * mm,
                    width=15 * mm, height=15 * mm, preserveAspectRatio=True,
                    anchor="c", mask="auto",
                )
            except Exception:
                pass
        pdf_canvas.setFillColor(colors.HexColor("#1F2937"))
        pdf_canvas.setFont("Helvetica-Bold", 9)
        pdf_canvas.drawString(36 * mm if logo_bytes else 18 * mm, page_height - 13 * mm,
                              _clean_text(display_name))
        if contact:
            pdf_canvas.setFillColor(colors.HexColor("#596579"))
            pdf_canvas.setFont("Helvetica", 7)
            pdf_canvas.drawString(36 * mm if logo_bytes else 18 * mm, page_height - 18 * mm, contact)
        pdf_canvas.setStrokeColor(colors.HexColor("#D7DEE8"))
        pdf_canvas.setLineWidth(0.5)
        pdf_canvas.line(18 * mm, 14 * mm, page_width - 18 * mm, 14 * mm)
        pdf_canvas.setFillColor(colors.HexColor("#596579"))
        pdf_canvas.setFont("Helvetica", 8)
        pdf_canvas.drawCentredString(page_width / 2, 9 * mm, ORGANIZATION_PDF_FOOTER)
        pdf_canvas.restoreState()
    return draw


def draw_platform_pdf_header(pdf_canvas, document) -> None:
    """OneCore logo mark and identity; deliberately no tenant logo or footer."""
    pdf_canvas.saveState()
    _, page_height = getattr(document, "pagesize", A4) if document is not None else A4
    x, y, mark = 18 * mm, page_height - 21 * mm, 15 * mm
    pdf_canvas.setFillColor(colors.HexColor("#1F2937"))
    pdf_canvas.roundRect(x, y, mark, mark, 2.5 * mm, stroke=0, fill=1)
    pdf_canvas.setStrokeColor(colors.white)
    pdf_canvas.setLineWidth(1.2)
    pdf_canvas.circle(x + mark / 2, y + mark / 2, 4.2 * mm, stroke=1, fill=0)
    pdf_canvas.setFillColor(colors.HexColor("#2563EB"))
    pdf_canvas.circle(x + mark / 2, y + mark / 2, 1.7 * mm, stroke=0, fill=1)
    pdf_canvas.setFillColor(colors.HexColor("#1F2937"))
    pdf_canvas.setFont("Helvetica-Bold", 10)
    pdf_canvas.drawString(x + mark + 3 * mm, y + 5 * mm, PLATFORM_PDF_BRAND)
    pdf_canvas.restoreState()


def draw_organization_pdf_footer(pdf_canvas, document) -> None:
    """Compatibility callback for tenant PDFs without an organisation context."""
    pdf_canvas.saveState()
    page_width, _ = getattr(document, 'pagesize', A4) if document is not None else A4
    pdf_canvas.setStrokeColor(colors.HexColor("#D7DEE8"))
    pdf_canvas.setLineWidth(0.5)
    pdf_canvas.line(18 * mm, 14 * mm, page_width - 18 * mm, 14 * mm)
    pdf_canvas.setFillColor(colors.HexColor("#596579"))
    pdf_canvas.setFont("Helvetica", 8)
    pdf_canvas.drawCentredString(page_width / 2, 9 * mm, ORGANIZATION_PDF_FOOTER)
    pdf_canvas.restoreState()
