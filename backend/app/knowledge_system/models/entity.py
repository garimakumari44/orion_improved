"""
Knowledge graph entity model.

Represents a persistent, typed entity extracted from a document.
This is distinct from the lightweight extraction result in
knowledge_system.enrichment.entities.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

from pydantic import Field

from .base import BaseModel
from .enums import EntityType


class Entity(BaseModel):
    """A persistent entity in the knowledge system."""

    id: UUID = Field(default_factory=uuid4)

    name: str = Field(
        ...,
        min_length=1,
        max_length=512,
        description="Canonical entity name.",
    )

    type: EntityType = Field(
        ...,
        description="Entity category.",
    )

    confidence: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Extraction confidence, when available.",
    )

    document_id: UUID | None = Field(
        default=None,
        description="Source document identifier.",
    )

    description: str | None = None

    aliases: list[str] = Field(default_factory=list)

    properties: dict[str, Any] = Field(default_factory=dict)
