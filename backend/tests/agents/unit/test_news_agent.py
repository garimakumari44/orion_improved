from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.agents.base.agent_context import AgentContext
from app.agents.base.agent_result import AgentResult
from app.agents.base.agent_services import AgentServices
from app.agents.news.agent import NewsAgent


def make_agent(
    *,
    tool_result=None,
    has_tool=True,
    retrieval_response=None,
):
    services = AgentServices(
        llm=MagicMock(),
        knowledge=MagicMock(),
        retrieval=MagicMock(),
        memory=None,
        tools=MagicMock(),
        mcp=MagicMock(),
        orchestration=MagicMock(),
    )

    if tool_result is None:
        tool_result = {
            "success": True,
            "output": {
                "company": "Acme",
                "news": [],
                "events": [],
            },
            "error": None,
        }

    if retrieval_response is None:
        retrieval_response = SimpleNamespace(
            query="company news",
            documents=[],
            metadata={
                "owner_scope_enforced": True,
                "dense_enabled": False,
                "graph_enabled": False,
                "personal_memory_enabled": False,
            },
        )

    services.tools.has_tool.return_value = has_tool
    services.tools.execute = AsyncMock(return_value=tool_result)

    services.retrieval.retrieve_for_context = AsyncMock(
        return_value=retrieval_response
    )

    agent = NewsAgent(services=services)

    agent.earnings_analyzer.analyze = AsyncMock(
        return_value={
            "signal": "NEUTRAL",
            "insights": [],
        }
    )

    agent.event_analyzer.analyze = AsyncMock(
        return_value={
            "risk": "LOW",
            "events": [],
        }
    )

    context = AgentContext(
        user_id=42,
        company="Acme",
        task_id="news-task-1",
        task_type="research",
        services=services,
    )

    return agent, context, services


@pytest.mark.asyncio
async def test_news_agent_uses_context_scoped_retrieval_when_tool_is_empty():
    agent, context, services = make_agent()

    result = await agent.run(context)

    assert isinstance(result, AgentResult)
    assert result.agent_name == "news_agent"
    assert result.task_id == "news-task-1"

    services.tools.execute.assert_awaited_once_with(
        "company_news",
        company="Acme",
    )

    services.retrieval.retrieve_for_context.assert_awaited_once()

    call = services.retrieval.retrieve_for_context.await_args
    assert call.kwargs["context"] is context
    assert call.kwargs["top_k"] == 10
    assert "Acme" in call.kwargs["query"]

    assert result.data["analysis_status"] == (
        "placeholder_not_evidence_derived"
    )
    assert result.data["summary"]["market_impact"] == "NOT_ASSESSED"
    assert result.metadata["owner_scope_enforced"] is True
    assert result.metadata["is_live_news"] is False


@pytest.mark.asyncio
async def test_news_agent_maps_retrieved_documents_to_evidence():
    document = SimpleNamespace(
        id="document-123",
        content="Acme announced a new research facility.",
        title="Acme announcement",
    )

    retrieved = SimpleNamespace(
        document=document,
        score=0.87,
        source=None,
        metadata={"section": "company_updates"},
    )

    response = SimpleNamespace(
        documents=[retrieved],
        metadata={"owner_scope_enforced": True},
    )

    agent, context, services = make_agent(
        retrieval_response=response,
    )

    result = await agent.run(context)

    assert len(result.evidence) == 1
    assert result.evidence[0]["text"] == (
        "Acme announced a new research facility."
    )
    assert result.evidence[0]["document_id"] == "document-123"
    assert result.evidence[0]["title"] == "Acme announcement"
    assert result.evidence[0]["score"] == pytest.approx(0.87)
    assert result.evidence[0]["source"] == "internal_knowledge_base"

    assert result.data["news"]["is_live_news"] is False
    assert result.data["news"]["owner_scope_enforced"] is True
    assert services.retrieval.retrieve_for_context.await_count == 1


@pytest.mark.asyncio
async def test_news_agent_does_not_label_tool_results_as_live_news():
    payload = {
        "company": "Acme",
        "news": [
            {
                "title": "Example stored item",
                "source": "Example source",
            }
        ],
        "events": [],
    }

    agent, context, services = make_agent(
        tool_result={
            "success": True,
            "output": payload,
            "error": None,
        }
    )

    result = await agent.run(context)

    assert result.data["news"]["items"] == payload["news"]
    assert result.data["news"]["is_live_news"] is False
    assert result.metadata["is_live_news"] is False

    services.retrieval.retrieve_for_context.assert_not_awaited()


@pytest.mark.asyncio
async def test_news_agent_falls_back_when_tool_reports_failure():
    agent, context, services = make_agent(
        tool_result={
            "success": False,
            "output": None,
            "error": "Provider unavailable",
        }
    )

    result = await agent.run(context)

    assert isinstance(result, AgentResult)
    services.retrieval.retrieve_for_context.assert_awaited_once()


@pytest.mark.asyncio
async def test_news_agent_falls_back_when_tool_is_not_registered():
    agent, context, services = make_agent(
        has_tool=False,
    )

    result = await agent.run(context)

    assert isinstance(result, AgentResult)
    services.tools.execute.assert_not_awaited()
    services.retrieval.retrieve_for_context.assert_awaited_once()


@pytest.mark.asyncio
async def test_news_agent_rejects_missing_company():
    agent, context, services = make_agent()

    context.company = None
    context.ticker = None
    context.data = {}
    context.company_id = 123

    with pytest.raises(ValueError, match="company name or ticker"):
        await agent.run(context)

    services.tools.execute.assert_not_awaited()
    services.retrieval.retrieve_for_context.assert_not_awaited()


@pytest.mark.asyncio
async def test_news_agent_resolves_ticker_from_context():
    agent, context, services = make_agent()

    context.company = None
    context.ticker = "ACME"

    result = await agent.run(context)

    assert result.data["company"] == "ACME"
    services.retrieval.retrieve_for_context.assert_awaited_once()

    call = services.retrieval.retrieve_for_context.await_args
    assert "ACME" in call.kwargs["query"]


@pytest.mark.asyncio
async def test_news_agent_resolves_company_from_context_data():
    agent, context, services = make_agent()

    context.company = None
    context.ticker = None
    context.data = {"symbol": "ACME"}

    result = await agent.run(context)

    assert result.data["company"] == "ACME"


@pytest.mark.asyncio
async def test_news_agent_passes_company_to_placeholder_analyzers():
    agent, context, services = make_agent()

    await agent.run(context)

    agent.earnings_analyzer.analyze.assert_awaited_once_with("Acme")
    agent.event_analyzer.analyze.assert_awaited_once_with("Acme")


@pytest.mark.asyncio
async def test_news_agent_fails_closed_when_scoped_retrieval_is_unavailable():
    agent, context, services = make_agent()

    services.tools.has_tool.return_value = False
    services.retrieval.retrieve_for_context = None

    with pytest.raises(
        RuntimeError,
        match="Context-scoped knowledge retrieval is unavailable",
    ):
        await agent.run(context)


def test_news_agent_does_not_expose_unscoped_retrieval_fallback():
    agent, context, services = make_agent()

    assert hasattr(services.retrieval, "retrieve_for_context")
    assert services.retrieval.retrieve_for_context is not None
    assert agent.services is services
    assert context.services is services