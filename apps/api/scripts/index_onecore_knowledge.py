#!/usr/bin/env python3
"""Crawl OneCore repository sources into a deterministic lexical/vector RAG index.

Run from any directory:
  python apps/api/scripts/index_onecore_knowledge.py --root . --output apps/api/app/data/onecore_knowledge_index.json
Add --embed to create vectors using an OpenAI-compatible embeddings endpoint.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

TEXT_SUFFIXES = {".md", ".mdx", ".py", ".ts", ".tsx", ".js", ".jsx", ".json", ".yaml", ".yml", ".toml", ".ini", ".sql", ".sh", ".txt"}
EXCLUDED_PARTS = {".git", ".venv", "venv", "node_modules", "__pycache__", "dist", "build", "coverage", ".next", ".turbo", "vendor", "backups", "fixtures_private", "data", "generated", "uploads", "customer_data", "logs", "tmp", "storage", ".cache"}
EXCLUDED_NAMES = {".env", ".env.local", ".env.production", ".npmrc", ".pypirc", ".netrc", "id_rsa", "id_ed25519", "credentials.json", "secrets.json", "service-account.json"}
SECRET_PATTERNS = [
    re.compile(r"(?i)(api[_-]?key|service[_-]?role[_-]?key|access[_-]?key[_-]?id|secret|password|token|private[_-]?key|signing[_-]?key|encryption[_-]?key|database[_-]?url|connection[_-]?string)\s*([=:])\s*(['\"]?)[A-Za-z0-9_./+=:-]{12,}\3"),
    re.compile(r"(?i)(authorization\s*[:=]\s*bearer\s+)[A-Za-z0-9._~+/-]{16,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S),
    re.compile(r"(?i)(postgres(?:ql)?://[^\s:'\"]+:)[^@\s:'\"]+(@)"),
]
MODULE_HINTS = {
    "finance": ("finance", "accounting", "journal", "budget", "fx", "bank"),
    "billing": ("billing", "invoice", "subscription"),
    "payments": ("payment", "mpesa", "card_terminal", "settlement"),
    "hr": ("hr", "payroll", "employee", "workforce"),
    "inventory": ("inventory", "stock", "warehouse"),
    "procurement": ("procurement", "supplier", "purchase"),
    "pos": ("pos", "point_of_sale", "restaurant_pos"),
    "school": ("school", "student", "education"),
    "hospital": ("healthcare", "hospital", "patient"),
    "pharmacy": ("pharmacy", "dispens"),
    "laboratory": ("laboratory", "lab_"),
    "sacco": ("sacco", "loan", "member_saving"),
    "property": ("property", "rent", "lease"),
    "hotel": ("hotel", "reservation", "folio"),
    "restaurant": ("restaurant", "kitchen", "menu"),
    "services": ("services", "work_order", "job_card"),
    "developer": ("developer", "webhook", "api_key"),
    "ai": ("ai_", "knowledge", "agent"),
    "identity": ("auth", "identity", "permission", "security", "tenancy"),
    "platform_admin": ("platform", "superadmin", "organization"),
}


def _commit(root: Path) -> str:
    try:
        return subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL).strip()
    except Exception:
        return os.getenv("GITHUB_SHA", "working-tree")


def _allowed(path: Path, root: Path) -> bool:
    rel = path.relative_to(root)
    if any(part in EXCLUDED_PARTS for part in rel.parts):
        return False
    if path.name in EXCLUDED_NAMES or path.name.startswith(".env"):
        return False
    if path.suffix.lower() not in TEXT_SUFFIXES or path.is_symlink():
        return False
    try:
        return path.stat().st_size <= 1_000_000
    except OSError:
        return False


def _redact(text: str) -> str:
    value = text
    for pattern in SECRET_PATTERNS:
        value = pattern.sub("[REDACTED_SECRET]", value)
    return value


def _module(path: str) -> str:
    lowered = path.lower()
    for module, hints in MODULE_HINTS.items():
        if any(hint in lowered for hint in hints):
            return module
    return "platform"


def _audience(path: str) -> str:
    lowered = path.lower()
    public_docs = {
        "docs/user_guide.md", "docs/administrator_guide.md",
        "docs/onecore-ai/readme.md", "docs/onecore-ai/module_catalogue.yaml",
        "docs/onecore-ai/workflow_map.md", "docs/onecore-ai/accounting_effects.md",
        "docs/onecore-ai/hosting_intelligence.md",
    }
    if lowered in public_docs:
        return "platform_public"
    developer_docs = {
        "docs/developer_guide.md", "docs/onecore-ai/api_and_data_contracts.md",
        "docs/onecore-ai/developer_intelligence.md",
    }
    if lowered in developer_docs:
        return "developer"
    if (lowered.startswith(("src/", "apps/web/", "apps/api/app/", "apps/api/tests/",
                            "apps/api/migrations/", "apps/api/docs/", "apps/api/scripts/",
                            "packages/", ".github/workflows/"))
            or lowered.startswith("render") or lowered in {"vercel.json", "dockerfile"}):
        return "developer"
    return "platform_internal"


def _python_chunks(source: str):
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    chunks = []
    for node in tree.body:
        start = getattr(node, "lineno", 1)
        end = getattr(node, "end_lineno", start)
        lines = source.splitlines()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            symbol = node.name
        else:
            symbol = f"module:{type(node).__name__}:{start}"
        content = "\n".join(lines[start - 1:end])
        chunks.append((symbol, start, end, content))
    return chunks


def _split(path: str, source: str):
    lines = source.splitlines()
    if path.endswith(".py"):
        chunks = _python_chunks(source)
        if chunks:
            return chunks
    if path.lower().endswith((".md", ".mdx")):
        chunks, title, start, buffer = [], Path(path).stem.replace("_", " ").title(), 1, []
        for number, line in enumerate(lines, 1):
            if line.startswith("#"):
                if buffer:
                    chunks.append((title, start, number - 1, "\n".join(buffer)))
                title = line.lstrip("# ").strip()[:180] or title
                start, buffer = number, [line]
            else:
                buffer.append(line)
            if len("\n".join(buffer)) >= 7000:
                chunks.append((title, start, number, "\n".join(buffer)))
                start, buffer = number + 1, []
        if buffer:
            chunks.append((title, start, len(lines), "\n".join(buffer)))
        return chunks
    chunks = []
    for offset in range(0, len(lines), 120):
        end = min(len(lines), offset + 120)
        chunks.append((Path(path).name, offset + 1, end, "\n".join(lines[offset:end])))
    return chunks


def _module_dossiers(chunks):
    dossiers = {}
    for chunk in chunks:
        module = chunk["module"]
        dossier = dossiers.setdefault(module, {"module": module, "sources": [], "symbols": [], "routes": [], "models": [], "migrations": [], "tests": [], "permissions": []})
        path = chunk["path"]
        if path not in dossier["sources"]:
            dossier["sources"].append(path)
        symbol = chunk.get("symbol")
        if symbol and symbol not in dossier["symbols"]:
            dossier["symbols"].append(symbol)
        text = chunk["content"]
        if path.startswith("apps/api/app/api/"):
            dossier["routes"].extend(re.findall(r"@router\.(?:get|post|put|patch|delete)\([\"']([^\"']+)", text, re.I))
        dossier["models"].extend(re.findall(r"__tablename__\s*=\s*[\"']([^\"']+)", text))
        if "/migrations/versions/" in path:
            dossier["migrations"].extend(re.findall(r"revision\s*=\s*[\"']([^\"']+)", text))
        if "/tests/" in path or "/test" in path:
            dossier["tests"].extend(re.findall(r"def\s+(test_[A-Za-z0-9_]+)", text))
        dossier["permissions"].extend(re.findall(r"(?:require_permission|has_effective_permission)\([^\n]{0,160}", text))
    for dossier in dossiers.values():
        for key in ("sources", "symbols", "routes", "models", "migrations", "tests", "permissions"):
            dossier[key] = sorted(set(dossier[key]))[:1000]
        dossier["evidence_status"] = "repository_discovery_only"
        dossier["warning"] = "Discovered symbols are not proof of complete or deployed workflows; verify handlers, policies, migrations, tests and staging evidence."
    return dossiers


def _embed_chunks(chunks):
    import httpx
    base = os.getenv("AI_BASE_URL", "").strip().rstrip("/")
    key = os.getenv("AI_API_KEY", os.getenv("OPENAI_API_KEY", "")).strip()
    model = os.getenv("ONECORE_AI_EMBEDDING_MODEL", "").strip()
    if not (base and key and model):
        raise RuntimeError("--embed requires AI_BASE_URL, AI_API_KEY and ONECORE_AI_EMBEDDING_MODEL")
    endpoint = base if base.endswith("/embeddings") else base + "/embeddings"
    for offset in range(0, len(chunks), 32):
        batch = chunks[offset:offset + 32]
        response = httpx.post(endpoint, headers={"Authorization": f"Bearer {key}"},
                              json={"model": model, "input": [x["content"][:8000] for x in batch]},
                              timeout=httpx.Timeout(60, connect=10))
        response.raise_for_status()
        vectors = response.json().get("data") or []
        if len(vectors) != len(batch):
            raise RuntimeError("Embedding provider returned an unexpected vector count")
        for chunk, item in zip(batch, vectors):
            chunk["embedding"] = item["embedding"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    parser.add_argument("--output", default="apps/api/app/data/onecore_knowledge_index.json")
    parser.add_argument("--embed", action="store_true")
    parser.add_argument("--dossiers-dir", default="")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    output = Path(args.output).resolve()
    chunks = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or not _allowed(path, root):
            continue
        rel = path.relative_to(root).as_posix()
        try:
            raw = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        safe = _redact(raw)
        for symbol, start, end, content in _split(rel, safe):
            content = content.strip()
            if not content:
                continue
            digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
            chunks.append({
                "id": hashlib.sha256(f"{rel}:{symbol}:{start}:{digest}".encode()).hexdigest()[:24],
                "path": rel, "title": symbol[:180], "symbol": symbol if rel.endswith(".py") else "",
                "start_line": start, "end_line": end, "module": _module(rel),
                "audience": _audience(rel), "content_hash": digest,
                "tags": [_module(rel), Path(rel).suffix.lstrip(".")], "content": content[:12000],
            })
    if args.embed:
        _embed_chunks(chunks)
    payload = {"version": 1, "repository": os.getenv("GITHUB_REPOSITORY", "kiiplangatemanuel-bit/onecore-digital-hub"),
               "commit": _commit(root), "generated_at": datetime.now(timezone.utc).isoformat(),
               "chunk_count": len(chunks), "dossiers": _module_dossiers(chunks), "chunks": chunks}
    output.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    if output.suffix == ".gz":
        import gzip
        with gzip.open(output, "wt", encoding="utf-8", compresslevel=9) as handle:
            handle.write(serialized)
    else:
        output.write_text(serialized, encoding="utf-8")
    if args.dossiers_dir:
        dossier_root = Path(args.dossiers_dir).resolve()
        dossier_root.mkdir(parents=True, exist_ok=True)
        for module, dossier in payload["dossiers"].items():
            sections = [f"# {module.replace('_', ' ').title()} — repository evidence dossier", "",
                        "> Generated from repository source. Discovery evidence is not proof of deployed acceptance.", "",
                        f"**Status:** {dossier['evidence_status']}", "",
                        "## API routes", *[f"- `{item}`" for item in dossier["routes"]], "",
                        "## Database tables", *[f"- `{item}`" for item in dossier["models"]], "",
                        "## Migrations", *[f"- `{item}`" for item in dossier["migrations"]], "",
                        "## Permission references", *[f"- `{item}`" for item in dossier["permissions"]], "",
                        "## Test references", *[f"- `{item}`" for item in dossier["tests"]], "",
                        "## Source files", *[f"- `{item}`" for item in dossier["sources"]], "",
                        "## Symbols", *[f"- `{item}`" for item in dossier["symbols"]], "",
                        dossier["warning"], ""]
            (dossier_root / f"{module}.md").write_text("\n".join(sections), encoding="utf-8")
    print(json.dumps({"output": str(output), "chunks": len(chunks), "modules": len(payload["dossiers"]),
                      "commit": payload["commit"], "vectors": sum(1 for x in chunks if x.get("embedding"))}))


if __name__ == "__main__":
    main()
