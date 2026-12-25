from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.adaptive_retrieval.retrievers.manager import RetrievalManager


class DummyChunk:
    def __init__(self, idx):
        self.id = str(idx)
        self.text = f"chunk {idx}"


def make_manager():
    manager = RetrievalManager.__new__(RetrievalManager)

    manager.memory = None
    manager.hybrid = SimpleNamespace(
        retrieve=AsyncMock(return_value=[DummyChunk(1), DummyChunk(2)])
    )
    manager.graph = SimpleNamespace(
        retrieve=AsyncMock(return_value=[DummyChunk(3)])
    )
    manager.multi_source = SimpleNamespace(
        merge=MagicMock(side_effect=lambda results: [
            chunk
            for source_chunks in results.values()
            for chunk in source_chunks
        ])
    )
    manager.metadata = SimpleNamespace(
        retrieve=MagicMock(side_effect=lambda chunks, filters=None: chunks)
    )
    manager.temporal = SimpleNamespace(
        retrieve_latest=MagicMock(side_effect=lambda chunks, limit: chunks[:limit])
    )

    return manager


@pytest.mark.asyncio
async def test_basic_pipeline_uses_hybrid_and_merges_results():
    manager = make_manager()

    result = await manager.retrieve("python", top_k=5)

    manager.hybrid.retrieve.assert_awaited_once_with(
        query="python",
        top_k=5,
    )
    manager.graph.retrieve.assert_not_awaited()
    manager.multi_source.merge.assert_called_once()

    assert len(result) == 2
    assert result[0].text == "chunk 1"


@pytest.mark.asyncio
async def test_optional_graph_metadata_and_temporal_retrievers():
    manager = make_manager()
    filters = {"document_type": "research"}

    result = await manager.retrieve(
        "artificial intelligence",
        use_graph=True,
        use_metadata=True,
        use_temporal=True,
        filters=filters,
        top_k=5,
    )

    manager.hybrid.retrieve.assert_awaited_once()
    manager.graph.retrieve.assert_awaited_once_with(
        query="artificial intelligence",
        top_k=5,
        filters=filters,
    )
    manager.metadata.retrieve.assert_called_once_with(
        result,
        filters=filters,
    )
    manager.temporal.retrieve_latest.assert_called_once_with(
        result,
        limit=5,
    )

    assert len(result) == 3


@pytest.mark.asyncio
async def test_top_k_limits_merged_results():
    manager = make_manager()

    manager.hybrid.retrieve.return_value = [
        DummyChunk(i) for i in range(20)
    ]

    result = await manager.retrieve("llm", top_k=5)

    assert len(result) == 5


@pytest.mark.asyncio
async def test_memory_remains_disabled_even_when_requested():
    manager = make_manager()

    result = await manager.retrieve(
        "private user query",
        use_memory=True,
    )

    assert manager.memory is None
    assert len(result) == 2
    assert not hasattr(manager.memory, "retrieve") if manager.memory else True


def test_global_memory_manager_injection_is_rejected():
    with pytest.raises(
        RuntimeError,
        match="External memory managers are disabled",
    ):
        RetrievalManager(
            knowledge_system=object(),
            memory_manager=object(),
        )


@pytest.mark.asyncio
async def test_unscoped_memory_clear_is_rejected():
    manager = make_manager()

    with pytest.raises(
        RuntimeError,
        match="Global memory clearing is disabled",
    ):
        await manager.clear_memory()
