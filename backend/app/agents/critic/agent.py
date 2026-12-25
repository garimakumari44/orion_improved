"""
app/agents/critic/agent.py

Critic / Research Quality Control Agent.

Canonical architecture:

    ExecutionEngine
          |
          v
      AgentContext
          |
          v
      CriticAgent
          |
          +── upstream AgentResults
          +── VerificationEngine
          +── HallucinationDetector
          +── deterministic quality evaluation
          |
          v
      AgentResult

Responsibilities
----------------
- Evaluate research outputs produced by upstream agents.
- Verify claims.
- Detect potential hallucinations.
- Evaluate evidence quality.
- Evaluate reasoning/reliability signals.
- Produce a canonical AgentResult.
"""

from __future__ import annotations

import inspect
import logging
import math
from typing import Any

from app.agents.base.agent_context import AgentContext
from app.agents.base.agent_result import AgentResult
from app.agents.base.agent_services import AgentServices
from app.agents.base.base_agent import BaseAgent

from .verification import VerificationEngine
from app.agents.evidence.verification_service import PassageVerifier
import os
from .hallucination import HallucinationDetector


logger = logging.getLogger(__name__)


class CriticAgent(BaseAgent):
    """
    Research quality-control agent.

    The CriticAgent consumes upstream research through the canonical
    AgentContext and returns a canonical AgentResult.

    It intentionally does not own orchestration. Dependency resolution,
    task scheduling, lifecycle management, and execution are handled by
    AgentManager / ExecutionEngine.
    """

    # =====================================================================
    # Agent metadata
    # =====================================================================

    agent_id = "critic"

    category = "research"

    display_name = "Research Critic Agent"

    description = (
        "Evaluates research outputs for factual reliability, "
        "evidence quality, reasoning quality, hallucination risk, "
        "and overall research integrity."
    )

    capabilities = [
        "research.critique",
        "research.verification",
        "research.hallucination_detection",
        "research.quality_control",
    ]

    # =====================================================================
    # Initialization
    # =====================================================================

    def __init__(
        self,
        services: AgentServices,
        verifier: VerificationEngine | None = None,
        hallucination_detector: HallucinationDetector | None = None,
    ) -> None:
        """
        Initialize CriticAgent.

        AgentManager injects the canonical AgentServices instance.
        """

        super().__init__(
            services=services,
        )

        self.verifier = (
            verifier
            if verifier is not None
            else VerificationEngine(PassageVerifier(
                judge=services.llm.generate if os.getenv("ORION_VERIFIER_MODEL") else None,
                model=os.getenv("ORION_VERIFIER_MODEL"),
            ))
        )

        self.hallucination_detector = (
            hallucination_detector
            if hallucination_detector is not None
            else HallucinationDetector()
        )

    # =====================================================================
    # Canonical execution entrypoint
    # =====================================================================

    async def run(
        self,
        context: AgentContext,
    ) -> AgentResult:
        """
        Canonical BaseAgent execution entrypoint.

        Reads upstream research from AgentContext, performs verification
        and hallucination detection, and returns AgentResult.
        """

        if context is None:
            raise ValueError(
                "AgentContext is required for CriticAgent"
            )

        task_id = getattr(
            context,
            "task_id",
            None,
        )

        research_id = getattr(
            context,
            "research_id",
            None,
        )

        logger.info(
            "CRITIC AGENT START | "
            "context_object_id=%s | "
            "task_id=%r | "
            "research_id=%r",
            id(context),
            task_id,
            research_id,
        )

        try:
            # =============================================================
            # 1. Collect upstream research
            # =============================================================

            research_output = self._collect_research_output(
                context=context,
            )

            if not research_output:
                raise ValueError(
                    "No upstream research output is available "
                    "in AgentContext for CriticAgent."
                )

            # =============================================================
            # 2. Run critic analysis
            # =============================================================

            result = await self.analyze(
                research_output=research_output,
                context=context,
            )

            # =============================================================
            # 3. Store critic result in context
            # =============================================================

            context.set_data(
                "critic",
                result,
            )

            context.set_data(
                "critic_analysis",
                result,
            )

            # =============================================================
            # 4. Return canonical AgentResult
            # =============================================================

            logger.info(
                "CRITIC AGENT COMPLETED | "
                "context_object_id=%s | "
                "task_id=%r | "
                "research_id=%r",
                id(context),
                task_id,
                research_id,
            )

            return AgentResult.success(
                agent_name=self.agent_id,
                task_id=task_id,
                data=result,
                confidence=0.0,
                metadata={"confidence_calibrated": False},
            )

        except Exception as exc:

            logger.exception(
                "CRITIC AGENT FAILED | "
                "task_id=%r | "
                "research_id=%r | "
                "exception_type=%s | "
                "exception=%s",
                task_id,
                research_id,
                type(exc).__name__,
                str(exc),
            )

            return AgentResult.failure(
                agent_name=self.agent_id,
                task_id=task_id,
                error=str(exc),
            )

    # =====================================================================
    # Research output resolution
    # =====================================================================

    def _collect_research_output(
        self,
        context: AgentContext,
    ) -> dict[str, Any]:
        """
        Collect upstream research from AgentContext.

        The critic should primarily consume canonical AgentContext data
        rather than directly reaching into repositories or orchestrators.
        """

        output: dict[str, Any] = {}

        # -----------------------------------------------------------------
        # 1. Canonical context data
        # -----------------------------------------------------------------

        context_data = getattr(
            context,
            "data",
            None,
        )

        if isinstance(
            context_data,
            dict,
        ):
            output.update(
                context_data
            )

        # -----------------------------------------------------------------
        # 2. Upstream AgentResults
        # -----------------------------------------------------------------

        agent_results = getattr(
            context,
            "agent_results",
            None,
        )

        if agent_results:

            output[
                "agent_results"
            ] = self._serialize_agent_results(
                agent_results
            )

        # -----------------------------------------------------------------
        # 3. Explicit research output
        # -----------------------------------------------------------------

        research_output = getattr(
            context,
            "research_output",
            None,
        )

        if isinstance(
            research_output,
            dict,
        ):

            output[
                "research_output"
            ] = research_output

        # -----------------------------------------------------------------
        # 4. Metadata fallback
        # -----------------------------------------------------------------

        metadata = getattr(
            context,
            "metadata",
            None,
        )

        if isinstance(
            metadata,
            dict,
        ):

            upstream = metadata.get(
                "research_output"
            )

            if isinstance(
                upstream,
                dict,
            ):

                output[
                    "research_output"
                ] = upstream

        return output

    # =====================================================================
    # Serialization
    # =====================================================================

    def _serialize_agent_results(
        self,
        agent_results: Any,
    ) -> Any:
        """
        Convert AgentResult objects and nested structures into
        serialization-safe dictionaries.
        """

        if isinstance(
            agent_results,
            dict,
        ):

            return {
                key: self._serialize_agent_results(
                    value
                )
                for key, value in agent_results.items()
            }

        if isinstance(
            agent_results,
            list,
        ):

            return [
                self._serialize_agent_results(
                    item
                )
                for item in agent_results
            ]

        if isinstance(
            agent_results,
            tuple,
        ):

            return [
                self._serialize_agent_results(
                    item
                )
                for item in agent_results
            ]

        if isinstance(
            agent_results,
            AgentResult,
        ):

            return {
                "agent_name": agent_results.agent_name,
                "status": str(
                    agent_results.status
                ),
                "task_id": agent_results.task_id,
                "data": agent_results.data,
                "sources": agent_results.sources,
                "confidence": agent_results.confidence,
                "reasoning": agent_results.reasoning,
                "error": agent_results.error,
                "metadata": agent_results.metadata,
            }

        if hasattr(
            agent_results,
            "model_dump",
        ):

            try:
                return agent_results.model_dump(
                    mode="json"
                )
            except TypeError:
                return agent_results.model_dump()

        return agent_results

    # =====================================================================
    # Main critic workflow
    # =====================================================================

    async def analyze(
        self,
        research_output: dict[str, Any],
        context: AgentContext | None = None,
    ) -> dict[str, Any]:
        """
        Main critic workflow.

        Performs:

            1. Claim extraction
            2. Claim verification
            3. Hallucination detection
            4. Quality scoring
            5. Structured result generation
        """

        if not isinstance(
            research_output,
            dict,
        ):
            raise TypeError(
                "research_output must be a dictionary."
            )

        # ================================================================
        # 1. Extract claims
        # ================================================================

        claims = self._extract_claims(
            research_output
        )

        financial_data_consistency = (
            self._check_financial_data_consistency(
                claims=claims,
                research_output=research_output,
            )
        )

        # ================================================================
        # 2. Verification
        # ================================================================

        verification_result = await self._verify_claims(
            claims=claims,
            context=context,
        )

        # ================================================================
        # 3. Hallucination detection
        # ================================================================

        hallucination_result = await self._detect_hallucinations(
            research_output=research_output,
            context=context,
        )

        # ================================================================
        # 4. Deterministic quality assessment
        # ================================================================

        quality = self._calculate_quality(
            verification_result=verification_result,
            hallucination_result=hallucination_result,
            claims=claims,
        )

        # ================================================================
        # 5. Final structured result
        # ================================================================

        return {
            "agent": self.agent_id,

            "status": "completed",

            "claims": claims,

            "verification": verification_result,

            "financial_data_consistency": financial_data_consistency,

            "hallucination": hallucination_result,

            "quality": quality,

            "metadata": {
                "critic_version": "passage_v2",
                "claim_count": len(claims),
                "research_id": (
                    getattr(
                        context,
                        "research_id",
                        None,
                    )
                    if context is not None
                    else None
                ),
            },
        }

    # =====================================================================
    # Claim extraction
    # =====================================================================

    def _extract_claims(
        self,
        research_output: dict[str, Any],
    ) -> list[Any]:
        """Extract explicit claims from research and EvidenceAgent outputs.

        EvidenceAgent packages claims under its own AgentResult. Resolve that
        canonical location as well as legacy top-level locations so the
        critic evaluates the same claims that the evidence stage processed.
        """
        if not isinstance(research_output, dict):
            return []

        def as_list(value: Any) -> list[Any]:
            if isinstance(value, list):
                return value
            if isinstance(value, tuple):
                return list(value)
            return [value] if value is not None else []

        collected: list[dict[str, Any]] = []
        seen: dict[str, dict] = {}

        def add_claim(value: Any, evidence: dict[str, Any] | None = None) -> None:
            if isinstance(value, dict):
                claim = dict(value)
            elif isinstance(value, str):
                claim = {"text": value}
            else:
                return
            text = str(claim.get("text") or claim.get("claim") or "").strip()
            if not text:
                return
            key = " ".join(text.casefold().split())
            own = claim.get("evidence")
            items = own if isinstance(own, list) else ([own] if isinstance(own, dict) else [])
            if evidence is not None:
                items = [*items, evidence]
            if key in seen:
                existing = seen[key]
                existing["evidence"].extend(items)

                conflicts = existing.setdefault(
                    "_claim_metadata_conflicts",
                    {},
                )

                for field, incoming_value in claim.items():
                    if field in {"text", "claim", "evidence"}:
                        continue

                    if incoming_value is None:
                        continue

                    if field not in existing:
                        existing[field] = incoming_value
                        continue

                    existing_value = existing[field]

                    if (
                        field in {"metric", "value"}
                        and existing_value is not None
                        and existing_value != incoming_value
                    ):
                        values = conflicts.setdefault(
                            field,
                            [existing_value],
                        )

                        if incoming_value not in values:
                            values.append(incoming_value)

                if not conflicts:
                    existing.pop("_claim_metadata_conflicts", None)

                return

            claim["evidence"] = items
            seen[key] = claim
            collected.append(claim)

        def scan(value: Any, depth: int = 0) -> None:
            if depth > 5:
                return
            if isinstance(value, list):
                for item in value:
                    scan(item, depth + 1)
                return
            if not isinstance(value, dict):
                return

            claims_value = value.get("claims")
            if claims_value is not None:
                for claim in as_list(claims_value):
                    add_claim(claim)

            evidence_value = value.get("evidence")
            if isinstance(evidence_value, list):
                for evidence in evidence_value:
                    if not isinstance(evidence, dict):
                        continue
                    claim_value = evidence.get("claim_data") or evidence.get("claim") or evidence.get("claim_text")
                    add_claim(claim_value, evidence)

            # Only traverse known result containers to avoid treating
            # arbitrary nested text fields as factual claims.
            for key in ("agent_results", "data", "research_output"):
                child = value.get(key)
                if key == "agent_results" and isinstance(child, dict):
                    for result in child.values():
                        scan(result, depth + 1)
                elif isinstance(child, (dict, list)):
                    scan(child, depth + 1)

        scan(research_output)
        return collected

    # =====================================================================
    # Financial data consistency
    # =====================================================================

    def _check_financial_data_consistency(
        self,
        claims: list[Any],
        research_output: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Compare explicitly identified financial metric claims against
        provenance-backed observations from the same ticker and snapshot.

        This report is deliberately independent of verification quality:
        a provider observation is a consistency signal, not proof of
        factual correctness.
        """

        if not isinstance(claims, list):
            claims = []

        if not isinstance(research_output, dict):
            research_output = {}

        currency_metrics = {
            "current_price",
            "previous_close",
            "open",
            "day_high",
            "day_low",
            "52_week_high",
            "52_week_low",
            "market_cap",
            "enterprise_value",
            "dividend_rate",
        }

        observations: list[dict[str, Any]] = []
        seen_observations: set[str] = set()

        def collect_observations(value: Any, depth: int = 0) -> None:
            if depth > 12:
                return

            if isinstance(value, list):
                for item in value:
                    collect_observations(item, depth + 1)
                return

            if not isinstance(value, dict):
                return

            financial_observations = value.get("financial_observations")
            if isinstance(financial_observations, list):
                for item in financial_observations:
                    if not isinstance(item, dict):
                        continue

                    # Remove repeated copies of the exact same record only.
                    # Preserve distinct source IDs, values, units and snapshots.
                    fingerprint = repr(sorted(item.items()))
                    if fingerprint not in seen_observations:
                        seen_observations.add(fingerprint)
                        observations.append(item)

            for child in value.values():
                if isinstance(child, (dict, list)):
                    collect_observations(child, depth + 1)

        collect_observations(research_output)

        def finite_number(value: Any) -> float | None:
            if isinstance(value, bool) or value is None:
                return None

            if not isinstance(value, (int, float)):
                return None

            try:
                number = float(value)
            except (TypeError, ValueError, OverflowError):
                return None

            return number if math.isfinite(number) else None

        def normalized_text(value: Any) -> str | None:
            if not isinstance(value, str):
                return None
            result = value.strip()
            return result.casefold() if result else None

        results: list[dict[str, Any]] = []

        for claim in claims:
            if not isinstance(claim, dict):
                continue

            metric = normalized_text(claim.get("metric"))

            # Ignore malformed metric types and claims not explicitly
            # identified as financial metrics.
            if metric is None:
                continue

            source_agent = normalized_text(
                claim.get("source_agent") or claim.get("agent")
            )
            field = normalized_text(claim.get("field"))

            if source_agent != "financial" and field != "financial_metrics":
                continue

            claim_value = finite_number(claim.get("value"))
            ticker = normalized_text(claim.get("ticker"))
            retrieval_id = normalized_text(claim.get("retrieval_id"))

            result = {
                "claim": claim.get("text") or claim.get("claim"),
                "metric": metric,
                "claim_value": claim.get("value"),
                "ticker": claim.get("ticker"),
                "retrieval_id": claim.get("retrieval_id"),
                "status": "insufficient_data",
                "reason": None,
                "observation_value": None,
                "observation_count": 0,
            }

            if claim_value is None:
                result["reason"] = "invalid_claim_value"
                results.append(result)
                continue

            if ticker is None or retrieval_id is None:
                result["reason"] = "missing_claim_identity"
                results.append(result)
                continue

            claim_conflicts = claim.get("_claim_metadata_conflicts")
            if isinstance(claim_conflicts, dict) and (
                claim_conflicts.get("metric")
                or claim_conflicts.get("value")
            ):
                result["reason"] = "conflicting_claim_metadata"
                results.append(result)
                continue

            matching: list[dict[str, Any]] = []

            for observation in observations:
                observation_metric = normalized_text(
                    observation.get("metric")
                )

                if observation_metric != metric:
                    continue

                # Statement observations are period-based and must not
                # be compared with current market/valuation snapshots.
                if (
                    normalized_text(observation.get("operation")) == "financials"
                    or observation.get("statement_type") is not None
                ):
                    continue

                if normalized_text(observation.get("ticker")) != ticker:
                    continue

                if normalized_text(observation.get("retrieval_id")) != retrieval_id:
                    continue

                # Validate provenance against the provider's source ID
                # contract before allowing an observation to corroborate.
                provider = normalized_text(observation.get("provider"))
                operation = normalized_text(observation.get("operation"))
                source_id = normalized_text(observation.get("source_id"))
                observation_ticker = normalized_text(
                    observation.get("ticker")
                )
                observation_retrieval_id = normalized_text(
                    observation.get("retrieval_id")
                )

                if (
                    provider != "yahoo_finance"
                    or operation not in {"overview", "valuation"}
                    or source_id is None
                    or observation_ticker is None
                    or observation_retrieval_id is None
                ):
                    continue

                expected_source_id = (
                    f"{provider}:{observation_ticker}:"
                    f"{operation}:{observation_retrieval_id}"
                )

                if source_id != expected_source_id:
                    continue

                matching.append(observation)

            if not matching:
                result["reason"] = "no_matching_observations"
                results.append(result)
                continue

            result["observation_count"] = len(matching)

            numeric_values: list[float] = []

            malformed_value = False
            for observation in matching:
                observation_value = finite_number(
                    observation.get("value")
                )
                if observation_value is None:
                    malformed_value = True
                    break
                numeric_values.append(observation_value)

            if malformed_value:
                result["reason"] = "invalid_observation_value"
                results.append(result)
                continue

            if metric in currency_metrics:
                missing_unit = any(
                    not isinstance(observation.get("unit"), str)
                    or not observation.get("unit", "").strip()
                    for observation in matching
                )
                if missing_unit:
                    result["reason"] = "missing_observation_unit"
                    results.append(result)
                    continue

            # Units are part of observation identity. Equal numeric values
            # expressed in different units are not interchangeable.
            observation_units = [
                normalized_text(observation.get("unit"))
                for observation in matching
            ]

            if any(
                unit != observation_units[0]
                for unit in observation_units[1:]
            ):
                result["status"] = "ambiguous"
                result["reason"] = "conflicting_observation_units"
                results.append(result)
                continue

            raw_claim_unit = claim.get("unit")
            claim_unit = normalized_text(raw_claim_unit)

            if raw_claim_unit is not None and claim_unit is None:
                result["reason"] = "invalid_claim_unit"
                results.append(result)
                continue

            if (
                claim_unit is not None
                and any(unit != claim_unit for unit in observation_units)
            ):
                result["reason"] = "claim_observation_unit_mismatch"
                results.append(result)
                continue

            first_value = numeric_values[0]
            result["observation_value"] = matching[0].get("value")

            # Multiple conflicting values from the same snapshot mean
            # the source data is ambiguous; do not choose one arbitrarily.
            if any(
                not math.isclose(
                    value,
                    first_value,
                    rel_tol=1e-9,
                    abs_tol=1e-9,
                )
                for value in numeric_values[1:]
            ):
                result["status"] = "ambiguous"
                result["reason"] = "conflicting_observations"
                results.append(result)
                continue

            if math.isclose(
                claim_value,
                first_value,
                rel_tol=1e-6,
                abs_tol=1e-6,
            ):
                result["status"] = "consistent"
                result["reason"] = None
            else:
                result["status"] = "mismatch"
                result["reason"] = "claim_observation_mismatch"

            results.append(result)

        summary = {
            "consistent": 0,
            "mismatch": 0,
            "ambiguous": 0,
            "insufficient_data": 0,
        }

        for result in results:
            status = result["status"]
            if status in summary:
                summary[status] += 1

        return {
            "total_claims": len(results),
            "summary": summary,
            "results": results,
        }

    # =====================================================================
    # Verification
    # =====================================================================

    async def _verify_claims(
        self,
        claims: list[Any],
        context: AgentContext | None,
    ) -> Any:
        """
        Execute VerificationEngine with compatibility handling for
        supported verification signatures.
        """

        verify = getattr(
            self.verifier,
            "verify",
            None,
        )

        if not callable(
            verify
        ):
            raise AttributeError(
                "VerificationEngine does not expose verify()."
            )

        # ---------------------------------------------------------------
        # Preferred signature
        # ---------------------------------------------------------------

        try:

            value = verify(
                claims,
                context=context,
            )

            if inspect.isawaitable(
                value
            ):
                return await value

            return value

        except TypeError:
            pass

        # ---------------------------------------------------------------
        # Claims-only legacy signature
        # ---------------------------------------------------------------

        value = verify(
            claims
        )

        if inspect.isawaitable(
            value
        ):
            return await value

        return value

    # =====================================================================
    # Hallucination detection
    # =====================================================================

    async def _detect_hallucinations(
        self,
        research_output: dict[str, Any],
        context: AgentContext | None,
    ) -> Any:
        """
        Execute HallucinationDetector with compatibility handling.
        """

        detect = getattr(
            self.hallucination_detector,
            "detect",
            None,
        )

        if not callable(
            detect
        ):
            raise AttributeError(
                "HallucinationDetector does not expose detect()."
            )

        # ---------------------------------------------------------------
        # Preferred signature
        # ---------------------------------------------------------------

        try:

            value = detect(
                research_output,
                context=context,
            )

            if inspect.isawaitable(
                value
            ):
                return await value

            return value

        except TypeError:
            pass

        # ---------------------------------------------------------------
        # Legacy signature
        # ---------------------------------------------------------------

        value = detect(
            research_output
        )

        if inspect.isawaitable(
            value
        ):
            return await value

        return value

    # =====================================================================
    # Quality scoring
    # =====================================================================

    def _calculate_quality(
        self,
        verification_result: Any,
        hallucination_result: Any,
        claims: list[Any],
    ) -> dict[str, Any]:
        """
        Calculate deterministic quality metadata.

        This intentionally remains conservative.

        The critic does not invent confidence values when the underlying
        verification/detection engines do not expose numeric scores.
        """

        verification_score = self._extract_score(
            verification_result,
            keys=(
                "score",
                "verification_score",
                "accuracy_score",
                "confidence",
            ),
        )

        hallucination_score = self._extract_score(
            hallucination_result,
            keys=(
                "score",
                "hallucination_score",
                "risk_score",
                "confidence",
            ),
        )

        return {
            "claim_count": len(
                claims
            ),
            "verification_score": verification_score,
            "hallucination_score": hallucination_score,
            "assessment": (
                "review_required" if not isinstance(verification_result, dict)
                or not verification_result.get("total_claims")
                or verification_result.get("failed")
                else "passage_supported"
            ),
            "verification_is_factual_accuracy": False,
        }

    # =====================================================================
    # Score extraction
    # =====================================================================

    def _extract_score(
        self,
        value: Any,
        keys: tuple[str, ...],
    ) -> float | None:
        """
        Safely extract a numeric score from a dictionary or Pydantic model.
        """

        if value is None:
            return None

        if isinstance(
            value,
            dict,
        ):

            for key in keys:

                raw = value.get(
                    key
                )

                score = self._to_float(
                    raw
                )

                if score is not None:
                    return score

            return None

        if hasattr(
            value,
            "model_dump",
        ):

            try:
                return self._extract_score(
                    value.model_dump(),
                    keys,
                )
            except Exception:
                return None

        for key in keys:

            raw = getattr(
                value,
                key,
                None,
            )

            score = self._to_float(
                raw
            )

            if score is not None:
                return score

        return None

    # =====================================================================
    # Numeric conversion
    # =====================================================================

    def _to_float(
        self,
        value: Any,
    ) -> float | None:
        """
        Convert a value to float when possible.
        """

        if value is None:
            return None

        if isinstance(
            value,
            bool,
        ):
            return None

        try:
            return float(
                value
            )
        except (
            TypeError,
            ValueError,
        ):
            return None

    # =====================================================================
    # Assessment
    # =====================================================================

    def _derive_assessment(
        self,
        verification_score: float | None,
        hallucination_score: float | None,
    ) -> str:
        """
        Produce a conservative quality label.

        If the underlying engines do not provide numeric scores,
        the result remains "review_required".
        """

        if (
            verification_score is None
            and hallucination_score is None
        ):
            return "review_required"

        # Higher verification score is assumed to be better.
        # Higher hallucination score is assumed to represent greater
        # hallucination risk.

        if verification_score is not None:

            if verification_score < 0.5:
                return "poor"

            if verification_score < 0.75:
                return "moderate"

        if hallucination_score is not None:

            if hallucination_score >= 0.75:
                return "poor"

            if hallucination_score >= 0.5:
                return "moderate"

        return "good"

    # =====================================================================
    # Compatibility API
    # =====================================================================

    async def review_agent_output(
        self,
        agent_name: str,
        output: dict[str, Any],
        context: AgentContext | None = None,
    ) -> dict[str, Any]:
        """
        Compatibility helper for direct callers.

        Canonical runtime execution should use run(context).
        """

        result = await self.analyze(
            research_output=output,
            context=context,
        )

        result[
            "reviewed_agent"
        ] = agent_name

        return result