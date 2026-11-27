"""Microsoft Entra ID (Azure AD) sign-in: OpenID Connect authorization-code flow, server side.

The client secret never leaves the backend. The id_token is received directly from Microsoft's token endpoint over TLS
(confidential client), and its claims (issuer, audience, tenant, expiry, nonce) are checked here. The app then issues its
own signed, HTTP-only session cookie.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request

from app.config import get_settings

COOKIE = "hg_session"
STATE_COOKIE = "hg_oauth"
SESSION_TTL = 8 * 3600
_SECRET_FILE = get_settings().runtime_dir / ".session_secret"


def _secret() -> bytes:
    s = get_settings().session_secret.get_secret_value()
    if s:
        return s.encode()
    if not _SECRET_FILE.exists():
        _SECRET_FILE.parent.mkdir(parents=True, exist_ok=True)
        _SECRET_FILE.write_text(secrets.token_hex(32))
        _SECRET_FILE.chmod(0o600)
    return _SECRET_FILE.read_text().strip().encode()


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def sign(payload: dict) -> str:
    body = _b64(json.dumps(payload, separators=(",", ":")).encode())
    return f"{body}.{_b64(hmac.new(_secret(), body.encode(), hashlib.sha256).digest())}"


def unsign(token: str | None) -> dict | None:
    if not token or "." not in token:
        return None
    body, sig = token.rsplit(".", 1)
    if not hmac.compare_digest(sig, _b64(hmac.new(_secret(), body.encode(), hashlib.sha256).digest())):
        return None
    try:
        data = json.loads(_unb64(body))
    except ValueError:
        return None
    return data if data.get("exp", 0) > time.time() else None


def redirect_uri() -> str:
    return get_settings().public_base_url.rstrip("/") + "/api/auth/callback"


def _authority() -> str:
    return f"https://login.microsoftonline.com/{get_settings().azure_ad__tenant_id}"


def authorize_url(state: str, nonce: str) -> str:
    q = urllib.parse.urlencode({
        "client_id": get_settings().azure_ad__client_id, "response_type": "code", "redirect_uri": redirect_uri(),
        "response_mode": "query", "scope": "openid profile email", "state": state, "nonce": nonce, "prompt": "select_account",
    })
    return f"{_authority()}/oauth2/v2.0/authorize?{q}"


def logout_url() -> str:
    return f"{_authority()}/oauth2/v2.0/logout?" + urllib.parse.urlencode({"post_logout_redirect_uri": get_settings().public_base_url.rstrip("/") + "/login"})


class SSOError(Exception):
    pass


def exchange_code(code: str, nonce: str) -> dict:
    """Swap the authorization code for tokens and return the verified identity: {email, name}."""
    s = get_settings()
    data = urllib.parse.urlencode({
        "client_id": s.azure_ad__client_id, "client_secret": s.azure_ad__client_secret.get_secret_value(), "grant_type": "authorization_code",
        "code": code, "redirect_uri": redirect_uri(), "scope": "openid profile email",
    }).encode()
    req = urllib.request.Request(f"{_authority()}/oauth2/v2.0/token", data=data, headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:  # noqa: S310 (fixed https URL)
            tok = json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read()).get("error_description", "")
        except ValueError:
            msg = ""
        raise SSOError(msg.splitlines()[0] if msg else f"Microsoft sign-in failed ({e.code})") from e
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        raise SSOError("Could not reach Microsoft sign-in. Try again.") from e
    idt = tok.get("id_token", "")
    try:
        claims = json.loads(_unb64(idt.split(".")[1]))
    except (IndexError, ValueError) as e:
        raise SSOError("Microsoft did not return an identity token.") from e
    if claims.get("aud") != s.azure_ad__client_id or claims.get("tid") != s.azure_ad__tenant_id:
        raise SSOError("The sign-in token was issued for a different application or tenant.")
    if claims.get("exp", 0) < time.time() or not hmac.compare_digest(str(claims.get("nonce", "")), nonce):
        raise SSOError("The sign-in expired or was replayed. Try again.")
    email = (claims.get("email") or claims.get("preferred_username") or claims.get("upn") or "").strip().lower()
    if "@" not in email:
        raise SSOError("Your Microsoft account has no email address.")
    return {"email": email, "name": claims.get("name") or email.split("@")[0].replace(".", " ").title()}
