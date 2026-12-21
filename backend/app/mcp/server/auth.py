"""Reuse Orion's JWT verification and active account check."""
from app.core.security import verify_access_token
from app.db.database import AsyncSessionLocal
from app.db.models.user import Users


async def authenticate_orion_user(token: str) -> bool:
    subject = verify_access_token(token)
    if not subject:
        return False
    try:
        user_id = int(subject)
    except (TypeError, ValueError):
        return False
    async with AsyncSessionLocal() as db:
        user = await db.get(Users, user_id)
        return bool(user and user.is_active)
