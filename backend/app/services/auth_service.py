# app/services/auth_service.py

import hashlib
from datetime import datetime, timezone
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    create_refresh_token,
    verify_refresh_token_claims,
)
from app.db.models.refresh_session import RefreshSession
from app.db.models.user import Users
from app.repositories.user_repository import UserRepository


user_repository = UserRepository()


class AuthService:

    @staticmethod
    def _unauthorized() -> HTTPException:
        return HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    @staticmethod
    def _hash_refresh_token(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    @staticmethod
    def _refresh_expiry(claims: dict) -> datetime:
        return datetime.fromtimestamp(
            int(claims["exp"]),
            tz=timezone.utc,
        )

    async def register(
        self,
        db: AsyncSession,
        email: str,
        password: str,
        full_name: str | None,
    ):
        existing_user = await user_repository.get_by_email(db, email)

        if existing_user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email already registered",
            )

        user = Users(
            email=email,
            full_name=full_name,
            hashed_password=hash_password(password),
        )

        return await user_repository.create(db, user)

    async def login(
        self,
        db: AsyncSession,
        email: str,
        password: str,
    ):
        user = await user_repository.get_by_email(db, email)

        if (
            user is None
            or not verify_password(password, user.hashed_password)
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid credentials",
            )

        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account is inactive",
            )

        user_id = user.id

        # End the implicit read transaction before creating the session.
        await db.commit()

        family_id = uuid4()
        refresh_token = create_refresh_token(
            subject=user_id,
            family_id=family_id,
        )

        claims = verify_refresh_token_claims(refresh_token)
        if claims is None:
            raise RuntimeError("Newly created refresh token failed validation")

        session = RefreshSession(
            user_id=user_id,
            family_id=family_id,
            token_hash=self._hash_refresh_token(refresh_token),
            expires_at=self._refresh_expiry(claims),
        )

        db.add(session)

        try:
            await db.commit()
        except Exception:
            await db.rollback()
            raise

        return {
            "access_token": create_access_token(user_id),
            "refresh_token": refresh_token,
            "token_type": "bearer",
        }

    async def refresh(
        self,
        db: AsyncSession,
        raw_refresh_token: str,
    ):
        claims = verify_refresh_token_claims(raw_refresh_token)
        if claims is None:
            raise self._unauthorized()

        try:
            user_id = int(claims["sub"])
            family_id = UUID(claims["family_id"])
            UUID(claims["jti"])
        except (TypeError, ValueError, KeyError):
            raise self._unauthorized()

        token_hash = self._hash_refresh_token(raw_refresh_token)

        try:
            result = await db.execute(
                select(RefreshSession)
                .where(RefreshSession.token_hash == token_hash)
                .with_for_update()
            )
            current_session = result.scalar_one_or_none()

            if current_session is None:
                await db.rollback()
                raise self._unauthorized()

            # Validate the signed identity against the persisted session
            # before allowing this token to affect any session family.
            if (
                current_session.user_id != user_id
                or current_session.family_id != family_id
            ):
                await db.rollback()
                raise self._unauthorized()

            # A previously rotated token has been presented again.
            # Revoke the entire validated family and COMMIT before 401.
            if current_session.revoked_at is not None:
                await db.execute(
                    update(RefreshSession)
                    .where(RefreshSession.family_id == family_id)
                    .values(
                        revoked_at=func.coalesce(
                            RefreshSession.revoked_at,
                            func.now(),
                        )
                    )
                )
                await db.commit()
                raise self._unauthorized()

            now = datetime.now(timezone.utc)

            if current_session.expires_at <= now:
                await db.rollback()
                raise self._unauthorized()

            user = await db.get(Users, user_id)

            if user is None or not user.is_active:
                await db.rollback()
                raise self._unauthorized()

            new_refresh_token = create_refresh_token(
                subject=user_id,
                family_id=family_id,
            )

            new_claims = verify_refresh_token_claims(new_refresh_token)
            if new_claims is None:
                raise RuntimeError("Replacement refresh token failed validation")

            replacement = RefreshSession(
                user_id=user_id,
                family_id=family_id,
                token_hash=self._hash_refresh_token(new_refresh_token),
                expires_at=self._refresh_expiry(new_claims),
            )

            db.add(replacement)
            await db.flush()

            current_session.revoked_at = now
            current_session.last_used_at = now
            current_session.replaced_by_id = replacement.id

            await db.commit()

            return {
                "access_token": create_access_token(user_id),
                "refresh_token": new_refresh_token,
                "token_type": "bearer",
            }

        except HTTPException:
            raise
        except Exception:
            await db.rollback()
            raise

    async def logout(
        self,
        db: AsyncSession,
        raw_refresh_token: str,
    ) -> None:
        claims = verify_refresh_token_claims(raw_refresh_token)

        if claims is None:
            raise self._unauthorized()

        try:
            user_id = int(claims["sub"])
            family_id = UUID(claims["family_id"])
        except (TypeError, ValueError, KeyError):
            raise self._unauthorized()

        token_hash = self._hash_refresh_token(raw_refresh_token)

        try:
            result = await db.execute(
                select(RefreshSession)
                .where(RefreshSession.token_hash == token_hash)
                .with_for_update()
            )
            session = result.scalar_one_or_none()

            if (
                session is None
                or session.user_id != user_id
                or session.family_id != family_id
            ):
                await db.rollback()
                raise self._unauthorized()

            await db.execute(
                update(RefreshSession)
                .where(RefreshSession.family_id == family_id)
                .values(
                    revoked_at=func.coalesce(
                        RefreshSession.revoked_at,
                        func.now(),
                    )
                )
            )

            await db.commit()

        except HTTPException:
            raise
        except Exception:
            await db.rollback()
            raise


auth_service = AuthService()