import json
from pathlib import Path

from app.services import onecore_knowledge as knowledge


def test_repository_retrieval_returns_source_citations(tmp_path, monkeypatch):
    index = tmp_path / "index.json"
    index.write_text(json.dumps({
        "version": 1, "commit": "abc123", "chunks": [{
            "title": "Payroll approval", "path": "apps/api/app/api/hr_payroll.py",
            "symbol": "approve_payroll", "start_line": 20, "end_line": 42,
            "audience": "platform_internal", "content": "Payroll approval requires HR permission and maker checker.",
            "tags": ["payroll", "hr"], "embedding": [],
        }]
    }), encoding="utf-8")
    monkeypatch.setenv("ONECORE_AI_KNOWLEDGE_INDEX_PATH", str(index))
    knowledge._CACHE.update(mtime=None, payload=None)
    result = knowledge.retrieve_repository_knowledge("payroll approval", audience="platform_internal")
    assert result[0]["citation"] == "apps/api/app/api/hr_payroll.py:20-42"
    assert result[0]["commit"] == "abc123"


def test_repository_retrieval_does_not_return_internal_sources_to_public_audience(tmp_path, monkeypatch):
    index = tmp_path / "index.json"
    index.write_text(json.dumps({
        "version": 1, "commit": "abc123", "chunks": [{
            "title": "Internal deployment secret guide", "path": "apps/api/docs/internal.md",
            "start_line": 1, "end_line": 4, "audience": "platform_internal",
            "content": "private deployment architecture", "tags": [],
        }]
    }), encoding="utf-8")
    monkeypatch.setenv("ONECORE_AI_KNOWLEDGE_INDEX_PATH", str(index))
    knowledge._CACHE.update(mtime=None, payload=None)
    assert knowledge.retrieve_repository_knowledge("deployment architecture", audience="platform_public") == []


def test_repository_retrieval_uses_lexical_match_when_embeddings_are_unavailable(tmp_path, monkeypatch):
    index = tmp_path / "index.json"
    index.write_text(json.dumps({
        "version": 1, "commit": "abc123", "chunks": [
            {"title": "Domain DNS verification", "path": "docs/HOSTING.md", "start_line": 1,
             "end_line": 9, "audience": "platform_public", "content": "Verify DNS TXT and SSL certificate."},
            {"title": "Payroll calculation", "path": "docs/PAYROLL.md", "start_line": 1,
             "end_line": 8, "audience": "platform_public", "content": "Calculate approved employee payroll."},
        ]
    }), encoding="utf-8")
    monkeypatch.setenv("ONECORE_AI_KNOWLEDGE_INDEX_PATH", str(index))
    monkeypatch.delenv("ONECORE_AI_EMBEDDING_MODEL", raising=False)
    knowledge._CACHE.update(mtime=None, payload=None)
    result = knowledge.retrieve_repository_knowledge("DNS SSL certificate", audience="platform_public")
    assert result and "HOSTING" in result[0]["path"]

def test_repository_retrieval_uses_semantic_vector_similarity_when_available(tmp_path, monkeypatch):
    index = tmp_path / "index.json"
    index.write_text(json.dumps({
        "version": 1, "commit": "abc123", "chunks": [
            {"title": "OneCore API auth", "path": "apps/api/auth.py", "start_line": 1,
             "end_line": 10, "audience": "platform_public", "content": "authentication",
             "embedding": [1.0, 0.0]},
            {"title": "DNS hosting", "path": "docs/dns.md", "start_line": 1,
             "end_line": 10, "audience": "platform_public", "content": "domain",
             "embedding": [0.0, 1.0]},
        ]
    }), encoding="utf-8")
    monkeypatch.setenv("ONECORE_AI_KNOWLEDGE_INDEX_PATH", str(index))
    monkeypatch.setattr(knowledge, "_query_embedding", lambda query, provider: [0.0, 1.0])
    knowledge._CACHE.update(path=None, mtime=None, payload=None)
    result = knowledge.retrieve_repository_knowledge("unmatched", audience="platform_public")
    assert result[0]["path"] == "docs/dns.md"

def test_developer_audience_can_access_code_but_public_audience_cannot(tmp_path, monkeypatch):
    index = tmp_path / "index.json"
    index.write_text(json.dumps({
        "version": 1, "commit": "abc123", "chunks": [{
            "title": "API route", "path": "apps/api/app/api/routes.py",
            "start_line": 10, "end_line": 20, "audience": "developer",
            "content": "FastAPI route registration and permissions",
        }]
    }), encoding="utf-8")
    monkeypatch.setenv("ONECORE_AI_KNOWLEDGE_INDEX_PATH", str(index))
    knowledge._CACHE.update(path=None, mtime=None, payload=None)
    assert knowledge.retrieve_repository_knowledge("FastAPI route", audience="platform_public") == []
    assert knowledge.retrieve_repository_knowledge("FastAPI route", audience="developer")
    assert knowledge.retrieve_repository_knowledge("FastAPI route", audience="platform_internal")
