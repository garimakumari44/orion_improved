# Orion Research Reliability

## Current implementation changes

- Claim verification no longer assigns confidence from the number of attached evidence records.
- A source URL without a retained passage is classified as `unsupported`.
- A source-linked passage without an explicit semantic support verdict is classified as `needs_review`.
- Only an explicit `supported` / `entailed` verdict is classified as `verified`.
- Explicit contradiction verdicts are classified as `conflicting`.
- Unmatched claims are retained in the Evidence Agent output rather than silently dropped.
- Citation generation skips entries without any source/document reference.
- Critic claim extraction now searches the Evidence Agent result structure as well as top-level research claims.
- Evidence confidence is left unknown until a calibrated verifier evaluates claim support; source presence alone no longer earns a numeric confidence value.
- The UI includes a Research Reliability page for the selected research run. It reads persisted research results and displays available claim verdicts without inventing metrics.

## Status meanings

| Status | Meaning |
| --- | --- |
| `verified` | An evidence verifier explicitly judged a retained passage to support the claim. |
| `needs_review` | A source and passage exist, but semantic support has not been established. |
| `unsupported` | No usable source-linked passage exists, or evidence was explicitly judged not to support the claim. |
| `conflicting` | An evidence verifier explicitly judged a passage to contradict the claim. |

## Important limitation

This change makes the current pipeline more conservative; it does not yet provide semantic entailment verification by itself. Orion still needs an independently evaluated verifier (model-based or a suitable NLI model), source freshness checks, and a labeled benchmark before it can claim factual accuracy. Do not treat source presence, lexical overlap, or an LLM's self-reported confidence as proof.

## Tests

Focused unit tests:

```bash
cd backend
python -m pytest tests/agents/unit/test_reliability_verification.py -q
```

The existing `tests/agents/unit/test_critic_agent.py` has a stale import of `app.agents.critic.critic_agent`; the current implementation is in `app.agents.critic.agent`. That pre-existing test issue is not hidden by this change.

## Passage verifier v2

The current upgrade replaces producer-supplied support labels with a shared
PassageVerifier used by EvidenceAgent and CriticAgent. It retains multiple
source passages, merges attached and context evidence, checks full-statement
matches and a deliberately narrow comparable percentage-change grammar, and
abstains otherwise. Critic results include method, quote, reason, source locator
and version. No confidence is inferred from citations; legacy numeric
AgentResult fields are set to a conservative sentinel of 0 with metadata
confidence_calibrated=false. The investment committee prompt is instructed not
to treat unresolved claims as facts; final generated reports are not yet
independently reverified.

Optional semantic evaluation: export ORION_VERIFIER_MODEL to a model ID
supported by Orion's existing LLMManager. The critic uses at most 8 judge
requests per verification run, a 20-second per-call wait, a strict JSON result
and a verbatim quote requirement. The requested model is recorded, not the
actual provider fallback model. A failed or malformed judgment becomes
needs_review. This mode is off by default and has not been benchmarked against
a real model. A judge can still be wrong or share the generator's biases.

### Offline regression results

Run from backend:

~~~bash
python -m app.research_evaluation.benchmark_runner
python -m pytest tests/agents/unit/test_reliability_verification.py tests/research_evaluation tests/mcp/test_inbound_server.py -q
~~~

The 24 hand-labeled synthetic fixtures exercise correct quotes, comparison
periods, direction, conflicting sources, missing passages, forged support
labels and harder semantic cases. The v1 baseline reproduces the previous
trust-label policy on this data.

| Metric | Baseline | Current deterministic |
| --- | ---: | ---: |
| Exact status matches | 7/24 | 20/24 |
| False accepts among fixtures | 14 | 0 |
| Support precision | 3/17 (17.6%) | 3/3 (100%) |
| Support recall | 3/5 (60%) | 3/5 (60%) |
| Conflict recall | 1/5 (20%) | 3/5 (60%) |

The benchmark is intentionally small and adversarial, not representative of
live research. Four cases are missed: paraphrase, semantic negation, unit
conversion, and a dollar amount contradiction. All four abstain rather than
false-accept. This does not establish financial factual accuracy, source
authentication, freshness, or model calibration. There are no live provider
results in this benchmark.

The Research Reliability page displays this actual benchmark from
GET /api/evaluation/verification-benchmark and separately displays saved
claim verification for the selected research run. Older positive labels are
marked review-needed until re-run. Select a research run from the existing
workspace; no database migration is required for the benchmark.

Next: establish true retrieval provenance (passage hashes, source timestamps,
retrieval metadata), independent source availability/freshness verification,
structured financial value reconciliation, a human-reviewed held-out real
research dataset, final report verification, and model/provider comparisons
including latency and cost. Do not report fixture accuracy as Orion's factual
accuracy.
