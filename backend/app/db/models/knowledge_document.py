from __future__ import annotations

import uuid

from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    JSON,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


class KnowledgeDocument(Base):
    """
    Persistent source document.

    Private documents require an owner.
    Public documents are explicitly shared and have no private owner.
    """

    __tablename__ = "knowledge_documents"

    __table_args__ = (
        CheckConstraint(
            """
            (
                visibility = 'private'
                AND owner_user_id IS NOT NULL
            )
            OR
            (
                visibility = 'public'
                AND owner_user_id IS NULL
            )
            """,
            name="ck_knowledge_documents_visibility_owner",
        ),
        Index(
            "ix_knowledge_documents_owner_created",
            "owner_user_id",
            "created_at",
        ),
        Index(
            "ix_knowledge_documents_visibility",
            "visibility",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    owner_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
    )

    visibility: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="private",
    )

    title: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )

    source: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    document_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    content: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )

    checksum: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        index=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    chunks: Mapped[list["KnowledgeChunk"]] = relationship(
        "KnowledgeChunk",
        back_populates="document",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="KnowledgeChunk.chunk_index",
    )

    def __repr__(self) -> str:
        return (
            f"<KnowledgeDocument "
            f"id={self.id} "
            f"visibility={self.visibility}>"
        )
