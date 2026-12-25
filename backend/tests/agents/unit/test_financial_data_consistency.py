from app.agents.base.agent_services import AgentServices
import pytest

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


def make_research_output(
    claim_value=125.5,
    observations=None,
    ticker="AAPL",
    retrieval_id="snapshot-123",
):
    if observations is None:
        observations = [
            {
                "metric": "current_price",
                "value": 125.5,
                "ticker": ticker,
                "retrieval_id": retrieval_id,
                "provider": "yahoo_finance",
                "source_id": f"yahoo_finance:{ticker}:overview:{retrieval_id}",
                "unit": "USD",
                "operation": "overview",
            }
        ]

    for observation in observations:
        observation.setdefault("provider", "yahoo_finance")
        operation = observation.get("operation", "overview")
        observation.setdefault(
            "source_id",
            f"yahoo_finance:{observation.get('ticker', ticker)}:"
            f"{operation}:{observation.get('retrieval_id', retrieval_id)}",
        )

    return {
        "claims": [
            {
                "text": f"Current price is {claim_value}",
                "metric": "current_price",
                "value": claim_value,
                "agent": "financial",
                "source_agent": "financial",
                "field": "financial_metrics",
                "ticker": ticker,
                "retrieval_id": retrieval_id,
            }
        ],
        "agent_results": {
            "financial": {
                "agent_name": "financial",
                "data": {
                    "ticker": ticker,
                    "financial_data": {
                        "financial_observations": observations,
                    },
                },
            }
        },
    }


def test_financial_consistency_accepts_matching_observation():
    critic = make_critic()
    output = make_research_output()

    report = critic._check_financial_data_consistency(
        claims=critic._extract_claims(output),
        research_output=output,
    )

    assert report["results"][0]["status"] == "consistent"


def test_financial_consistency_marks_disagreeing_observations_ambiguous():
    critic = make_critic()
    output = make_research_output(
        observations=[
            {
                "metric": "current_price",
                "value": 125.5,
                "ticker": "AAPL",
                "retrieval_id": "snapshot-123",
                "unit": "USD",
                "operation": "overview",
            },
            {
                "metric": "current_price",
                "value": 130.0,
                "ticker": "AAPL",
                "retrieval_id": "snapshot-123",
                "unit": "USD",
                "operation": "valuation",
            },
        ],
    )

    report = critic._check_financial_data_consistency(
        claims=critic._extract_claims(output),
        research_output=output,
    )

    assert report["results"][0]["status"] == "ambiguous"


def test_financial_consistency_detects_numeric_mismatch():
    critic = make_critic()
    output = make_research_output(claim_value=130.0)

    report = critic._check_financial_data_consistency(
        claims=critic._extract_claims(output),
        research_output=output,
    )

    assert report["results"][0]["status"] == "mismatch"


def test_financial_consistency_rejects_different_ticker():
    critic = make_critic()
    output = make_research_output()
    output["agent_results"]["financial"]["data"]["financial_data"][
        "financial_observations"
    ][0]["ticker"] = "MSFT"

    report = critic._check_financial_data_consistency(
        claims=critic._extract_claims(output),
        research_output=output,
    )

    assert report["results"][0]["status"] == "insufficient_data"


def test_financial_consistency_rejects_different_snapshot():
    critic = make_critic()
    output = make_research_output()
    output["agent_results"]["financial"]["data"]["financial_data"][
        "financial_observations"
    ][0]["retrieval_id"] = "snapshot-999"

    report = critic._check_financial_data_consistency(
        claims=critic._extract_claims(output),
        research_output=output,
    )

    assert report["results"][0]["status"] == "insufficient_data"


def test_financial_consistency_rejects_boolean_claim_value():
    critic = make_critic()
    output = make_research_output(claim_value=True)
    output["claims"][0]["value"] = True

    report = critic._check_financial_data_consistency(
        claims=critic._extract_claims(output),
        research_output=output,
    )

    assert report["results"][0]["status"] == "insufficient_data"
    assert report["results"][0]["reason"] == "invalid_claim_value"


def test_financial_consistency_requires_explicit_currency_unit():
    critic = make_critic()
    output = make_research_output()
    observation = output["agent_results"]["financial"]["data"][
        "financial_data"
    ]["financial_observations"][0]
    observation.pop("unit")

    report = critic._check_financial_data_consistency(
        claims=critic._extract_claims(output),
        research_output=output,
    )

    assert report["results"][0]["status"] == "insufficient_data"


@pytest.mark.asyncio
async def test_analyze_includes_financial_report_without_changing_quality(
    monkeypatch,
):
    critic = make_critic()
    output = make_research_output()

    async def fake_verify_claims(claims, context):
        return {
            "total_claims": len(claims),
            "verified_count": 0,
            "verification_score": None,
        }

    async def fake_detect_hallucinations(research_output, context):
        return {"detected": False}

    monkeypatch.setattr(critic, "_verify_claims", fake_verify_claims)
    monkeypatch.setattr(
        critic,
        "_detect_hallucinations",
        fake_detect_hallucinations,
    )

    result = await critic.analyze(output)

    assert result["financial_data_consistency"]["results"][0]["status"] == "consistent"
    assert result["quality"]["verification_is_factual_accuracy"] is False
    assert result["quality"]["verification_score"] is None


def test_financial_consistency_ignores_malformed_metric_type():
    critic = make_critic()
    output = make_research_output()
    claims = [
        {
            "text": "Malformed financial metric",
            "metric": [],
            "value": 125.5,
            "source_agent": "financial",
            "field": "financial_metrics",
            "ticker": "AAPL",
            "retrieval_id": "snapshot-123",
        }
    ]

    report = critic._check_financial_data_consistency(
        claims=claims,
        research_output=output,
    )

    assert report["total_claims"] == 0
    assert report["results"] == []


def test_financial_consistency_excludes_statement_observations():
    critic = make_critic()
    statement_observation = {
        "metric": "current_price",
        "value": 125.5,
        "ticker": "AAPL",
        "retrieval_id": "snapshot-123",
        "unit": "USD",
        "operation": "financials",
        "statement_type": "income_statement",
        "reporting_period": "2025-12-31",
    }
    output = make_research_output(
        observations=[statement_observation],
    )

    report = critic._check_financial_data_consistency(
        claims=output["claims"],
        research_output=output,
    )

    assert report["results"][0]["status"] == "insufficient_data"
    assert report["results"][0]["reason"] == "no_matching_observations"


def test_financial_consistency_accepts_duplicate_agreeing_observations():
    critic = make_critic()
    observation = {
        "metric": "current_price",
        "value": 125.5,
        "ticker": "AAPL",
        "retrieval_id": "snapshot-123",
        "unit": "USD",
        "operation": "overview",
    }
    output = make_research_output(
        observations=[observation, dict(observation)],
    )

    report = critic._check_financial_data_consistency(
        claims=output["claims"],
        research_output=output,
    )

    assert report["results"][0]["status"] == "consistent"
    assert report["results"][0]["observation_value"] == 125.5
    assert report["summary"]["consistent"] == 1


def test_financial_consistency_reports_missing_claim_identity():
    critic = make_critic()
    output = make_research_output()
    claims = [
        {
            "text": "Current price is 125.5",
            "metric": "current_price",
            "value": 125.5,
            "source_agent": "financial",
            "field": "financial_metrics",
        }
    ]

    report = critic._check_financial_data_consistency(
        claims=claims,
        research_output=output,
    )

    assert report["total_claims"] == 1
    assert report["results"][0]["status"] == "insufficient_data"
    assert report["results"][0]["reason"] == "missing_claim_identity"
    assert report["summary"]["insufficient_data"] == 1


def test_financial_consistency_rejects_malformed_duplicate_observation():
    critic = make_critic()
    valid_observation = {
        "metric": "current_price",
        "value": 125.5,
        "ticker": "AAPL",
        "retrieval_id": "snapshot-123",
        "unit": "USD",
        "operation": "overview",
    }
    malformed_observation = {
        **valid_observation,
        "value": "unknown",
    }
    output = make_research_output(
        observations=[valid_observation, malformed_observation],
    )

    report = critic._check_financial_data_consistency(
        claims=output["claims"],
        research_output=output,
    )

    assert report["results"][0]["status"] == "insufficient_data"
    assert report["results"][0]["reason"] == "invalid_observation_value"

def test_financial_consistency_rejects_claim_with_different_currency_unit():
    critic = make_critic()
    output = make_research_output()
    output["claims"][0]["unit"] = "EUR"

    report = critic._check_financial_data_consistency(
        claims=critic._extract_claims(output),
        research_output=output,
    )

    assert report["results"][0]["status"] == "insufficient_data"
    assert report["results"][0]["reason"] == "claim_observation_unit_mismatch"


def test_financial_consistency_rejects_duplicate_observations_with_different_units():
    critic = make_critic()
    observation = {
        "metric": "current_price",
        "value": 125.5,
        "ticker": "AAPL",
        "retrieval_id": "snapshot-123",
        "unit": "USD",
        "operation": "overview",
    }
    conflicting_observation = {
        **observation,
        "unit": "EUR",
    }
    output = make_research_output(
        observations=[observation, conflicting_observation],
    )

    report = critic._check_financial_data_consistency(
        claims=output["claims"],
        research_output=output,
    )

    assert report["results"][0]["status"] == "ambiguous"
    assert report["results"][0]["reason"] == "conflicting_observation_units"

@pytest.mark.parametrize("missing_field", ["provider", "source_id"])
def test_financial_consistency_rejects_observation_missing_source_provenance(
    missing_field,
):
    critic = make_critic()
    output = make_research_output()
    observation = output["agent_results"]["financial"]["data"][
        "financial_data"
    ]["financial_observations"][0]
    observation.pop(missing_field)

    report = critic._check_financial_data_consistency(
        claims=critic._extract_claims(output),
        research_output=output,
    )

    assert report["results"][0]["status"] == "insufficient_data"
    assert report["results"][0]["reason"] == "no_matching_observations"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("source_id", "yahoo_finance:MSFT:overview:snapshot-123"),
        ("provider", "untrusted_provider"),
        ("operation", "news"),
    ],
)
def test_financial_consistency_rejects_inconsistent_source_provenance(
    field,
    value,
):
    critic = make_critic()
    output = make_research_output()
    observation = output["agent_results"]["financial"]["data"][
        "financial_data"
    ]["financial_observations"][0]
    observation[field] = value

    report = critic._check_financial_data_consistency(
        claims=critic._extract_claims(output),
        research_output=output,
    )

    assert report["results"][0]["status"] == "insufficient_data"
    assert report["results"][0]["reason"] == "no_matching_observations"

def test_financial_consistency_deduplicates_same_observation_across_nested_paths():
    critic = make_critic()
    output = make_research_output()

    observation = output["agent_results"]["financial"]["data"][
        "financial_data"
    ]["financial_observations"][0]

    # The same record is exposed through two paths in the research output.
    output["financial_observations"] = [dict(observation)]

    report = critic._check_financial_data_consistency(
        claims=critic._extract_claims(output),
        research_output=output,
    )

    assert report["results"][0]["status"] == "consistent"
    assert report["results"][0]["observation_count"] == 1

def test_financial_consistency_preserves_distinct_source_observations():
    critic = make_critic()
    output = make_research_output(
        observations=[
            {
                "metric": "current_price",
                "value": 125.5,
                "ticker": "AAPL",
                "retrieval_id": "snapshot-123",
                "unit": "USD",
                "operation": "overview",
            },
            {
                "metric": "current_price",
                "value": 125.5,
                "ticker": "AAPL",
                "retrieval_id": "snapshot-123",
                "unit": "USD",
                "operation": "valuation",
            },
        ],
    )

    report = critic._check_financial_data_consistency(
        claims=critic._extract_claims(output),
        research_output=output,
    )

    assert report["results"][0]["status"] == "consistent"
    assert report["results"][0]["observation_count"] == 2

