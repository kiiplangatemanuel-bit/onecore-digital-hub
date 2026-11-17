"""Tenant-safe host resolution for shared OneCore and verified customer domains.

The public application and its API are shared hosts: they must not select a
tenant from the Host header. Shared-host requests still require an authenticated
X-Organization-ID and an active membership in active_membership(). Customer-owned
custom domains continue to require an active, TLS-ready domain record and are
bound to that domain's organization.
"""
import logging
import os

from fastapi import HTTPException
from sqlalchemy.orm import Session
from app.core.models import CustomDomain, Organization

logger = logging.getLogger(__name__)


# These are platform entry points, not tenant aliases. Keep this list narrow;
# additional shared hosts must be explicitly configured by the operator.
_DEFAULT_SHARED_HOSTS = {
    "localhost",
    "127.0.0.1",
    "onecore.co.ke",
    "www.onecore.co.ke",
    "onecore-digital-hub.vercel.app",
    "onecore-digital-hub.onrender.com",
}


def _shared_platform_hosts() -> set[str]:
    configured = {
        value.strip().lower().rstrip(".")
        for value in os.getenv("ONECORE_SHARED_HOSTS", "").split(",")
        if value.strip()
    }
    return _DEFAULT_SHARED_HOSTS | configured


def organization_for_host(db: Session, hostname: str):
    host = (hostname or "").split(":")[0].strip().lower().rstrip(".")
    if not host:
        return None

    # Shared OneCore entry points never imply a tenant. The caller must supply
    # X-Organization-ID and prove an active membership before RLS is bound.
    if host in _shared_platform_hosts() or host.endswith(".onecore.co.ke"):
        return None

    domain = db.query(CustomDomain).filter_by(
        hostname=host, status="active", tls_status="active"
    ).first()
    if not domain:
        # Log the normalized host so production diagnostics can identify a
        # missing shared-host allowlist entry without weakening tenant routing.
        logger.warning("Rejected request for unknown or inactive tenant host: %r", host)
        raise HTTPException(404, "Unknown or inactive host")
    org = db.get(Organization, domain.organization_id)
    if not org or not org.is_active:
        logger.warning("Rejected request for inactive tenant organization on host: %r", host)
        raise HTTPException(404, "Unknown or inactive host")
    return org
