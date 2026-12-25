"""
News and Events Intelligence Agent.

Uses the canonical BaseAgent lifecycle and AgentServices.
Stored knowledge retrieval is always scoped to AgentContext.user_id.
"""

from __future__ import annotations

import logging
from typing import Any

from app.agents.base.agent_context import AgentContext
from app.agents.base.agent_result import AgentResult
from app.agents.base.agent_services import AgentServices
from app.agents.base.base_agent import BaseAgent

from app.agents.news.earnings import EarningsAnalyzer
from app.agents.news.events import EventAnalyzer


logger = logging.getLogger(__name__)


class NewsAgent(BaseAgent):
    """Research company news and return structured, provenance-aware output."""

    agent_id = "news_agent"
    category = "research"
    display_name = "News Research Agent"
    description = (
        "Researches company news, earnings, corporate events, "
        "regulatory updates and market-moving information."
    )
    capabilities = [
        "news.research",
        "news.analysis",
        "news.events",
        "news.earnings",
    ]

    def __init__(self, services: AgentServices) -> None:
        super().__init__(services=services)
        self.earnings_analyzer = EarningsAnalyzer()
        self.event_analyzer = EventAnalyzer()

    async def run(self, context: AgentContext) -> AgentResult:
        """Execute domain logic; BaseAgent owns the lifecycle boundary."""

        company = self._resolve_company(context)
        if not company:
            raise ValueError(
                "A company name or ticker is required for news analysis."
            )

        company_label = self._company_label(company)
        logger.info("Running News Analysis for %s", company_label)

        news_data = await self._retrieve_news(
            context=context,
            company=company_label,
        )

        # These analyzers currently accept a company string and return
        # neutral placeholder values. Do not imply they analyze articles.
        earnings = await self.earnings_analyzer.analyze(company_label)
        events = await self.event_analyzer.analyze(company_label)

        analysis_is_placeholder = True
        summary = {
            "earnings_signal": earnings.get("signal"),
            "event_risk": events.get("risk"),
            "market_impact": "NOT_ASSESSED",
            "assessment_status": "placeholder_analyzers",
        }

        evidence = list(news_data.get("items", []))
        sources = sorted({
            str(item.get("source"))
            for item in evidence
            if isinstance(item, dict) and item.get("source")
        })

        result_data = {
            "agent": self.agent_id,
            "company": company_label,
            "news": news_data,
            "earnings": earnings,
            "events": events,
            "summary": summary,
            "analysis_status": (
                "placeholder_not_evidence_derived"
                if analysis_is_placeholder
                else "completed"
            ),
            "analysis_notice": (
                "Earnings and event analyzers currently return "
                "placeholder outputs; they do not analyze retrieved articles."
            ),
        }

        return AgentResult.success(
            agent_name=self.agent_id,
            task_id=context.task_id,
            data=result_data,
            findings=evidence,
            evidence=evidence,
            sources=sources,
            confidence=0.0 if analysis_is_placeholder else 1.0,
            reasoning=(
                "News sources were retrieved, but earnings and event "
                "assessment remain placeholder functionality."
            ),
            metadata={
                "retrieval_source": news_data.get("source"),
                "is_live_news": news_data.get("is_live_news", False),
                "owner_scope_enforced": news_data.get(
                    "owner_scope_enforced", False
                ),
                "analysis_is_placeholder": analysis_is_placeholder,
            },
        )

    def _resolve_company(self, context: AgentContext) -> Any | None:
        """Resolve company identity from canonical context fields."""

        direct = getattr(context, "company", None)
        if direct:
            return direct

        ticker = getattr(context, "ticker", None)
        if ticker:
            return ticker

        data = context.data or {}
        if isinstance(data, dict):
            for key in ("company", "ticker", "symbol"):
                value = data.get(key)
                if value:
                    return value

        # An ID alone is not a reliable company search term.
        return None

    @staticmethod
    def _company_label(company: Any) -> str:
        if isinstance(company, dict):
            value = (
                company.get("name")
                or company.get("company_name")
                or company.get("ticker")
                or company.get("symbol")
            )
        else:
            value = company

        if not isinstance(value, str) or not value.strip():
            raise ValueError("Company name or ticker is invalid.")

        return value.strip()

    def _build_news_query(self, company: str) -> str:
        return (
            f"Company news, earnings announcements, corporate events, "
            f"regulatory updates and market-moving information for {company}"
        )

    @staticmethod
    def _has_usable_items(payload: Any) -> bool:
        """Return true only when a response contains actual item records."""

        if isinstance(payload, list):
            return len(payload) > 0

        if not isinstance(payload, dict):
            return False

        for key in ("news", "items", "articles", "events", "results"):
            value = payload.get(key)
            if isinstance(value, list) and value:
                return True

        return False

    @staticmethod
    def _normalise_external_result(
        payload: Any,
        *,
        company: str,
        source: str,
    ) -> dict[str, Any]:
        if isinstance(payload, dict):
            items = []
            for key in ("news", "items", "articles", "events", "results"):
                value = payload.get(key)
                if isinstance(value, list):
                    items.extend(value)

            return {
                "company": company,
                "items": items,
                "news": payload.get("news", []),
                "events": payload.get("events", []),
                "source": source,
                "is_live_news": source == "external_news_tool",
                "owner_scope_enforced": False,
            }

        if isinstance(payload, list):
            return {
                "company": company,
                "items": payload,
                "news": payload,
                "events": [],
                "source": source,
                "is_live_news": source == "external_news_tool",
                "owner_scope_enforced": False,
            }

        return {
            "company": company,
            "items": [],
            "news": [],
            "events": [],
            "source": source,
            "is_live_news": False,
            "owner_scope_enforced": False,
        }

    async def _retrieve_news(
        self,
        context: AgentContext,
        company: str,
    ) -> dict[str, Any]:
        """
        Retrieval order:
        1. Optional dedicated news research capability.
        2. Registered company_news tool.
        3. Tenant-scoped persistent knowledge retrieval.

        No unscoped retrieval method is called.
        """

        query = self._build_news_query(company)

        # 1. Optional dedicated news capability.
        news_research = getattr(self.services, "news_research", None)
        if news_research is not None:
            research_method = getattr(news_research, "research", None)
            if research_method is not None:
                result = await research_method(
                    company=company,
                    context=context,
                )
                if self._has_usable_items(result):
                    return self._normalise_external_result(
                        result,
                        company=company,
                        source="dedicated_news_research",
                    )

        # 2. Registered tool. Its current implementation is a stub,
        # so an empty result falls through to stored knowledge.
        tools = self.services.tools
        if tools is not None and tools.has_tool("company_news"):
            tool_result = await tools.execute(
                "company_news",
                company=company,
            )

            if (
                isinstance(tool_result, dict)
                and tool_result.get("success") is True
            ):
                output = tool_result.get("output")
                if self._has_usable_items(output):
                    return self._normalise_external_result(
                        output,
                        company=company,
                        source="external_news_tool",
                    )

        # 3. Tenant-scoped retrieval only.
        retrieval = self.services.retrieval
        retrieve_for_context = getattr(
            retrieval,
            "retrieve_for_context",
            None,
        )

        if retrieve_for_context is None:
            raise RuntimeError(
                "Context-scoped knowledge retrieval is unavailable."
            )

        response = await retrieve_for_context(
            query=query,
            context=context,
            top_k=10,
        )

        items: list[dict[str, Any]] = []
        for retrieved in getattr(response, "documents", []) or []:
            document = getattr(retrieved, "document", None)
            metadata = getattr(retrieved, "metadata", {}) or {}

            item = {
                "text": getattr(document, "content", None)
                or getattr(document, "text", None),
                "document_id": getattr(document, "document_id", None)
                or getattr(document, "id", None),
                "title": getattr(document, "title", None),
                "score": getattr(retrieved, "score", 0.0),
                "source": getattr(retrieved, "source", None)
                or "internal_knowledge_base",
                "metadata": metadata,
            }
            items.append(item)

        response_metadata = getattr(response, "metadata", {}) or {}

        return {
            "company": company,
            "items": items,
            "news": items,
            "events": [],
            "source": "internal_knowledge_base",
            "is_live_news": False,
            "owner_scope_enforced": bool(
                response_metadata.get("owner_scope_enforced", False)
            ),
            "notice": (
                "Stored knowledge evidence only. This is not a live news feed."
            ),
            "retrieval_metadata": response_metadata,
        }
