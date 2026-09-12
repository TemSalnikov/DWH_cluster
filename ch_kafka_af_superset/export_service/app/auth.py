from __future__ import annotations

import secrets
import time
from dataclasses import dataclass, field
from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, Response

from .config import settings
from .superset_client import SupersetClient, SupersetAuthError


SESSION_COOKIE = "export_session"


@dataclass
class UserSession:
    session_id: str
    username: str
    access_token: str
    is_admin: bool
    accessible_dashboard_ids: set[int] = field(default_factory=set)
    ids_fetched_at: float = 0.0


# In-memory sessions (MVP). Restart clears logins.
_SESSIONS: dict[str, UserSession] = {}


def _is_admin_username(username: str) -> bool:
    allowed = {u.strip().lower() for u in settings.auth_admin_usernames.split(",") if u.strip()}
    return username.strip().lower() in allowed


def create_session(username: str, password: str) -> UserSession:
    client = SupersetClient(username=username, password=password)
    try:
        token = client.login_user()
    except SupersetAuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc

    session = UserSession(
        session_id=secrets.token_urlsafe(32),
        username=username.strip(),
        access_token=token,
        is_admin=_is_admin_username(username),
    )
    _refresh_access(session, force=True)
    _SESSIONS[session.session_id] = session
    return session


def destroy_session(session_id: str | None) -> None:
    if session_id:
        _SESSIONS.pop(session_id, None)


def set_session_cookie(response: Response, session: UserSession) -> None:
    response.set_cookie(
        key=SESSION_COOKIE,
        value=session.session_id,
        httponly=True,
        samesite="lax",
        max_age=settings.auth_session_ttl_seconds,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/")


def _manifest_dashboard_ids() -> set[int]:
    from .registry import ManifestRegistry

    return {int(m.superset.dashboard_id) for m in ManifestRegistry(settings.manifests_path).all()}


def _refresh_access(session: UserSession, force: bool = False) -> None:
    now = time.time()
    ttl = settings.auth_acl_cache_seconds
    if not force and session.ids_fetched_at and (now - session.ids_fetched_at) < ttl:
        return
    client = SupersetClient.from_token(session.access_token)
    try:
        session.accessible_dashboard_ids = client.list_accessible_dashboard_ids(
            _manifest_dashboard_ids()
        )
        session.ids_fetched_at = now
    except SupersetAuthError:
        # Token expired / revoked — drop session
        _SESSIONS.pop(session.session_id, None)
        raise HTTPException(
            status_code=401,
            detail="Сессия истекла. Войдите снова через логин Superset.",
        ) from None
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=502,
            detail=f"Не удалось проверить права в Superset: {exc}",
        ) from exc


def get_optional_session(
    export_session: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> UserSession | None:
    if not export_session:
        return None
    session = _SESSIONS.get(export_session)
    if not session:
        return None
    # Absolute session TTL
    return session


def require_user(
    session: Annotated[UserSession | None, Depends(get_optional_session)],
) -> UserSession:
    if session is None:
        raise HTTPException(
            status_code=401,
            detail="Требуется вход. Используйте логин и пароль от Superset.",
        )
    return session


def require_admin(user: Annotated[UserSession, Depends(require_user)]) -> UserSession:
    if not user.is_admin:
        raise HTTPException(
            status_code=403,
            detail="Подключение отчётов доступно только администраторам.",
        )
    return user


def user_can_access_dashboard(user: UserSession, superset_dashboard_id: int) -> bool:
    _refresh_access(user)
    return int(superset_dashboard_id) in user.accessible_dashboard_ids


def require_dashboard_access(user: UserSession, superset_dashboard_id: int) -> None:
    if not user_can_access_dashboard(user, superset_dashboard_id):
        raise HTTPException(
            status_code=403,
            detail="Нет доступа к этому дашборду в Superset — выгрузка недоступна.",
        )


def public_user_info(user: UserSession) -> dict:
    _refresh_access(user)
    return {
        "username": user.username,
        "is_admin": user.is_admin,
        "accessible_dashboard_count": len(user.accessible_dashboard_ids),
        "acl_cache_seconds": settings.auth_acl_cache_seconds,
    }
