"""FastAPI dependencies for authentication and authorization.

`get_current_user` is the gate every protected route depends on: it validates
the bearer access token, loads the user, and rejects inactive accounts.
`require_roles(...)` builds a dependency that additionally enforces role.
"""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime

import jwt
from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models.enums import UserRole
from app.models.user import ApiKey, AuthSession, User
from app.security import PASSWORD_MAX_BYTES, decode_token, hash_api_key

# auto_error=False so we can raise our own 401 with a clear message.
_bearer = HTTPBearer(auto_error=False)

_CREDENTIALS_EXC = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Could not validate credentials",
    headers={"WWW-Authenticate": "Bearer"},
)


def get_current_user_allow_password_change(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    session: Session = Depends(get_session),
) -> User:
    if creds is None:
        raise _CREDENTIALS_EXC
    try:
        payload = decode_token(creds.credentials, expected_type="access")
        user_id = uuid.UUID(payload["sub"])
        sid = uuid.UUID(payload["sid"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise _CREDENTIALS_EXC from None  # don't leak token-parsing details

    user = session.get(User, user_id)
    if user is None or not user.is_active:
        raise _CREDENTIALS_EXC
    live = session.scalar(select(AuthSession.id).where(
        AuthSession.id == sid, AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None)))
    if live is None:  # signed out, or its password changed (D16)
        raise _CREDENTIALS_EXC
    request.state.session_id = sid
    return user


def require_password_fits(plain: str) -> None:
    if len(plain.encode()) > PASSWORD_MAX_BYTES:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"Password must be at most {PASSWORD_MAX_BYTES} bytes",
        )


# Returned as the 403 `detail` so clients can tell it apart from a role denial.
PASSWORD_CHANGE_REQUIRED = "password_change_required"


def get_current_user(
    user: User = Depends(get_current_user_allow_password_change),
) -> User:
    """The gate every protected route depends on.

    Beyond authentication it enforces the first-login rule: an account flagged
    `must_change_password` can reach nothing except the endpoints that use
    `get_current_user_allow_password_change` (/auth/me, /auth/change-password).
    The flag is read from the DB on each request, so it takes effect at once
    (e.g. right after an admin resets someone's password).
    """
    if user.must_change_password:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=PASSWORD_CHANGE_REQUIRED
        )
    # D17: Blue Team accounts reach only /blue-team (get_blue_team_user), never the red team's API.
    # D18: dashboard accounts reach only /dashboards (get_dashboard_user).
    if user.role in (UserRole.blue_team, UserRole.dashboard):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
    return user


def get_blue_team_user(
    user: User = Depends(get_current_user_allow_password_change),
) -> User:
    """The gate of the /blue-team routes: a Blue Team account past its first-login change."""
    if user.must_change_password:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=PASSWORD_CHANGE_REQUIRED
        )
    if user.role != UserRole.blue_team:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
    return user


def get_dashboard_user(
    user: User = Depends(get_current_user_allow_password_change),
) -> User:
    """The gate of the /dashboards routes (D18): admins and dashboard accounts."""
    if user.must_change_password:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=PASSWORD_CHANGE_REQUIRED
        )
    if user.role not in (UserRole.admin, UserRole.dashboard):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
    return user


def get_any_user(
    user: User = Depends(get_current_user_allow_password_change),
) -> User:
    """Any role past its first-login change: for what every account has, like its notifications."""
    if user.must_change_password:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=PASSWORD_CHANGE_REQUIRED
        )
    return user


def require_roles(*roles: UserRole) -> Callable[..., User]:
    """Dependency factory: require the current user to hold one of `roles`."""

    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )
        return user

    return checker


def get_api_key(
    x_api_key: str | None = Header(default=None),
    session: Session = Depends(get_session),
) -> ApiKey:
    """Authenticate a machine caller by `X-API-Key` (SPEC §10.1, D7).

    Used only by the integration API (/v1). One generic 401 for every failure (missing,
    unknown, revoked, expired) so the response doesn't reveal which keys exist.
    """
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or missing API key",
        headers={"WWW-Authenticate": "ApiKey"},
    )
    if not x_api_key:
        raise unauthorized
    key = session.scalar(select(ApiKey).where(ApiKey.key_hash == hash_api_key(x_api_key)))
    now = datetime.now(UTC).replace(tzinfo=None)
    if key is None or key.revoked_at is not None or (key.expires_at and key.expires_at <= now):
        raise unauthorized
    # A key speaks for the administrator who made it: deactivating that account stops its keys
    # too (someone who left must not keep a way in through a script).
    creator = session.get(User, key.created_by)
    if creator is None or not creator.is_active:
        raise unauthorized
    key.last_used_at = now
    session.commit()  # record usage even if the request is later rejected
    return key


def require_scope(*any_of: str):
    """Dependency: an API key holding at least one of `any_of` (D13)."""

    def checker(key: ApiKey = Depends(get_api_key)) -> ApiKey:
        if not set(any_of) & set(key.scopes or []):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"This API key lacks the scope {' or '.join(repr(s) for s in any_of)}",
            )
        return key

    return checker
