"""
Unit tests for the Knowledge Index Manager.
"""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from app.knowledge_system.indexing.manager import IndexManager


def make_manager():
    keyword_index = type("FakeKeywordIndex", (), {})()
    keyword_index.build = AsyncMock()
    return IndexManager(keyword_index=keyword_index), keyword_index


def test_index_manager_can_be_created():
    manager = IndexManager()
    assert isinstance(manager, IndexManager)


@pytest.mark.asyncio
async def test_index_returns_empty_list_for_empty_input():
    manager, keyword_index = make_manager()

    result = await manager.index([])

    assert result == []
    keyword_index.build.assert_awaited_once_with([])


@pytest.mark.asyncio
async def test_index_returns_same_documents():
    manager, keyword_index = make_manager()
    documents = [
        {"id": "doc1", "title": "Document One", "text": "Hello world"},
        {"id": "doc2", "title": "Document Two", "text": "Another document"},
    ]

    result = await manager.index(documents)

    assert result == documents
    keyword_index.build.assert_awaited_once_with(documents)


@pytest.mark.asyncio
async def test_index_preserves_document_order():
    manager, _ = make_manager()
    documents = [{"id": "1"}, {"id": "2"}, {"id": "3"}]

    result = await manager.index(documents)

    assert [doc["id"] for doc in result] == ["1", "2", "3"]


@pytest.mark.asyncio
async def test_index_returns_new_list():
    manager, _ = make_manager()
    documents = [{"id": "doc1"}]

    result = await manager.index(documents)

    assert result is documents
    assert result == documents


@pytest.mark.asyncio
async def test_index_preserves_document_objects():
    manager, _ = make_manager()
    document = {"id": "doc1", "text": "hello"}

    result = await manager.index([document])

    assert result[0] is document


@pytest.mark.asyncio
async def test_index_handles_documents_with_metadata():
    manager, _ = make_manager()
    documents = [
        {
            "id": "doc1",
            "metadata": {
                "source": "github",
                "author": "alice",
                "tags": ["python", "ai"],
            },
            "content": "Example",
        }
    ]

    result = await manager.index(documents)

    assert result == documents
    assert result[0]["metadata"]["source"] == "github"
    assert result[0]["metadata"]["tags"] == ["python", "ai"]