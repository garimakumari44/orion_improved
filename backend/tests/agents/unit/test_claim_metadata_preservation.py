from app.agents.base.agent_services import AgentServices
from app.agents.critic.agent import CriticAgent


def make_critic():
    services = AgentServices(
        llm=None,
        knowledge=None,
        retrieval=None,
        memory=None,
        tools=None,
        mcp=None,
        orchestration=None,
    )
    return CriticAgent(services)


def test_critic_merges_missing_financial_metadata():
    critic = make_critic()

    research_output = {
        "claims": [
            {"text": "Current Price is 125.5"},
        ],
        "agent_results": {
            "financial": {
                "data": {
                    "claims": [
                        {
                            "text": "Current Price is 125.5",
                            "metric": "current_price",
                            "value": 125.5,
                            "source_agent": "financial",
                            "field": "financial_metrics",
                        }
                    ]
                }
            }
        },
    }

    claims = critic._extract_claims(research_output)

    matching = [
        claim for claim in claims
        if claim["text"] == "Current Price is 125.5"
    ]

    assert len(matching) == 1
    assert matching[0]["metric"] == "current_price"
    assert matching[0]["value"] == 125.5
    assert matching[0]["source_agent"] == "financial"
    assert matching[0]["field"] == "financial_metrics"


def test_critic_records_conflicting_financial_metadata():
    critic = make_critic()

    research_output = {
        "claims": [
            {
                "text": "Current Price is 125.5",
                "metric": "current_price",
                "value": 100.0,
                "source_agent": "financial",
            },
        ],
        "agent_results": {
            "financial": {
                "data": {
                    "claims": [
                        {
                            "text": "Current Price is 125.5",
                            "metric": "current_price",
                            "value": 125.5,
                            "source_agent": "financial",
                        }
                    ]
                }
            }
        },
    }

    claims = critic._extract_claims(research_output)

    matching = [
        claim for claim in claims
        if claim["text"] == "Current Price is 125.5"
    ]

    assert len(matching) == 1
    assert matching[0]["value"] == 100.0
    assert matching[0]["_claim_metadata_conflicts"]["value"] == [
        100.0,
        125.5,
    ]
