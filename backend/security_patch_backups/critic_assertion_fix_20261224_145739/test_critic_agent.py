from types import SimpleNamespace

import pytest

from app.agents.base.agent_context import AgentContext
from app.agents.base.agent_result import AgentResult, AgentStatus
from app.agents.base.agent_services import AgentServices
from app.agents.critic.agent import CriticAgent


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


class FakeVerifier:
    def __init__(self, result=None):
        self.calls = []
        self.result = result or {
            "total_claims": 1,
            "verified_claims": 1,
            "verification_score": 1.0,
            "results": [],
        }

    async def verify(self, claims, context=None):
        self.calls.append((claims, context))
        return self.result


class FakeHallucinationDetector:
    def __init__(self, result=None):
        self.calls = []
        self.result = result or {
            "score": 0.0,
            "risk": "low",
            "issues": [],
        }

    async def detect(self, research_output, context=None):
        self.calls.append((research_output, context))
        return self.result


def make_agent():
    services = make_services()
    verifier = FakeVerifier()
    detector = FakeHallucinationDetector()

    agent = CriticAgent(
        services=services,
        verifier=verifier,
        hallucination_detector=detector,
    )
    return agent, services, verifier, detector


def make_context(services, data=None):
    return AgentContext(
        query="Evaluate the research output",
        task_id="critic-task-001",
        task_type="research_critique",
        services=services,
        data=data or {},
    )


def financial_claim(value=150.0, **overrides):
    claim = {
        "text": "The current share price is 150 USD.",
        "metric": "current_price",
        "value": value,
        "ticker": "ACME",
        "retrieval_id": "snapshot-001",
        "source_agent": "financial",
        "field": "financial_metrics",
        "unit": "USD",
    }
    claim.update(overrides)
    return claim


def financial_observation(value=150.0, **overrides):
    observation = {
        "metric": "current_price",
        "value": value,
        "ticker": "ACME",
        "retrieval_id": "snapshot-001",
        "provider": "yahoo_finance",
        "operation": "overview",
        "source_id": "yahoo_finance:acme:overview:snapshot-001",
        "unit": "USD",
    }
    observation.update(overrides)
    return observation


def test_initialization_uses_canonical_services_and_metadata():
    agent, services, _, _ = make_agent()

    assert agent.services is services
    assert agent.agent_id == "critic"
    assert agent.category == "research"
    assert agent.display_name == "Research Critic Agent"
    assert set(agent.capabilities) == {
        "research.critique",
        "research.verification",
        "research.hallucination_detection",
        "research.quality_control",
    }


def test_financial_claim_matches_provenance_backed_observation():
    agent, _, _, _ = make_agent()

    result = agent._check_financial_data_consistency(
        [financial_claim()],
        {"financial_observations": [financial_observation()]},
    )

    assert result["total_claims"] == 1
    assert result["summary"]["consistent"] == 1
    assert result["results"][0]["status"] == "consistent"


def test_financial_claim_mismatch_is_reported():
    agent, _, _, _ = make_agent()

    result = agent._check_financial_data_consistency(
        [financial_claim(value=155.0)],
        {"financial_observations": [financial_observation(value=150.0)]},
    )

    assert result["summary"]["mismatch"] == 1
    assert result["results"][0]["reason"] == "claim_observation_mismatch"


def test_financial_claim_without_matching_snapshot_abstains():
    agent, _, _, _ = make_agent()

    result = agent._check_financial_data_consistency(
        [financial_claim()],
        {
            "financial_observations": [
                financial_observation(retrieval_id="different-snapshot")
            ]
        },
    )

    assert result["summary"]["insufficient_data"] == 1
    assert result["results"][0]["reason"] == "no_matching_observations"


def test_financial_observation_with_invalid_source_id_is_not_trusted():
    agent, _, _, _ = make_agent()

    result = agent._check_financial_data_consistency(
        [financial_claim()],
        {
            "financial_observations": [
                financial_observation(source_id="unverified-provider-record")
            ]
        },
    )

    assert result["summary"]["insufficient_data"] == 1
    assert result["results"][0]["reason"] == "no_matching_observations"


def test_financial_claim_with_different_unit_is_not_compared():
    agent, _, _, _ = make_agent()

    result = agent._check_financial_data_consistency(
        [financial_claim(unit="EUR")],
        {"financial_observations": [financial_observation(unit="USD")]},
    )

    assert result["summary"]["insufficient_data"] == 1
    assert result["results"][0]["reason"] == "claim_observation_unit_mismatch"


def test_financial_claim_with_missing_retrieval_identity_abstains():
    agent, _, _, _ = make_agent()

    result = agent._check_financial_data_consistency(
        [financial_claim(retrieval_id=None)],
        {"financial_observations": [financial_observation()]},
    )

    assert result["summary"]["insufficient_data"] == 1
    assert result["results"][0]["reason"] == "missing_claim_identity"


@pytest.mark.asyncio
async def test_analyze_delegates_verification_and_hallucination_detection():
    agent, _, verifier, detector = make_agent()
    context = SimpleNamespace()

    research_output = {
        "claims": [
            {
                "text": "Revenue increased by 10% year over year.",
                "source_agent": "financial",
            }
        ],
        "sources": [{"source_id": "source-001"}],
    }

    result = await agent.analyze(research_output, context)

    assert result["agent"] == "critic"
    assert result["status"] == "completed"
    assert len(verifier.calls) == 1
    assert verifier.calls[0][1] is context
    assert len(detector.calls) == 1
    assert detector.calls[0][0] is research_output
    assert detector.calls[0][1] is context
    assert result["metadata"]["critic_version"] == "passage_v2"
    assert result["quality"]["verification_is_factual_accuracy"] is False


@pytest.mark.asyncio
async def test_run_returns_agent_result_and_stores_analysis_in_context():
    agent, services, verifier, detector = make_agent()

    context = make_context(
        services,
        data={
            "claims": [
                {
                    "text": "Revenue increased by 10% year over year.",
                    "source_agent": "financial",
                }
            ],
            "sources": [{"source_id": "source-001"}],
        },
    )

    result = await agent.run(context)

    assert isinstance(result, AgentResult)
    assert result.agent_name == "critic"
    assert result.status == AgentStatus.COMPLETED
    assert result.confidence == 0.0
    assert result.metadata["confidence_calibrated"] is False
    assert context.get_data("critic") is result.data
    assert context.get_data("critic_analysis") is result.data
    assert len(verifier.calls) == 1
    assert len(detector.calls) == 1


@pytest.mark.asyncio
async def test_run_without_research_output_returns_failure_result():
    agent, services, verifier, detector = make_agent()
    context = make_context(services)

    result = await agent.run(context)

    assert isinstance(result, AgentResult)
    assert result.status == AgentStatus.FAILED
    assert result.error
    assert verifier.calls == []
    assert detector.calls == []


@pytest.mark.asyncio
async def test_run_passes_serialized_agent_results_into_analysis():
    agent, services, verifier, detector = make_agent()

    context = make_context(
        services,
        data={
            "agent_results": {
                "financial": {
                    "agent_name": "financial",
                    "status": "completed",
                    "data": {
                        "claims": [
                            {
                                "text": "Revenue increased by 10% year over year.",
                                "source_agent": "financial",
                            }
                        ]
                    },
                }
            }
        },
    )

    result = await agent.run(context)

    assert isinstance(result, AgentResult)
    assert result.status == AgentStatus.COMPLETED
    assert len(verifier.calls) == 1
    assert len(detector.calls) == 1


@pytest.mark.asyncio
async def test_verification_failure_is_normalized_by_run():
    class BrokenVerifier:
        async def verify(self, claims, context=None):
            raise RuntimeError("verification unavailable")

    services = make_services()
    agent = CriticAgent(
        services=services,
        verifier=BrokenVerifier(),
        hallucination_detector=FakeHallucinationDetector(),
    )
    context = make_context(
        services,
        data={"claims": [{"text": "A test claim."}]},
    )

    result = await agent.run(context)

    assert isinstance(result, AgentResult)
    assert result.status == AgentStatus.FAILED
    assert "verification unavailable" in str(result.error)