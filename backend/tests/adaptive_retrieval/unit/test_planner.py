"""Tests for the canonical adaptive retrieval planning contract."""

from types import SimpleNamespace

import pytest

from app.adaptive_retrieval.planner.intent_classifier import (
    IntentClassifier,
    RetrievalIntent,
)
from app.adaptive_retrieval.planner.query_analyzer import QueryAnalyzer
from app.adaptive_retrieval.planner.retrieval_planner import (
    RetrievalMode,
    RetrievalPlanner,
)


@pytest.fixture
def analyzer():
    return QueryAnalyzer()


@pytest.fixture
def planner():
    return RetrievalPlanner()


@pytest.mark.parametrize(
    "query",
    [
        "hello",
        "latest AI news",
        "implement python authentication",
        "Explain the relationship between OpenAI models and transformer architecture",
        "Who is Sam Altman?",
        "Python API documentation guide",
        "Explain machine learning",
    ],
)
def test_planner_uses_canonical_analysis_contract(planner, analyzer, query):
    analysis = analyzer.analyze(query)
    plan = planner.plan(
        request=SimpleNamespace(query=query),
        analysis=analysis,
    )

    assert plan is not None
    assert isinstance(plan.mode, RetrievalMode)
    assert isinstance(plan.retrievers, list)


@pytest.mark.parametrize(
    "query",
    [
        "hello",
        "latest AI news",
        "implement python authentication",
        "Explain the relationship between OpenAI models and transformer architecture",
        "Who is Sam Altman?",
        "Python API documentation guide",
        "Explain machine learning",
    ],
)
def test_planner_disables_unavailable_memory_and_web(planner, analyzer, query):
    analysis = analyzer.analyze(query)
    plan = planner.plan(
        request=SimpleNamespace(query=query),
        analysis=analysis,
    )

    assert plan.use_memory is False
    assert plan.memory_types == []
    assert plan.use_web is False
    assert "memory" not in plan.retrievers
    assert "web" not in plan.retrievers
    assert "code" not in plan.retrievers
    assert plan.metadata["personal_memory"] == "disabled_pending_user_isolation"
    assert plan.metadata["external_web"] == "not_configured"


def test_planner_only_returns_supported_retriever_names(planner, analyzer):
    supported = {"dense", "sparse", "keyword", "graph", "hybrid"}

    for query in [
        "hello",
        "latest AI news",
        "implement python authentication",
        "Explain machine learning",
        "Who is Sam Altman?",
    ]:
        analysis = analyzer.analyze(query)
        plan = planner.plan(
            request=SimpleNamespace(query=query),
            analysis=analysis,
        )
        assert set(plan.retrievers).issubset(supported)


def test_planner_preserves_temporal_analysis(planner, analyzer):
    query = "Explain the latest developments in retrieval systems"
    analysis = analyzer.analyze(query)
    plan = planner.plan(
        request=SimpleNamespace(query=query),
        analysis=analysis,
    )

    assert analysis.has_temporal_reference is True
    assert plan.use_temporal is True
    assert plan.use_web is False


def test_greeting_planning_contract(planner, analyzer):
    query = "hello"
    analysis = analyzer.analyze(query)
    plan = planner.plan(
        request=SimpleNamespace(query=query),
        analysis=analysis,
    )

    assert plan is not None
    if analysis.intent.primary == RetrievalIntent.UNKNOWN:
        assert plan.mode == RetrievalMode.NONE
        assert plan.rerank is False


def test_intent_classifier_definition():
    result = IntentClassifier().classify(
        "What is retrieval augmented generation?"
    )
    assert result.primary == RetrievalIntent.DEFINITION
    assert result.confidence > 0


def test_intent_classifier_comparison():
    result = IntentClassifier().classify(
        "Compare BM25 vs vector search"
    )
    assert result.primary == RetrievalIntent.COMPARISON
    assert result.confidence > 0