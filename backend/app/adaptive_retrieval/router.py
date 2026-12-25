"""
Query Router

Selects a single public retrieval strategy. Actual execution
capabilities are determined by the retrieval plan.
"""

from __future__ import annotations

from dataclasses import dataclass
from app.knowledge_system.types import RetrievalStrategy


@dataclass
class QueryRouter:
    def route(
        self,
        query: str | None = None,
        complexity: str | None = None,
        *,
        analysis=None,
        request=None,
    ) -> RetrievalStrategy:
        if analysis is not None:
            query = analysis.original_query
            complexity = analysis.complexity

        if request is not None:
            query = request.query

        text = (query or "").lower()

        if any(term in text for term in ("exact phrase", "exact match")):
            return RetrievalStrategy.KEYWORD

        if complexity in ("high", "complex"):
            return RetrievalStrategy.HYBRID

        return RetrievalStrategy.HYBRID
