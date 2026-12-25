from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class KnowledgeChunkCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1)
    chunk_index: int = Field(ge=0)
    start_char: int | None = Field(default=None, ge=0)
    end_char: int | None = Field(default=None, ge=0)
    token_count: int | None = Field(default=None, ge=0)
    checksum: str | None = None
    metadata_json: dict[str, Any] = Field(default_factory=dict)


class KnowledgeDocumentCreate(BaseModel):
    """
    User-created documents are always private.

    owner_user_id and visibility are deliberately excluded.
    """

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=500)
    source: str = Field(min_length=1)
    document_type: str = Field(min_length=1, max_length=100)
    content: str = Field(min_length=1)
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    checksum: str | None = Field(default=None, max_length=64)
    chunks: list[KnowledgeChunkCreate] = Field(
        default_factory=list,
        max_length=10000,
    )


class KnowledgeDocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    visibility: Literal["private", "public"]
    title: str
    source: str
    document_type: str
    content: str
    metadata_json: dict[str, Any]
    checksum: str | None = None
    created_at: datetime
    updated_at: datetime


class KnowledgeDocumentListResponse(BaseModel):
    items: list[KnowledgeDocumentResponse]
    total: int


class KnowledgeChunkResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    document_id: UUID
    text: str
    chunk_index: int
    start_char: int | None = None
    end_char: int | None = None
    token_count: int | None = None
    checksum: str | None = None
    metadata_json: dict[str, Any]
    created_at: datetime
