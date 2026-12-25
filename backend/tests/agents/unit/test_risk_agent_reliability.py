from types import SimpleNamespace

import pytest

from app.agents.base.agent_context import AgentContext
from app.agents.base.agent_services import AgentServices
from app.agents.risk.agent import RiskAgent


def make_services():
    return AgentServices(
        llm=SimpleNamespace(),
        knowledge=SimpleNamespace(),
        retrieval=SimpleNamespace(),
        memory=SimpleNamespace(),
        tools=SimpleNamespace(),
        mcp=SimpleNamespace(),
        orchestration=SimpleNamespace(),
    )


@pytest.mark.asyncio
async def test_risk_agent_without_analyzers_reports_insufficient_analysis():
    services = make_services()
    context = AgentContext(
        query="Assess company risk",
        task_id="risk-no-analyzers",
        task_type="research",
        services=services,
    )
    agent = RiskAgent(services=services)

    result = await agent.analyze(
        company={"name": "Example Corp", "ticker": "EXM"},
        context=context,
    )

    assert result.risk_score is None
    assert result.overall_risk == "unknown"
    assert result.metadata["analysis_status"] == "insufficient_evidence"
    assert result.metadata["configured_analyzers"] == []


@pytest.mark.asyncio
async def test_risk_agent_does_not_report_zero_risk_when_no_analyzers_exist():
    services = make_services()
    context = AgentContext(
        query="Assess company risk",
        task_id="risk-empty",
        task_type="research",
        services=services,
    )
    agent = RiskAgent(services=services)

    result = await agent.analyze(
        company={"name": "Example Corp", "ticker": "EXM"},
        context=context,
    )

    assert result.risks == []
    assert result.risk_score is None
    assert result.metadata["risk_count"] == 0
    assert result.metadata["analysis_status"] != "completed"
from types import SimpleNamespace

import pytest

from app.agents.base.agent_context import AgentContext
from app.agents.base.agent_services import AgentServices
from app.agents.risk.agent import RiskAgent


def make_services():
    return AgentServices(
        llm=SimpleNamespace(),
        knowledge=SimpleNamespace(),
        retrieval=SimpleNamespace(),
        memory=SimpleNamespace(),
        tools=SimpleNamespace(),
        mcp=SimpleNamespace(),
        orchestration=SimpleNamespace(),
    )


@pytest.mark.asyncio
async def test_risk_analyzer_internal_type_error_is_not_retried():
    services = make_services()
    agent = RiskAgent(services=services)
    calls = []

    class BrokenAnalyzer:
        async def analyze(self, company):
            calls.append(company)
            raise TypeError("internal analyzer defect")

    company = {"name": "Example Corp"}

    with pytest.raises(TypeError, match="internal analyzer defect"):
        await agent._run_analyzer(
            analyzer=BrokenAnalyzer(),
            company=company,
            context=None,
            evidence={},
        )

    assert len(calls) == 1


@pytest.mark.asyncio
async def test_risk_analyzer_legacy_signature_is_supported():
    services = make_services()
    agent = RiskAgent(services=services)
    calls = []

    class LegacyAnalyzer:
        async def analyze(self, company):
            calls.append(company)
            return [{"title": "Debt risk", "severity": "high"}]

    company = {"name": "Example Corp"}
    result = await agent._run_analyzer(
        analyzer=LegacyAnalyzer(),
        company=company,
        context=None,
        evidence={},
    )

    assert result == [{"title": "Debt risk", "severity": "high"}]
    assert calls == [company]

@pytest.mark.asyncio
async def test_risk_analyzer_modern_signature_internal_type_error_is_not_retried():
    agent = RiskAgent(services=make_services())
    calls = []

    class BrokenAnalyzer:
        async def analyze(self, company, context=None, evidence=None):
            calls.append(company)
            raise TypeError("internal modern analyzer defect")

    company = {"name": "Example Corp"}

    with pytest.raises(TypeError, match="internal modern analyzer defect"):
        await agent._run_analyzer(
            analyzer=BrokenAnalyzer(),
            company=company,
            context=None,
            evidence={},
        )

    assert len(calls) == 1


def test_upstream_evidence_preserves_list_shaped_agent_results():
    agent = RiskAgent(services=make_services())
    upstream = [
        {
            "agent_name": "financial",
            "status": "success",
            "data": {
                "ticker": "NVDA",
                "financial_observations": [
                    {
                        "metric": "Total Debt",
                        "value": 100,
                        "ticker": "NVDA",
                        "provider": "yahoo_finance",
                        "source_id": "source-1",
                        "retrieval_id": "retrieval-1",
                        "statement_type": "balance_sheet",
                    }
                ],
            },
        }
    ]

    evidence = agent._extract_upstream_evidence(
        {"agent_results": upstream}
    )

    assert evidence["agent_results"] == upstream

@pytest.mark.asyncio
async def test_financial_risk_analyzer_ignores_non_finite_and_boolean_metrics():
    from app.agents.risk.financial import FinancialRiskAnalyzer

    analyzer = FinancialRiskAnalyzer()
    risks = await analyzer.analyze({
        "financials": {
            "debt_ratio": True,
            "free_cash_flow": float("nan"),
            "operating_margin": float("inf"),
        }
    })

    assert risks == []


@pytest.mark.asyncio
async def test_financial_risk_analyzer_detects_valid_financial_thresholds():
    from app.agents.risk.financial import FinancialRiskAnalyzer

    analyzer = FinancialRiskAnalyzer()
    risks = await analyzer.analyze({
        "financials": {
            "debt_ratio": 0.7,
            "free_cash_flow": -100.0,
            "operating_margin": 0.05,
        }
    })

    assert {risk["type"] for risk in risks} == {
        "debt_risk",
        "cashflow_risk",
        "margin_risk",
    }

def test_risk_agent_wires_financial_analyzer_by_default():
    from app.agents.risk.financial import FinancialRiskAnalyzer

    agent = RiskAgent(services=make_services())

    assert isinstance(agent.financial_analyzer, FinancialRiskAnalyzer)
    assert agent.operational_analyzer is None
    assert agent.regulatory_analyzer is None
    assert agent.scenario_engine is None
