from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict


@dataclass(slots=True)
class ProcessingDocument:
    """
    Document flowing through the processing pipeline.

    `content` is the canonical stored field.
    `text` is a compatibility property used by the
    normalizer, deduplicator, and splitter.
    """

    id: str
    content: str
    source: str = ""
    title: str = ""
    language: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def text(self) -> str:
        """Return document content using the processing terminology."""
        return self.content

    @text.setter
    def text(self, value: str) -> None:
        """Update canonical document content."""
        if not isinstance(value, str):
            raise TypeError("Document text must be a string.")

        self.content = value


@dataclass(slots=True)
class Chunk:
    """
    Atomic retrieval unit linked to its parent document.
    """

    id: str
    document_id: str
    text: str
    index: int
    start_char: int = 0
    end_char: int = 0
    metadata: Dict[str, Any] = field(default_factory=dict)
