from pathlib import Path
from datetime import datetime
import shutil

repo_path = Path("app/repositories/knowledge_repository.py")
manager_path = Path("app/adaptive_retrieval/manager.py")
repo_tests_path = Path("tests/unit/security/test_knowledge_document_owner_isolation.py")
retrieval_tests_path = Path("tests/unit/security/test_context_scoped_retrieval.py")

timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
backup = Path("security_patch_backups") / f"retrieval_regression_{timestamp}"
backup.mkdir(parents=True, exist_ok=False)

for path in (repo_path, manager_path, repo_tests_path):
    shutil.copy2(path, backup / path.name)

print(f"Backup created: {backup}")

# Fix tokenizer escaping.
repo = repo_path.read_text(encoding="utf-8")
old_regex = r'r"[\\w-]{2,}"'
new_regex = r'r"[\w-]{2,}"'

if old_regex in repo:
    repo = repo.replace(old_regex, new_regex, 1)
elif new_regex not in repo:
    raise RuntimeError("Could not locate lexical tokenizer expression.")

repo_path.write_text(repo, encoding="utf-8", newline="")

# Fix context newline escaping.
manager = manager_path.read_text(encoding="utf-8")
old_join = r'context_text = "\\n\\n".join('
new_join = r'context_text = "\n\n".join('

if old_join in manager:
    manager = manager.replace(old_join, new_join, 1)
elif new_join not in manager:
    raise RuntimeError("Could not locate retrieval context join expression.")

manager_path.write_text(manager, encoding="utf-8", newline="")

# Add repository regression tests.
repo_tests = repo_tests_path.read_text(encoding="utf-8")

if "test_search_accessible_chunks_scopes_owner_and_public" not in repo_tests:
    repo_tests += '''

@pytest.mark.asyncio
async def test_search_accessible_chunks_scopes_owner_and_public(db):
    repository = KnowledgeRepository(db)
    db.execute.return_value.all.return_value = []

    results = await repository.search_accessible_chunks(
        user_id=42,
        query="transformer attention research",
        top_k=7,
    )

    assert results == []

    statement = db.execute.await_args.args[0]
    sql = compiled_sql(statement)

    assert "JOIN knowledge_documents" in sql
    assert "knowledge_documents.owner_user_id = 42" in sql
    assert "knowledge_documents.visibility = 'public'" in sql
    assert "knowledge_chunks.text ILIKE" in sql
    assert "lexical_score" in sql
    assert "LIMIT 7" in sql


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "user_id,query,top_k",
    [
        (None, "attention", 5),
        (True, "attention", 5),
        (0, "attention", 5),
        (42, "", 5),
        (42, "   ", 5),
        (42, "attention", 0),
        (42, "attention", 51),
        (42, "attention", True),
    ],
)
async def test_search_accessible_chunks_rejects_invalid_inputs(
    db, user_id, query, top_k
):
    repository = KnowledgeRepository(db)

    with pytest.raises(ValueError):
        await repository.search_accessible_chunks(
            user_id=user_id,
            query=query,
            top_k=top_k,
        )

    db.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_search_accessible_chunks_returns_empty_for_no_search_terms(db):
    repository = KnowledgeRepository(db)

    results = await repository.search_accessible_chunks(
        user_id=42,
        query="a I",
        top_k=5,
    )

    assert results == []
    db.execute.assert_not_awaited()
'''

repo_tests_path.write_text(repo_tests, encoding="utf-8", newline="")

# Add context-scoped retrieval tests.
retrieval_tests = r'''from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

import app.adaptive_retrieval.manager as retrieval_module
from app.adaptive_retrieval.manager import AdaptiveRetrievalManager


class FakeAsyncSessionContext:
    def __init__(self, session):
        self.session = session

    async def __aenter__(self):
        return self.session

    async def __aexit__(self, exc_type, exc, tb):
        return False


@pytest.mark.asyncio
@pytest.mark.parametrize("user_id", [None, True, False, 0, -1, "42", 42.0])
async def test_retrieve_for_context_rejects_invalid_owner_before_session(
    monkeypatch, user_id
):
    session_factory = lambda: pytest.fail(
        "Database session must not open for an invalid owner."
    )
    monkeypatch.setattr(
        retrieval_module,
        "AsyncSessionLocal",
        session_factory,
    )

    manager = AdaptiveRetrievalManager.__new__(AdaptiveRetrievalManager)
    context = SimpleNamespace(user_id=user_id)

    with pytest.raises(ValueError, match="authenticated research owner"):
        await manager.retrieve_for_context(
            query="attention research",
            context=context,
        )


@pytest.mark.asyncio
async def test_retrieve_for_context_returns_scoped_provenance(monkeypatch):
    chunk_id = uuid4()
    document_id = uuid4()

    chunk = SimpleNamespace(
        id=chunk_id,
        document_id=document_id,
        text="Transformer attention enables contextual representations.",
        chunk_index=3,
        metadata_json={"section": "Methods"},
    )

    document = SimpleNamespace(
        id=document_id,
        title="Attention Is All You Need",
        source="arxiv:1706.03762",
        document_type="paper",
        visibility="private",
        created_at=None,
    )

    session = object()
    session_factory_calls = []

    def session_factory():
        session_factory_calls.append(True)
        return FakeAsyncSessionContext(session)

    class FakeRepository:
        def __init__(self, db):
            assert db is session

        async def search_accessible_chunks(self, **kwargs):
            assert kwargs == {
                "user_id": 42,
                "query": "transformer attention",
                "top_k": 5,
            }
            return [(chunk, document, 2.0)]

    monkeypatch.setattr(
        retrieval_module,
        "AsyncSessionLocal",
        session_factory,
    )
    monkeypatch.setattr(
        retrieval_module,
        "KnowledgeRepository",
        FakeRepository,
    )

    manager = AdaptiveRetrievalManager.__new__(AdaptiveRetrievalManager)
    context = SimpleNamespace(user_id=42)

    response = await manager.retrieve_for_context(
        query="transformer attention",
        context=context,
        top_k=5,
    )

    assert len(session_factory_calls) == 1
    assert response.total_results == 1
    assert response.documents[0].score == 2.0
    assert response.documents[0].document.text == chunk.text
    assert response.documents[0].metadata["chunk_id"] == str(chunk_id)
    assert response.documents[0].metadata["document_id"] == str(document_id)
    assert response.documents[0].metadata["document_title"] == document.title
    assert response.documents[0].metadata["visibility"] == "private"

    assert response.metadata["owner_scope_enforced"] is True
    assert response.metadata["dense_retrieval"] == "disabled"
    assert response.metadata["graph_retrieval"] == "disabled"
    assert response.metadata["personal_memory"] == "disabled"
    assert response.metadata["live_news"] is False

    assert response.metadata["context"] == chunk.text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "query,top_k",
    [
        ("", 5),
        ("attention", 0),
        ("attention", 51),
        ("attention", True),
    ],
)
async def test_retrieve_for_context_rejects_invalid_query_and_limit(
    monkeypatch, query, top_k
):
    monkeypatch.setattr(
        retrieval_module,
        "AsyncSessionLocal",
        lambda: pytest.fail("Session must not open for invalid input."),
    )

    manager = AdaptiveRetrievalManager.__new__(AdaptiveRetrievalManager)

    with pytest.raises(ValueError):
        await manager.retrieve_for_context(
            query=query,
            context=SimpleNamespace(user_id=42),
            top_k=top_k,
        )
'''

retrieval_tests_path.write_text(
    retrieval_tests,
    encoding="utf-8",
    newline="",
)

print("Fixed lexical tokenizer escaping.")
print("Fixed context newline escaping.")
print("Added repository lexical-search regression tests.")
print("Added context-scoped retrieval regression tests.")
'''

script_path = Path("security_patch_backups/apply_retrieval_regression_tests.py")
script_path.write_text(script, encoding="utf-8", newline="")
print(f"Created patch script: {script_path}")
