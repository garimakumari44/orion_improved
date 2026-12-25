from __future__ import annotations

import uuid
from typing import List

from .models import Chunk, ProcessingDocument


class TextSplitter:
    """
    Splits documents into overlapping chunks.

    Each chunk retains its parent document ID and metadata.
    """

    def __init__(
        self,
        chunk_size: int = 512,
        chunk_overlap: int = 100,
    ):
        if (
            isinstance(chunk_size, bool)
            or not isinstance(chunk_size, int)
            or chunk_size <= 0
        ):
            raise ValueError("chunk_size must be a positive integer.")

        if (
            isinstance(chunk_overlap, bool)
            or not isinstance(chunk_overlap, int)
            or chunk_overlap < 0
        ):
            raise ValueError("chunk_overlap must be a non-negative integer.")

        if chunk_overlap >= chunk_size:
            raise ValueError(
                "chunk_overlap must be smaller than chunk_size."
            )

        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def split(
        self,
        document: ProcessingDocument,
    ) -> List[Chunk]:

        if not isinstance(document, ProcessingDocument):
            raise TypeError(
                "document must be a ProcessingDocument instance."
            )

        text = document.text

        if not isinstance(text, str):
            raise TypeError("Document text must be a string.")

        chunks: List[Chunk] = []

        start = 0
        index = 0
        step = self.chunk_size - self.chunk_overlap

        while start < len(text):
            end = min(start + self.chunk_size, len(text))
            chunk_text = text[start:end]

            chunks.append(
                Chunk(
                    id=str(uuid.uuid4()),
                    document_id=document.id,
                    text=chunk_text,
                    index=index,
                    start_char=start,
                    end_char=end,
                    metadata=document.metadata.copy(),
                )
            )

            if end == len(text):
                break

            start += step
            index += 1

        return chunks

