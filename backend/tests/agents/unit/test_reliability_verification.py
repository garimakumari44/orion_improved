from types import SimpleNamespace

import pytest

from app.agents.critic.verification import VerificationEngine
from app.agents.evidence.evidence_matching import EvidenceMatcher


@pytest.mark.asyncio
async def test_source_url_without_passage_is_not_verified():
    result = await VerificationEngine().verify(
        [{"text": "Revenue increased by 12%", "evidence": [{"url": "https://example.com"}]}]
    )
    assert result["verified_count"] == 0
    assert result["results"][0]["status"] == "unsupported"


@pytest.mark.asyncio
async def test_passage_without_semantic_verdict_needs_review():
    result = await VerificationEngine().verify(
        [{"text": "Revenue increased by 12%"}],
        context=SimpleNamespace(evidence=[{
            "claim": "Revenue increased by 12%",
            "source": "Annual report",
            "url": "https://example.com/report",
            "content": "Revenue increased year over year."
        }]),
    )
    assert result["verified_count"] == 0
    assert result["needs_review_count"] == 1
    assert result["results"][0]["status"] == "needs_review"


@pytest.mark.asyncio
async def test_upstream_support_verdict_cannot_verify_unestablished_claim():
    result = await VerificationEngine().verify(
        [{"text": "Revenue increased by 12%", "evidence": [{
            "source": "Annual report",
            "url": "https://example.com/report",
            "content": "Revenue increased by 12% year over year.",
            "support_status": "supported"
        }]}]
    )
    assert result["verified_count"] == 0
    assert result["results"][0]["status"] == "needs_review"


@pytest.mark.asyncio
async def test_upstream_contradiction_is_not_trusted():
    result = await VerificationEngine().verify(
        [{"text": "Revenue increased by 12%", "evidence": [{
            "source": "Annual report",
            "url": "https://example.com/report",
            "content": "Revenue declined by 12% year over year.",
            "support_status": "contradicted"
        }]}]
    )
    assert result["conflicting_count"] == 0
    assert result["results"][0]["status"] == "needs_review"


@pytest.mark.asyncio
async def test_evidence_matcher_requires_passage_and_verdict():
    matcher = EvidenceMatcher()
    result = await matcher.verify({"text": "A claim", "evidence": {
        "source": "Filing", "url": "https://example.com", "content": "Some passage"
    }})
    assert result["verified"] is False
    assert result["status"] == "needs_review"



@pytest.mark.asyncio
async def test_no_claims_does_not_create_a_zero_accuracy_score():
    result = await VerificationEngine().verify([])
    assert result["total_claims"] == 0
    assert result["verification_score"] is None


@pytest.mark.asyncio
async def test_citation_manager_does_not_create_blank_citation():
    from app.agents.evidence.citation_manager import CitationManager

    citations = await CitationManager().create([
        {"claim": "A claim without a source"},
        {"claim": "A sourced claim", "source": "Annual report", "url": "https://example.com/report"},
    ])
    assert len(citations) == 1
    assert citations[0]["claim"] == "A sourced claim"


def test_source_presence_does_not_generate_confidence():
    assert EvidenceMatcher.calculate_confidence({"url": "https://example.com"}) is None
