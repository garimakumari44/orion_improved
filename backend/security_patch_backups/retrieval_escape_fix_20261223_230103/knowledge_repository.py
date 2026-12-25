from __future__ import annotations

from typing import Any, Sequence
from uuid import UUID, uuid4

from sqlalchemy import case, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.knowledge_document import KnowledgeDocument
from app.db.models.knowledge_chunk import KnowledgeChunk


class KnowledgeRepository:
    """
    Owner-scoped persistence for knowledge documents and chunks.

    Security rules:
    - Private documents are accessible only to their owner.
    - Public documents are readable by authenticated users.
    - Ordinary user operations cannot create or modify public documents.
    - Chunk access is always checked through its parent document.
    """

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    @staticmethod
    def _validate_user_id(user_id: int) -> None:
        if (
            user_id is None
            or isinstance(user_id, bool)
            or not isinstance(user_id, int)
            or user_id <= 0
        ):
            raise ValueError("A valid user_id is required.")

    @staticmethod
    def _validate_uuid(value: UUID, field_name: str) -> None:
        if not isinstance(value, UUID):
            raise ValueError(f"{field_name} must be a UUID.")

    @staticmethod
    def _validate_pagination(limit: int, offset: int) -> None:
        if isinstance(limit, bool) or not isinstance(limit, int):
            raise ValueError("limit must be an integer.")
        if limit < 1 or limit > 200:
            raise ValueError("limit must be between 1 and 200.")

        if isinstance(offset, bool) or not isinstance(offset, int):
            raise ValueError("offset must be an integer.")
        if offset < 0:
            raise ValueError("offset cannot be negative.")

    @staticmethod
    def _accessible_document_filter(user_id: int):
        return or_(
            KnowledgeDocument.owner_user_id == user_id,
            KnowledgeDocument.visibility == "public",
        )

    @staticmethod
    def _build_chunks(
        document_id: UUID,
        chunks: Sequence[dict[str, Any]],
    ) -> list[KnowledgeChunk]:
        result: list[KnowledgeChunk] = []
        seen_indexes: set[int] = set()

        for item in chunks:
            if not isinstance(item, dict):
                raise ValueError("Each chunk must be a dictionary.")

            index = item.get("chunk_index")
            if (
                isinstance(index, bool)
                or not isinstance(index, int)
                or index < 0
            ):
                raise ValueError("chunk_index must be a non-negative integer.")

            if index in seen_indexes:
                raise ValueError("Duplicate chunk_index values are not allowed.")
            seen_indexes.add(index)

            text = item.get("text")
            if not isinstance(text, str) or not text.strip():
                raise ValueError("Chunk text must be a non-empty string.")

            metadata = item.get("metadata_json", {})
            if not isinstance(metadata, dict):
                raise ValueError("Chunk metadata_json must be a dictionary.")

            result.append(
                KnowledgeChunk(
                    document_id=document_id,
                    text=text,
                    chunk_index=index,
                    start_char=item.get("start_char"),
                    end_char=item.get("end_char"),
                    token_count=item.get("token_count"),
                    checksum=item.get("checksum"),
                    metadata_json=dict(metadata),
                )
            )

        return result

    async def create_private_document(
        self,
        *,
        user_id: int,
        title: str,
        source: str,
        document_type: str,
        content: str,
        metadata_json: dict[str, Any] | None = None,
        checksum: str | None = None,
        chunks: Sequence[dict[str, Any]] = (),
    ) -> KnowledgeDocument:
        """Create a private document owned by the authenticated user."""

        self._validate_user_id(user_id)

        for field_name, value in (
            ("title", title),
            ("source", source),
            ("document_type", document_type),
            ("content", content),
        ):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field_name} must be a non-empty string.")

        if metadata_json is not None and not isinstance(metadata_json, dict):
            raise ValueError("metadata_json must be a dictionary.")

        document_id = uuid4()

        document = KnowledgeDocument(
            id=document_id,
            owner_user_id=user_id,
            visibility="private",
            title=title,
            source=source,
            document_type=document_type,
            content=content,
            metadata_json=dict(metadata_json or {}),
            checksum=checksum,
        )

        document_chunks = self._build_chunks(document_id, chunks)

        try:
            self.db.add(document)
            if document_chunks:
                self.db.add_all(document_chunks)

            await self.db.commit()
            await self.db.refresh(document)
            return document
        except Exception:
            await self.db.rollback()
            raise

    async def list_accessible_documents(
        self,
        *,
        user_id: int,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[KnowledgeDocument], int]:
        """List the user's private documents and explicitly public documents."""

        self._validate_user_id(user_id)
        self._validate_pagination(limit, offset)

        base_filter = self._accessible_document_filter(user_id)

        query = (
            select(KnowledgeDocument)
            .where(base_filter)
            .order_by(KnowledgeDocument.created_at.desc())
            .offset(offset)
            .limit(limit)
        )

        result = await self.db.execute(query)
        documents = list(result.scalars().all())

        count_result = await self.db.execute(
            select(func.count(KnowledgeDocument.id)).where(base_filter)
        )

        return documents, count_result.scalar_one()

    async def get_accessible_document(
        self,
        *,
        document_id: UUID,
        user_id: int,
    ) -> KnowledgeDocument | None:
        """Get a private owned document or an explicitly public document."""

        self._validate_uuid(document_id, "document_id")
        self._validate_user_id(user_id)

        result = await self.db.execute(
            select(KnowledgeDocument).where(
                KnowledgeDocument.id == document_id,
                self._accessible_document_filter(user_id),
            )
        )

        return result.scalar_one_or_none()

    async def get_accessible_chunk(
        self,
        *,
        chunk_id: UUID,
        user_id: int,
    ) -> KnowledgeChunk | None:
        """Get a chunk only if its parent document is accessible."""

        self._validate_uuid(chunk_id, "chunk_id")
        self._validate_user_id(user_id)

        result = await self.db.execute(
            select(KnowledgeChunk)
            .join(
                KnowledgeDocument,
                KnowledgeChunk.document_id == KnowledgeDocument.id,
            )
            .where(
                KnowledgeChunk.id == chunk_id,
                self._accessible_document_filter(user_id),
            )
        )

        return result.scalar_one_or_none()

    async def search_accessible_chunks(
        self,
        *,
        user_id: int,
        query: str,
        top_k: int = 10,
    ) -> list[tuple[KnowledgeChunk, KnowledgeDocument, float]]:
        """
        Search accessible chunks using PostgreSQL-compatible lexical matching.

        The owner/public predicate is applied in SQL before results are
        returned. Private documents belonging to other users are excluded.
        This is keyword retrieval, not dense or hybrid retrieval.
        """

        self._validate_user_id(user_id)

        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must be a non-empty string.")

        if (
            isinstance(top_k, bool)
            or not isinstance(top_k, int)
            or top_k < 1
            or top_k > 50
        ):
            raise ValueError("top_k must be between 1 and 50.")

        import re

        terms = []
        seen = set()

        for term in re.findall(r"[\\w-]{2,}", query.casefold()):
            if term not in seen:
                seen.add(term)
                terms.append(term)
            if len(terms) == 12:
                break

        if not terms:
            return []

        predicates = [
            KnowledgeChunk.text.ilike(f"%{term}%")
            for term in terms
        ]

        score_expression = sum(
            (
                case((predicate, 1), else_=0)
                for predicate in predicates
            ),
            0,
        ).label("lexical_score")

        statement = (
            select(
                KnowledgeChunk,
                KnowledgeDocument,
                score_expression,
            )
            .join(
                KnowledgeDocument,
                KnowledgeChunk.document_id == KnowledgeDocument.id,
            )
            .where(
                self._accessible_document_filter(user_id),
                or_(*predicates),
            )
            .order_by(
                score_expression.desc(),
                KnowledgeDocument.created_at.desc(),
                KnowledgeChunk.chunk_index.asc(),
            )
            .limit(top_k)
        )

        result = await self.db.execute(statement)

        return [
            (chunk, document, float(score or 0))
            for chunk, document, score in result.all()
        ]

    async def replace_private_document_chunks(
        self,
        *,
        document_id: UUID,
        user_id: int,
        chunks: Sequence[dict[str, Any]],
    ) -> bool:
        """Replace chunks only when the caller owns the private document."""

        self._validate_uuid(document_id, "document_id")
        self._validate_user_id(user_id)

        if not isinstance(chunks, (list, tuple)):
            raise ValueError("chunks must be a list or tuple.")

        ownership_result = await self.db.execute(
            select(KnowledgeDocument.id).where(
                KnowledgeDocument.id == document_id,
                KnowledgeDocument.owner_user_id == user_id,
                KnowledgeDocument.visibility == "private",
            )
            .with_for_update()
        )

        if ownership_result.scalar_one_or_none() is None:
            return False

        new_chunks = self._build_chunks(document_id, chunks)

        try:
            await self.db.execute(
                delete(KnowledgeChunk).where(
                    KnowledgeChunk.document_id == document_id
                )
            )

            if new_chunks:
                self.db.add_all(new_chunks)

            await self.db.commit()
            return True
        except Exception:
            await self.db.rollback()
            raise

    async def delete_private_document(
        self,
        *,
        document_id: UUID,
        user_id: int,
    ) -> bool:
        """Delete only a private document owned by the authenticated user."""

        self._validate_uuid(document_id, "document_id")
        self._validate_user_id(user_id)

        try:
            result = await self.db.execute(
                delete(KnowledgeDocument).where(
                    KnowledgeDocument.id == document_id,
                    KnowledgeDocument.owner_user_id == user_id,
                    KnowledgeDocument.visibility == "private",
                )
            )

            await self.db.commit()
            return result.rowcount > 0
        except Exception:
            await self.db.rollback()
            raise
