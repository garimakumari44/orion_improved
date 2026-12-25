from types import SimpleNamespace
from uuid import uuid4

import pytest

import app.adaptive_retrieval.manager as retrieval_module
from app.adaptive_retrieval.manager import AdaptiveRetrievalManager


class FakeSessionContext:
    def __init__(self, session):
        self.session = session

    async def __aenter__(self):
        return self.session

    async def __aexit__(self, exc_type, exc, tb):
        return False


@pytest.mark.asyncio
@pytest.mark.parametrize("user_id", [None, True, False, 0, -1, "42", 42.0])
async def test_invalid_owner_is_rejected_before_database_access(
    monkeypatch, user_id
):
    monkeypatch.setattr(
        retrieval_module,
        "AsyncSessionLocal",
        lambda: pytest.fail("Database session must not open."),
    )

    manager = AdaptiveRetrievalManager.__new__(AdaptiveRetrievalManager)

    with pytest.raises(ValueError, match="authenticated research owner"):
        await manager.retrieve_for_context(
            query="attention research",
            context=SimpleNamespace(user_id=user_id),
        )


@pytest.mark.asyncio
async def test_context_retrieval_preserves_provenance_and_owner_scope(monkeypatch):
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
    )

    session = object()
    session_calls = []

    def session_factory():
        session_calls.append(True)
        return FakeSessionContext(session)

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
        retrieval_module, "AsyncSessionLocal", session_factory
    )
    monkeypatch.setattr(
        retrieval_module, "KnowledgeRepository", FakeRepository
    )

    manager = AdaptiveRetrievalManager.__new__(AdaptiveRetrievalManager)

    response = await manager.retrieve_for_context(
        query="transformer attention",
        context=SimpleNamespace(user_id=42),
        top_k=5,
    )

    assert len(session_calls) == 1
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
async def test_invalid_query_or_limit_is_rejected_before_database_access(
    monkeypatch, query, top_k
):
    monkeypatch.setattr(
        retrieval_module,
        "AsyncSessionLocal",
        lambda: pytest.fail("Database session must not open."),
    )

    manager = AdaptiveRetrievalManager.__new__(AdaptiveRetrievalManager)

    with pytest.raises(ValueError):
        await manager.retrieve_for_context(
            query=query,
            context=SimpleNamespace(user_id=42),
            top_k=top_k,
        )
