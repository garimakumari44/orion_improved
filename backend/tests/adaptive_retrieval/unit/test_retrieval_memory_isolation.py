"""
Regression tests for retrieval memory isolation.

Personal-memory retrieval must remain disabled until owner-scoped
memory access has been implemented and verified.
"""

import pytest

from app.adaptive_retrieval.retrievers.manager import RetrievalManager


class RecordingRetriever:
    def __init__(self, name, results):
        self.name = name
        self.results = results
        self.calls = []

    async def retrieve(self, **kwargs):
        self.calls.append(kwargs)
        return self.results


class ForbiddenMemoryRetriever:
    async def retrieve(self, *args, **kwargs):
        raise AssertionError(
            "Personal-memory retrieval must remain disabled."
        )


class RecordingMerger:
    def __init__(self):
        self.received = None

    def merge(self, retrievals):
        self.received = dict(retrievals)

        merged = []
        for chunks in retrievals.values():
            merged.extend(chunks)

        return merged


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "use_hybrid,use_graph,expected_sources",
    [
        (True, False, {"hybrid"}),
        (False, True, {"graph"}),
        (True, True, {"hybrid", "graph"}),
        (False, False, set()),
    ],
)
@pytest.mark.parametrize("use_memory", [True, False])
async def test_retrieval_source_mapping_and_memory_isolation(
    use_hybrid,
    use_graph,
    expected_sources,
    use_memory,
):
    manager = RetrievalManager.__new__(RetrievalManager)

    hybrid_result = [object()]
    graph_result = [object()]

    manager.hybrid = RecordingRetriever(
        "hybrid",
        hybrid_result,
    )
    manager.graph = RecordingRetriever(
        "graph",
        graph_result,
    )
    manager.memory = ForbiddenMemoryRetriever()
    manager.multi_source = RecordingMerger()

    result = await manager.retrieve(
        query="isolation regression test",
        use_memory=use_memory,
        use_hybrid=use_hybrid,
        use_graph=use_graph,
        top_k=10,
    )

    assert manager.multi_source.received is not None
    assert set(manager.multi_source.received) == expected_sources

    if use_hybrid:
        assert manager.multi_source.received["hybrid"] == hybrid_result
        assert len(manager.hybrid.calls) == 1
    else:
        assert manager.hybrid.calls == []

    if use_graph:
        assert manager.multi_source.received["graph"] == graph_result
        assert len(manager.graph.calls) == 1
    else:
        assert manager.graph.calls == []

    if not use_hybrid and not use_graph:
        assert manager.multi_source.received == {}
        assert result == []

    # Both values of use_memory must leave personal memory untouched.
    assert isinstance(manager.memory, ForbiddenMemoryRetriever)
