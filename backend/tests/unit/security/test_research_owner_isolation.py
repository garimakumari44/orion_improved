from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from app.repositories.research_repository import ResearchRepository
from app.services.research_service import ResearchService


@pytest.mark.asyncio
@pytest.mark.parametrize("invalid_user_id", [None, True, False, 0, -1, "7"])
async def test_repository_rejects_invalid_user_ids(invalid_user_id):
    db = AsyncMock()
    repository = ResearchRepository(db)

    with pytest.raises(ValueError, match="valid user_id"):
        await repository.get_by_id_for_user(
            research_id=uuid4(),
            user_id=invalid_user_id,
        )

    db.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_repository_scopes_lookup_to_research_and_owner():
    expected_research_id = uuid4()
    expected_user_id = 42
    expected_research = object()

    result = SimpleNamespace(
        scalar_one_or_none=lambda: expected_research
    )
    db = AsyncMock()
    db.execute.return_value = result

    repository = ResearchRepository(db)

    actual = await repository.get_by_id_for_user(
        research_id=expected_research_id,
        user_id=expected_user_id,
    )

    assert actual is expected_research
    db.execute.assert_awaited_once()

    statement = db.execute.await_args.args[0]
    sql = str(statement)
    params = statement.compile().params

    assert "research.id" in sql
    assert "research.user_id" in sql
    assert expected_research_id in params.values()
    assert expected_user_id in params.values()


@pytest.mark.asyncio
@pytest.mark.parametrize("invalid_owner_id", [None, True, False, 0, -1, "42"])
async def test_ownerless_or_invalid_research_never_reaches_execution_engine(
    invalid_owner_id,
):
    research_id = uuid4()

    research = SimpleNamespace(
        id=research_id,
        user_id=invalid_owner_id,
        status="created",
        metadata_json={},
    )

    service = ResearchService.__new__(ResearchService)
    service.db = AsyncMock()
    service.repository = SimpleNamespace(
        get_by_id=AsyncMock(
            side_effect=[research, research]
        )
    )
    service.execution_engine = AsyncMock()

    with pytest.raises(
        RuntimeError,
        match="Research record has no valid owner",
    ):
        await service.execute_research(
            research_id=research_id,
            execution_plan=object(),
        )

    service.execution_engine.execute.assert_not_awaited()

    assert research.status == "failed"
    assert research.metadata_json["current_stage"] == "Failed"
    assert "no valid owner" in research.metadata_json["error"]

    service.db.rollback.assert_awaited_once()
    service.db.commit.assert_awaited_once()
