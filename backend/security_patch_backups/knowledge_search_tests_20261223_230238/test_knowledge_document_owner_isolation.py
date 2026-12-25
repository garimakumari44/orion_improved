from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql

from app.repositories.knowledge_repository import KnowledgeRepository
from app.db.models.knowledge_document import KnowledgeDocument
from app.db.models.knowledge_chunk import KnowledgeChunk


def compiled_sql(statement) -> str:
    return str(
        statement.compile(
            dialect=postgresql.dialect(),
            compile_kwargs={"literal_binds": True},
        )
    )


@pytest.fixture
def db():
    session = MagicMock()

    # AsyncSession.execute is async, but SQLAlchemy Result methods
    # such as scalar_one_or_none are synchronous.
    result = MagicMock()
    result.scalar_one_or_none = MagicMock(return_value=None)
    result.scalar_one = MagicMock(return_value=0)
    result.rowcount = 0

    session.execute = AsyncMock(return_value=result)
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.refresh = AsyncMock()
    session.add = MagicMock()
    session.add_all = MagicMock()

    return session


@pytest.mark.asyncio
@pytest.mark.parametrize("user_id", [None, True, False, 0, -1, "7", 7.0])
async def test_invalid_user_id_rejected_before_database_access(db, user_id):
    repository = KnowledgeRepository(db)

    with pytest.raises(ValueError, match="user_id"):
        await repository.get_accessible_document(
            document_id=uuid4(),
            user_id=user_id,
        )

    db.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_accessible_document_query_scopes_owner_and_public(db):
    repository = KnowledgeRepository(db)
    db.execute.return_value.scalar_one_or_none.return_value = None

    await repository.get_accessible_document(
        document_id=uuid4(),
        user_id=42,
    )

    statement = db.execute.await_args.args[0]
    sql = compiled_sql(statement)

    assert "knowledge_documents.owner_user_id = 42" in sql
    assert "knowledge_documents.visibility = 'public'" in sql
    assert "knowledge_documents.id =" in sql


@pytest.mark.asyncio
async def test_chunk_query_joins_parent_document_and_checks_access(db):
    repository = KnowledgeRepository(db)
    db.execute.return_value.scalar_one_or_none.return_value = None

    await repository.get_accessible_chunk(
        chunk_id=uuid4(),
        user_id=42,
    )

    statement = db.execute.await_args.args[0]
    sql = compiled_sql(statement)

    assert "JOIN knowledge_documents" in sql
    assert "knowledge_documents.owner_user_id = 42" in sql
    assert "knowledge_documents.visibility = 'public'" in sql
    assert "knowledge_chunks.id =" in sql


@pytest.mark.asyncio
async def test_delete_requires_private_document_owner(db):
    repository = KnowledgeRepository(db)
    db.execute.return_value.rowcount = 0

    result = await repository.delete_private_document(
        document_id=uuid4(),
        user_id=42,
    )

    statement = db.execute.await_args.args[0]
    sql = compiled_sql(statement)

    assert result is False
    assert "knowledge_documents.owner_user_id = 42" in sql
    assert "knowledge_documents.visibility = 'private'" in sql
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_chunk_replacement_checks_owner_before_delete(db):
    repository = KnowledgeRepository(db)

    db.execute.return_value.scalar_one_or_none.return_value = None

    result = await repository.replace_private_document_chunks(
        document_id=uuid4(),
        user_id=42,
        chunks=[],
    )

    statement = db.execute.await_args.args[0]
    sql = compiled_sql(statement)

    assert result is False
    assert "knowledge_documents.owner_user_id = 42" in sql
    assert "knowledge_documents.visibility = 'private'" in sql
    assert db.commit.await_count == 0


@pytest.mark.asyncio
async def test_private_document_creation_sets_trusted_owner(db):
    repository = KnowledgeRepository(db)

    async def refresh(document):
        return None

    db.refresh.side_effect = refresh

    document = await repository.create_private_document(
        user_id=42,
        title="Research paper",
        source="arxiv",
        document_type="paper",
        content="Document content",
        chunks=[
            {
                "text": "First chunk",
                "chunk_index": 0,
                "start_char": 0,
                "end_char": 12,
            }
        ],
    )

    assert document.owner_user_id == 42
    assert document.visibility == "private"
    db.add.assert_called_once_with(document)
    db.add_all.assert_called_once()
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_public_visibility_cannot_be_selected_on_private_create(db):
    repository = KnowledgeRepository(db)

    with pytest.raises(TypeError):
        await repository.create_private_document(
            user_id=42,
            title="Public document",
            source="external",
            document_type="paper",
            content="Content",
            visibility="public",
        )

    db.add.assert_not_called()
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_duplicate_chunk_indexes_rejected(db):
    repository = KnowledgeRepository(db)

    with pytest.raises(ValueError, match="Duplicate"):
        await repository.create_private_document(
            user_id=42,
            title="Research paper",
            source="arxiv",
            document_type="paper",
            content="Document content",
            chunks=[
                {"text": "A", "chunk_index": 0},
                {"text": "B", "chunk_index": 0},
            ],
        )

    db.add.assert_not_called()
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_invalid_user_id_rejected_before_document_creation(db):
    repository = KnowledgeRepository(db)

    with pytest.raises(ValueError, match="user_id"):
        await repository.create_private_document(
            user_id=True,
            title="Research paper",
            source="arxiv",
            document_type="paper",
            content="Document content",
        )

    db.add.assert_not_called()
    db.commit.assert_not_awaited()



@pytest.mark.asyncio
async def test_document_uuid_exists_before_chunks_are_created(db):
    repository = KnowledgeRepository(db)

    document = await repository.create_private_document(
        user_id=42,
        title="UUID regression test",
        source="arxiv",
        document_type="paper",
        content="Document content",
        chunks=[
            {
                "text": "First chunk",
                "chunk_index": 0,
            },
            {
                "text": "Second chunk",
                "chunk_index": 1,
            },
        ],
    )

    assert isinstance(document.id, type(uuid4()))

    saved_document = db.add.call_args.args[0]
    saved_chunks = db.add_all.call_args.args[0]

    assert saved_document is document
    assert len(saved_chunks) == 2

    for chunk in saved_chunks:
        assert isinstance(chunk, KnowledgeChunk)
        assert chunk.document_id == document.id

    db.commit.assert_awaited_once()
    db.refresh.assert_awaited_once_with(document)
