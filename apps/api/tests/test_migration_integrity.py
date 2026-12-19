"""Structural integrity checks for every OneCore Alembic migration."""
import ast
import importlib.util
import sys
from pathlib import Path

import pytest

API_ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS_DIR = API_ROOT / "migrations" / "versions"
EXPECTED_HEAD = "0162_staff_solution_groups"


def _migration_paths():
    paths = sorted(MIGRATIONS_DIR.glob("*.py"))
    assert paths, f"No Alembic migrations found in {MIGRATIONS_DIR}"
    return paths


def _top_level_literal(tree, name, path):
    for statement in tree.body:
        if isinstance(statement, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == name
            for target in statement.targets
        ):
            return ast.literal_eval(statement.value)
        if (
            isinstance(statement, ast.AnnAssign)
            and isinstance(statement.target, ast.Name)
            and statement.target.id == name
        ):
            return ast.literal_eval(statement.value)
    raise AssertionError(f"{path}: missing literal {name} assignment")


def _revision_refs(value, path, field):
    if value is None:
        return ()
    if isinstance(value, str):
        return (value,)
    if isinstance(value, (tuple, list)) and all(
        isinstance(item, str) for item in value
    ):
        return tuple(value)
    raise AssertionError(
        f"{path}: {field} must be None, a revision string, or a tuple/list "
        f"of revision strings; got {value!r}"
    )


def test_every_migration_compiles_as_python():
    for path in _migration_paths():
        source = path.read_text(encoding="utf-8")
        compile(source, str(path), "exec")


def test_every_migration_imports_and_exposes_alembic_operations(monkeypatch):
    monkeypatch.syspath_prepend(str(API_ROOT))
    for index, path in enumerate(_migration_paths()):
        module_name = f"_onecore_alembic_migration_{index}_{path.stem}"
        spec = importlib.util.spec_from_file_location(module_name, path)
        assert spec is not None and spec.loader is not None, path
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        try:
            spec.loader.exec_module(module)
        finally:
            sys.modules.pop(module_name, None)

        assert isinstance(getattr(module, "revision", None), str), path
        assert hasattr(module, "down_revision"), path
        assert callable(getattr(module, "upgrade", None)), path
        assert callable(getattr(module, "downgrade", None)), path


def test_revision_ids_dependencies_heads_and_cycles_are_valid():
    migrations = {}
    graph = {}

    for path in _migration_paths():
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path))
        revision = _top_level_literal(tree, "revision", path)
        assert isinstance(revision, str) and revision, (
            f"{path}: revision must be a non-empty string"
        )
        assert len(revision) <= 32, (
            f"{path}: revision exceeds Alembic's default version_num column length"
        )

        down_revision = _revision_refs(
            _top_level_literal(tree, "down_revision", path), path, "down_revision"
        )
        try:
            depends_value = _top_level_literal(tree, "depends_on", path)
        except AssertionError:
            depends_value = None
        depends_on = _revision_refs(depends_value, path, "depends_on")

        functions = {
            node.name for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }
        assert "upgrade" in functions, f"{path}: missing upgrade()"
        assert "downgrade" in functions, f"{path}: missing downgrade()"

        migrations.setdefault(revision, []).append(path)
        graph[revision] = tuple(dict.fromkeys((*down_revision, *depends_on)))

    duplicates = {
        revision: paths
        for revision, paths in migrations.items()
        if len(paths) > 1
    }
    assert not duplicates, f"Duplicate Alembic revision IDs: {duplicates}"

    known_revisions = set(migrations)
    missing = {
        revision: [parent for parent in parents if parent not in known_revisions]
        for revision, parents in graph.items()
        if any(parent not in known_revisions for parent in parents)
    }
    assert not missing, f"Missing Alembic dependency references: {missing}"

    referenced = {parent for parents in graph.values() for parent in parents}
    heads = known_revisions - referenced
    assert heads == {EXPECTED_HEAD}, (
        f"Expected exactly one Alembic head {EXPECTED_HEAD!r}; "
        f"found {sorted(heads)}"
    )

    state = {}

    def visit(revision):
        marker = state.get(revision, 0)
        assert marker != 1, f"Alembic migration dependency cycle includes {revision}"
        if marker == 2:
            return
        state[revision] = 1
        for parent in graph[revision]:
            visit(parent)
        state[revision] = 2

    for revision in sorted(known_revisions):
        visit(revision)
