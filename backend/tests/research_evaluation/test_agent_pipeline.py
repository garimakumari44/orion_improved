"""Actual AgentContext/AgentResult integration, with offline fixture data."""
import pytest

from app.agents.base.agent_context import AgentContext
from app.agents.base.agent_result import AgentResult
from app.agents.base.agent_services import AgentServices
from app.agents.critic.agent import CriticAgent
from app.agents.evidence.agent import EvidenceAgent

@pytest.mark.asyncio
async def test_evidence_and_critic_share_context_and_keep_conflicts():
    services = AgentServices(llm=None, knowledge=None, retrieval=None, memory=None,
                             tools=None, mcp=None, orchestration=None)
    context = AgentContext(research_id="fixture", task_id="task", services=services)
    claim = "Acme revenue increased by 12% year over year"
    context.add_result(AgentResult.success("financial", {
        "claims":[{"text":claim}, {"text":"Acme opened an office in France"}],
        "sources":[
            {"url":"https://example.com/a", "name":"Filing A", "content":claim},
            {"url":"https://example.com/b", "name":"Filing B", "content":"Acme revenue declined by 12% year over year"},
        ],
    }))
    evidence = await EvidenceAgent(services).run(context)
    # Only the two revenue passages are relevant evidence.
    assert evidence.data["evidence_count"] == 2
    assert len(evidence.data["claims"]) == 2
    assert {
        item["claim"] for item in evidence.data["matched_evidence"]
    } == {claim}

    context.add_result(evidence)
    critic = await CriticAgent(services).run(context)
    assert critic.error is None, critic.error
    results = critic.data["verification"]["results"]
    assert any(row["claim"] == claim and row["status"] == "conflicting" for row in results)
    assert any(row["claim"] == "Acme opened an office in France" and row["status"] != "verified" for row in results)
    assert context.get_data("critic_analysis")["verification"]["total_claims"] >= 2
