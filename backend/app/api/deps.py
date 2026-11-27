"""Request helpers. DEMO AUTH: the caller is identified by the X-User-Email header (the UI's role switcher
sets it). There is no password/SSO - roles are still enforced server-side. Replace with SSO for production."""
from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends, Header, HTTPException, Request
from sqlmodel import Session, select

from app.config import get_settings
from app.db import get_session
from app.models.tables import User, ts
from app.services import sso


def current_user(request: Request, x_user_email: str | None = Header(default=None), session: Session = Depends(get_session)) -> User:
    if get_settings().sso_enabled:  # real sign-in: only a valid signed session cookie counts, the demo header is ignored
        sess = sso.unsign(request.cookies.get(sso.COOKIE))
        user = session.get(User, sess["u"]) if sess else None
        if user is None:
            raise HTTPException(401, "Please sign in")
    else:
        user = session.get(User, x_user_email) if x_user_email else None
    if user is None:
        user = session.exec(select(User).where(User.role == "compliance_officer").order_by(User.id)).first()
    if user is None:
        raise HTTPException(401, "No users configured")
    user.last_active = ts()
    session.add(user)
    session.commit()
    return user


def require(*roles: str) -> Callable[..., User]:
    def dep(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(403, f"This action needs the role: {' or '.join(roles)}. You are signed in as {user.role}.")
        return user

    return dep


def actor(user: User) -> dict:
    return {"actor": f"user:{user.id}", "actor_name": user.name}
