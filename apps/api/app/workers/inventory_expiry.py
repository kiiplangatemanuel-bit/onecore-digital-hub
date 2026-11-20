"""Render cron entrypoint for tenant-scoped inventory expiry automation.

The scheduler logs in as a dedicated organization service account for each run,
then calls the authenticated API. It never connects directly to the database.
"""
import json
import os
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def _required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"Required environment variable {name} is not configured")
    return value


def _request(url: str, data: bytes, headers: dict[str, str]) -> dict:
    request = Request(url, data=data, headers=headers, method="POST")
    try:
        with urlopen(request, timeout=45) as response:
            payload = response.read(1_000_000)
            return json.loads(payload.decode("utf-8")) if payload else {}
    except HTTPError as exc:
        detail = exc.read(4000).decode("utf-8", errors="replace")
        raise RuntimeError(f"Inventory expiry API returned HTTP {exc.code}: {detail}") from exc
    except URLError as exc:
        raise RuntimeError(f"Inventory expiry API connection failed: {exc.reason}") from exc


def main() -> int:
    base_url = _required("INVENTORY_EXPIRY_API_URL").rstrip("/")
    if not base_url.startswith("https://"):
        raise RuntimeError("INVENTORY_EXPIRY_API_URL must use HTTPS")
    organization_ids = [item.strip() for item in _required("INVENTORY_EXPIRY_ORGANIZATION_IDS").split(",") if item.strip()]
    if not organization_ids or any(not item.isdigit() or int(item) <= 0 for item in organization_ids):
        raise RuntimeError("INVENTORY_EXPIRY_ORGANIZATION_IDS must be a comma-separated list of positive organization IDs")
    email = _required("INVENTORY_EXPIRY_LOGIN_EMAIL")
    password = _required("INVENTORY_EXPIRY_LOGIN_PASSWORD")
    job_token = _required("INVENTORY_EXPIRY_JOB_TOKEN")
    login = _request(
        f"{base_url}/api/v1/auth/login",
        urlencode({"username": email, "password": password}).encode("utf-8"),
        {"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
    )
    access_token = str(login.get("access_token") or "").strip()
    if not access_token:
        raise RuntimeError("OneCore login did not return an access token")
    results = []
    failures = []
    for organization_id in organization_ids:
        try:
            result = _request(
                f"{base_url}/api/v1/inventory/jobs/expire",
                b"{}",
                {
                    "Authorization": f"Bearer {access_token}",
                    "X-Organization-ID": organization_id,
                    "X-OneCore-Job-Token": job_token,
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
            )
            results.append({"organization_id": organization_id, **result})
        except Exception as exc:
            failures.append({"organization_id": organization_id, "error": str(exc)})
    # Deliberately omit credentials and tokens from logs.
    print(json.dumps({"results": results, "failures": failures}, sort_keys=True))
    return 1 if failures else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Inventory expiry run failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
