"""
app/adaptive_retrieval/manager.py

Main orchestration layer for adaptive retrieval.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional
from types import SimpleNamespace

from app.db.database import AsyncSessionLocal
from app.repositories.knowledge_repository import KnowledgeRepository

from app.knowledge_system.manager import KnowledgeSystem
from app.knowledge_system.types import (
    RetrievalRequest,
    RetrievalResponse,
    RetrievedDocument,
    RetrievalStrategy,
)

from .config import AdaptiveRetrievalConfig
from .router import QueryRouter
from .planner.query_analyzer import QueryAnalyzer
from .planner.retrieval_planner import RetrievalPlanner
from .ranking.reranker import ResultReranker
from .ranking.result_merger import ResultMerger
from .retrievers.manager import RetrievalManager
from .compression.contextual import ContextualCompressor
from .context.builder import ContextBuilder


logger = logging.getLogger(__name__)


class AdaptiveRetrievalManager:
    """
    Central orchestration layer for adaptive retrieval.

    Pipeline

        Query
          |
          v
    Query Analyzer
          |
          v
    Retrieval Planner
          |
          v
    Query Router
          |
          v
    Retrieval Manager
          |
          v
    Result Merger
          |
          v
    Reranker
          |
          v
    Compressor
          |
          v
    Context Builder
          |
          v
    RetrievalResponse
    """

    def __init__(
        self,
        config: Optional[AdaptiveRetrievalConfig] = None,
        knowledge_system: Optional[KnowledgeSystem] = None,
        router: Optional[QueryRouter] = None,
        analyzer: Optional[QueryAnalyzer] = None,
        planner: Optional[RetrievalPlanner] = None,
        retriever: Optional[RetrievalManager] = None,
        merger: Optional[ResultMerger] = None,
        reranker: Optional[ResultReranker] = None,
        compressor: Optional[ContextualCompressor] = None,
        context_builder: Optional[ContextBuilder] = None,
    ) -> None:

        self.config = (
            config
            if config is not None
            else AdaptiveRetrievalConfig()
        )

        self.knowledge_system = (
            knowledge_system
            if knowledge_system is not None
            else KnowledgeSystem()
        )

        self.router = (
            router
            if router is not None
            else QueryRouter()
        )

        self.analyzer = (
            analyzer
            if analyzer is not None
            else QueryAnalyzer()
        )

        self.planner = (
            planner
            if planner is not None
            else RetrievalPlanner()
        )

        self.retriever = (
            retriever
            if retriever is not None
            else RetrievalManager(
                knowledge_system=self.knowledge_system,
            )
        )

        self.merger = (
            merger
            if merger is not None
            else ResultMerger()
        )

        self.reranker = (
            reranker
            if reranker is not None
            else ResultReranker()
        )

        self.compressor = (
            compressor
            if compressor is not None
            else ContextualCompressor()
        )

        self.context_builder = (
            context_builder
            if context_builder is not None
            else ContextBuilder()
        )

        self._initialized = False

    # =========================================================
    # Lifecycle
    # =========================================================

    async def initialize(self) -> None:
        """
        Initialize retrieval dependencies.
        """

        if self._initialized:
            return

        await self.knowledge_system.initialize()

        for component in (
            self.router,
            self.analyzer,
            self.planner,
            self.retriever,
            self.merger,
            self.reranker,
            self.compressor,
            self.context_builder,
        ):

            initialize = getattr(
                component,
                "initialize",
                None,
            )

            if initialize is not None:
                result = initialize()

                if hasattr(result, "__await__"):
                    await result

        self._initialized = True

        logger.info(
            "Adaptive Retrieval Manager initialized."
        )

    # =========================================================
    # Public API
    # =========================================================

    async def retrieve(
        self,
        request: RetrievalRequest,
    ) -> RetrievalResponse:
        """Execute the adaptive retrieval pipeline."""

        if not self._initialized:
            await self.initialize()

        analysis = self.analyzer.analyze(request.query)
        retrieval_plan = self.planner.plan(
            request=request,
            analysis=analysis,
        )

        # Report the strategy that the retrieval plan actually executes.
        if retrieval_plan.mode.value == "none":
            strategy = request.strategy
        elif retrieval_plan.use_hybrid:
            strategy = RetrievalStrategy.HYBRID
        elif retrieval_plan.use_graph:
            strategy = RetrievalStrategy.GRAPH
        elif retrieval_plan.use_metadata:
            strategy = RetrievalStrategy.METADATA
        else:
            strategy = request.strategy

        documents, context = await self._run_pipeline(
            query=request.query,
            top_k=min(request.top_k, retrieval_plan.top_k),
            filters=request.filters or retrieval_plan.filters,
            use_hybrid=retrieval_plan.use_hybrid,
            use_graph=retrieval_plan.use_graph,
            use_metadata=retrieval_plan.use_metadata,
            use_temporal=retrieval_plan.use_temporal,
        )

        if retrieval_plan.mode.value == "none":
            documents = []
            context = ""

        return RetrievalResponse(
            query=request.query,
            strategy=strategy,
            documents=documents,
            total_results=len(documents),
            metadata={
                "analysis": analysis,
                "strategy": strategy.value,
                "retrieval_plan": retrieval_plan.to_dict(),
                "context": context,
                "returned_documents": len(documents),
                "personal_memory": "disabled_pending_user_isolation",
            },
        )

    async def retrieve_for_context(
        self,
        *,
        query: str,
        context: Any,
        top_k: int = 10,
    ) -> RetrievalResponse:
        """
        Retrieve persistent knowledge for one authenticated research context.

        The trusted user identity comes from AgentContext, which is populated
        by the canonical ResearchService from the persisted research owner.
        A fresh database session is opened for this operation.

        This safe release path intentionally uses PostgreSQL lexical search.
        Dense, graph, personal-memory and unscoped legacy retrievers are not
        invoked here.
        """

        user_id = getattr(context, "user_id", None)

        if (
            isinstance(user_id, bool)
            or not isinstance(user_id, int)
            or user_id <= 0
        ):
            raise ValueError(
                "A valid authenticated research owner is required for retrieval."
            )

        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must be a non-empty string.")

        if (
            isinstance(top_k, bool)
            or not isinstance(top_k, int)
            or top_k < 1
            or top_k > 50
        ):
            raise ValueError("top_k must be between 1 and 50.")

        async with AsyncSessionLocal() as db:
            repository = KnowledgeRepository(db)
            rows = await repository.search_accessible_chunks(
                user_id=user_id,
                query=query,
                top_k=top_k,
            )

            documents = []

            for chunk, source_document, score in rows:
                metadata_json = dict(chunk.metadata_json or {})

                provenance = {
                    "chunk_id": str(chunk.id),
                    "document_id": str(source_document.id),
                    "document_title": source_document.title,
                    "document_source": source_document.source,
                    "document_type": source_document.document_type,
                    "visibility": source_document.visibility,
                    "chunk_index": chunk.chunk_index,
                    "retrieval_backend": "postgresql_owner_scoped_lexical",
                }

                documents.append(
                    RetrievedDocument(
                        document=SimpleNamespace(
                            id=chunk.id,
                            document_id=chunk.document_id,
                            text=chunk.text,
                            chunk_index=chunk.chunk_index,
                            metadata_json=metadata_json,
                        ),
                        score=score,
                        source=source_document.source,
                        metadata={
                            **metadata_json,
                            **provenance,
                        },
                    )
                )

        context_text = "\\n\\n".join(
            item.document.text for item in documents
        )

        return RetrievalResponse(
            query=query,
            strategy=RetrievalStrategy.KEYWORD,
            documents=documents,
            total_results=len(documents),
            metadata={
                "context": context_text,
                "retrieval_backend": "postgresql_owner_scoped_lexical",
                "retrieval_type": "lexical_keyword",
                "owner_scope_enforced": True,
                "public_documents_included": True,
                "dense_retrieval": "disabled",
                "graph_retrieval": "disabled",
                "personal_memory": "disabled",
                "live_news": False,
            },
        )

    # =========================================================
    # Simple Search API
    # =========================================================

    async def search(
        self,
        query: str,
        top_k: int = 10,
    ) -> List[RetrievedDocument]:
        """
        Simple retrieval API.
        """

        response = await self.retrieve(
            RetrievalRequest(
                query=query,
                top_k=top_k,
            )
        )

        return response.documents

    # =========================================================
    # Explicit Strategy
    # =========================================================

    async def retrieve_with_strategy(
        self,
        query: str,
        strategy: RetrievalStrategy,
        top_k: int = 10,
    ) -> List[RetrievedDocument]:
        """Execute a supported explicit retrieval strategy."""

        if not self._initialized:
            await self.initialize()

        if strategy == RetrievalStrategy.MEMORY:
            raise RuntimeError(
                "Personal-memory retrieval is disabled pending user isolation."
            )

        use_graph = strategy == RetrievalStrategy.GRAPH
        use_hybrid = strategy in (
            RetrievalStrategy.HYBRID,
            RetrievalStrategy.VECTOR,
            RetrievalStrategy.KEYWORD,
            RetrievalStrategy.BM25,
            RetrievalStrategy.METADATA,
        )
        use_metadata = strategy == RetrievalStrategy.METADATA

        documents, _ = await self._run_pipeline(
            query=query,
            top_k=top_k,
            filters=None,
            use_hybrid=use_hybrid,
            use_graph=use_graph,
            use_metadata=use_metadata,
            use_temporal=False,
        )
        return documents

    async def _run_pipeline(
        self,
        *,
        query: str,
        top_k: int,
        filters: Optional[dict],
        use_hybrid: bool,
        use_graph: bool,
        use_metadata: bool,
        use_temporal: bool,
    ):
        """Run retrieval using the actual sync/async component contracts."""

        chunks = await self.retriever.retrieve(
            query=query,
            top_k=top_k,
            filters=filters,
            use_memory=False,
            use_hybrid=use_hybrid,
            use_graph=use_graph,
            use_metadata=use_metadata,
            use_temporal=use_temporal,
        )

        wrapped = []
        for chunk in chunks:
            wrapped.append(
                RetrievedDocument(
                    document=chunk,
                    score=float(getattr(chunk, "score", 0.0) or 0.0),
                    source=getattr(chunk, "source", None),
                    metadata={
                        "id": str(chunk.id),
                        "document_id": str(chunk.document_id),
                    },
                )
            )

        # These components are synchronous.
        merged = self.merger.merge(wrapped)
        ranked = self.reranker.rerank(
            query=query,
            documents=[item.document for item in merged],
            top_k=top_k,
        )

        ranked_by_id = {}
        for item in ranked:
            document_id = str(getattr(item.document, "id", ""))
            ranked_by_id[document_id] = item

        ranked_chunks = [item.document for item in ranked]

        # Compressor accepts Chunk instances, not RankedDocument wrappers.
        compressed = self.compressor.compress(
            query=query,
            chunks=ranked_chunks,
        )

        merged_by_id = {
            str(item.document.id): item
            for item in merged
        }

        final_documents = []
        context_documents = []

        for chunk in compressed:
            key = str(chunk.id)
            original = merged_by_id.get(key)
            ranked_item = ranked_by_id.get(key)

            score = (
                float(ranked_item.score)
                if ranked_item is not None
                else (original.score if original is not None else 0.0)
            )
            source = original.source if original is not None else "knowledge"

            final_documents.append(
                RetrievedDocument(
                    document=chunk,
                    score=score,
                    source=source,
                    metadata={
                        "id": key,
                        "document_id": str(chunk.document_id),
                        "source": source,
                    },
                )
            )

            context_documents.append({
                "text": chunk.text,
                "source": source or "knowledge",
                "retriever": source or "knowledge",
                "score": score,
            })

        # ContextBuilder is synchronous and returns a string.
        context = self.context_builder.build(context_documents)

        return final_documents[:top_k], context

    # =========================================================
    # Health
    # =========================================================

    async def health(self) -> Dict[str, Any]:
        """
        Return health of complete retrieval pipeline.
        """

        return {
            "initialized": self._initialized,
            "knowledge_system":
                await self.knowledge_system.health(),

            "router":
                await _health(self.router),

            "planner":
                await _health(self.planner),

            "retriever":
                await _health(self.retriever),

            "merger":
                await _health(self.merger),

            "reranker":
                await _health(self.reranker),

            "compressor":
                await _health(self.compressor),

            "context_builder":
                await _health(self.context_builder),

            "analyzer":
                await _health(self.analyzer),
        }

    # =========================================================
    # Cleanup
    # =========================================================

    async def close(self) -> None:
        """
        Shutdown retrieval pipeline.
        """

        components = (
            self.context_builder,
            self.compressor,
            self.reranker,
            self.merger,
            self.retriever,
            self.planner,
            self.analyzer,
            self.router,
        )

        for component in components:

            close = getattr(
                component,
                "close",
                None,
            )

            if close is None:
                continue

            try:

                result = close()

                if hasattr(result, "__await__"):
                    await result

            except Exception:

                logger.exception(
                    "Failed to close %s",
                    component.__class__.__name__,
                )

        await self.knowledge_system.shutdown()

        self._initialized = False


async def _health(component: Any) -> Dict[str, Any]:
    """
    Safely call component health().
    """

    health = getattr(
        component,
        "health",
        None,
    )

    if health is None:
        return {
            "available": True,
        }

    try:

        result = health()

        if hasattr(result, "__await__"):
            result = await result

        if isinstance(result, dict):
            return result

        return {
            "healthy": bool(result),
        }

    except Exception as exc:

        logger.exception(
            "Health check failed for %s",
            component.__class__.__name__,
        )

        return {
            "healthy": False,
            "error": str(exc),
        }