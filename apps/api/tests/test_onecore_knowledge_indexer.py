import importlib.util
from pathlib import Path


def _load_indexer():
    path = Path(__file__).parents[1] / "scripts" / "index_onecore_knowledge.py"
    spec = importlib.util.spec_from_file_location("onecore_indexer", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_indexer_excludes_secret_files_and_redacts_secret_values():
    indexer = _load_indexer()
    assert not indexer._allowed(Path("/repo/.env.production"), Path("/repo"))
    text = indexer._redact('AI_API_KEY="sk_test_1234567890abcdef"')
    assert "sk_test_1234567890abcdef" not in text
    service_key = indexer._redact("SUPABASE_SERVICE_ROLE_KEY=eyJhbGciOiJIUzI1NiJ9.payload.signature")
    assert "eyJhbGciOiJIUzI1NiJ9.payload.signature" not in service_key
    bearer = indexer._redact("Authorization: Bearer abcdefghijklmnopqrstuvwxyz012345")
    assert "abcdefghijklmnopqrstuvwxyz012345" not in bearer


def test_python_chunker_extracts_named_symbols_with_line_ranges():
    indexer = _load_indexer()
    chunks = indexer._split("apps/api/app/api/sample.py", "def one():\n    return 1\n\nclass Two:\n    pass\n")
    assert [item[0] for item in chunks] == ["one", "Two"]
    assert chunks[0][1:3] == (1, 2)


def test_module_dossiers_are_marked_as_discovery_not_acceptance():
    indexer = _load_indexer()
    dossiers = indexer._module_dossiers([{
        "module": "finance", "path": "apps/api/app/api/accounting.py", "symbol": "post_journal",
        "content": '@router.post("/journal")\n__tablename__ = "journals"\ndef test_post_journal(): pass',
    }])
    assert dossiers["finance"]["routes"] == ["/journal"]
    assert dossiers["finance"]["models"] == ["journals"]
    assert dossiers["finance"]["evidence_status"] == "repository_discovery_only"

def test_indexer_assigns_distinct_public_developer_and_internal_audiences():
    indexer = _load_indexer()
    assert indexer._audience("docs/onecore-ai/WORKFLOW_MAP.md") == "platform_public"
    assert indexer._audience("apps/api/app/api/ai_routes.py") == "developer"
    assert indexer._audience("docs/onecore-ai/SECURITY_AND_PERMISSIONS.md") == "platform_internal"
