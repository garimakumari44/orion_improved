# app/core/security.py

from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from uuid import UUID, uuid4

from jose import JWTError, jwt
from pwdlib import PasswordHash

from app.core.config import settings


# =====================================================
# Password Hashing Configuration
# =====================================================

password_hash = PasswordHash.recommended()


# =====================================================
# Password Utilities
# =====================================================

def hash_password(password: str) -> str:
    """Hash a password before storing it."""
    return password_hash.hash(password)


def verify_password(
    plain_password: str,
    hashed_password: str,
) -> bool:
    """Verify a password against its stored hash."""
    return password_hash.verify(plain_password, hashed_password)


# =====================================================
# JWT Creation
# =====================================================

def create_access_token(
    subject: str | int,
    expires_delta: Optional[timedelta] = None,
    extra_claims: Optional[dict[str, Any]] = None,
) -> str:
    """Create an access token without permitting reserved-claim overrides."""

    reserved_claims = {"sub", "exp", "type"}

    if extra_claims is not None:
        if not isinstance(extra_claims, dict):
            raise TypeError("extra_claims must be a dictionary")

        conflicts = reserved_claims.intersection(extra_claims)

        if conflicts:
            raise ValueError(
                "extra_claims cannot override reserved claims: "
                + ", ".join(sorted(conflicts))
            )

    expire = datetime.now(timezone.utc) + (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )

    payload: dict[str, Any] = {
        "sub": str(subject),
        "exp": expire,
        "type": "access",
    }

    if extra_claims:
        payload.update(extra_claims)

    return jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )


def create_refresh_token(
    subject: str | int,
    family_id: UUID | str,
    jti: UUID | str | None = None,
    expires_delta: Optional[timedelta] = None,
) -> str:
    """Create a refresh token bound to a session family and unique token ID."""

    try:
        normalized_family_id = str(UUID(str(family_id)))
        normalized_jti = str(UUID(str(jti))) if jti is not None else str(uuid4())
    except (TypeError, ValueError, AttributeError) as exc:
        raise ValueError("family_id and jti must be valid UUIDs") from exc

    expire = datetime.now(timezone.utc) + (
        expires_delta
        if expires_delta is not None
        else timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    )

    payload = {
        "sub": str(subject),
        "exp": expire,
        "type": "refresh",
        "jti": normalized_jti,
        "family_id": normalized_family_id,
    }

    return jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )


# =====================================================
# JWT Verification
# =====================================================

def decode_token(
    token: str,
) -> Optional[dict[str, Any]]:
    """Decode and validate a signed, unexpired JWT."""

    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )

        return payload

    except (JWTError, TypeError, ValueError):
        return None


def verify_access_token(
    token: str,
) -> Optional[str]:
    """Validate an access token and return its subject."""

    payload = decode_token(token)

    if not payload or payload.get("type") != "access":
        return None

    subject = payload.get("sub")

    if not isinstance(subject, str) or not subject.strip():
        return None

    return subject


def verify_refresh_token_claims(
    token: str,
) -> Optional[dict[str, Any]]:
    """
    Validate refresh-token claims required by session rotation.

    Returns the validated claims or None.
    """

    payload = decode_token(token)

    if not payload or payload.get("type") != "refresh":
        return None

    subject = payload.get("sub")
    jti = payload.get("jti")
    family_id = payload.get("family_id")

    if not isinstance(subject, str) or not subject.strip():
        return None

    try:
        normalized_jti = str(UUID(str(jti)))
        normalized_family_id = str(UUID(str(family_id)))
    except (TypeError, ValueError, AttributeError):
        return None

    return {
        **payload,
        "sub": subject,
        "jti": normalized_jti,
        "family_id": normalized_family_id,
    }


def verify_refresh_token(
    token: str,
) -> Optional[str]:
    """Validate a refresh token and return its subject."""

    claims = verify_refresh_token_claims(token)

    if claims is None:
        return None

    return claims["sub"]