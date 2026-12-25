from pathlib import Path
from datetime import datetime
import shutil

repository_path = Path("app/repositories/knowledge_repository.py")
manager_path = Path("app/adaptive_retrieval/manager.py")

for path in (repository_path, manager_path):
    if not path.is_file():
        raise FileNotFoundError(path)

timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
backup_dir = Path("security_patch_backups") / f"tenant_scoped_lexical_{timestamp}"
backup_dir.mkdir(parents=True, exist_ok=False)

for path in (repository_path, manager_path):
    shutil.copy2(path, backup_dir / path.name)

print(f"Backup created: {backup_dir}")

# ------------------------------------------------------------
# 1. KnowledgeRepository: owner-scoped lexical search
# ------------------------------------------------------------

repository = repository_path.read_text(encoding="utf-8")

if "async def search_accessible_chunks(" in repository:
    raise RuntimeError("search_accessible_chunks already exists; refusing duplicate patch.")

repository_imports = "from sqlalchemy import delete, func, or_, select"
if repository_imports not in repository:
    raise RuntimeError("Repository SQLAlchemy import anchor not found.")

repository = repository.replace(
    repository_imports,
    "from sqlalchemy import case, delete, func, or_, select",
    1,
)

repository_anchor = "    async def replace_private_document_chunks(\n"

repository_method = '''    async def search_accessible_chunks(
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

        for term in re.findall(r"[\\\\w-]{2,}", query.casefold()):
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

'''

if repository_anchor not in repository:
    raise RuntimeError("Repository method insertion anchor not found.")

repository = repository.replace(
    repository_anchor,
    repository_method + repository_anchor,
    1,
)

repository_path.write_text(repository, encoding="utf-8", newline="")

# ------------------------------------------------------------
# 2. AdaptiveRetrievalManager: context-scoped safe entry point
# ------------------------------------------------------------

manager = manager_path.read_text(encoding="utf-8")

if "async def retrieve_for_context(" in manager:
    raise RuntimeError("retrieve_for_context already exists; refusing duplicate patch.")

manager_import_anchor = "from typing import Any, Dict, List, Optional\n"
if manager_import_anchor not in manager:
    raise RuntimeError("Manager typing import anchor not found.")

manager = manager.replace(
    manager_import_anchor,
    manager_import_anchor
    + "from types import SimpleNamespace\n\n"
    + "from app.db.database import AsyncSessionLocal\n"
    + "from app.repositories.knowledge_repository import KnowledgeRepository\n",
    1,
)

manager_anchor = "    # =========================================================\n    # Simple Search API\n"

manager_method = '''    async def retrieve_for_context(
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

        context_text = "\\\\n\\\\n".join(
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

'''

if manager_anchor not in manager:
    raise RuntimeError("Manager method insertion anchor not found.")

manager = manager.replace(
    manager_anchor,
    manager_method + manager_anchor,
    1,
)

manager_path.write_text(manager, encoding="utf-8", newline="")

print("Patched KnowledgeRepository.search_accessible_chunks")
print("Patched AdaptiveRetrievalManager.retrieve_for_context")
print("No other application files were modified by this script.")
