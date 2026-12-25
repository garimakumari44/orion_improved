
"""
app/agents/valuation/agent.py

Valuation Analysis Agent.

Performs intrinsic and relative valuation using evidence
available through AgentContext and AgentServices.

Deterministic financial calculations remain authoritative.
LLM synthesis is optional and cannot modify valuation figures.
"""

from __future__ import annotations

import logging
import math
from dataclasses import asdict, is_dataclass
from typing import Any, Dict, List, Optional

from app.agents.base.agent_context import AgentContext
from app.agents.base.agent_result import AgentResult
from app.agents.base.agent_services import AgentServices
from app.agents.base.base_agent import BaseAgent

from .comparables import ComparableAnalysis
from .dcf import DCFModel
from .models import (
    ComparableCompany,
    ValuationInput,
    ValuationReport,
)


logger = logging.getLogger(__name__)

EQUITY_BRIDGE_LIMITATION = (
    "The model equates enterprise value with equity value; "
    "debt, cash, and minority-interest adjustments are not included. "
    "The resulting per-share value is conditional on this "
    "simplifying assumption."
)


class ValuationAgent(BaseAgent):
    """Deterministic valuation agent with optional LLM synthesis."""

    agent_id = "valuation"
    category = "research"
    display_name = "Valuation Analysis Agent"

    description = (
        "Performs intrinsic and relative valuation using "
        "financial, market, company, and comparable-company evidence."
    )

    capabilities = [
        "valuation",
        "dcf",
        "comparables",
        "multiples",
        "sensitivity_analysis",
    ]

    def __init__(self, services: AgentServices) -> None:
        super().__init__(services=services)

    # =========================================================
    # Execution
    # =========================================================

    async def run(self, context: AgentContext) -> AgentResult:
        logger.info(
            "Starting valuation analysis | agent=%s | research_id=%s | company=%s",
            self.agent_id,
            getattr(context, "research_id", None),
            self._company_name(context),
        )

        valuation_input = await self._build_valuation_input(context)
        peers = await self._get_peers(context)

        report = self.analyze(
            valuation_input=valuation_input,
            peers=peers,
        )

        report = await self._synthesize(
            context=context,
            report=report,
        )

        return AgentResult.success(
            agent_name=self.agent_id,
            task_id=getattr(context, "task_id", None),
            data=self._report_to_data(report),
            metadata={
                "company": valuation_input.company_name,
                "valuation_methods": self._valuation_methods(report),
            },
        )

    # =========================================================
    # Deterministic Analysis
    # =========================================================

    def analyze(
        self,
        valuation_input: ValuationInput,
        peers: Optional[List[ComparableCompany]] = None,
    ) -> ValuationReport:
        """
        Perform deterministic valuation.

        DCF is calculated only when FCF, shares, FCF growth,
        and discount rate are available and valid.

        Relative analysis is calculated only from supplied peers.
        """

        report = ValuationReport(
            company=valuation_input.company_name,
        )

        # -----------------------------------------------------
        # DCF
        # -----------------------------------------------------

        fcf = self._finite_float(valuation_input.free_cash_flow)
        shares = self._finite_float(valuation_input.shares_outstanding)
        growth = self._finite_float(valuation_input.growth_rate)
        discount = self._finite_float(valuation_input.discount_rate)

        if all(value is not None for value in (fcf, shares, growth, discount)):
            if shares <= 0:
                logger.warning(
                    "DCF skipped: shares outstanding must be positive."
                )
            elif discount <= 0:
                logger.warning(
                    "DCF skipped: discount rate must be positive."
                )
            elif discount <= 0.03:
                logger.warning(
                    "DCF skipped: discount rate must exceed the "
                    "current DCF terminal-growth assumption of 3%%."
                )
            else:
                try:
                    dcf_model = DCFModel(
                        growth_rate=growth,
                        discount_rate=discount,
                    )

                    report.dcf = dcf_model.calculate(
                        free_cash_flow=fcf,
                        shares_outstanding=shares,
                    )

                except (ValueError, TypeError, ArithmeticError):
                    logger.exception(
                        "DCF calculation failed for %s.",
                        valuation_input.company_name,
                    )
        else:
            logger.info(
                "DCF skipped: one or more required inputs are missing "
                "or invalid for %s.",
                valuation_input.company_name,
            )

        # -----------------------------------------------------
        # Comparable companies
        # -----------------------------------------------------

        normalized_peers = self._normalize_peers(peers or [])

        if normalized_peers:
            try:
                comparable_analysis = ComparableAnalysis(
                    companies=normalized_peers,
                )

                summary = comparable_analysis.valuation_summary()

                report.comparable_analysis = self._report_to_data(
                    summary
                ) if is_dataclass(summary) else (
                    summary if isinstance(summary, dict) else {}
                )

            except Exception:
                logger.exception(
                    "Comparable-company analysis failed for %s.",
                    valuation_input.company_name,
                )

        # -----------------------------------------------------
        # Multiples and sensitivity
        # -----------------------------------------------------
        #
        # Not calculated in this implementation.
        #
        # The current input contract does not yet establish all
        # required target-company financials and peer-derived
        # multiples. Sensitivity also needs to recalculate the
        # DCF forecast for each WACC / terminal-growth scenario.
        #
        # Returning empty dictionaries is preferable to presenting
        # unsupported valuation outputs.
        # -----------------------------------------------------

        report.multiples_analysis = {}
        report.sensitivity_analysis = {}

        # -----------------------------------------------------
        # Deterministic conclusion
        # -----------------------------------------------------

        report.conclusion = self._build_deterministic_conclusion(
            valuation_input=valuation_input,
            report=report,
            peer_count=len(normalized_peers),
        )

        return report

    def _build_deterministic_conclusion(
        self,
        valuation_input: ValuationInput,
        report: ValuationReport,
        peer_count: int,
    ) -> str:
        """Build a conclusion using only calculated results."""

        statements = []

        if report.dcf is not None:
            fair_value = self._finite_float(
                report.dcf.fair_value_per_share
            )

            if fair_value is not None:
                statements.append(
                    "A discounted cash flow valuation was calculated "
                    "using the available FCF, growth, discount-rate, "
                    "and share-count assumptions."
                )
        else:
            statements.append(
                "A DCF valuation could not be calculated because "
                "required financial inputs were unavailable or invalid."
            )

        if report.dcf is not None:
            statements.append(EQUITY_BRIDGE_LIMITATION)

        if report.comparable_analysis:
            statements.append(
                f"Comparable-company analysis used {peer_count} "
                "normalized peer records."
            )
        else:
            statements.append(
                "Comparable-company valuation was unavailable "
                "because usable peer records were not supplied."
            )

        statements.append(
            "The results should be interpreted in light of the "
            "available inputs and model assumptions."
        )

        return " ".join(statements)

    # =========================================================
    # Peer Retrieval
    # =========================================================

    async def _get_peers(
        self,
        context: AgentContext,
    ) -> List[ComparableCompany]:
        """
        Retrieve peer evidence from upstream results or context data.

        Only explicitly named peer/comparable sections are considered.
        No peers are generated or inferred.
        """

        candidates = []

        agent_results = getattr(
            context,
            "agent_results",
            None,
        )

        if isinstance(agent_results, dict):
            for key in (
                "comparables",
                "comparable",
                "peer_analysis",
                "peers",
            ):
                if key in agent_results:
                    candidates.append(
                        self._extract_result_data(agent_results[key])
                    )

        for key in (
            "peer_companies",
            "comparable_companies",
            "peers",
            "comparables",
            "peer_analysis",
        ):
            data = self._get_context_data(context, key)

            if data:
                candidates.append(data)

        for candidate in candidates:
            raw_peers = self._extract_peer_records(candidate)

            normalized = self._normalize_peers(raw_peers)

            if normalized:
                logger.info(
                    "Resolved %d comparable companies.",
                    len(normalized),
                )
                return normalized

        logger.info("No usable comparable-company records were found.")
        return []

    @staticmethod
    def _extract_peer_records(data: Any) -> Any:
        """Extract peer records from supported container shapes."""

        if isinstance(data, (list, tuple)):
            return data

        if not isinstance(data, dict):
            return []

        for key in (
            "peer_companies",
            "comparable_companies",
            "peers",
            "comparables",
            "companies",
        ):
            value = data.get(key)

            if isinstance(value, (list, tuple, dict)):
                return value

        return []

    # =========================================================
    # Input Construction
    # =========================================================

    async def _build_valuation_input(
        self,
        context: AgentContext,
    ) -> ValuationInput:

        company = self._get_company_data(context)
        financial = self._get_financial_data(context)
        market = self._get_market_data(context)

        company_name = (
            company.get("name")
            or company.get("company_name")
            or company.get("company")
            or financial.get("company_name")
            or financial.get("company")
            or getattr(context, "company", None)
            or getattr(context, "company_name", None)
            or "Unknown Company"
        )

        financial_sources = [financial]

        nested_financial_data = financial.get("financial_data")

        if isinstance(nested_financial_data, dict):
            financial_sources.append(nested_financial_data)

        for source in list(financial_sources):
            nested_metrics = source.get("financial_metrics")

            if isinstance(nested_metrics, dict):
                financial_sources.append(nested_metrics)

        def first_financial_value(*keys: str) -> Any:
            for source in financial_sources:
                value = self._first_value(source, *keys)

                if value is not None:
                    return value

            return None

        return ValuationInput(
            company_name=str(company_name),
            ticker=(
                company.get("ticker")
                or financial.get("ticker")
            ),
            revenue=first_financial_value(
                "revenue",
                "revenue_ttm",
                "total_revenue",
            ),
            earnings=first_financial_value(
                "net_income",
                "earnings",
                "net_income_ttm",
            ),
            free_cash_flow=first_financial_value(
                "free_cash_flow",
                "free_cash_flow_ttm",
                "fcf",
                "fcf_ttm",
            ),
            shares_outstanding=first_financial_value(
                "shares_outstanding",
                "shares",
                "shares_out",
            ),
            growth_rate=first_financial_value(
                "fcf_growth",
                "fcf_growth_rate",
                "growth_rate",
            ),
            discount_rate=first_financial_value(
                "discount_rate",
                "wacc",
            ),
            current_price=self._first_value(
                market,
                "price",
                "current_price",
                "share_price",
            ),
            financial_data=financial,
        )

    # =========================================================
    # Optional LLM Synthesis
    # =========================================================

    async def _synthesize(
        self,
        context: AgentContext,
        report: ValuationReport,
    ) -> ValuationReport:
        """
        Optionally improve the written conclusion.

        The LLM is not permitted to modify DCF, peer analysis,
        multiples, or sensitivity values.
        """

        llm = getattr(self, "llm", None)

        if llm is None:
            return report

        chat = getattr(llm, "chat", None)

        if not callable(chat):
            return report

        prompt = self._build_synthesis_prompt(
            context=context,
            report=report,
        )

        messages = [
            {
                "role": "system",
                "content": (
                    "You are an equity research analyst. "
                    "Write a concise, evidence-grounded valuation "
                    "conclusion. Do not invent financial data, "
                    "valuation figures, price targets, or assumptions. "
                    "Do not recalculate any valuation. "
                    "Do not introduce facts absent from the supplied data."
                ),
            },
            {
                "role": "user",
                "content": prompt,
            },
        ]

        try:
            response = chat(
                messages=messages,
                task="chat",
                temperature=0.1,
                max_tokens=500,
            )

            if not isinstance(response, str):
                logger.warning(
                    "Valuation synthesis returned an unexpected type."
                )
                return report

            conclusion = response.strip()

            if conclusion:
                if (
                    "debt, cash, and minority-interest adjustments "
                    "are not included"
                ) not in conclusion.lower():
                    conclusion = (
                        f"{conclusion} {EQUITY_BRIDGE_LIMITATION}"
                    )

                report.conclusion = conclusion

        except Exception:
            logger.exception(
                "Optional valuation LLM synthesis failed. "
                "Keeping deterministic conclusion."
            )

        return report

    def _build_synthesis_prompt(
        self,
        context: AgentContext,
        report: ValuationReport,
    ) -> str:
        """Build an evidence-constrained synthesis prompt."""

        data = self._report_to_data(report)

        return (
            "Write a concise valuation conclusion based only on "
            "the following deterministic analysis.\n\n"
            f"Company: {report.company}\n\n"
            f"Valuation report: {data}\n\n"
            "Requirements:\n"
            "- Explain which valuation methods produced results.\n"
            "- Identify missing analysis where relevant.\n"
            "- Do not invent missing financial information.\n"
            "- Do not introduce unsupported numerical values.\n"
            "- Do not change or estimate a fair value.\n"
            "- Do not claim an investment recommendation unless "
            "the supplied analysis supports it.\n"
            "- Keep the conclusion concise."
        )

    # =========================================================
    # Context Helpers
    # =========================================================

    @staticmethod
    def _get_financial_data(
        context: AgentContext,
    ) -> Dict[str, Any]:
        return ValuationAgent._get_result_data(
            context=context,
            agent_names=["financial", "financial_agent"],
            fallback_keys=[
                "financial",
                "financial_analysis",
                "financials",
                "financial_data",
            ],
        )

    @staticmethod
    def _get_company_data(
        context: AgentContext,
    ) -> Dict[str, Any]:
        return ValuationAgent._get_result_data(
            context=context,
            agent_names=["company", "company_agent"],
            fallback_keys=[
                "company",
                "company_research",
            ],
        )

    @staticmethod
    def _get_market_data(
        context: AgentContext,
    ) -> Dict[str, Any]:
        return ValuationAgent._get_result_data(
            context=context,
            agent_names=["market", "market_agent"],
            fallback_keys=[
                "market",
                "market_analysis",
            ],
        )

    @staticmethod
    def _get_result_data(
        context: AgentContext,
        agent_names: List[str],
        fallback_keys: Optional[List[str]] = None,
    ) -> Dict[str, Any]:

        agent_results = getattr(context, "agent_results", None)

        if isinstance(agent_results, dict):
            for agent_name in agent_names:
                data = ValuationAgent._extract_result_data(
                    agent_results.get(agent_name)
                )

                if data:
                    return data

        get_result_data = getattr(context, "get_result_data", None)

        if callable(get_result_data):
            for agent_name in agent_names:
                try:
                    data = ValuationAgent._coerce_dict(
                        get_result_data(agent_name)
                    )

                    if data:
                        return data

                except (AttributeError, KeyError, TypeError):
                    continue

        context_data = getattr(context, "data", None)

        if isinstance(context_data, dict):
            for key in fallback_keys or []:
                data = ValuationAgent._coerce_dict(
                    context_data.get(key)
                )

                if data:
                    return data

        metadata = getattr(context, "metadata", None)

        if isinstance(metadata, dict):
            for key in fallback_keys or []:
                data = ValuationAgent._coerce_dict(
                    metadata.get(key)
                )

                if data:
                    return data

        return {}

    @staticmethod
    def _extract_result_data(result: Any) -> Dict[str, Any]:

        if result is None:
            return {}

        data = getattr(result, "data", None)

        if isinstance(data, dict):
            return data

        if isinstance(result, dict):
            nested_data = result.get("data")

            if isinstance(nested_data, dict):
                return nested_data

            return result

        model_dump = getattr(result, "model_dump", None)

        if callable(model_dump):
            try:
                dumped = model_dump()

                if isinstance(dumped, dict):
                    return dumped

            except Exception:
                pass

        return {}

    @staticmethod
    def _get_context_data(
        context: AgentContext,
        key: str,
    ) -> Dict[str, Any]:

        get_data = getattr(context, "get_data", None)

        if callable(get_data):
            try:
                data = get_data(key)

                if isinstance(data, dict):
                    return data

            except (AttributeError, KeyError, TypeError):
                pass

        context_data = getattr(context, "data", None)

        if isinstance(context_data, dict):
            data = context_data.get(key)

            if isinstance(data, dict):
                return data

            if isinstance(data, list):
                return {"peers": data}

        metadata = getattr(context, "metadata", None)

        if isinstance(metadata, dict):
            data = metadata.get(key)

            if isinstance(data, dict):
                return data

            if isinstance(data, list):
                return {"peers": data}

        return {}

    # =========================================================
    # Value Helpers
    # =========================================================

    @staticmethod
    def _first_value(
        data: Dict[str, Any],
        *keys: str,
    ) -> Any:

        if not isinstance(data, dict):
            return None

        for key in keys:
            value = data.get(key)

            if value is not None:
                return value

        return None

    @staticmethod
    def _finite_float(value: Any) -> Optional[float]:
        """Convert a value to a finite float without accepting booleans."""

        if value is None or isinstance(value, bool):
            return None

        try:
            number = float(value)
        except (TypeError, ValueError, OverflowError):
            return None

        return number if math.isfinite(number) else None

    # =========================================================
    # Company Identity
    # =========================================================

    @staticmethod
    def _company_name(context: AgentContext) -> str:

        company = getattr(context, "company", None)

        if isinstance(company, str) and company.strip():
            return company.strip()

        if isinstance(company, dict):
            name = (
                company.get("name")
                or company.get("company_name")
                or company.get("company")
            )

            if name:
                return str(name)

        company_name = getattr(context, "company_name", None)

        if company_name:
            return str(company_name)

        return "Unknown Company"

    # =========================================================
    # Peer Normalization
    # =========================================================

    @staticmethod
    def _normalize_peers(
        peers: Any,
    ) -> List[ComparableCompany]:
        """
        Normalize and validate comparable-company records.

        Required fields:
            name, ticker, market_cap, revenue, earnings

        Dictionary inputs:
            Invalid required fields reject the peer.
            Invalid optional multiples become None.

        ComparableCompany inputs:
            Invalid required fields reject the peer.
            Supplied invalid optional multiples reject the peer.

        Boolean, NaN, and infinite numeric values are rejected.
        """

        if isinstance(peers, dict):
            peers = [peers]

        if not isinstance(peers, (list, tuple)):
            return []

        normalized: List[ComparableCompany] = []

        required_fields = (
            "market_cap",
            "revenue",
            "earnings",
        )

        optional_fields = (
            "ev_revenue",
            "ev_ebitda",
            "pe_ratio",
        )

        for peer in peers:
            is_model = isinstance(peer, ComparableCompany)

            if is_model:
                source = {
                    "name": peer.name,
                    "ticker": peer.ticker,
                    "market_cap": peer.market_cap,
                    "revenue": peer.revenue,
                    "earnings": peer.earnings,
                    "ev_revenue": peer.ev_revenue,
                    "ev_ebitda": peer.ev_ebitda,
                    "pe_ratio": peer.pe_ratio,
                }

            elif isinstance(peer, dict):
                source = peer

            else:
                logger.warning(
                    "Skipping comparable record with unsupported type."
                )
                continue

            # Validate company identity.
            name = source.get("name")
            ticker = source.get("ticker")

            if (
                not isinstance(name, str)
                or not name.strip()
                or not isinstance(ticker, str)
                or not ticker.strip()
            ):
                logger.warning(
                    "Skipping comparable record with invalid identity."
                )
                continue

            # Validate required financial metrics.
            required_values: Dict[str, float] = {}
            invalid_required = False

            for field in required_fields:
                value = ValuationAgent._finite_float(
                    source.get(field)
                )

                if value is None:
                    invalid_required = True
                    break

                required_values[field] = value

            if invalid_required:
                logger.warning(
                    "Skipping comparable record with invalid required metrics."
                )
                continue

            # Validate optional valuation multiples.
            optional_values: Dict[str, Optional[float]] = {}
            invalid_existing_model = False

            for field in optional_fields:
                original_value = source.get(field)

                value = ValuationAgent._finite_float(
                    original_value
                )

                if (
                    is_model
                    and original_value is not None
                    and value is None
                ):
                    invalid_existing_model = True
                    break

                optional_values[field] = value

            if invalid_existing_model:
                logger.warning(
                    "Skipping ComparableCompany with invalid optional multiples."
                )
                continue

            try:
                normalized.append(
                    ComparableCompany(
                        name=name.strip(),
                        ticker=ticker.strip(),
                        market_cap=required_values["market_cap"],
                        revenue=required_values["revenue"],
                        earnings=required_values["earnings"],
                        ev_revenue=optional_values["ev_revenue"],
                        ev_ebitda=optional_values["ev_ebitda"],
                        pe_ratio=optional_values["pe_ratio"],
                    )
                )

            except (TypeError, ValueError, OverflowError):
                logger.exception(
                    "Unable to construct comparable-company record."
                )

        return normalized

    # =========================================================
    # Valuation Methods
    # =========================================================

    @staticmethod
    def _valuation_methods(
        report: ValuationReport,
    ) -> List[str]:

        methods = []

        if report.dcf is not None:
            methods.append("DCF")

        if report.comparable_analysis:
            methods.append("Comparable Companies")

        if report.multiples_analysis:
            methods.append("Trading Multiples")

        if report.sensitivity_analysis:
            methods.append("Sensitivity Analysis")

        return methods

    # =========================================================
    # Report Serialization
    # =========================================================

    @staticmethod
    def _report_to_data(
        report: ValuationReport,
    ) -> Dict[str, Any]:
        """
        Convert report and nested domain objects into JSON-safe data.

        Dataclasses become dictionaries.
        NaN and infinity become None.
        """

        def make_json_safe(value: Any) -> Any:

            if value is None:
                return None

            if isinstance(value, bool):
                return value

            if isinstance(value, (int, float)):
                return value if math.isfinite(value) else None

            if isinstance(value, dict):
                return {
                    str(key): make_json_safe(item)
                    for key, item in value.items()
                }

            if isinstance(value, (list, tuple, set)):
                return [
                    make_json_safe(item)
                    for item in value
                ]

            if is_dataclass(value) and not isinstance(value, type):
                return make_json_safe(asdict(value))

            model_dump = getattr(value, "model_dump", None)

            if callable(model_dump):
                try:
                    dumped = model_dump()

                    if isinstance(dumped, dict):
                        return make_json_safe(dumped)

                except Exception:
                    logger.exception(
                        "Nested model serialization failed."
                    )

            dict_method = getattr(value, "dict", None)

            if callable(dict_method):
                try:
                    dumped = dict_method()

                    if isinstance(dumped, dict):
                        return make_json_safe(dumped)

                except Exception:
                    logger.exception(
                        "Nested model dict serialization failed."
                    )

            isoformat = getattr(value, "isoformat", None)

            if callable(isoformat):
                try:
                    return isoformat()
                except Exception:
                    pass

            return str(value)

        if is_dataclass(report) and not isinstance(report, type):
            data = asdict(report)
        else:
            model_dump = getattr(report, "model_dump", None)

            if callable(model_dump):
                data = model_dump()
            else:
                data = {
                    "company": getattr(report, "company", None),
                    "dcf": getattr(report, "dcf", None),
                    "comparable_analysis": getattr(
                        report, "comparable_analysis", None
                    ),
                    "multiples_analysis": getattr(
                        report, "multiples_analysis", None
                    ),
                    "sensitivity_analysis": getattr(
                        report, "sensitivity_analysis", None
                    ),
                    "conclusion": getattr(report, "conclusion", None),
                }

        safe_data = make_json_safe(data)

        if not isinstance(safe_data, dict):
            raise TypeError(
                "ValuationReport serialization did not produce a dictionary."
            )

        return safe_data

    # =========================================================
    # Dictionary Coercion
    # =========================================================

    @staticmethod
    def _coerce_dict(value: Any) -> Dict[str, Any]:

        if value is None:
            return {}

        if isinstance(value, dict):
            return value

        data = getattr(value, "data", None)

        if isinstance(data, dict):
            return data

        if is_dataclass(value) and not isinstance(value, type):
            return asdict(value)

        model_dump = getattr(value, "model_dump", None)

        if callable(model_dump):
            try:
                dumped = model_dump()

                if isinstance(dumped, dict):
                    return dumped

            except Exception:
                pass

        dict_method = getattr(value, "dict", None)

        if callable(dict_method):
            try:
                dumped = dict_method()

                if isinstance(dumped, dict):
                    return dumped

            except Exception:
                pass

        return {}
