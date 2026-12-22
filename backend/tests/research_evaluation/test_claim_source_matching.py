import pytest

from app.agents.base.agent_context import AgentContext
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
