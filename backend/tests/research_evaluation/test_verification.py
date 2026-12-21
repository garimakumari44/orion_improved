import asyncio
import json
from types import SimpleNamespace

import pytest

from app.agents.critic.verification import VerificationEngine
from app.agents.evidence.verification_service import PassageVerifier
from app.research_evaluation.benchmark_runner import run_benchmark

@pytest.mark.asyncio
async def test_regression_cases_and_baseline():
    result = await run_benchmark()
    assert result["baseline"]["false_accepts"] > 0
    assert result["current"]["false_accepts"] == 0
    assert result["current"]["correct"] > result["baseline"]["correct"]
    assert result["current"]["correct"] < result["current"]["total"]  # known semantic limitations

@pytest.mark.asyncio
async def test_attached_evidence_does_not_hide_context_contradiction():
    claim = "Acme revenue increased by 12% year over year"
    a = {"url":"https://example.com/a", "passage":claim}
    b = {"url":"https://example.com/b", "claim":claim, "passage":"Acme revenue fell by 12% year over year"}
    result = await VerificationEngine().verify([{"text":claim,"evidence":[a]}], SimpleNamespace(evidence=[b]))
    assert result["results"][0]["status"] == "conflicting"
    assert len(result["results"][0]["evidence"]) == 2

@pytest.mark.asyncio
@pytest.mark.parametrize("response", [
    "not JSON",
    json.dumps({"verdict":"supported","quote":"a fabricated quotation","reason":"fake"}),
    json.dumps({"verdict":"malformed","quote":"Revenue was reported as ten million dollars","reason":"fake"}),
])
async def test_bad_judge_output_abstains(response):
    verifier = PassageVerifier(lambda *a, **k: response, "test")
    result = await verifier.evaluate("Acme had $10 million revenue", {"url":"https://example.com","passage":"Revenue was reported as ten million dollars"}, allow_judge=True)
    assert result["support_status"] == "needs_review"

@pytest.mark.asyncio
async def test_judge_quote_and_budget():
    calls=[]
    def judge(*args, **kwargs):
        calls.append(kwargs)
        return json.dumps({"verdict":"supported","quote":"Revenue was reported as ten million dollars","reason":"The passage states the amount."})
    engine=VerificationEngine(PassageVerifier(judge,"test",max_judgments=1))
    claim={"text":"Acme had $10 million revenue","evidence":[{"url":"https://example.com","passage":"Revenue was reported as ten million dollars"}]}
    result=await engine.verify([claim,claim])
    assert len(calls)==1
    assert result["results"][0]["status"]=="verified"
    assert result["results"][1]["status"]=="needs_review"
    assert result["judge_calls"]==1

@pytest.mark.asyncio
async def test_judge_exception_fails_closed():
    def judge(*a, **kw):
        raise RuntimeError("unavailable")
    verifier=PassageVerifier(judge,"test")
    value=await verifier.evaluate("Acme had revenue",{"url":"https://example.com","passage":"Company data available."},allow_judge=True)
    assert value["support_status"]=="needs_review"

@pytest.mark.asyncio
async def test_question_is_not_an_asserted_fact():
    claim = "Acme revenue increased by 12% year over year"
    value = await PassageVerifier().evaluate(claim, {"url":"https://example.com", "passage":claim+"?"})
    assert value["support_status"] == "needs_review"
