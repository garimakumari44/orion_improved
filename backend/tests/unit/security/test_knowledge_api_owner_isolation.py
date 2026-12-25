import inspect
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.core.dependencies import (
    get_current_active_user,
    get_knowledge_repository,
)
from app.schemas.knowledge import KnowledgeDocumentCreate
from app.api.routes import knowledge


def _assert_dependencies(endpoint):
    signature = inspect.signature(endpoint)

    assert (
        signature.parameters["current_user"].default.dependency
        is get_current_active_user
    )

    assert (
        signature.parameters["repository"].default.dependency
        is get_knowledge_repository
    )


def test_all_knowledge_endpoints_require_authentication_and_repository():
    endpoints = [
        knowledge.create_knowledge_document,
        knowledge.list_knowledge_documents,
        knowledge.get_knowledge_document,
        knowledge.get_knowledge_chunk,
        knowledge.delete_knowledge_document,
    ]

    for endpoint in endpoints:
        _assert_dependencies(endpoint)


def test_document_create_rejects_client_supplied_owner():
    with pytest.raises(ValidationError):
        KnowledgeDocumentCreate.model_validate({
            "title": "Private document",
            "source": "arxiv",
            "document_type": "paper",
            "content": "Research content",
            "owner_user_id": 999,
        })


def test_document_create_rejects_client_supplied_visibility():
    with pytest.raises(ValidationError):
        KnowledgeDocumentCreate.model_validate({
            "title": "Public document",
            "source": "arxiv",
            "document_type": "paper",
            "content": "Research content",
            "visibility": "public",
        })


@pytest.mark.asyncio
async def test_create_uses_authenticated_user_id():
    user_id = 42
    repository = SimpleNamespace(
        create_private_document=AsyncMock(return_value=object())
    )

    payload = KnowledgeDocumentCreate(
        title="Private research",
        source="arxiv",
        document_type="paper",
        content="Document content",
        chunks=[
            {
                "text": "Evidence chunk",
                "chunk_index": 0,
            }
        ],
    )

    await knowledge.create_knowledge_document(
        payload=payload,
        current_user=SimpleNamespace(id=user_id),
        repository=repository,
    )

    kwargs = repository.create_private_document.await_args.kwargs

    assert kwargs["user_id"] == user_id
    assert kwargs["title"] == "Private research"
    assert len(kwargs["chunks"]) == 1
    assert "owner_user_id" not in kwargs
    assert "visibility" not in kwargs


@pytest.mark.asyncio
async def test_list_uses_authenticated_user_id():
    repository = SimpleNamespace(
        list_accessible_documents=AsyncMock(
            return_value=([], 0)
        )
    )

    await knowledge.list_knowledge_documents(
        limit=25,
        offset=5,
        current_user=SimpleNamespace(id=84),
        repository=repository,
    )

    repository.list_accessible_documents.assert_awaited_once_with(
        user_id=84,
        limit=25,
        offset=5,
    )


@pytest.mark.asyncio
async def test_foreign_or_missing_document_returns_404():
    repository = SimpleNamespace(
        get_accessible_document=AsyncMock(return_value=None)
    )

    with pytest.raises(HTTPException) as exc:
        await knowledge.get_knowledge_document(
            document_id=uuid4(),
            current_user=SimpleNamespace(id=42),
            repository=repository,
        )

    assert exc.value.status_code == 404
    assert repository.get_accessible_document.await_args.kwargs["user_id"] == 42


@pytest.mark.asyncio
async def test_foreign_or_missing_chunk_returns_404():
    repository = SimpleNamespace(
        get_accessible_chunk=AsyncMock(return_value=None)
    )

    with pytest.raises(HTTPException) as exc:
        await knowledge.get_knowledge_chunk(
            chunk_id=uuid4(),
            current_user=SimpleNamespace(id=42),
            repository=repository,
        )

    assert exc.value.status_code == 404
    assert repository.get_accessible_chunk.await_args.kwargs["user_id"] == 42


@pytest.mark.asyncio
async def test_delete_only_passes_authenticated_owner():
    repository = SimpleNamespace(
        delete_private_document=AsyncMock(return_value=False)
    )

    with pytest.raises(HTTPException) as exc:
        await knowledge.delete_knowledge_document(
            document_id=uuid4(),
            current_user=SimpleNamespace(id=42),
            repository=repository,
        )

    assert exc.value.status_code == 404
    assert repository.delete_private_document.await_args.kwargs["user_id"] == 42


@pytest.mark.asyncio
async def test_delete_returns_success_for_owned_document():
    repository = SimpleNamespace(
        delete_private_document=AsyncMock(return_value=True)
    )

    result = await knowledge.delete_knowledge_document(
        document_id=uuid4(),
        current_user=SimpleNamespace(id=42),
        repository=repository,
    )

    assert result is None
