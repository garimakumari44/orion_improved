from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.dependencies import (
    get_current_active_user,
    get_knowledge_repository,
)
from app.repositories.knowledge_repository import KnowledgeRepository
from app.schemas.knowledge import (
    KnowledgeChunkResponse,
    KnowledgeDocumentCreate,
    KnowledgeDocumentListResponse,
    KnowledgeDocumentResponse,
)


router = APIRouter(
    prefix="/knowledge",
    tags=["Knowledge"],
)


@router.post(
    "/documents",
    response_model=KnowledgeDocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_knowledge_document(
    payload: KnowledgeDocumentCreate,
    current_user=Depends(get_current_active_user),
    repository: KnowledgeRepository = Depends(get_knowledge_repository),
):
    try:
        return await repository.create_private_document(
            user_id=current_user.id,
            title=payload.title,
            source=payload.source,
            document_type=payload.document_type,
            content=payload.content,
            metadata_json=payload.metadata_json,
            checksum=payload.checksum,
            chunks=[
                chunk.model_dump()
                for chunk in payload.chunks
            ],
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


@router.get(
    "/documents",
    response_model=KnowledgeDocumentListResponse,
)
async def list_knowledge_documents(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user=Depends(get_current_active_user),
    repository: KnowledgeRepository = Depends(get_knowledge_repository),
):
    documents, total = await repository.list_accessible_documents(
        user_id=current_user.id,
        limit=limit,
        offset=offset,
    )

    return KnowledgeDocumentListResponse(
        items=documents,
        total=total,
    )


@router.get(
    "/documents/{document_id}",
    response_model=KnowledgeDocumentResponse,
)
async def get_knowledge_document(
    document_id: UUID,
    current_user=Depends(get_current_active_user),
    repository: KnowledgeRepository = Depends(get_knowledge_repository),
):
    document = await repository.get_accessible_document(
        document_id=document_id,
        user_id=current_user.id,
    )

    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Knowledge document not found",
        )

    return document


@router.get(
    "/chunks/{chunk_id}",
    response_model=KnowledgeChunkResponse,
)
async def get_knowledge_chunk(
    chunk_id: UUID,
    current_user=Depends(get_current_active_user),
    repository: KnowledgeRepository = Depends(get_knowledge_repository),
):
    chunk = await repository.get_accessible_chunk(
        chunk_id=chunk_id,
        user_id=current_user.id,
    )

    if chunk is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Knowledge chunk not found",
        )

    return chunk


@router.delete(
    "/documents/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_knowledge_document(
    document_id: UUID,
    current_user=Depends(get_current_active_user),
    repository: KnowledgeRepository = Depends(get_knowledge_repository),
):
    deleted = await repository.delete_private_document(
        document_id=document_id,
        user_id=current_user.id,
    )

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Knowledge document not found",
        )

    return None
