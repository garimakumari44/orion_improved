"""
Context Builder.

Creates clean LLM context from retrieved knowledge,
memory, and supporting documents.

Source provenance remains available separately through
build_with_metadata().
"""

from __future__ import annotations

from typing import Any, Dict, List


class ContextBuilder:
    """
    Builds the context supplied to the LLM.

    Memory documents are prioritized. Source metadata is
    preserved separately and is not injected into content.
    """

    def __init__(self, max_tokens: int = 3000) -> None:
        if (
            isinstance(max_tokens, bool)
            or not isinstance(max_tokens, int)
            or max_tokens <= 0
        ):
            raise ValueError("max_tokens must be a positive integer.")

        self.max_tokens = max_tokens

    def build(self, documents: List[Dict[str, Any]]) -> str:
        if not documents:
            return ""

        memory_docs = [
            doc for doc in documents
            if doc.get("retriever") == "memory"
        ]

        knowledge_docs = [
            doc for doc in documents
            if doc.get("retriever") != "memory"
        ]

        parts: List[str] = []
        token_count = 0

        for doc in memory_docs + knowledge_docs:
            text = doc.get("text", "")

            if not isinstance(text, str):
                continue

            text = text.strip()

            if not text:
                continue

            tokens = len(text.split())

            if token_count + tokens > self.max_tokens:
                break

            parts.append(text)
            token_count += tokens

        return "\n\n".join(parts)

    def build_with_metadata(
        self,
        documents: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        return {
            "context": self.build(documents),
            "sources": [
                doc.get("source")
                for doc in documents
                if doc.get("source") is not None
            ],
            "source_details": [
                {
                    "source": doc.get("source"),
                    "retriever": doc.get("retriever"),
                    "score": doc.get("score"),
                    "memory_type": doc.get("memory_type"),
                }
                for doc in documents
            ],
            "document_count": len(documents),
            "memory_count": sum(
                1
                for doc in documents
                if doc.get("retriever") == "memory"
            ),
        }
