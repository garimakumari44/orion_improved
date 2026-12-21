# app/api/routes/auth.py

from fastapi import (
    APIRouter,
    Depends,
    Form,
    status,
)

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.schemas.auth import (
    UserCreate,
    UserLogin,
    TokenResponse,
    UserResponse,
    RefreshTokenRequest,
)
from app.services.auth_service import auth_service
from app.core.dependencies import get_current_user
from app.db.models.user import Users


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)


class SwaggerLoginForm:

    def __init__(
        self,
        username: str = Form(...),
        password: str = Form(...),
    ):
        self.username = username
        self.password = password


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register(
    data: UserCreate,
    db: AsyncSession = Depends(get_db),
):
    return await auth_service.register(
        db,
        data.email,
        data.password,
        data.full_name,
    )


@router.post(
    "/login",
    response_model=TokenResponse,
)
async def login(
    data: UserLogin,
    db: AsyncSession = Depends(get_db),
):
    return await auth_service.login(
        db,
        data.email,
        data.password,
    )


@router.post(
    "/token",
    response_model=TokenResponse,
)
async def login_token(
    form_data: SwaggerLoginForm = Depends(),
    db: AsyncSession = Depends(get_db),
):
    return await auth_service.login(
        db,
        form_data.username,
        form_data.password,
    )


@router.post(
    "/refresh",
    response_model=TokenResponse,
)
async def refresh_tokens(
    data: RefreshTokenRequest,
    db: AsyncSession = Depends(get_db),
):
    return await auth_service.refresh(
        db,
        data.refresh_token,
    )


@router.post(
    "/logout",
    status_code=status.HTTP_200_OK,
)
async def logout(
    data: RefreshTokenRequest,
    db: AsyncSession = Depends(get_db),
):
    await auth_service.logout(
        db,
        data.refresh_token,
    )

    return {"message": "Session revoked"}


@router.get(
    "/me",
    response_model=UserResponse,
)
async def get_current_user_profile(
    user: Users = Depends(get_current_user),
):
    return user