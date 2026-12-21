"""Aggregate source-passage judgments into an auditable claim report."""
from __future__ import annotations

from typing import Any

from app.agents.evidence.verification_service import (
    VERSION, PassageVerifier, normalize, passage_of, source_locator,
)


class VerificationEngine:
    def __init__(self, passage_verifier: PassageVerifier | None = None):
        self.passage_verifier = passage_verifier or PassageVerifier()

    async def verify(self, claims: list[Any], context: Any | None = None) -> dict[str, Any]:
        evidence_items = self._collect_evidence(context)
        results = []
        judge_budget = self.passage_verifier.max_judgments
        for index, raw in enumerate(claims):
            claim = raw if isinstance(raw, dict) else {"text": str(raw)}
            text = str(claim.get("text") or claim.get("claim") or "").strip()
            attached = self._as_evidence_list(claim.get("evidence"))
            related = [*attached, *self._find_related_evidence(text, evidence_items)]
            seen = set()
            evaluated = []
            for item in related:
                key = (str(item.get("url") or item.get("source_url") or item.get("source_id") or item.get("source")), passage_of(item))
                if key in seen:
                    continue
                seen.add(key)
                # Preserve multiple distinct sources, including conflicting ones.
                verdict = await self.passage_verifier.evaluate(text, item, allow_judge=judge_budget > 0)
                if verdict["method"] == "llm_judge":
                    judge_budget -= 1
                evaluated.append({
                    "source": item.get("source") or item.get("provider"),
                    "url": item.get("url") or item.get("source_url"),
                    "source_id": item.get("source_id"),
                    "document": item.get("document") or item.get("title"),
                    "date": item.get("date"),
                    "passage": passage_of(item),
                    **verdict,
                })
            statuses = {item["support_status"] for item in evaluated}
            if "contradicted" in statuses:
                status, reason = "conflicting", "At least one retained passage contradicts the claim."
            elif "supported" in statuses:
                status, reason = "verified", "At least one retained passage supports the claim; source authenticity is not established."
            elif "needs_review" in statuses:
                status, reason = "needs_review", "No retained passage has an established support or contradiction verdict."
            else:
                status, reason = "unsupported", "No usable source-linked passage was available."
            results.append({
                "claim_id": str(index), "claim": text, "source_agent": claim.get("source_agent"),
                "status": status, "verified": status == "verified",
                "evidence_count": sum(bool(e["passage"]) and e["source_reference_present"] for e in evaluated),
                "evidence": evaluated, "reason": reason, "confidence": None,
            })
        counts = {status: sum(item["status"] == status for item in results)
                  for status in ("verified", "needs_review", "unsupported", "conflicting")}
        total = len(results)
        return {
            "verification_version": VERSION,
            "total_claims": total, **{f"{k}_count": v for k, v in counts.items()},
            "verified": [r for r in results if r["verified"]],
            "failed": [r for r in results if not r["verified"]],
            "results": results,
            "verification_score": round(counts["verified"] / total, 4) if total else None,
            "verification_score_definition": "Passage-supported / extracted claims, not factual accuracy",
            "source_authenticity_checked": False,
            "judge_calls": self.passage_verifier.max_judgments - judge_budget,
        }

    @staticmethod
    def _as_evidence_list(value: Any) -> list[dict[str, Any]]:
        if isinstance(value, dict):
            return [value]
        return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []

    def _collect_evidence(self, context: Any | None) -> list[dict[str, Any]]:
        if context is None:
            return []
        collected = self._as_evidence_list(getattr(context, "evidence", None))
        getter = getattr(context, "get_data", None)
        if callable(getter):
            collected += self._as_evidence_list(getter("evidence", []))
        return collected

    @staticmethod
    def _find_related_evidence(claim: str, evidence: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [item for item in evidence if claim.strip() and normalize(str(item.get("claim") or item.get("claim_text") or "")) == normalize(claim)]
