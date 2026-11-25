#!/usr/bin/env python3
"""Fast, deterministic retrieval/citation regression checks for the built index."""
from __future__ import annotations

import json
import os
from pathlib import Path

from app.services.onecore_knowledge import retrieve_repository_knowledge

CASES = [
    ("API router registration", "include_router FastAPI api routes", ("apps/api/app/main.py",)),
    ("API-owned AI execution", "approved AI jobs processed inside FastAPI without standalone worker", ("apps/api/app/main.py", "ai_platform_routes.py", "AI_AGENT_WORKER.md")),
    ("Tenant isolation", "RLS organization tenant isolation permissions", ("tenancy", "authorization", "SECURITY")),
    ("Payroll", "payroll payslip employee statutory payroll", ("payroll", "hr_payroll")),
    ("Finance", "journal posting accounting reconciliation", ("accounting", "finance")),
    ("Hosting", "Render Vercel DNS SSL deployment domain", ("render", "vercel", "HOSTING")),
]


def main():
    results = []
    for name, query, expected in CASES:
        hits = retrieve_repository_knowledge(query, limit=10, audience="platform_internal")
        paths = [item["path"] for item in hits]
        matched = any(any(token.lower() in path.lower() for token in expected) for path in paths)
        results.append({"case": name, "passed": matched, "citations": [x["citation"] for x in hits[:3]]})
    report = {"passed": sum(x["passed"] for x in results), "total": len(results), "cases": results}
    print(json.dumps(report, indent=2))
    if report["passed"] != report["total"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
