"""SSO endpoints. /auth/login -> Microsoft -> /auth/callback -> signed session cookie -> app."""
from __future__ import annotations

import secrets
import time
import urllib.parse

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, RedirectResponse
from sqlmodel import Session

from app.config import get_settings
from app.db import get_session
from app.models.tables import User
from app.services import audit, sso

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _secure() -> bool:
    return get_settings().public_base_url.startswith("https://")


@router.get("/config")
def config():
    return {"sso": get_settings().sso_enabled}


@router.get("/login")
def login():
    if not get_settings().sso_enabled:
        return RedirectResponse("/login?error=" + "SSO+is+not+configured", 302)
    state, nonce = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
    r = RedirectResponse(sso.authorize_url(state, nonce), 302)
    r.set_cookie(sso.STATE_COOKIE, sso.sign({"s": state, "n": nonce, "exp": time.time() + 600}), max_age=600, httponly=True, samesite="lax", secure=_secure(), path="/api/auth")
    return r


@router.get("/callback")
def callback(request: Request, code: str = "", state: str = "", error: str = "", error_description: str = "", session: Session = Depends(get_session)):
    def fail(msg: str) -> RedirectResponse:
        r = RedirectResponse("/login?error=" + msg.replace(" ", "+")[:200], 302)
        r.delete_cookie(sso.STATE_COOKIE, path="/api/auth")
        return r

    if error:
        return fail(error_description.splitlines()[0] if error_description else error)
    st = sso.unsign(request.cookies.get(sso.STATE_COOKIE))
    if not st or not code or not secrets.compare_digest(st["s"], state):
        return fail("Sign-in session expired. Please try again.")
    try:
        who = sso.exchange_code(code, st["n"])
    except sso.SSOError as e:
        return fail(str(e))
    user = session.get(User, who["email"])
    if user is None and who["email"] in get_settings().sso_admin_list:  # bootstrap admins (SSO_ADMIN_EMAILS) may always enter
        user = User(id=who["email"], name=who["name"], role="admin", title="", department="", status="Active")
        session.add(user)
        audit.record(session, action="sso_user_created", entity_type="user", entity_id=user.id, after={"role": "admin"}, actor=f"user:{user.id}", actor_name=user.name)
    if user is None:  # only people an admin added under Users & Roles may sign in
        audit.record(session, action="sign_in_denied", entity_type="user", entity_id=who["email"], extra={"reason": "not_added"}, actor=f"user:{who['email']}", actor_name=who["name"])
        session.commit()
        r = RedirectResponse("/login?error=not_added&email=" + urllib.parse.quote(who["email"]), 302)
        r.delete_cookie(sso.STATE_COOKIE, path="/api/auth")
        return r
    if user.id in get_settings().sso_admin_list and user.role != "admin":  # bootstrap list always keeps its admins
        user.role = "admin"
        session.add(user)
    audit.record(session, action="signed_in", entity_type="user", entity_id=user.id, after={"method": "sso"}, actor=f"user:{user.id}", actor_name=user.name)
    session.commit()
    r = RedirectResponse("/", 302)
    r.set_cookie(sso.COOKIE, sso.sign({"u": user.id, "exp": time.time() + sso.SESSION_TTL}), max_age=sso.SESSION_TTL, httponly=True, samesite="lax", secure=_secure(), path="/")
    r.delete_cookie(sso.STATE_COOKIE, path="/api/auth")
    return r


@router.post("/logout")
def logout():
    cfg = get_settings()
    # Default: end OUR session only (reliable, no Azure setup). Set SSO_FULL_LOGOUT=true to also sign out of Microsoft.
    r = JSONResponse({"logout_url": sso.logout_url() if cfg.sso_enabled and cfg.sso_full_logout else ""})
    r.delete_cookie(sso.COOKIE, path="/")
    return r
