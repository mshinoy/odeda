"""The server's one part in "Connect with Strava" on the public recap page.

Swapping Strava's one-time code for a token needs the app's secret, which a browser cannot
hold; so does giving the access back. Both pass straight through: nothing is stored or
logged, and the activities themselves go from Strava to the visitor's browser, never here.

Off unless `STRAVA_CLIENT_ID` and `STRAVA_CLIENT_SECRET` are set.
"""

from __future__ import annotations

import json
import os
from base64 import b64encode
from urllib.parse import urlencode
from urllib.request import Request, urlopen

TOKEN_URL = "https://www.strava.com/oauth/token"
REVOKE_URL = "https://www.strava.com/oauth/revoke"


class StravaError(Exception):
    """Strava refused, or could not be reached."""


def _app() -> tuple[str, str] | None:
    client = os.environ.get("STRAVA_CLIENT_ID", "").strip()
    secret = os.environ.get("STRAVA_CLIENT_SECRET", "").strip()
    return (client, secret) if client and secret else None


def client_id() -> str | None:
    app = _app()
    return app[0] if app else None


def _post(url: str, fields: dict[str, str], auth: tuple[str, str] | None = None) -> bytes:
    """One form POST to Strava. The standard library's, as the app has no HTTP client of
    its own to lean on."""
    headers = {}
    if auth:
        headers["Authorization"] = "Basic " + b64encode(":".join(auth).encode()).decode()
    request = Request(url, data=urlencode(fields).encode(), headers=headers, method="POST")
    try:
        with urlopen(request, timeout=20) as response:
            return response.read()
    except OSError as exc:  # URLError and HTTPError are both OSErrors
        raise StravaError(type(exc).__name__) from None


def access_token(code: str) -> str:
    app = _app()
    if app is None:
        raise StravaError("not set up")
    body = _post(TOKEN_URL, {
        "client_id": app[0],
        "client_secret": app[1],
        "code": code,
        "grant_type": "authorization_code",
    })
    try:
        return str(json.loads(body)["access_token"])
    except (KeyError, TypeError, ValueError) as exc:
        raise StravaError(type(exc).__name__) from None


def revoke(token: str) -> None:
    app = _app()
    if app is None:
        raise StravaError("not set up")
    _post(REVOKE_URL, {"token": token}, auth=app)
