from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_active_user
from app.db.models.saved_artifact import SaveDestination
from app.db.session import get_db
from app.schemas.saved_artifact import (
    SavedArtifactListResponse,
    SavedArtifactResponse,
)
from app.services.saved_artifact_service import (
    SavedArtifactService,
)


router = APIRouter(
    prefix="/reports",
    tags=["Reports"],
)


@router.get(
    "",
    response_model=SavedArtifactListResponse,
)
async def list_reports(
    research_id: UUID | None = Query(
        default=None,
    ),
    current_user = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> SavedArtifactListResponse:
    """
    Return saved research artifacts belonging to Reports.

    Reports are backed by the canonical saved_artifacts table.
    """

    service = SavedArtifactService(db)

    items, total = await service.list(
        user_id=current_user.id,
        destination=SaveDestination.REPORTS,
        research_id=research_id,
    )

    return SavedArtifactListResponse(
        items=items,
        total=total,
    )


@router.get(
    "/{artifact_id}",
    response_model=SavedArtifactResponse,
)
async def get_report(
    artifact_id: UUID,
    current_user = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> SavedArtifactResponse:
    """
    Return one saved report.

    The artifact must belong to the Reports destination.
    """

    service = SavedArtifactService(db)

    artifact = await service.get(
        artifact_id,
        user_id=current_user.id,
    )

    if artifact is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found",
        )

    if artifact.destination != SaveDestination.REPORTS:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found",
        )

    return artifact


@router.delete(
    "/{artifact_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_report(
    artifact_id: UUID,
    current_user = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """
    Remove a saved report.

    This removes the saved-artifact record only.
    The underlying Research record remains intact.
    """

    service = SavedArtifactService(db)

    artifact = await service.get(
        artifact_id,
        user_id=current_user.id,
    )

    if artifact is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found",
        )

    if artifact.destination != SaveDestination.REPORTS:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found",
        )

    deleted = await service.delete(
        artifact_id,
        user_id=current_user.id,
    )

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found",
        )

    return None