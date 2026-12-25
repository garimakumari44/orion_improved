"""
Retrieval Manager

Coordinates all retrieval strategies using the Knowledge System
and the long-term Memory System.
"""

from __future__ import annotations

import asyncio
from typing import Dict, List, Optional

from app.knowledge_system.manager import KnowledgeSystem
from app.knowledge_system.models.chunk import Chunk

# Memory

from .bm25 import BM25Retriever
from .dense import DenseRetriever
from .graph import GraphRetriever
from .hybrid import HybridRetriever
from .keyword import KeywordRetriever
from .metadata import MetadataRetriever
from .multi_source import MultiSourceRetriever
from .sparse import SparseRetriever
from .temporal import TemporalRetriever


class RetrievalManager:
    """
    Central orchestration layer for every retrieval strategy.

    Responsibilities
    ----------------
    • Dense retrieval
    • Sparse retrieval
    • Keyword retrieval
    • Graph retrieval
    • Memory retrieval
    • Hybrid fusion
    • Metadata filtering
    • Temporal ranking
    """

    def __init__(
        self,
        knowledge_system: Optional[KnowledgeSystem] = None,
        memory_manager: Optional[Any] = None,
    ) -> None:

        self.knowledge_system = knowledge_system or KnowledgeSystem()

        # Personal memory is disabled until user-scoped storage exists.
        # Reject injected global stores rather than silently accepting them.
        if memory_manager is not None:
            raise RuntimeError(
                "External memory managers are disabled pending user isolation."
            )

        self.memory = None

        storage = self.knowledge_system.storage
        indexing = self.knowledge_system.indexing

        # ---------------------------------------------------------
        # Base Retrievers
        # ---------------------------------------------------------

        self.dense = DenseRetriever(
            vector_store=storage.vector_store,
        )

        self.sparse = SparseRetriever(
            document_store=storage.document_store,
        )

        self.keyword = KeywordRetriever(
            keyword_index=indexing.keyword_index,
            document_store=storage.document_store,
        )

        self.graph = GraphRetriever(
            graph_store=storage.graph_store,
            document_store=storage.document_store,
        )

        self.bm25 = BM25Retriever()

        self.metadata = MetadataRetriever()

        self.temporal = TemporalRetriever()

        self.multi_source = MultiSourceRetriever()

        self.hybrid = HybridRetriever(
            dense=self.dense,
            sparse=self.sparse,
            keyword=self.keyword,
            graph=self.graph,
        )

    # ============================================================
    # Retrieval
    # ============================================================

    async def retrieve(
        self,
        query: str,
        *,
        use_memory: bool = True,
        use_hybrid: bool = True,
        use_graph: bool = False,
        use_metadata: bool = False,
        use_temporal: bool = False,
        top_k: int = 10,
        filters: Optional[dict] = None,
        memory_types: Optional[List[str]] = None,
    ) -> List[Chunk]:
        """
        Execute retrieval pipeline.

        Pipeline

        1. Hybrid retrieval (when enabled)
        2. Graph retrieval (when enabled)
        3. Merge
        4. Metadata filter (when enabled)
        5. Temporal rerank (when enabled)

        Personal-memory retrieval and interaction storage are disabled
        pending verified per-user memory isolation.
        """

        retrievals: Dict[str, List[Chunk]] = {}

        tasks = []

        # ---------------------------------------------------------
        # Memory Retrieval
        # ---------------------------------------------------------


        # ---------------------------------------------------------
        # Hybrid Retrieval
        # ---------------------------------------------------------

        if use_hybrid:

            tasks.append(
                asyncio.create_task(
                    self.hybrid.retrieve(
                        query=query,
                        top_k=top_k,
                    )
                )
            )

        # ---------------------------------------------------------
        # Graph Retrieval
        # ---------------------------------------------------------

        if use_graph:

            tasks.append(
                asyncio.create_task(
                    self.graph.retrieve(
                        query=query,
                        top_k=top_k,
                        filters=filters,
                    )
                )
            )

        # ---------------------------------------------------------
        # Execute Concurrent Retrieval
        # ---------------------------------------------------------

        results = await asyncio.gather(
            *tasks,
            return_exceptions=False,
        )

        index = 0

        # Personal-memory retrieval is intentionally disabled.
        # Map only the sources that actually executed.
        if use_hybrid:
            retrievals["hybrid"] = results[index]
            index += 1

        if use_graph:
            retrievals["graph"] = results[index]
            index += 1

        # ---------------------------------------------------------
        # Merge
        # ---------------------------------------------------------

        merged = self.multi_source.merge(retrievals)

        # ---------------------------------------------------------
        # Metadata filtering
        # ---------------------------------------------------------

        if use_metadata:

            merged = self.metadata.retrieve(
                merged,
                filters=filters,
            )

        # ---------------------------------------------------------
        # Temporal reranking
        # ---------------------------------------------------------

        if use_temporal:

            merged = self.temporal.retrieve_latest(
                merged,
                limit=top_k,
            )

        merged = merged[:top_k]

        # ---------------------------------------------------------
        # Store successful retrieval in memory
        # ---------------------------------------------------------


        return merged

    # ============================================================
    # Memory
    # ============================================================

    async def clear_memory(self) -> None:
        """Prevent unscoped cross-user memory deletion."""
        raise RuntimeError(
            "Global memory clearing is disabled pending user isolation."
        )

    # ============================================================
    # Health
    # ============================================================

    async def health(self) -> dict:

        return {
            "knowledge_system": self.knowledge_system.initialized,
            "memory_system": "disabled_pending_user_isolation",
            "vector_store": self.knowledge_system.storage.vector_store is not None,
            "document_store": self.knowledge_system.storage.document_store is not None,
            "graph_store": self.knowledge_system.storage.graph_store is not None,
            "keyword_index": self.knowledge_system.indexing.keyword_index is not None,
        }

    # ============================================================
    # Shutdown
    # ============================================================

    async def close(self) -> None:
        # Personal-memory retrieval is disabled pending owner isolation.
        return None