"""Authenticated API resolver for shared platform provider credentials."""
import httpx
from app.core.config import settings


def get_shared_provider_credentials(provider_key: str) -> dict[str, str] | None:
    base = settings.integration_worker_api_base_url.strip().rstrip("/")
    token = settings.integration_worker_token.strip()
    if not base or not token:
        return None
    if not base.startswith("https://") and settings.app_env.strip().lower() in {"production", "prod", "staging"}:
        raise RuntimeError("Integration worker API URL must use HTTPS")
    response = httpx.get(
        f"{base}/api/v1/internal/integrations/runtime/{provider_key}",
        headers={"Authorization": f"Bearer {token}"},
        timeout=10.0,
        follow_redirects=False,
        trust_env=False,
    )
    if response.status_code == 404:
        return None
    response.raise_for_status()
    result = response.json()
    if not isinstance(result, dict) or not result.get("configured"):
        return None
    credentials = result.get("credentials")
    if not isinstance(credentials, dict) or any(not isinstance(k, str) or not isinstance(v, str) for k, v in credentials.items()):
        raise RuntimeError("Shared provider credential response has an invalid shape")
    return credentials


def get_platform_shared_credentials(provider_key: str) -> dict[str, str] | None:
    """Resolve a shared provider inside the trusted API process without a worker DB role."""
    from cryptography.fernet import Fernet
    from sqlalchemy import text
    from app.core.database import SessionLocal
    from app.core.integration_registry_models import PlatformIntegrationCredential
    key = settings.platform_integration_credentials_encryption_key.strip()
    if not key:
        return None
    with SessionLocal() as db:
        db.execute(text("SELECT set_config('app.integration_worker', 'true', true)"))
        row = db.query(PlatformIntegrationCredential).filter_by(provider_key=provider_key, enabled=True).first()
        if row is None:
            return None
        try:
            value = Fernet(key.encode("ascii")).decrypt(row.encrypted_payload.encode("ascii"))
            import json
            credentials = json.loads(value.decode("utf-8"))
        except Exception as exc:
            raise RuntimeError("Shared provider credentials cannot be decrypted") from exc
        if not isinstance(credentials, dict) or any(not isinstance(k, str) or not isinstance(v, str) for k, v in credentials.items()):
            raise RuntimeError("Shared provider credentials have an invalid shape")
        return credentials
