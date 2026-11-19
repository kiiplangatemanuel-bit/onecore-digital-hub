"""Read-only retrieval over the versioned OneCore repository knowledge index."""
from __future__ import annotations

import gzip
import json
import math
import os
import re
from pathlib import Path
from typing import Any

_TOKEN_RE = re.compile(r"[a-z0-9_./:-]{2,}", re.I)
_CACHE: dict[str, Any] = {"path": None, "mtime": None, "payload": None}


def _index_path() -> Path:
    configured = os.getenv("ONECORE_AI_KNOWLEDGE_INDEX_PATH", "").strip()
    if configured:
        return Path(configured)
    return Path(__file__).resolve().parents[1] / "data" / "onecore_knowledge_index.json.gz"


def load_index() -> dict:
    path = _index_path()
    try:
        stat = path.stat()
    except OSError:
        return {"version": 1, "chunks": [], "dossiers": {}}
    if _CACHE["path"] == str(path) and _CACHE["mtime"] == stat.st_mtime and _CACHE["payload"] is not None:
        return _CACHE["payload"]
    try:
        raw = gzip.open(path, "rt", encoding="utf-8").read() if path.suffix == ".gz" else path.read_text(encoding="utf-8")
        payload = json.loads(raw)
        if payload.get("version") != 1 or not isinstance(payload.get("chunks"), list):
            return {"version": 1, "chunks": [], "dossiers": {}}
    except (OSError, ValueError, TypeError):
        return {"version": 1, "chunks": [], "dossiers": {}}
    _CACHE.update(path=str(path), mtime=stat.st_mtime, payload=payload)
    return payload


def _tokens(value: str) -> list[str]:
    return _TOKEN_RE.findall((value or "").lower())


def _cosine(left: list[float], right: list[float]) -> float:
    if not left or len(left) != len(right):
        return 0.0
    dot = sum(a * b for a, b in zip(left, right))
    norm_l = math.sqrt(sum(a * a for a in left))
    norm_r = math.sqrt(sum(b * b for b in right))
    return dot / (norm_l * norm_r) if norm_l and norm_r else 0.0


def _query_embedding(query: str, provider: dict | None) -> list[float] | None:
    model = os.getenv("ONECORE_AI_EMBEDDING_MODEL", "").strip()
    if not model or not provider:
        return None
    try:
        import httpx
        base = str(provider.get("base_url") or "").rstrip("/")
        key = str(provider.get("api_key") or "")
        if not base or not key:
            return None
        url = base if base.endswith("/embeddings") else base + "/embeddings"
        response = httpx.post(
            url,
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={"model": model, "input": query[:8000]},
            timeout=httpx.Timeout(20.0, connect=5.0),
        )
        response.raise_for_status()
        data = response.json().get("data") or []
        vector = data[0].get("embedding") if data else None
        return [float(value) for value in vector] if isinstance(vector, list) else None
    except Exception:
        return None


def retrieve_repository_knowledge(
    query: str, limit: int = 6, provider: dict | None = None,
    audience: str = "platform_public",
) -> list[dict]:
    """Return ranked source chunks; no database writes or cross-tenant lookup."""
    payload = load_index()
    chunks = payload.get("chunks") or []
    if not query.strip() or not chunks:
        return []
    query_tokens = set(_tokens(query))
    query_vector = _query_embedding(query, provider)
    ranked = []
    allowed_audiences = {audience, "platform_public"}
    if audience == "platform_internal":
        allowed_audiences.add("developer")
    for chunk in chunks:
        if chunk.get("audience", "platform_internal") not in allowed_audiences:
            continue
        title = str(chunk.get("title") or "")
        path = str(chunk.get("path") or "")
        content = str(chunk.get("content") or "")
        tags = " ".join(chunk.get("tags") or [])
        tokens = _tokens(title + " " + path + " " + tags + " " + content)
        if not tokens:
            continue
        token_counts: dict[str, int] = {}
        for token in tokens:
            token_counts[token] = token_counts.get(token, 0) + 1
        lexical = sum(min(token_counts.get(term, 0), 4) for term in query_tokens)
        lexical += 3 * sum(1 for term in query_tokens if term in title.lower())
        lexical += 2 * sum(1 for term in query_tokens if term in path.lower())
        vector = chunk.get("embedding")
        semantic = _cosine(query_vector, vector) if query_vector and isinstance(vector, list) else 0.0
        score = lexical + semantic * 8.0
        if score:
            ranked.append((score, chunk))
    ranked.sort(key=lambda item: (item[0], item[1].get("path", ""), item[1].get("start_line", 0)), reverse=True)
    results = []
    for score, chunk in ranked[:max(1, min(limit, 20))]:
        results.append({
            "title": str(chunk.get("title") or chunk.get("path") or "Repository source")[:180],
            "path": str(chunk.get("path") or ""),
            "symbol": str(chunk.get("symbol") or ""),
            "start_line": int(chunk.get("start_line") or 1),
            "end_line": int(chunk.get("end_line") or 1),
            "commit": str(payload.get("commit") or "unknown"),
            "score": round(score, 4),
            "content": str(chunk.get("content") or "")[:6000],
            "citation": f"{chunk.get('path', '')}:{chunk.get('start_line', 1)}-{chunk.get('end_line', 1)}",
        })
    return results
