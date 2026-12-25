"""
Central SQLAlchemy model registry.

All ORM models must be imported here so they are registered
with Base.metadata and discovered by Alembic.
"""

from app.db.database import Base

# Core
from app.db.models.user import Users
from app.db.models.refresh_session import RefreshSession
from app.db.models.company import Company

# Industry catalog
from app.db.models.industry import Industry
from app.db.models.industry_metadata import IndustryMetadata
from app.db.models.industry_classification_source import (
    IndustryClassificationSource,
)

# Research
from app.db.models.research import Research
from app.db.models.research_execution import ResearchExecution
from app.db.models.research_result import ResearchResult

# Knowledge storage
from app.db.models.knowledge_document import KnowledgeDocument
from app.db.models.knowledge_chunk import KnowledgeChunk

__all__ = [
    "Base",
    "Users",
    "RefreshSession",
    "Company",
    "Industry",
    "IndustryMetadata",
    "IndustryClassificationSource",
    "Research",
    "ResearchExecution",
    "ResearchResult",
    "KnowledgeDocument",
    "KnowledgeChunk",
]
