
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

    # Verify the enterprise-to-equity limitation survives
    # deterministic execution when LLM synthesis is unavailable.
    bridge = result.data["dcf"]["assumptions"]["equity_value_bridge"]

    assert bridge["debt_adjustment_included"] is False
    assert bridge["cash_adjustment_included"] is False
    assert bridge["minority_interest_adjustment_included"] is False

    conclusion = result.data["conclusion"].lower()
    assert "enterprise value with equity value" in conclusion
    assert (
        "debt, cash, and minority-interest adjustments are not included"
        in conclusion
    )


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
@pytest.mark.asyncio
async def test_valuation_input_reads_nested_financial_metrics(services):
    context = create_valuation_context(
        services,
        task_id="nested-financial-metrics",
    )

    context.data = {
        "financial_data": {
            "currency": "USD",
            "financial_metrics": {
                "free_cash_flow": 250.0,
                "shares_outstanding": 25.0,
                "growth_rate": 0.05,
                "discount_rate": 0.10,
            },
        }
    }

    agent = ValuationAgent(services=services)
    valuation_input = await agent._build_valuation_input(context)

    assert valuation_input.free_cash_flow == 250.0
    assert valuation_input.shares_outstanding == 25.0
    assert valuation_input.financial_data["currency"] == "USD"

@pytest.mark.parametrize(
    "fcf",
    [
        None,
        float("nan"),
        float("inf"),
        float("-inf"),
        True,
        "invalid",
    ],
)
def test_valuation_agent_skips_dcf_for_invalid_fcf(services, fcf):
    from app.agents.valuation.models import ValuationInput

    agent = ValuationAgent(services=services)

    valuation_input = ValuationInput(
        company_name="Test Company",
        free_cash_flow=fcf,
        shares_outstanding=10.0,
        growth_rate=0.05,
        discount_rate=0.10,
    )

    report = agent.analyze(valuation_input)

    assert report.dcf is None
    assert "could not be calculated" in report.conclusion

@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("shares_outstanding", None),
        ("shares_outstanding", 0),
        ("shares_outstanding", -10),
        ("shares_outstanding", float("nan")),
        ("shares_outstanding", True),
        ("discount_rate", None),
        ("discount_rate", 0),
        ("discount_rate", -0.01),
        ("discount_rate", 0.03),
        ("discount_rate", float("inf")),
        ("discount_rate", True),
        ("growth_rate", None),
        ("growth_rate", float("nan")),
        ("growth_rate", float("inf")),
        ("growth_rate", True),
        ("growth_rate", "invalid"),
    ],
)
def test_valuation_agent_skips_dcf_for_invalid_assumptions(
    services,
    field,
    value,
):
    from app.agents.valuation.models import ValuationInput

    agent = ValuationAgent(services=services)

    inputs = {
        "company_name": "Test Company",
        "free_cash_flow": 250.0,
        "shares_outstanding": 10.0,
        "growth_rate": 0.05,
        "discount_rate": 0.10,
    }
    inputs[field] = value

    valuation_input = ValuationInput(**inputs)
    report = agent.analyze(valuation_input)

    assert report.dcf is None
    assert "could not be calculated" in report.conclusion

def test_valuation_agent_accepts_finite_negative_growth(services):
    from app.agents.valuation.models import ValuationInput
    import math

    agent = ValuationAgent(services=services)

    valuation_input = ValuationInput(
        company_name="Declining Company",
        free_cash_flow=250.0,
        shares_outstanding=10.0,
        growth_rate=-0.05,
        discount_rate=0.10,
    )

    report = agent.analyze(valuation_input)

    assert report.dcf is not None
    assert math.isfinite(report.dcf.fair_value_per_share)
    assert report.dcf.assumptions["growth_rate"] == -0.05


def test_dcf_discloses_enterprise_to_equity_value_assumption(services):
    from app.agents.valuation.models import ValuationInput

    agent = ValuationAgent(services=services)

    valuation_input = ValuationInput(
        company_name="Test Company",
        free_cash_flow=250.0,
        shares_outstanding=25.0,
        growth_rate=0.05,
        discount_rate=0.10,
    )

    report = agent.analyze(valuation_input)
    data = agent._report_to_data(report)

    bridge = data["dcf"]["assumptions"]["equity_value_bridge"]

    assert bridge["method"] == "enterprise_value_equals_equity_value"
    assert bridge["debt_adjustment_included"] is False
    assert bridge["cash_adjustment_included"] is False
    assert bridge["minority_interest_adjustment_included"] is False


@pytest.mark.asyncio
async def test_successful_llm_synthesis_preserves_equity_bridge_limitation(
    services,
):
    from app.agents.valuation.models import ValuationInput

    services.llm.chat.return_value = (
        "The DCF indicates a positive estimated value per share."
    )

    context = create_valuation_context(
        services,
        task_id="valuation-equity-bridge-synthesis",
    )

    agent = ValuationAgent(services=services)

    valuation_input = ValuationInput(
        company_name="Test Company",
        free_cash_flow=250.0,
        shares_outstanding=25.0,
        growth_rate=0.05,
        discount_rate=0.10,
    )

    report = agent.analyze(valuation_input)
    report = await agent._synthesize(context, report)

    assert "The DCF indicates" in report.conclusion
    assert "enterprise value" in report.conclusion.lower()
    assert "debt" in report.conclusion.lower()
    assert "cash" in report.conclusion.lower()
    assert "not included" in report.conclusion.lower()
