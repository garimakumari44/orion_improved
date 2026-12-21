"""
app/agents/evidence/evidence_matching.py

Evidence Matching Engine.

Maps research claims to supporting evidence sources.
"""

from __future__ import annotations

from typing import Any


class EvidenceMatcher:
    """
    Connects:

        Claim
          |
        Evidence
          |
        Source
    """

    async def match(
        self,
        claims: list[dict[str, Any]],
        sources: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """
        Match claims against available sources.

        This remains a lightweight fallback matcher.

        EvidenceAgent performs stronger source association before
        calling this fallback.
        """

        results: list[dict[str, Any]] = []

        for claim in claims:

            if not isinstance(
                claim,
                dict,
            ):
                continue

            matched_source = self.find_source(
                claim,
                sources,
            )

            results.append(
                {
                    "claim": claim.get(
                        "text"
                    ),
                    "claim_data": claim,
                    "source_id": matched_source.get("source_id") if matched_source else None,
                    "source": (
                        matched_source.get(
                            "name"
                        )
                        or matched_source.get(
                            "title"
                        )
                        or matched_source.get(
                            "provider"
                        )
                        if matched_source
                        else None
                    ),
                    "provider": (
                        matched_source.get(
                            "provider"
                        )
                        if matched_source
                        else None
                    ),
                    "url": (
                        matched_source.get(
                            "url"
                        )
                        if matched_source
                        else None
                    ),
                    "document": (
                        matched_source.get(
                            "document"
                        )
                        or matched_source.get(
                            "title"
                        )
                        if matched_source
                        else None
                    ),
                    "date": (
                        matched_source.get(
                            "date"
                        )
                        if matched_source
                        else None
                    ),
                    "content": (
                        matched_source.get("passage")
                        or matched_source.get("content")
                        or matched_source.get(
                            "excerpt"
                        )
                        or matched_source.get("snippet")
                        if matched_source
                        else None
                    ),
                    "confidence": self.calculate_confidence(
                        matched_source
                    ),
                }
            )

        return results

    async def verify(
        self,
        claim: dict[str, Any],
    ) -> dict[str, Any]:
        """Check supplied passages without trusting producer verdicts."""
        from .verification_service import PassageVerifier

        if not isinstance(claim, dict):
            return {"claim": claim, "verified": False, "status": "unsupported",
                    "reason": "Invalid claim format"}
        items = claim.get("evidence")
        items = items if isinstance(items, list) else [items]
        text = str(claim.get("text") or claim.get("claim") or "")
        verdicts = [await PassageVerifier().evaluate(text, item)
                    for item in items if isinstance(item, dict)]
        statuses = {item["support_status"] for item in verdicts}
        status = ("conflicting" if "contradicted" in statuses else
                  "verified" if "supported" in statuses else
                  "needs_review" if "needs_review" in statuses else "unsupported")
        return {"claim": claim, "verified": status == "verified", "status": status,
                "evidence_count": len(verdicts), "results": verdicts,
                "reason": "; ".join(v["reason"] for v in verdicts) or "No evidence passage."}

    def find_source(
        self,
        claim: dict[str, Any],
        sources: list[dict[str, Any]],
    ) -> dict[str, Any] | None:
        """
        Lightweight keyword fallback.

        Prefer explicit source-agent relationships whenever
        possible.
        """

        if not isinstance(
            claim,
            dict,
        ):
            return None

        claim_agent = claim.get(
            "source_agent"
        )

        claim_text = str(
            claim.get(
                "text",
                ""
            )
        ).lower()

        # -----------------------------------------------------
        # First: source-agent relationship
        # -----------------------------------------------------

        if claim_agent:

            for source in sources:

                if not isinstance(
                    source,
                    dict,
                ):
                    continue

                if (
                    source.get(
                        "agent"
                    )
                    == claim_agent
                ):
                    return source

                if (
                    source.get(
                        "source_agent"
                    )
                    == claim_agent
                ):
                    return source

        # -----------------------------------------------------
        # Second: keyword fallback
        # -----------------------------------------------------

        keywords = [
            word
            for word in claim_text.split()
            if len(word) >= 4
        ]

        if not keywords:
            return None

        for source in sources:

            if not isinstance(
                source,
                dict,
            ):
                continue

            source_text = str(
                source
            ).lower()

            if any(
                word in source_text
                for word in keywords
            ):
                return source

        return None

    @staticmethod
    def calculate_confidence(
        source: dict[str, Any] | None,
    ) -> float | None:
        """Do not infer claim confidence from source presence.

        Source quality and claim support are separate measurements. Until a
        calibrated verifier evaluates the passage, confidence is unknown.
        """
        return None
