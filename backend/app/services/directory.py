"""Check a work email against Microsoft Entra ID (Azure AD) through Microsoft Graph.

Uses the same app registration as SSO with an app-only token (client credentials). The app needs the
`User.Read.All` APPLICATION permission with admin consent. The secret stays on the backend.

lookup() never raises: it returns {"state": ...} where state is
  valid | not_found | disabled   -> Azure AD gave a definite answer
  unavailable                    -> Azure AD is not configured or could not be asked (the caller decides what to do)
"""
from __future__ import annotations

import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from app.config import get_settings

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+'-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$")
_GRAPH = "https://graph.microsoft.com/v1.0"
_lock = threading.Lock()
_tok: dict = {"value": "", "exp": 0.0}


class _Unavailable(Exception):
    pass


def configured() -> bool:
    return get_settings().sso_enabled


def _token() -> str:
    with _lock:
        if _tok["value"] and _tok["exp"] > time.time() + 60:
            return _tok["value"]
        s = get_settings()
        data = urllib.parse.urlencode({
            "client_id": s.azure_ad__client_id, "client_secret": s.azure_ad__client_secret.get_secret_value(),
            "grant_type": "client_credentials", "scope": "https://graph.microsoft.com/.default",
        }).encode()
        req = urllib.request.Request(
            f"https://login.microsoftonline.com/{s.azure_ad__tenant_id}/oauth2/v2.0/token", data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as r:  # noqa: S310 (fixed https URL)
                j = json.loads(r.read())
        except (urllib.error.URLError, TimeoutError, ValueError) as e:
            raise _Unavailable("Could not reach Azure AD.") from e
        _tok.update(value=j.get("access_token", ""), exp=time.time() + int(j.get("expires_in", 300)))
        if not _tok["value"]:
            raise _Unavailable("Azure AD did not return an access token.")
        return _tok["value"]


def _graph_users(email: str) -> list[dict]:
    e = email.replace("'", "''")  # OData string escape; EMAIL_RE already blocks every other special character
    flt = f"mail eq '{e}' or userPrincipalName eq '{e}'"
    q = urllib.parse.urlencode({"$filter": flt, "$select": "displayName,mail,userPrincipalName,accountEnabled,jobTitle,department", "$top": "2"}, quote_via=urllib.parse.quote)
    req = urllib.request.Request(f"{_GRAPH}/users?{q}", headers={"Authorization": f"Bearer {_token()}"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:  # noqa: S310 (fixed https URL)
            return json.loads(r.read()).get("value", [])
    except urllib.error.HTTPError as ex:
        if ex.code in (401, 403):
            _tok["exp"] = 0.0
            raise _Unavailable("Azure AD lookup is not permitted yet. Ask your tenant admin to grant the app the User.Read.All permission.") from ex
        raise _Unavailable(f"Azure AD lookup failed ({ex.code}).") from ex
    except (urllib.error.URLError, TimeoutError, ValueError) as ex:
        raise _Unavailable("Could not reach Azure AD.") from ex


def lookup(email: str) -> dict:
    if not configured():
        return {"state": "unavailable", "message": "Azure AD is not connected, so only the email format was checked."}
    try:
        rows = _graph_users(email)
    except _Unavailable as e:
        return {"state": "unavailable", "message": f"{e} Only the email format was checked."}
    if not rows:
        return {"state": "not_found", "message": "This email was not found in Azure AD. Check the spelling or use the work email."}
    u = rows[0]
    info = {"name": u.get("displayName") or "", "title": u.get("jobTitle") or "", "department": u.get("department") or ""}
    if u.get("accountEnabled") is False:
        return {"state": "disabled", "message": "This Azure AD account is disabled.", **info}
    return {"state": "valid", "message": f"Found in Azure AD: {info['name'] or email}", **info}
