import ipaddress
import os
import re
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import AliasChoices, Field, ValidationError, model_validator

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    app_name: str = "OneCore Solutions Ltd"
    app_env: str = "development"
    debug: bool = False
    secret_key: str = Field(default="unsafe-development-key-change-me")
    access_token_expire_minutes: int = Field(default=30, ge=5, le=60)
    refresh_token_expire_days: int = Field(default=7, ge=1, le=30)
    trusted_hosts: str = "*"
    force_https: bool = False
    login_rate_limit_attempts: int = Field(default=5, ge=1, le=30)
    login_rate_limit_window_seconds: int = Field(default=60, ge=10, le=3600)
    redis_url: str = ""  # Optional shared rate-limit store; ingress/WAF remains required in production.
    database_url: str = "sqlite:///./onecore.db"
    alembic_database_url: str = ""
    webhook_worker_database_url: str = ""
    # Legacy compatibility fallback; explicit DATABASE_URL/ALEMBIC_DATABASE_URL win.
    supabase_db_url: str = ""
    supabase_url: str = ""
    supabase_anon_key: str = ""
    database_pool_size: int = Field(default=5, ge=1, le=30)
    database_max_overflow: int = Field(default=5, ge=0, le=50)
    database_pool_recycle_seconds: int = Field(default=1800, ge=60, le=86400)
    cors_origins: str = "http://localhost:3000,http://localhost:8000"
    portal_redirect_origins: str = ""
    # Optional designated Root Superadmin email repaired at startup; must be configured explicitly via environment.
    root_superadmin_email: str = ""
    bootstrap_admin_email: str = ""
    bootstrap_admin_password: str = ""
    require_tracked_sessions: bool = False

    integration_credentials_encryption_key: str = ""  # 32-byte hex AES-256 key for tenant provider secrets.
    platform_integration_credentials_encryption_key: str = ""  # Dedicated Fernet key for platform-owned shared provider credentials.
    integration_mpesa_enabled: bool = False
    mpesa_base_url: str = ""
    # Production Daraja calls stay blocked until sandbox/UAT and business go-live approval.
    mpesa_allow_live_transactions: bool = False
    mpesa_consumer_key: str = ""
    mpesa_consumer_secret: str = ""
    mpesa_shortcode: str = ""
    mpesa_till_number: str = ""
    mpesa_passkey: str = ""
    mpesa_transaction_type: str = "CustomerPayBillOnline"
    mpesa_callback_url: str = ""
    mpesa_initiator_name: str = ""
    mpesa_security_credential: str = ""
    mpesa_b2c_result_url: str = ""
    mpesa_b2c_timeout_url: str = ""
    # Dedicated callbacks for additional Daraja products; routes are enabled as each workflow ships.
    mpesa_c2b_validation_url: str = ""
    mpesa_c2b_confirmation_url: str = ""
    mpesa_b2b_result_url: str = ""
    mpesa_b2b_timeout_url: str = ""
    mpesa_transaction_status_result_url: str = ""
    mpesa_transaction_status_timeout_url: str = ""
    mpesa_account_balance_result_url: str = ""
    mpesa_account_balance_timeout_url: str = ""
    mpesa_reversal_result_url: str = ""
    mpesa_reversal_timeout_url: str = ""
    mpesa_bill_manager_callback_url: str = ""

    integration_etims_enabled: bool = False
    etims_base_url: str = ""
    etims_client_id: str = ""
    etims_client_secret: str = ""
    etims_device_serial: str = ""
    etims_encryption_key: str = ""
    etims_environment: str = "sandbox"
    etims_allow_production: bool = False

    integration_sha_enabled: bool = False
    sha_base_url: str = ""
    sha_client_id: str = ""
    sha_client_secret: str = ""
    sha_facility_code: str = ""

    integration_bank_enabled: bool = False
    bank_base_url: str = ""
    bank_client_id: str = ""
    bank_client_secret: str = ""

    integration_email_enabled: bool = False
    resend_api_key: str = ""
    resend_webhook_secret: str = ""
    email_host: str = ""
    email_port: int = 587
    email_username: str = ""
    email_password: str = ""
    email_from: str = ""
    email_use_starttls: bool = True
    public_site_url: str = ""

    integration_sms_enabled: bool = False
    sms_provider: str = "generic_rest"
    sms_base_url: str = ""
    sms_api_key: str = ""
    sms_sender_id: str = ""

    integration_whatsapp_enabled: bool = False
    whatsapp_base_url: str = ""
    whatsapp_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_webhook_verify_token: str = ""
    whatsapp_app_secret: str = ""
    workflow_notification_callback_base_url: str = ""

    crm_public_base_url: str = ""
    crm_delivery_callback_secret: str = ""
    healthcare_phi_encryption_key: str = ""
    mfa_encryption_key: str = ""
    document_signing_encryption_key: str = ""  # Dedicated Fernet key protecting the CEO Ed25519 private key at rest.
    integration_worker_token: str = ""
    integration_worker_api_base_url: str = ""

    integration_ai_enabled: bool = False
    ai_provider: str = Field(default="openai", validation_alias=AliasChoices("AI_PROVIDER", "ONECORE_AI_PROVIDER"))
    ai_base_url: str = ""
    # Accept the provider conventional secret name without exposing it to clients.
    ai_api_key: str = Field(default="", validation_alias=AliasChoices("AI_API_KEY", "OPENAI_API_KEY"))
    ai_model: str = ""
    integration_ai_voice_enabled: bool = False
    ai_stt_model: str = ""
    ai_tts_model: str = ""
    ai_tts_voice: str = "alloy"
    ai_tts_voice_sw: str = ""
    ai_voice_max_upload_bytes: int = Field(default=10485760, ge=1048576, le=26214400)
    integration_ai_fallback_enabled: bool = False
    ai_fallback_base_url: str = ""
    ai_fallback_api_key: str = ""
    ai_fallback_model: str = ""
    integration_ai_tertiary_enabled: bool = False
    ai_tertiary_base_url: str = ""
    ai_tertiary_api_key: str = ""
    ai_tertiary_model: str = ""

    integration_object_storage_enabled: bool = False
    s3_endpoint_url: str = ""
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""
    s3_bucket: str = ""
    s3_region: str = ""
    support_sla_first_response_minutes: int = Field(default=240, ge=5, le=10080)
    support_sla_resolution_minutes: int = Field(default=2880, ge=30, le=43200)
    support_sla_warning_minutes: int = Field(default=30, ge=5, le=240)
    support_sla_use_business_hours: bool = True
    support_sla_timezone: str = "Africa/Nairobi"
    support_sla_business_start_hour: int = Field(default=8, ge=0, le=22)
    support_sla_business_end_hour: int = Field(default=17, ge=1, le=23)
    support_sla_holidays: str = ""
    support_reopen_window_days: int = Field(default=7, ge=1, le=90)
    support_attachment_scanning_enabled: bool = False
    clamav_host: str = ""
    clamav_port: int = Field(default=3310, ge=1, le=65535)
    clamav_timeout_seconds: int = Field(default=30, ge=5, le=120)
    inventory_expiry_job_token: str = ""  # Required by the authenticated per-tenant scheduled expiry endpoint.
    status_alert_worker_database_url: str = ""
    identity_email_encryption_key: str = ""
    identity_email_worker_database_url: str = ""
    sacco_kyc_encryption_key: str = ""
    sacco_kyc_hmac_key: str = ""


    @property
    def database_connection_url(self) -> str:
        """Application ORM URL: explicit DATABASE_URL, then legacy Supabase fallback."""
        database_url = self.database_url.strip()
        if database_url and database_url != "sqlite:///./onecore.db":
            return database_url
        return (self.supabase_db_url or database_url).strip()

    @property
    def alembic_connection_url(self) -> str:
        """Migration URL: explicit ALEMBIC_DATABASE_URL, then compatibility fallbacks."""
        return (
            self.alembic_database_url.strip()
            or self.database_connection_url
            or self.supabase_db_url.strip()
        )

    @property
    def is_production_like(self) -> bool:
        return self.app_env.strip().lower() in {"production", "prod", "staging"}

    @model_validator(mode="after")
    def validate_production_security(self):
        environment = self.app_env.strip().lower()
        production = environment in {"production", "prod"}
        production_like = production or environment == "staging"
        # Render is a production hosting environment for this API. Failing fast
        # prevents the development default from silently disabling the RLS role
        # switch and production security validation when APP_ENV is omitted.
        render_hosted = os.getenv("RENDER", "").strip().lower() == "true"
        if render_hosted and not production_like:
            raise ValueError("APP_ENV must be production or staging on Render deployments")
        if production_like:
            if self.debug:
                raise ValueError("DEBUG must be false in production")
            if self.secret_key == "unsafe-development-key-change-me" or len(self.secret_key) < 32:
                raise ValueError("SECRET_KEY must be a unique random value of at least 32 characters in production")
            # The email-only worker never reads or encrypts MFA factors. Keep
            # the MFA key exclusive to API processes instead of copying it to
            # a background service that has no need for it.
            worker_process = os.getenv("ONECORE_PROCESS_ROLE", "").strip().lower() == "identity_email_worker"
            if not worker_process:
                from cryptography.fernet import Fernet
                try:
                    Fernet(self.mfa_encryption_key.strip().encode("ascii"))
                except (ValueError, UnicodeEncodeError) as exc:
                    raise ValueError("MFA_ENCRYPTION_KEY must be a valid Fernet key in production") from exc
            # Validate both effective connections to prevent ORM/migration drift.
            from sqlalchemy.engine import make_url
            for setting_name, connection_value in (
                ("DATABASE_URL", self.database_connection_url),
                ("ALEMBIC_DATABASE_URL", self.alembic_connection_url),
            ):
                try:
                    database = make_url(connection_value)
                except Exception as exc:
                    raise ValueError(f"{setting_name} must be a valid SQLAlchemy URL") from exc
                if database.get_backend_name() != "postgresql":
                    raise ValueError(f"{setting_name} must use PostgreSQL in production or staging")
                host = (database.host or "").lower()
                is_supabase_host = host.endswith(".supabase.co") or host.endswith(".pooler.supabase.com")
                # Render staging/production may use an isolated Render-managed
                # PostgreSQL instance. Keep Supabase host validation everywhere
                # else; never silently accept arbitrary external DB hosts.
                is_render_postgres_host = (
                    host.endswith(".render.com")
                    or host.endswith(".internal")
                    # Render internal PostgreSQL hosts may use the database
                    # resource hostname directly (for example dpg-<id>-a).
                    or re.fullmatch(r"dpg-[a-z0-9]+(?:-[a-z0-9]+)?", host) is not None
                )
                if not is_supabase_host and not (render_hosted and is_render_postgres_host):
                    raise ValueError(
                        f"{setting_name} host must belong to Supabase or a Render-managed PostgreSQL hostname"
                    )
                if host.endswith(".pooler.supabase.com"):
                    username = (database.username or "").strip()
                    if "." not in username or not username.rsplit(".", 1)[-1]:
                        raise ValueError(f"{setting_name} using the shared pooler requires a project-qualified username such as postgres.<project-ref>")
            database_urls = [make_url(value) for value in (self.database_connection_url, self.alembic_connection_url)]
            if (database_urls[0].host or "").lower() != (database_urls[1].host or "").lower() or database_urls[0].database != database_urls[1].database:
                raise ValueError("DATABASE_URL and ALEMBIC_DATABASE_URL must target the same PostgreSQL database")
            if self.integration_sms_enabled:
                sms_provider = self.sms_provider.strip().lower()
                if sms_provider not in {"twilio", "generic_rest"}:
                    raise ValueError("SMS_PROVIDER must be twilio or generic_rest")
                if not (self.sms_base_url.startswith("https://") and self.sms_api_key.strip()
                        and self.sms_sender_id.strip() and self.workflow_notification_callback_base_url.startswith("https://")
                        and self.identity_email_encryption_key.strip()):
                    raise ValueError("Enabled SMS delivery requires HTTPS endpoint, API key, sender ID, callback URL and outbox encryption key")
                if sms_provider == "twilio":
                    if ":" not in self.sms_api_key:
                        raise ValueError("Twilio SMS_API_KEY must contain ACCOUNT_SID:AUTH_TOKEN")
                    account_sid, auth_token = self.sms_api_key.split(":", 1)
                    if (
                        not auth_token.strip()
                        or not self.sms_base_url.startswith("https://api.twilio.com/2010-04-01/Accounts/")
                        or f"/Accounts/{account_sid}/Messages.json" not in self.sms_base_url
                    ):
                        raise ValueError("Twilio SMS endpoint must be the HTTPS Messages endpoint for the configured account SID")
            if self.integration_whatsapp_enabled:
                if not (self.whatsapp_base_url.startswith("https://graph.facebook.com/") and self.whatsapp_token.strip()
                        and self.whatsapp_phone_number_id.strip()
                        and self.whatsapp_webhook_verify_token.strip()
                        and self.whatsapp_app_secret.strip()
                        and self.workflow_notification_callback_base_url.startswith("https://")
                        and self.identity_email_encryption_key.strip()):
                    raise ValueError("Enabled WhatsApp delivery requires HTTPS Graph API base, token, phone number ID, callback URL and outbox encryption key")
            origins = [item.strip() for item in self.cors_origins.split(",") if item.strip()]
            if not origins or "*" in origins or any(not origin.startswith("https://") for origin in origins):
                raise ValueError("CORS_ORIGINS must contain explicit HTTPS origins in production")
            hosts = [item.strip() for item in self.trusted_hosts.split(",") if item.strip()]
            if not hosts or "*" in hosts:
                raise ValueError("TRUSTED_HOSTS must contain explicit hostnames in production")
            if not self.force_https:
                raise ValueError("FORCE_HTTPS must be enabled in production")
            redirect_origins = [item.strip() for item in self.portal_redirect_origins.split(",") if item.strip()]
            if not redirect_origins or any(not item.startswith("https://") for item in redirect_origins):
                raise ValueError("PORTAL_REDIRECT_ORIGINS must contain the exact HTTPS origins of the independently deployed portals")
        if production_like and self.integration_object_storage_enabled and not self.support_attachment_scanning_enabled:
            raise ValueError("SUPPORT_ATTACHMENT_SCANNING_ENABLED must be true when production Support object storage is enabled")
        if self.support_attachment_scanning_enabled:
            scanner_host = self.clamav_host.strip().lower().rstrip(".")
            if not scanner_host:
                raise ValueError("CLAMAV_HOST is required when Support attachment scanning is enabled")
            try:
                scanner_ip = ipaddress.ip_address(scanner_host.strip("[]"))
                if not scanner_ip.is_private:
                    raise ValueError("CLAMAV_HOST must resolve to a private network address")
            except ValueError as exc:
                if "must resolve" in str(exc):
                    raise
                if "." in scanner_host and not scanner_host.endswith((".internal", ".local", ".svc", ".cluster.local")):
                    raise ValueError("CLAMAV_HOST must be a private IP or internal-only DNS hostname") from exc
        if bool(self.supabase_url.strip()) != bool(self.supabase_anon_key.strip()):
            raise ValueError("SUPABASE_URL and SUPABASE_ANON_KEY must be configured together")
        if self.supabase_url and not self.supabase_url.strip().startswith("https://"):
            raise ValueError("SUPABASE_URL must use HTTPS")
        if bool(self.bootstrap_admin_email) != bool(self.bootstrap_admin_password):
            raise ValueError("BOOTSTRAP_ADMIN_EMAIL and BOOTSTRAP_ADMIN_PASSWORD must be configured together")
        if self.bootstrap_admin_password and len(self.bootstrap_admin_password) < 14:
            raise ValueError("BOOTSTRAP_ADMIN_PASSWORD must contain at least 14 characters")
        if self.etims_environment not in {"sandbox", "production"}:
            raise ValueError("ETIMS_ENVIRONMENT must be sandbox or production")
        return self

# Pydantic's default ValidationError string includes the raw input value for each
# failed field. Deployment settings contain passwords, signing keys and provider
# credentials, so never let the default exception representation reach logs.
try:
    settings = Settings()
except ValidationError as exc:
    safe_errors = exc.errors(include_input=False, include_context=False)
    # Validator messages are developer-controlled but may interpolate rejected
    # values. Report schema field names only; never forward arbitrary error text.
    known_fields = {name.upper() for name in Settings.model_fields}
    fields = set()
    for item in safe_errors:
        location = tuple(str(part).upper() for part in item.get("loc", ()))
        if location:
            fields.update(part for part in location if part in known_fields)
        else:
            # Model-level validators have an empty location. Extract only known
            # setting identifiers from their developer-authored message; never
            # include the message itself or any rejected input/context values.
            message = str(item.get("msg", ""))
            mentioned = {
                name for name in known_fields
                if re.search(rf"\b{re.escape(name)}\b", message, re.IGNORECASE)
            }
            fields.update(mentioned or {"configuration"})
    field_summary = ", ".join(sorted(fields)) if fields else "configuration"
    raise RuntimeError(
        f"Invalid OneCore configuration for fields: {field_summary}. Secret values are redacted."
    ) from None
