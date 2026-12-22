
import pytest
from unittest.mock import MagicMock

from app.agents.base.agent_context import AgentContext
from app.agents.base.agent_services import AgentServices
from app.agents.base.agent_state import AgentState
from app.agents.valuation.agent import ValuationAgent


@pytest.fixture
def services():
    """Create the canonical service container with mocked dependencies."""

    return AgentServices(
        llm=MagicMock(),
        knowledge=MagicMock(),
        retrieval=MagicMock(),
        memory=MagicMock(),
        tools=MagicMock(),
        mcp=MagicMock(),
        orchestration=MagicMock(),
    )


def create_valuation_context(services, task_id):
    """Create a valid valuation context using canonical services."""

    return AgentContext(
        research_id="valuation-test",
        task_id=task_id,
        task_type="valuation",
        company="Test Company",
        ticker="TEST",
        data={
            "financial_data": {
                "free_cash_flow": 100.0,
                "shares_outstanding": 10.0,
                "growth_rate": 0.05,
                "discount_rate": 0.10,
            }
        },
        services=services,
    )


@pytest.mark.asyncio
async def test_valuation_agent_run_without_llm_synthesis(services):
    """Verify deterministic valuation execution."""

    # Simulate optional LLM synthesis being unavailable.
    services.llm.chat.side_effect = RuntimeError(
        "LLM unavailable"
    )

    context = create_valuation_context(
        services,
        task_id="valuation-task",
    )

    agent = ValuationAgent(services=services)

    # Verify canonical dependency injection.
    assert agent.services is services
    assert context.services is services

    # Execute specialized valuation logic directly.
    result = await agent.run(context)

    # Verify result.
    assert result is not None
    assert result.data is not None

    assert result.data["company"] == "Test Company"

    # Verify deterministic DCF calculation.
    assert result.data["dcf"] is not None
    assert result.data["dcf"]["enterprise_value"] > 0
    assert result.data["dcf"]["equity_value"] > 0
    assert result.data["dcf"]["fair_value_per_share"] > 0


@pytest.mark.asyncio
async def test_valuation_agent_execute_lifecycle(services):
    """Verify the complete BaseAgent execution lifecycle."""

    # Simulate optional LLM synthesis being unavailable.
    services.llm.chat.side_effect = RuntimeError(
        "LLM unavailable"
    )

    context = create_valuation_context(
        services,
        task_id="valuation-lifecycle-task",
    )

    agent = ValuationAgent(services=services)

    # Execute through the universal BaseAgent boundary.
    result = await agent.execute(context)

    # Verify successful execution.
    assert result is not None
    assert result.succeeded
    assert not result.failed

    # Verify lifecycle state.
    assert agent.state == AgentState.COMPLETED

    # Verify normalized result metadata.
    assert result.agent_name == "valuation"
    assert result.task_id == "valuation-lifecycle-task"

    # Verify valuation output.
    assert result.data is not None
    assert result.data["company"] == "Test Company"
    assert result.data["dcf"] is not None

    assert (
        result.data["dcf"]["enterprise_value"] > 0
    )

    assert (
        result.data["dcf"]["equity_value"] > 0
    )

    assert (
        result.data["dcf"]["fair_value_per_share"] > 0
    )

    # Verify result registration in AgentContext.
    assert context.has_result("valuation")

    assert (
        context.get_result("valuation") is result
    )

    # Verify JSON-safe serialization.
    serialized = result.ensure_json_safe()

    assert serialized["status"] == result.status.value
    assert serialized["agent_name"] == "valuation"

    assert (
        serialized["task_id"]
        == "valuation-lifecycle-task"
    )


@pytest.mark.asyncio
async def test_valuation_agent_execute_failure(services):
    """Verify failure handling in the BaseAgent lifecycle."""

    context = create_valuation_context(
        services,
        task_id="valuation-failure-task",
    )

    agent = ValuationAgent(services=services)

    async def failing_run(context):
        raise RuntimeError("Simulated valuation failure")

    agent.run = failing_run

    result = await agent.execute(context)

    # Verify failure result.
    assert result is not None
    assert result.failed
    assert not result.succeeded

    # Verify agent state.
    assert agent.state == AgentState.FAILED

    # Verify result metadata.
    assert result.agent_name == "valuation"
    assert result.task_id == "valuation-failure-task"

    # Verify failure registration.
    assert context.has_result("valuation")
    assert context.get_result("valuation") is result