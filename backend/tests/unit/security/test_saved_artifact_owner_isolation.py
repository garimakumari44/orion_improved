from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4
import inspect

import pytest

from app.db.models.research import Research
from app.db.models.saved_artifact import SaveDestination, SavedArtifact
from app.services.saved_artifact_service import SavedArtifactService
from app.core.dependencies import get_current_active_user

from app.api.routes import saved_artifacts, library, reports


def _result_with_scalar(value):
    return SimpleNamespace(
        scalar_one_or_none=lambda: value
    )


def _result_with_items(items):
    return SimpleNamespace(
        scalars=lambda: SimpleNamespace(
            all=lambda: items
        )
    )


def _assert_owner_filter(statement, expected_user_id):
    sql = str(statement)
    params = statement.compile().params

    assert "research.user_id" in sql
    assert expected_user_id in params.values()


@pytest.mark.asyncio
async def test_create_rejects_research_owned_by_another_user():
    db = AsyncMock()
    db.execute.return_value = _result_with_scalar(None)

    service = SavedArtifactService(db)

    payload = SimpleNamespace(
        research_id=uuid4(),
        destination=SaveDestination.LIBRARY,
        title="Private artifact",
        description="Test",
    )

    with pytest.raises(ValueError, match="does not exist"):
        await service.create(payload, user_id=42)

    db.execute.assert_awaited_once()

    statement = db.execute.await_args.args[0]
    _assert_owner_filter(statement, 42)

    db.add.assert_not_called()
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_list_and_count_both_filter_by_authenticated_owner():
    user_id = 42
    artifact = object()

    db = AsyncMock()
    db.execute.side_effect = [
        _result_with_items([artifact]),
        SimpleNamespace(scalar_one=lambda: 1),
    ]

    service = SavedArtifactService(db)

    items, total = await service.list(
        user_id=user_id,
        destination=SaveDestination.LIBRARY,
    )

    assert items == [artifact]
    assert total == 1
    assert db.execute.await_count == 2

    list_statement = db.execute.await_args_list[0].args[0]
    count_statement = db.execute.await_args_list[1].args[0]

    _assert_owner_filter(list_statement, user_id)
    _assert_owner_filter(count_statement, user_id)

    assert "saved_artifacts.destination" in str(list_statement)
    assert "saved_artifacts.destination" in str(count_statement)


@pytest.mark.asyncio
async def test_get_filters_artifact_lookup_by_owner():
    user_id = 42
    artifact_id = uuid4()
    expected = object()

    db = AsyncMock()
    db.execute.return_value = _result_with_scalar(expected)

    service = SavedArtifactService(db)

    actual = await service.get(
        artifact_id=artifact_id,
        user_id=user_id,
    )

    assert actual is expected

    statement = db.execute.await_args.args[0]
    _assert_owner_filter(statement, user_id)

    params = statement.compile().params
    assert artifact_id in params.values()


@pytest.mark.asyncio
async def test_delete_uses_owner_scoped_research_subquery():
    user_id = 42
    artifact_id = uuid4()

    db = AsyncMock()
    db.execute.return_value = SimpleNamespace(rowcount=0)

    service = SavedArtifactService(db)

    deleted = await service.delete(
        artifact_id=artifact_id,
        user_id=user_id,
    )

    assert deleted is False

    statement = db.execute.await_args.args[0]
    sql = str(statement)
    params = statement.compile().params

    assert "saved_artifacts.research_id IN" in sql
    assert "research.user_id" in sql
    assert artifact_id in params.values()
    assert user_id in params.values()

    db.commit.assert_awaited_once()


def _assert_endpoint_requires_authenticated_user(endpoint):
    signature = inspect.signature(endpoint)

    parameter = signature.parameters["current_user"]
    dependency = parameter.default

    assert dependency.dependency is get_current_active_user


def test_all_saved_artifact_library_and_report_routes_require_authentication():
    endpoints = [
        saved_artifacts.create_saved_artifact,
        saved_artifacts.list_saved_artifacts,
        saved_artifacts.get_saved_artifact,
        saved_artifacts.delete_saved_artifact,
        library.list_library,
        library.get_library_item,
        library.delete_library_item,
        reports.list_reports,
        reports.get_report,
        reports.delete_report,
    ]

    for endpoint in endpoints:
        _assert_endpoint_requires_authenticated_user(endpoint)


@pytest.mark.asyncio
async def test_library_list_passes_authenticated_user_and_library_destination(
    monkeypatch,
):
    user_id = 42
    expected_items = [
        SimpleNamespace(
            id=uuid4(),
            research_id=uuid4(),
            destination=SaveDestination.LIBRARY,
            title="Library test artifact",
            description=None,
            created_at=datetime.now(timezone.utc),
            updated_at=None,
        )
    ]

    service = SimpleNamespace(
        list=AsyncMock(return_value=(expected_items, 1))
    )

    monkeypatch.setattr(
        library,
        "SavedArtifactService",
        lambda db: service,
    )

    response = await library.list_library(
        research_id=None,
        current_user=SimpleNamespace(id=user_id),
        db=object(),
    )

    service.list.assert_awaited_once_with(
        user_id=user_id,
        destination=SaveDestination.LIBRARY,
        research_id=None,
    )

    assert response.total == 1


@pytest.mark.asyncio
async def test_reports_list_passes_authenticated_user_and_reports_destination(
    monkeypatch,
):
    user_id = 84
    expected_items = [
        SimpleNamespace(
            id=uuid4(),
            research_id=uuid4(),
            destination=SaveDestination.REPORTS,
            title="Reports test artifact",
            description=None,
            created_at=datetime.now(timezone.utc),
            updated_at=None,
        )
    ]

    service = SimpleNamespace(
        list=AsyncMock(return_value=(expected_items, 1))
    )

    monkeypatch.setattr(
        reports,
        "SavedArtifactService",
        lambda db: service,
    )

    response = await reports.list_reports(
        research_id=None,
        current_user=SimpleNamespace(id=user_id),
        db=object(),
    )

    service.list.assert_awaited_once_with(
        user_id=user_id,
        destination=SaveDestination.REPORTS,
        research_id=None,
    )

    assert response.total == 1
