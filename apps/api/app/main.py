"""FastAPI application entrypoint and API router registration.

This module owns the FastAPI app and registers the OneCore API routers through
app.include_router(...). Router registration is the authoritative map for REST
API availability, including Education Management, Academic Management, Finance,
M-Pesa, accounting, identity, and platform routes. Add new API routers here.
"""

from contextlib import asynccontextmanager, suppress
import asyncio
import logging
import os
import re
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware


class HealthProbeTrustedHostMiddleware(TrustedHostMiddleware):
    """Allow only health endpoints to be reached through internal probe hostnames."""

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope.get("path") in {"/health", "/ready"}:
            await self.app(scope, receive, send)
            return
        await super().__call__(scope, receive, send)
from sqlalchemy import bindparam, text, func
from app.core.platform_security import LoginRateLimiter, RedisLoginRateLimiter
from fastapi.responses import HTMLResponse
from app.core.config import settings
from app.core.database import SessionLocal
from app.core.models import User, AuditEvent
from app.core import identity_models  # noqa: F401 - register account-owned identity tables
from app.core import platform_control_models  # noqa: F401 - register platform feature flags
from app.core import platform_operations_models  # noqa: F401 - register maintenance and incident records
from app.core import platform_catalog_models  # noqa: F401 - register products, global config and tenant entitlements
from app.core import platform_solution_models  # noqa: F401 - register BOS solution and commercial catalogue tables
from app.core import developer_access_models  # noqa: F401 - register developer access approvals
from app.core import tax_models  # noqa: F401 - register Stage 19 tax and eTIMS tables
from app.core import website_review_models  # noqa: F401 - register customer website reviews and reports tables
from app.core import platform_product_models  # noqa: F401 - register product packages, profiles and provisioning jobs
from app.core import client_implementation_models  # noqa: F401 - register Superadmin client implementation tasks
from app.core import platform_messaging_models  # noqa: F401 - register OneCore internal staff messaging
from app.core.security import hash_password, set_verified_user_context
from app.api.routes import router
from app.api.inventory_completion import router as inventory_completion_router
from app.api.pos_completion import router as pos_completion_router
from app.api.card_terminal_routes import router as card_terminal_router
from app.api.platform_routes import router as platform_router
from app.api.platform_programme import router as platform_programme_router
from app.api.accounting_statements import router as accounting_statements_router
from app.api.accounting_completion import router as accounting_completion_router
from app.api.accounting_pos import router as accounting_pos_router
from app.api.tax_management import router as tax_management_router
from app.api.mpesa import router as mpesa_router
from app.api.mpesa_settlements import router as mpesa_settlements_router
from app.api.mpesa_accounting import router as mpesa_accounting_router
from app.api.crm_campaigns import router as crm_campaigns_router
from app.api.crm_automation import router as crm_automation_router
from app.api.crm_analytics import router as crm_analytics_router
from app.api.business_intelligence import router as business_intelligence_router
from app.api.healthcare_privacy import router as healthcare_privacy_router
from app.api.healthcare_hospital import router as healthcare_hospital_router
from app.api.pharmacy_lab import router as pharmacy_lab_router
from app.api.procurement_workflows import router as procurement_workflows_router
from app.api.school_advanced import router as school_advanced_router
from app.api.education_management import router as education_management_router
from app.api.education_academics import router as education_academics_router
from app.api.education_examinations import router as education_examinations_router
from app.api.education_finance import router as education_finance_router
from app.api.education_student_lifecycle import router as education_student_lifecycle_router
from app.api.ai_routes import router as ai_router
from app.api.ai_platform_routes import router as ai_platform_router
from app.api.ai_module_tools import router as ai_module_tools_router
from app.api.knowledge_base_routes import router as knowledge_base_router
from app.api.knowledge_lifecycle_routes import router as knowledge_lifecycle_router
from app.api.ai_usage_admin_routes import router as ai_usage_admin_router
from app.api.white_label_admin import router as white_label_admin_router
from app.api.hr_payroll import router as hr_payroll_router
from app.api.hr_workforce import router as hr_workforce_router
from app.api.hr_leave_completion import router as hr_leave_completion_router
from app.api.support import router as support_router
from app.api.auth_workflows import router as auth_workflows_router
from app.api.organization_registration import router as organization_registration_router
from app.api.portal_auth import router as portal_auth_router
from app.api.portal_workflows import router as portal_workflows_router
from app.api.public_site_admin import router as public_site_admin_router
from app.api.website_reviews import router as website_reviews_router
from app.api.legal_documents import router as legal_documents_router
from app.api.internal_delivery import router as internal_delivery_router
from app.api.public_site_admin import publish_due_scheduled_content
from app.api.auth_mfa import router as auth_mfa_router
from app.api.user_sessions import router as user_sessions_router, session_auth_router
from app.api.supabase_auth import router as supabase_auth_router
from app.api.developer_api_keys import router as developer_api_keys_router
from app.api.developer_access import router as developer_access_router
from app.api.developer_webhooks import router as developer_webhooks_router
from app.api.platform_commerce import router as platform_commerce_router
from app.api.platform_admin import router as platform_admin_router
from app.api.platform_messaging import router as platform_messaging_router
from app.api.product_centre import router as product_centre_router
from app.api.client_implementation import router as client_implementation_router
from app.api.catalogue_price_approvals import router as catalogue_price_approvals_router
from app.api.integration_registry import router as integration_registry_router
from app.api.qa_tenants import router as qa_tenants_router
from app.api.public_catalog import router as public_catalog_router
from app.api.website import router as website_router
from app.api.public_homepage_media import router as public_homepage_media_router
from app.api.industry_workflows import router as industry_workflows_router
from app.api.restaurant_pos import router as restaurant_pos_router
from app.api.hotel_accounting import router as hotel_accounting_router
from app.api.property_accounting import router as property_accounting_router
from app.api.services_billing import router as services_billing_router
from app.api.workflow_engine import router as workflow_engine_router
from app.api.document_center import router as document_center_router
from app.api.document_center_exports import router as document_center_exports_router
from app.api.department_operations import router as department_operations_router
from app.api.workflow_notification_receipts import router as workflow_notification_receipts_router
from app.api.workspace_access import router as workspace_access_router
from app.api.workspace_permissions import router as workspace_permissions_router
from app.api.workspace_dashboard import router as workspace_dashboard_router
from app.core import hr_payroll_models  # noqa: F401 - register HR/payroll tables
from app.core import hr_workforce_models  # noqa: F401 - register HR workforce lifecycle tables
from app.core import hr_leave_models  # noqa: F401 - register HR leave entitlement ledger tables
from app.core import models_status_alerts  # noqa: F401 - register Status alert outbox model
from app.core import education_models  # noqa: F401 - register higher-education domain models
from app.core import education_academic_models  # noqa: F401 - register university academic models
from app.core import education_exam_models  # noqa: F401 - register tenant-scoped examination models
from app.core import education_finance_models  # noqa: F401 - register university finance models
from app.core import mpesa_settlement_models  # noqa: F401 - register M-Pesa settlement models
from app.core import mpesa_accounting_models  # noqa: F401 - register M-Pesa accounting models
from app.core import finance_ops_models  # noqa: F401 - register FX and statutory payroll tables
from app.core import sacco_models  # noqa: F401 - register SACCO membership tables
from app.core import sacco_loan_models  # noqa: F401 - register SACCO loan tables
from app.core import platform_commerce_models  # noqa: F401 - register subscription and document tables
from app.core import integration_registry_models  # noqa: F401 - register integration registry tables
from app.core import corporate_management_models  # noqa: F401 - register OneCore corporate management tables
from app.api.finance_payroll_ops import router as finance_payroll_ops_router
from app.api.sacco import router as sacco_router
from app.api.sacco_loans import router as sacco_loans_router
from app.api.corporate_management import router as corporate_management_router
from app.workers.workflow_escalation_delivery import run_due_workflow_escalations
from app.workers.document_lifecycle import run_document_lifecycle_reminders
from app.workers.identity_email_delivery import run_identity_email_worker
from app.workers.support_sla_alerts import run_support_sla_alerts
from app.workers.support_email_outbox import run_support_email_outbox
from app.workers.ai_agent_execution import run_one_ai_agent_job

logger = logging.getLogger(__name__)

async def _public_site_publication_loop():
    """Publish due CMS content on the API service using the existing database."""
    await asyncio.sleep(10)
    while True:
        try:
            published = await asyncio.to_thread(publish_due_scheduled_content)
            if published:
                logger.info("Published %s scheduled public website items", published)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Scheduled public website publication iteration failed")
        await asyncio.sleep(30)


async def _identity_email_delivery_loop():
    """Drain only the encrypted identity-email outbox from the main API service."""
    await asyncio.sleep(3)
    while True:
        try:
            processed = await asyncio.to_thread(run_identity_email_worker)
            if processed:
                logger.info("Processed %s identity email deliveries", processed)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Identity email delivery iteration failed")
        await asyncio.sleep(10)




async def _ai_agent_execution_loop():
    """Poll approved AI jobs from inside the existing OneCore API service."""
    if not os.getenv("ONECORE_AI_WORKER_TOKEN", "").strip():
        logger.warning("OneCore AI execution worker is disabled: ONECORE_AI_WORKER_TOKEN is not configured")
        return
    await asyncio.sleep(8)
    while True:
        try:
            result = await asyncio.to_thread(run_one_ai_agent_job)
            if not result.get("processed"):
                await asyncio.sleep(2)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("OneCore AI agent worker iteration failed")
            await asyncio.sleep(5)





async def _support_email_outbox_loop():
    """Deliver encrypted support email outbox entries with retry/backoff."""
    await asyncio.sleep(25)
    while True:
        try:
            processed = await asyncio.to_thread(run_support_email_outbox)
            if processed:
                logger.info("Processed %s support email outbox entries", processed)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Support email outbox iteration failed")
        await asyncio.sleep(30)


async def _support_sla_alert_loop():
    """Evaluate support first-response and resolution deadlines every minute."""
    await asyncio.sleep(20)
    while True:
        try:
            processed = await asyncio.to_thread(run_support_sla_alerts)
            if processed:
                logger.info("Created %s support SLA warning/breach alerts", processed)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Support SLA alert iteration failed")
        await asyncio.sleep(60)


async def _workflow_escalation_loop():
    # A PostgreSQL advisory lock inside the worker ensures only one API instance
    # dispatches overdue notifications, even if the service later scales out.
    await asyncio.sleep(60)
    while True:
        try:
            processed = await asyncio.to_thread(run_due_workflow_escalations)
            if processed:
                logger.info("Dispatched %s workflow escalation notifications", processed)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Workflow escalation scheduler iteration failed")
        await asyncio.sleep(300)


async def _document_lifecycle_reminder_loop():
    """Queue contract expiry and acknowledgement reminders into the shared email outbox."""
    await asyncio.sleep(75)
    while True:
        try:
            processed = await asyncio.to_thread(run_document_lifecycle_reminders)
            if processed:
                logger.info("Queued %s document lifecycle reminder events", processed)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Document lifecycle reminder iteration failed")
        await asyncio.sleep(3600)


def _bootstrap_root_superadmin(db):
    """Repair the explicitly designated Root identity without changing credentials.

    Existing designated accounts are promoted regardless of whether temporary
    bootstrap credentials are configured. New account creation still requires
    the separately configured bootstrap email/password pair to match the
    designated root email. Every promotion invalidates existing sessions.
    """
    root_email = (settings.root_superadmin_email or settings.bootstrap_admin_email).strip().lower()
    if not root_email:
        return

    user = db.query(User).filter(func.lower(User.email) == root_email).first()
    if user is None:
        bootstrap_email = settings.bootstrap_admin_email.strip().lower()
        if bootstrap_email != root_email or not settings.bootstrap_admin_password:
            return
        user = User(
            email=root_email,
            full_name="OneCore Root Superadmin",
            password_hash=hash_password(settings.bootstrap_admin_password),
            platform_role="root_superadmin",
        )
        db.add(user)
        db.flush()
        set_verified_user_context(db, user.id)
        db.add(AuditEvent(
            actor_user_id=user.id,
            organization_id=None,
            action="platform.root_superadmin.bootstrapped",
            resource_type="user",
            resource_id=str(user.id),
            detail="Root Superadmin provisioned through controlled deployment bootstrap.",
        ))
        db.commit()
        logger.warning("Provisioned configured Root Superadmin account")
        return

    if user.platform_role != "root_superadmin":
        previous_role = user.platform_role
        user.platform_role = "root_superadmin"
        user.auth_version = int(user.auth_version or 0) + 1
        set_verified_user_context(db, user.id)
        db.add(AuditEvent(
            actor_user_id=user.id,
            organization_id=None,
            action="platform.root_superadmin.role_repaired",
            resource_type="user",
            resource_id=str(user.id),
            detail=f"Designated Root Superadmin role repaired from {previous_role!r}; prior sessions invalidated.",
        ))
        db.commit()
        logger.warning("Repaired designated Root Superadmin role; prior sessions invalidated")

@asynccontextmanager
async def lifespan(app: FastAPI):
    db = SessionLocal()
    try:
        _bootstrap_root_superadmin(db)
    finally:
        db.close()
    escalation_task = asyncio.create_task(_workflow_escalation_loop())
    document_lifecycle_task = asyncio.create_task(_document_lifecycle_reminder_loop())
    public_site_publication_task = asyncio.create_task(_public_site_publication_loop())
    support_sla_task = asyncio.create_task(_support_sla_alert_loop())
    support_email_task = asyncio.create_task(_support_email_outbox_loop())
    ai_agent_task = asyncio.create_task(_ai_agent_execution_loop())
    email_task = None
    if settings.integration_email_enabled:
        if settings.resend_api_key.strip() and settings.identity_email_worker_database_url.strip():
            email_task = asyncio.create_task(_identity_email_delivery_loop())
        else:
            logger.error(
                "Identity email delivery is enabled but RESEND_API_KEY or "
                "IDENTITY_EMAIL_WORKER_DATABASE_URL is missing; outbox will not be drained"
            )
    try:
        yield
    finally:
        tasks = [task for task in (escalation_task, public_site_publication_task, support_sla_task, support_email_task, email_task, ai_agent_task, document_lifecycle_task) if task is not None]
        for task in tasks:
            task.cancel()
        for task in tasks:
            with suppress(asyncio.CancelledError):
                await task

app = FastAPI(title=settings.app_name, version="0.1.0", description="OneCore modular-monolith foundation", lifespan=lifespan)
API_ROUTER_REGISTRATION_CONTEXT = (
    "FastAPI API router registration: include_router mounts the OneCore REST API routes "
    "from the application entrypoint."
)


def _fastapi_api_router_registration_index() -> str:
    """FastAPI API router registration index for include_router REST API routes."""
    return "FastAPI API routes include_router registration: app.include_router mounts all routers."


app.state.api_router_registration_context = _fastapi_api_router_registration_index()
trusted_hosts = [x.strip() for x in settings.trusted_hosts.split(",") if x.strip()]
if trusted_hosts and "*" not in trusted_hosts:
    app.add_middleware(HealthProbeTrustedHostMiddleware, allowed_hosts=trusted_hosts)
VERCEL_PREVIEW_ORIGIN_REGEX = r"^https://(?:onecorebos\.vercel\.app|(?:onecore-digital-[a-z0-9]+|onecore-digital-hub-git-[a-z0-9-]+)-emanuel-kiplangat-s-projects\.vercel\.app)$"
app.add_middleware(CORSMiddleware,
                   allow_origins=[o for o in dict.fromkeys([x.strip() for x in settings.cors_origins.split(",") if x.strip()] + ["https://onecore.co.ke", "https://www.onecore.co.ke", "https://onecore-digital-hub.vercel.app", "https://onecore-digital-hub-emanuel-kiplangat-s-projects.vercel.app", "https://onecore-digital-hub-git-main-emanuel-kiplangat-s-projects.vercel.app"]) if o != "*"],
                   allow_origin_regex=VERCEL_PREVIEW_ORIGIN_REGEX,
                   allow_credentials=True,
                   allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
                   allow_headers=["Authorization", "Content-Type", "X-Request-ID", "Idempotency-Key", "X-Organization-ID", "X-Branch-ID", "X-POS-Device-Token", "X-Support-Access-Token", "X-OneCore-API-Key", "X-OneCore-Visitor", "X-OneCore-CSRF"])
def _build_rate_limiter(max_attempts: int, window_seconds: int, key_prefix: str):
def _build_rate_limiter(max_attempts: int, window_seconds: int, key_prefix: str):
    if settings.redis_url.strip():
        return RedisLoginRateLimiter(
            settings.redis_url.strip(),
            max_attempts=max_attempts,
            window_seconds=window_seconds,
            key_prefix=key_prefix,
        )
    return LoginRateLimiter(max_attempts=max_attempts, window_seconds=window_seconds)


app.state.login_rate_limiter = _build_rate_limiter(
    settings.login_rate_limit_attempts,
    settings.login_rate_limit_window_seconds,
    "onecore:login",
)
app.state.public_write_rate_limiter = _build_rate_limiter(
    5, 300, "onecore:public-write"
)
app.state.session_refresh_rate_limiter = _build_rate_limiter(
    60, 60, "onecore:session-refresh"
)

app.include_router(router)
app.include_router(inventory_completion_router)
app.include_router(pos_completion_router)
app.include_router(card_terminal_router)
app.include_router(platform_router)
app.include_router(platform_programme_router)
app.include_router(accounting_statements_router)
app.include_router(accounting_completion_router)
app.include_router(accounting_pos_router)
app.include_router(tax_management_router)
app.include_router(mpesa_router)
app.include_router(mpesa_settlements_router)
app.include_router(mpesa_accounting_router)
app.include_router(crm_campaigns_router)
app.include_router(crm_automation_router)
app.include_router(crm_analytics_router)
app.include_router(business_intelligence_router)
app.include_router(healthcare_privacy_router)
app.include_router(healthcare_hospital_router)
app.include_router(pharmacy_lab_router)
app.include_router(procurement_workflows_router)
app.include_router(school_advanced_router)
app.include_router(education_management_router)
app.include_router(education_academics_router)
app.include_router(education_examinations_router)
app.include_router(education_finance_router)
app.include_router(education_student_lifecycle_router)
app.include_router(ai_router)
app.include_router(ai_platform_router)
app.include_router(ai_module_tools_router)
app.include_router(knowledge_base_router)
app.include_router(knowledge_lifecycle_router)
app.include_router(ai_usage_admin_router)
app.include_router(white_label_admin_router)
app.include_router(hr_payroll_router)
app.include_router(hr_workforce_router)
app.include_router(hr_leave_completion_router)
app.include_router(finance_payroll_ops_router)
app.include_router(sacco_router)
app.include_router(sacco_loans_router)
app.include_router(corporate_management_router)
app.include_router(support_router)
app.include_router(auth_workflows_router)
app.include_router(organization_registration_router)
app.include_router(portal_auth_router)
app.include_router(portal_workflows_router)
app.include_router(public_site_admin_router)
app.include_router(website_reviews_router)
app.include_router(legal_documents_router)
app.include_router(internal_delivery_router)
app.include_router(auth_mfa_router)
app.include_router(user_sessions_router)
app.include_router(session_auth_router)
app.include_router(supabase_auth_router)
app.include_router(developer_api_keys_router)
app.include_router(developer_access_router)
app.include_router(developer_webhooks_router)
app.include_router(platform_commerce_router)
app.include_router(platform_admin_router)
app.include_router(platform_messaging_router)
app.include_router(product_centre_router)
app.include_router(client_implementation_router)
app.include_router(catalogue_price_approvals_router)
app.include_router(integration_registry_router)
app.include_router(qa_tenants_router)
app.include_router(public_catalog_router)
app.include_router(website_router)
app.include_router(public_homepage_media_router)
app.include_router(industry_workflows_router)
app.include_router(restaurant_pos_router)
app.include_router(hotel_accounting_router)
app.include_router(property_accounting_router)
app.include_router(services_billing_router)
app.include_router(workflow_engine_router)
app.include_router(document_center_router)
app.include_router(document_center_exports_router, prefix="/api/v1/workspace/documents")
app.include_router(department_operations_router)
app.include_router(workflow_notification_receipts_router)
app.include_router(workspace_access_router)
app.include_router(workspace_permissions_router)
app.include_router(workspace_dashboard_router)

@app.get("/school", response_class=HTMLResponse)
def school_ui():
    page = Path(__file__).resolve().parent / "web" / "school.html"
    return HTMLResponse(page.read_text(encoding="utf-8"))


@app.get("/school/advanced", response_class=HTMLResponse)
def school_advanced_ui():
    page = Path(__file__).resolve().parent / "web" / "school_advanced.html"
    return HTMLResponse(page.read_text(encoding="utf-8"), headers={"Cache-Control":"no-store"})

@app.get("/pos", response_class=HTMLResponse)
def pos_ui():
    page = Path(__file__).resolve().parent / "web" / "pos.html"
    return HTMLResponse(page.read_text(encoding="utf-8"))

@app.get("/pos-sw.js", response_class=HTMLResponse)
def pos_service_worker():
    page = Path(__file__).resolve().parent / "web" / "pos-sw.js"
    return HTMLResponse(page.read_text(encoding="utf-8"), media_type="application/javascript", headers={"Service-Worker-Allowed": "/"})

@app.get("/procurement", response_class=HTMLResponse)
def procurement_ui():
    page = Path(__file__).resolve().parent / "web" / "procurement.html"
    return HTMLResponse(page.read_text(encoding="utf-8"))

@app.get("/crm", response_class=HTMLResponse)
def crm_ui():
    page = Path(__file__).resolve().parent / "web" / "crm.html"
    return HTMLResponse(page.read_text(encoding="utf-8"))

@app.get("/accounting", response_class=HTMLResponse)
def accounting_ui():
    page = Path(__file__).resolve().parent / "web" / "accounting.html"
    return HTMLResponse(page.read_text(encoding="utf-8"))

@app.get("/inventory", response_class=HTMLResponse)
def inventory_ui():
    page = Path(__file__).resolve().parent / "web" / "inventory.html"
    return HTMLResponse(page.read_text(encoding="utf-8"))

@app.get("/sacco", response_class=HTMLResponse)
def sacco_ui():
    page = Path(__file__).resolve().parent / "web" / "sacco.html"
    return HTMLResponse(page.read_text(encoding="utf-8"), headers={"Cache-Control":"no-store"})

@app.get("/crm/automation", response_class=HTMLResponse)
def crm_automation_ui():
    page = Path(__file__).resolve().parent / "web" / "crm_automation.html"
    return HTMLResponse(page.read_text(encoding="utf-8"), headers={"Cache-Control":"no-store"})

@app.get("/crm/forecast", response_class=HTMLResponse)
def crm_forecast_ui():
    page = Path(__file__).resolve().parent / "web" / "crm_forecast.html"
    return HTMLResponse(page.read_text(encoding="utf-8"), headers={"Cache-Control":"no-store"})

@app.get("/healthcare/hospital", response_class=HTMLResponse)
def healthcare_hospital_ui():
    page = Path(__file__).resolve().parent / "web" / "healthcare_hospital.html"
    return HTMLResponse(page.read_text(encoding="utf-8"), headers={"Cache-Control":"no-store"})

@app.get("/pharmacy-lab", response_class=HTMLResponse)
def pharmacy_lab_ui():
    page = Path(__file__).resolve().parent / "web" / "pharmacy_lab.html"
    return HTMLResponse(page.read_text(encoding="utf-8"), headers={"Cache-Control":"no-store"})

@app.get("/healthcare", response_class=HTMLResponse)
def healthcare_ui():
    page = Path(__file__).resolve().parent / "web" / "healthcare.html"
    return HTMLResponse(page.read_text(encoding="utf-8"), headers={"Cache-Control":"no-store"})

@app.middleware("http")
async def platform_security_middleware(request, call_next):
    import uuid
    from fastapi.responses import JSONResponse

    request_id = request.headers.get("x-request-id", "")
    if not request_id or len(request_id) > 128 or any(ord(ch) < 32 for ch in request_id):
        request_id = str(uuid.uuid4())

    client_ip = request.client.host if request.client else "unknown"
    login_request = request.url.path in {
        "/api/v1/auth/login",
        "/api/v1/auth/supabase-session",
        "/api/v1/auth/student/password-change",
    } and request.method == "POST"
    session_refresh_request = request.method == "POST" and request.url.path == "/api/v1/auth/refresh"
    public_write_request = request.method == "POST" and (
        request.url.path in {
            "/api/v1/auth/register-organization", "/api/v1/auth/register-partner", "/api/v1/auth/register-invited", "/api/v1/auth/register-applicant", "/api/v1/auth/registration/recover", "/api/v1/auth/verify-email", "/api/v1/auth/exchange-portal-code", "/api/v1/auth/password-reset/request", "/api/v1/auth/password-reset/confirm", "/api/v1/auth/mfa/challenge", "/api/v1/support/public/tickets"
        }
        or request.url.path.startswith("/api/v1/support/public/")
    )
    response = None
    is_health_probe = request.url.path in {"/health", "/ready"}
    if settings.force_https and request.url.scheme != "https" and not is_health_probe:
        response = JSONResponse({"detail": "HTTPS is required", "request_id": request_id}, status_code=400)
    elif session_refresh_request and not request.app.state.session_refresh_rate_limiter.allow(client_ip):
        response = JSONResponse(
            {"detail": "Too many session refresh attempts. Try again shortly.", "request_id": request_id},
            status_code=429, headers={"Retry-After": "60"},
        )
    elif public_write_request and not request.app.state.public_write_rate_limiter.allow(client_ip):
        response = JSONResponse(
            {"detail": "Too many public submissions. Try again later.", "request_id": request_id},
            status_code=429, headers={"Retry-After": "300"},
        )
    elif login_request and not request.app.state.login_rate_limiter.allow(client_ip):
        response = JSONResponse(
            {"detail": "Too many login attempts. Try again later.", "request_id": request_id},
            status_code=429, headers={"Retry-After": str(settings.login_rate_limit_window_seconds)},
        )
    if response is None:
        response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
        "img-src 'self' data: https:; connect-src 'self' https:; object-src 'none'; "
        "base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
    )
    if request.url.scheme == "https":
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    if request.url.path.startswith("/api/v1/"):
        response.headers["Cache-Control"] = "no-store, private"
        response.headers["Pragma"] = "no-cache"
        response.headers["Vary"] = "Authorization"
    if login_request and response.status_code < 400:
        client_ip = request.client.host if request.client else "unknown"
        request.app.state.login_rate_limiter.reset(client_ip)
    return response

@app.get("/health")
def health():
    return {"status": "ok", "service": "onecore-api"}

def _tenant_owned_model_table_names():
    """Return every loaded SQLAlchemy table carrying an organization_id."""
    from app.core.database import Base
    return {
        name for name, table in Base.metadata.tables.items()
        if "organization_id" in table.c
    }


def _verify_rls_database_boundary(connection, stage_callback=None):
    """Assume and verify the API runtime role before checking production RLS."""
    from app.core.runtime_role import apply_runtime_database_role

    # Production SQLAlchemy connections always expose a PostgreSQL dialect.
    # Lightweight unit-test doubles may not; those tests still validate the
    # returned role flags and RLS catalog below without simulating SET ROLE.
    dialect_name = getattr(getattr(connection, "dialect", None), "name", None)
    if dialect_name == "postgresql":
        assumed_role = apply_runtime_database_role(connection, stage_callback=stage_callback)
        if assumed_role != "onecore_api":
            raise RuntimeError("Production API must assume the onecore_api NOBYPASSRLS role")

    if stage_callback:
        stage_callback("runtime_role_boundary_check")
    role = connection.execute(text("""
        SELECT current_user AS role_name, r.rolsuper AS is_superuser,
               r.rolbypassrls AS bypasses_rls
        FROM pg_roles r WHERE r.rolname = current_user
    """)).mappings().one_or_none()
    if not role or role["is_superuser"] or role["bypasses_rls"]:
        raise RuntimeError("Production database role must be a non-superuser NOBYPASSRLS role")

    # In addition to the explicit critical-table list, require RLS for every
    # tenant-owned SQLAlchemy model loaded by the application. This keeps newly
    # added industry/subledger tables from silently escaping the readiness gate.
    metadata_tenant_tables = _tenant_owned_model_table_names()
    required_tables = (
        "portal_workflow_records", "support_tickets", "support_messages",
        "support_attachments", "support_ticket_verifications", "support_ticket_events",
        "support_notifications", "support_email_outbox", "workflow_notification_deliveries",
        "developer_api_keys", "developer_api_key_usages",
        "memberships", "audit_events", "mpesa_payment_intents",
        "mpesa_refund_intents", "mpesa_settlement_batches", "mpesa_settlement_lines",
        "procurement_settlements", "crm_campaign_deliveries",
        "developer_webhook_endpoints", "developer_webhook_deliveries",
        "records", "branches", "inventory_products", "inventory_stock_movements",
        "accounting_accounts", "accounting_journals", "accounting_journal_lines",
        "crm_contacts", "crm_leads", "procurement_suppliers",
        "procurement_purchase_orders", "pos_shifts", "pos_sales",
        "school_classes", "school_learners", "accounting_invoices", "sacco_members",
        "sacco_financial_transactions", "sacco_ledger_entries", "sacco_loan_products",
        "sacco_loan_applications", "sacco_loan_guarantors", "sacco_loan_collateral",
        "sacco_loan_installments", "sacco_loan_repayments",
        "sacco_loan_repayment_allocations", "sacco_loan_repayment_journal_lines",
        "status_alert_deliveries",
        # HR and payroll are tenant-owned financial records and must never be
        # served by a production API role unless FORCE ROW LEVEL SECURITY is active.
        "hr_employees", "hr_leave_requests", "hr_attendance_records", "hr_workforce_records",
        "hr_interviews", "hr_interview_panelists", "hr_interview_evaluations", "hr_interview_evaluation_scores",
        "hr_onboarding_tasks", "hr_job_offers",
        "payroll_rule_sets", "payroll_runs", "payroll_payslips",
        "payroll_accounting_mappings", "payroll_accounting_links",
        "payroll_adjustments", "payroll_payment_batches",
        "payroll_payment_batch_items", "payroll_bank_statement_lines",
        "accounting_fx_rates", "accounting_fx_postings", "accounting_fx_revaluations", "accounting_fx_settlements",
        "payroll_statutory_batches", "user_sessions", "portal_authorization_assurance",
        "subscription_plans", "organization_subscriptions", "subscription_payments", "subscription_change_requests", "organization_registration_orders", "managed_files", "managed_file_shares", "managed_file_versions",
        "platform_products", "platform_modules", "platform_global_configs", "tenant_entitlements",
        "organization_role_permissions", "membership_permission_overrides",
        # Account-global identity and MFA records are security-critical too.
        "users", "organizations", "notice_dismissals", "email_verifications",
        "portal_authorization_codes", "password_reset_tokens", "user_mfa_factors",
        "mfa_recovery_codes", "mfa_challenges", "identity_email_deliveries",
        "website_reviews", "website_review_reports",
    )
    required_tables = tuple(sorted(set(required_tables) | metadata_tenant_tables))
    if any(not re.fullmatch(r"[a-z_][a-z0-9_]*", name) for name in required_tables):
        raise RuntimeError("Invalid table identifier in RLS readiness check")
    if stage_callback:
        stage_callback("rls_catalog_check")
    catalog_query = text("""
        SELECT c.relname, c.relrowsecurity AS rls_enabled,
               c.relforcerowsecurity AS rls_forced,
               EXISTS (SELECT 1 FROM pg_policy p WHERE p.polrelid = c.oid) AS has_policy
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public' AND c.relname = ANY(:table_names)
    """).bindparams(bindparam("table_names", value=list(required_tables)))
    rows = connection.execute(catalog_query).mappings().all()
    verified = {row["relname"]: row for row in rows}
    missing = [name for name in required_tables if name not in verified]
    unsafe = [
        name for name, row in verified.items()
        if not row["rls_enabled"] or not row["rls_forced"] or not row["has_policy"]
    ]
    if missing or unsafe:
        raise RuntimeError("Critical tenant RLS schema is incomplete or unsafe")

    # Verify the exact append-only audit controls needed by pre-auth MFA flows.
    audit_insert_policy = connection.execute(text("""
        SELECT EXISTS (
            SELECT 1 FROM pg_policy p
            JOIN pg_class c ON c.oid = p.polrelid
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public' AND c.relname = 'audit_events'
              AND p.polname = 'audit_event_insert' AND p.polcmd = 'a'
        )
    """)).scalar_one()
    if not audit_insert_policy:
        raise RuntimeError("Critical audit_events INSERT RLS policy is missing")

    audit_immutability_trigger = connection.execute(text("""
        SELECT EXISTS (
            SELECT 1 FROM pg_trigger t
            JOIN pg_class c ON c.oid = t.tgrelid
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public' AND c.relname = 'audit_events'
              AND t.tgname = 'trg_audit_events_immutable'
              AND t.tgenabled IN ('O', 'A') AND NOT t.tgisinternal
        )
    """)).scalar_one()
    if not audit_immutability_trigger:
        raise RuntimeError("Critical audit_events immutability trigger is missing or disabled")

    branch_policy_gaps = [row["relname"] for row in connection.execute(text("""
        SELECT c.relname
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        JOIN pg_attribute a ON a.attrelid = c.oid
        WHERE n.nspname = 'public'
          AND c.relkind IN ('r', 'p')
          AND a.attname = 'branch_id'
          AND a.attnum > 0
          AND NOT a.attisdropped
          AND NOT EXISTS (
              SELECT 1 FROM pg_policy p
              WHERE p.polrelid = c.oid
                AND p.polname = 'onecore_branch_scope_restrictive'
                AND NOT p.polpermissive
                AND (SELECT oid FROM pg_roles WHERE rolname = 'onecore_api') = ANY(p.polroles)
                AND p.polqual IS NOT NULL
                AND p.polwithcheck IS NOT NULL
                AND pg_get_expr(p.polqual, p.polrelid) LIKE '%branch_id%'
                AND pg_get_expr(p.polqual, p.polrelid) LIKE '%app.branch_scope%'
                AND pg_get_expr(p.polwithcheck, p.polrelid) LIKE '%branch_id%'
                AND pg_get_expr(p.polwithcheck, p.polrelid) LIKE '%app.branch_scope%'
          )
        ORDER BY c.relname
    """)).all()]
    if branch_policy_gaps:
        raise RuntimeError("Branch RLS policies are missing from one or more branch-owned tables")


@app.get("/ready")
def readiness():
    from fastapi import HTTPException
    from app.core.database import engine
    stage = "database_connect"
    production = settings.app_env.strip().lower() in {"production", "prod", "staging"}
    try:
        with engine.connect() as connection:
            stage = "database_ping"
            connection.execute(text("SELECT 1"))
            if production:
                stage = "runtime_role_and_rls"
                def set_readiness_stage(value):
                    nonlocal stage
                    stage = value
                _verify_rls_database_boundary(connection, stage_callback=set_readiness_stage)
    except Exception as exc:
        logger.error(
            "Readiness check failed: stage=%s exception_type=%s production=%s runtime_role_configured=%s",
            stage,
            type(exc).__name__,
            production,
            bool(__import__("os").getenv("ONECORE_DATABASE_RUNTIME_ROLE", "").strip()),
        )
        raise HTTPException(status_code=503, detail="Service dependencies or tenant-security controls are not ready") from None
    return {"status": "ready", "service": "onecore-api"}

@app.get("/", response_class=HTMLResponse)
def public_home():
    return HTMLResponse('''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>OneCore Technologies Ltd</title><style>body{font:16px system-ui;margin:0;color:#152238;background:#f5f7fb}header,main,footer{max-width:1100px;margin:auto;padding:28px}header{display:flex;justify-content:space-between;align-items:center}a,button{color:#0757a6}.hero{padding:80px 28px;background:#10243d;color:white;border-radius:24px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:16px}.card{background:white;padding:22px;border-radius:14px}footer{text-align:center;color:#536273}</style></head><body><header><strong>ONECORE TECHNOLOGIES LTD</strong><nav><a href="/docs">Developer API</a></nav></header><main><section class="hero"><h1>One Platform. Every Organization. Anywhere.</h1><p>Powering Africa's Organizations Through Intelligent Software.</p><p>Connected business, industry and operations software on one shared platform.</p><a href="/docs" style="color:#fff">Explore API documentation →</a></section><h2>One connected ecosystem</h2><section class="grid"><div class="card"><h3>Core Platform</h3><p>Identity, tenants, permissions, billing, configuration and audit.</p></div><div class="card"><h3>Business & Industry OS</h3><p>Business, POS, School, Hospital, Finance, HR, Property and more.</p></div><div class="card"><h3>Digital Ecosystem</h3><p>Website, developer, docs, support, partners, community and files.</p></div><div class="card"><h3>Operations & Governance</h3><p>Monitoring, incidents, releases, security, continuity and compliance.</p></div></section></main><footer>Powered by OneCore Technologies Ltd</footer></body></html>''')
