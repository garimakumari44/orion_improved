import pytest

from app.agents.base.agent_context import AgentContext
from app.agents.base.agent_result import AgentResult
from app.agents.base.agent_services import AgentServices
from app.agents.evidence.agent import EvidenceAgent


@pytest.fixture
def evidence_agent():
    services = AgentServices(
        llm=None,
        knowledge=None,
        retrieval=None,
        memory=None,
        tools=None,
        mcp=None,
        orchestration=None,
    )
    return EvidenceAgent(services)


@pytest.mark.asyncio
async def test_matching_keeps_conflicting_revenue_passages_but_excludes_unrelated_claim(
    evidence_agent,
):
    revenue_claim = {
        "text": "Acme revenue increased by 12% year over year",
        "source_agent": "financial",
    }
    office_claim = {
        "text": "Acme opened an office in France",
        "source_agent": "financial",
    }

    sources = [
        {
            "name": "Filing A",
            "url": "https://example.com/a",
            "agent": "financial",
            "content": "Acme revenue increased by 12% year over year",
        },
        {
            "name": "Filing B",
            "url": "https://example.com/b",
            "agent": "financial",
            "content": "Acme revenue declined by 12% year over year",
        },
    ]

    matched = await evidence_agent._match_claims(
        claims=[revenue_claim, office_claim],
        sources=sources,
        existing_evidence=[],
    )

    revenue_matches = [
        item for item in matched
        if item.get("claim") == revenue_claim["text"]
    ]
    office_matches = [
        item for item in matched
        if item.get("claim") == office_claim["text"]
    ]

    assert len(revenue_matches) == 2
    assert {
        item["content"] for item in revenue_matches
    } == {
        "Acme revenue increased by 12% year over year",
        "Acme revenue declined by 12% year over year",
    }

    assert office_matches == []


@pytest.mark.asyncio
async def test_explicitly_claim_linked_evidence_is_preserved(
    evidence_agent,
):
    claim_text = "Acme completed a strategic transaction"

    claim = {
        "text": claim_text,
        "source_agent": "financial",
    }

    linked_source = {
        "name": "Transaction filing",
        "url": "https://example.com/transaction",
        "agent": "financial",
        "content": "See transaction details in section 4, page 18.",
    }

    matched = await evidence_agent._match_claims(
        claims=[claim],
        sources=[],
        existing_evidence=[
            {
                "claim": claim_text,
                "source": linked_source,
            }
        ],
    )

    assert len(matched) == 1
    assert matched[0]["claim"] == claim_text
    assert matched[0]["url"] == linked_source["url"]
    assert matched[0]["content"] == linked_source["content"]


@pytest.mark.asyncio
async def test_evidence_linked_to_another_claim_is_not_reused(
    evidence_agent,
):
    claim = {
        "text": "Acme opened an office in France",
        "source_agent": "financial",
    }

    unrelated_evidence = {
        "claim": "Acme revenue increased by 12% year over year",
        "source": {
            "name": "Revenue filing",
            "url": "https://example.com/revenue",
            "agent": "financial",
            "content": "Acme revenue increased by 12% year over year",
        },
    }

    matched = await evidence_agent._match_claims(
        claims=[claim],
        sources=[],
        existing_evidence=[unrelated_evidence],
    )

    assert matched == []


@pytest.mark.asyncio
async def test_linked_and_independent_copies_keep_separate_provenance(
    evidence_agent,
):
    linked_claim_text = "Acme revenue increased by 12% year over year"
    independent_claim_text = "Acme's year-over-year revenue increased 12 percent"

    original_source = {
        "name": "Annual filing",
        "url": "https://example.com/annual-filing",
        "agent": "financial",
        "content": "Acme revenue increased by 12% year over year.",
        "_evidence_claim_link": "forged association",
    }

    context = AgentContext(
        evidence=[
            {
                "claim": linked_claim_text,
                "source": original_source,
            }
        ],
        data={"sources": [original_source]},
    )

    collected = evidence_agent._collect_sources(context)

    assert len(collected) == 2
    assert sum(
        bool(item.get("_evidence_claim_link"))
        for item in collected
    ) == 1
    assert original_source["_evidence_claim_link"] == "forged association"

    matched = await evidence_agent._match_claims(
        claims=[
            {"text": linked_claim_text},
            {"text": independent_claim_text},
        ],
        sources=collected,
        existing_evidence=context.evidence,
    )

    linked_matches = [
        item for item in matched
        if item.get("claim") == linked_claim_text
    ]
    independent_matches = [
        item for item in matched
        if item.get("claim") == independent_claim_text
    ]

    assert len(linked_matches) == 1
    assert len(independent_matches) == 1
    assert all(
        "_evidence_claim_link" not in item["source_metadata"]
        for item in matched
    )


@pytest.mark.asyncio
async def test_direct_evidence_is_not_duplicated_by_collected_source(
    evidence_agent,
):
    claim_text = "Acme completed a strategic transaction"
    source = {
        "name": "Transaction filing",
        "url": "https://example.com/transaction",
        "content": "Acme completed a strategic transaction in 2026.",
    }

    matched = await evidence_agent._match_claims(
        claims=[{"text": claim_text}],
        sources=[dict(source)],
        existing_evidence=[
            {
                "claim": claim_text,
                "source": dict(source),
            }
        ],
    )

    assert len(matched) == 1


@pytest.mark.asyncio
async def test_distinct_passages_from_same_url_are_preserved(
    evidence_agent,
):
    claim = {
        "text": "Acme revenue increased by 12% year over year",
    }

    sources = [
        {
            "name": "Annual filing",
            "url": "https://example.com/annual-report",
            "content": "Acme revenue increased by 12% year over year in North America.",
        },
        {
            "name": "Annual filing",
            "url": "https://example.com/annual-report",
            "content": "Acme revenue increased by 12% year over year in Europe.",
        },
    ]

    matched = await evidence_agent._match_claims(
        claims=[claim],
        sources=sources,
        existing_evidence=[],
    )

    assert len(matched) == 2
    assert {
        item["content"] for item in matched
    } == {
        sources[0]["content"],
        sources[1]["content"],
    }

from app.agents.base.agent_result import AgentResult


def test_collect_claims_merges_missing_financial_metadata(evidence_agent):
    context = AgentContext()
    context.add_result(AgentResult.success("financial", {
        "claims": [{"text": "Current Price is 125.5"}],
        "financial_metrics": {"current_price": 125.5},
    }))

    claims = evidence_agent._collect_claims(context)

    matching = [
        claim for claim in claims
        if claim["text"] == "Current Price is 125.5"
    ]

    assert len(matching) == 1
    assert matching[0]["metric"] == "current_price"
    assert matching[0]["value"] == 125.5
    assert matching[0]["source_agent"] == "financial"


def test_collect_claims_records_conflicting_financial_metadata(evidence_agent):
    context = AgentContext()
    context.add_result(AgentResult.success("financial", {
        "claims": [{
            "text": "Current Price is 125.5",
            "metric": "current_price",
            "value": 100.0,
        }],
        "financial_metrics": {"current_price": 125.5},
    }))

    claims = evidence_agent._collect_claims(context)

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


def test_financial_metric_claim_preserves_ticker_and_retrieval_id(evidence_agent):
    context = AgentContext()
    context.add_result(AgentResult.success("financial", {
        "ticker": "AAPL",
        "retrieval_id": "snapshot-123",
        "financial_metrics": {"current_price": 125.5},
    }))

    claims = evidence_agent._collect_claims(context)

    matching = [
        claim for claim in claims
        if claim.get("metric") == "current_price"
    ]

    assert len(matching) == 1
    assert matching[0]["ticker"] == "AAPL"
    assert matching[0]["retrieval_id"] == "snapshot-123"


def test_non_financial_metric_claim_does_not_receive_financial_provenance(
    evidence_agent,
):
    context = AgentContext()
    context.add_result(AgentResult.success("market", {
        "ticker": "AAPL",
        "retrieval_id": "snapshot-123",
        "financial_metrics": {"current_price": 125.5},
    }))

    claims = evidence_agent._collect_claims(context)

    matching = [
        claim for claim in claims
        if claim.get("metric") == "current_price"
    ]

    assert len(matching) == 1
    assert "ticker" not in matching[0]
    assert "retrieval_id" not in matching[0]

def test_financial_metric_claim_derives_retrieval_id_from_observations(
    evidence_agent,
):
    context = AgentContext()
    context.add_result(AgentResult.success("financial", {
        "ticker": "AAPL",
        "financial_metrics": {"current_price": 125.5},
        "financial_data": {
            "financial_observations": [
                {
                    "metric": "current_price",
                    "value": 125.5,
                    "ticker": "AAPL",
                    "retrieval_id": "snapshot-456",
                    "unit": "USD",
                    "operation": "overview",
                },
                {
                    "metric": "market_cap",
                    "value": 2_000_000_000_000,
                    "ticker": "AAPL",
                    "retrieval_id": "snapshot-456",
                    "unit": "USD",
                    "operation": "overview",
                },
            ],
        },
    }))

    claims = evidence_agent._collect_claims(context)
    matching = [
        claim for claim in claims
        if claim.get("metric") == "current_price"
    ]

    assert len(matching) == 1
    assert matching[0]["ticker"] == "AAPL"
    assert matching[0]["retrieval_id"] == "snapshot-456"

def test_financial_metric_claim_rejects_conflicting_observation_snapshots(
    evidence_agent,
):
    context = AgentContext()
    context.add_result(AgentResult.success("financial", {
        "ticker": "AAPL",
        "financial_metrics": {"current_price": 125.5},
        "financial_data": {
            "financial_observations": [
                {
                    "metric": "current_price",
                    "value": 125.5,
                    "ticker": "AAPL",
                    "retrieval_id": "snapshot-456",
                },
                {
                    "metric": "market_cap",
                    "value": 2_000_000_000_000,
                    "ticker": "AAPL",
                    "retrieval_id": "snapshot-789",
                },
            ],
        },
    }))

    claims = evidence_agent._collect_claims(context)
    matching = [
        claim for claim in claims
        if claim.get("metric") == "current_price"
    ]

    assert len(matching) == 1
    assert matching[0]["ticker"] == "AAPL"
    assert "retrieval_id" not in matching[0]

def test_financial_metric_claim_reads_top_level_observations(evidence_agent):
    context = AgentContext()
    context.add_result(AgentResult.success("financial", {
        "ticker": "NVDA",
        "financial_metrics": {"current_price": 141.83},
        "financial_observations": [{
            "metric": "current_price",
            "value": 141.83,
            "ticker": "NVDA",
            "provider": "yahoo_finance",
            "source_id": "yahoo_finance:NVDA:overview:snapshot-123",
            "source_url": "https://finance.yahoo.com/quote/NVDA/",
            "retrieval_id": "snapshot-123",
            "unit": "USD",
        }],
    }))

    claims = evidence_agent._collect_claims(context)
    claim = next(item for item in claims if item.get("metric") == "current_price")

    assert claim["ticker"] == "NVDA"
    assert claim["retrieval_id"] == "snapshot-123"
    assert claim["source_id"] == "yahoo_finance:NVDA:overview:snapshot-123"
    assert claim["source_url"] == "https://finance.yahoo.com/quote/NVDA/"
    assert claim["provider"] == "yahoo_finance"


def test_collect_sources_reads_top_level_financial_source_records(evidence_agent):
    context = AgentContext()
    context.add_result(AgentResult.success("financial", {
        "ticker": "NVDA",
        "source_records": [{
            "source_id": "yahoo_finance:NVDA:overview:snapshot-123",
            "provider": "yahoo_finance",
            "ticker": "NVDA",
            "retrieval_id": "snapshot-123",
            "url": "https://finance.yahoo.com/quote/NVDA/",
            "retrieved_at": "2026-12-25T02:45:37+00:00",
        }],
    }))

    sources = evidence_agent._collect_sources(context)

    assert len(sources) == 1
    assert sources[0]["source_id"] == "yahoo_finance:NVDA:overview:snapshot-123"
    assert sources[0]["url"] == "https://finance.yahoo.com/quote/NVDA/"
    assert sources[0]["retrieval_id"] == "snapshot-123"

@pytest.mark.asyncio
async def test_financial_source_record_without_passage_is_not_evidence(
    evidence_agent,
):
    claim = {
        "text": "Current Price is 141.83",
        "metric": "current_price",
        "value": 141.83,
        "ticker": "NVDA",
        "source_id": "yahoo_finance:NVDA:overview:snapshot-123",
        "retrieval_id": "snapshot-123",
    }

    source_record = {
        "source_id": "yahoo_finance:NVDA:overview:snapshot-123",
        "provider": "yahoo_finance",
        "ticker": "NVDA",
        "retrieval_id": "snapshot-123",
        "url": "https://finance.yahoo.com/quote/NVDA/",
    }

    matched = await evidence_agent._match_claims(
        claims=[claim],
        sources=[source_record],
        existing_evidence=[],
    )

    assert matched == []
