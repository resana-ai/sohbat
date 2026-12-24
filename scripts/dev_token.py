"""Sign a person in on Resana Core v2 and print a token for a Sohbat client (local development).

    uv run python scripts/dev_token.py [client_id] [scope...]   # JSON: access_token, refresh_token, ...

``DEV_CORE`` (default http://core.localhost:8080) is the Core, ``DEV_EMAIL`` and ``DEV_PASSWORD`` the
person; the defaults are the fictional demo person of the shared local stack.
"""

import base64
import hashlib
import json
import os
import re
import secrets
import sys
from urllib.parse import parse_qs, urlparse

import httpx

CORE = os.environ.get("DEV_CORE", "http://core.localhost:8080")
EMAIL = os.environ.get("DEV_EMAIL", "negar@diginow.example")
PASSWORD = os.environ.get("DEV_PASSWORD", "Resana-Demo-2026!")
CLIENT = sys.argv[1] if len(sys.argv) > 1 else "sohbat-web"
SCOPES = " ".join(sys.argv[2:]) or (
    "openid profile email offline_access sohbat.practice:write sohbat.kits:read sohbat.kits:write sohbat.interviews:write sohbat.interviews:read sohbat.reports:read sohbat.reviews:write sohbat.live:write sohbat.org:admin"
)
REDIRECT = os.environ.get("DEV_REDIRECT", "http://sohbat.localhost:3800/api/auth/callback")


def csrf(html: str) -> str:
    m = re.search(r'name="csrf" value="([^"]+)"', html)
    if not m:
        raise SystemExit("no csrf field")
    return m.group(1)


web = httpx.Client(base_url=CORE, follow_redirects=False, trust_env=False, timeout=30)
page = web.get("/signin")
signed = web.post("/signin", data={"email": EMAIL, "password": PASSWORD, "csrf": csrf(page.text)})
if signed.status_code not in (302, 303):
    raise SystemExit(f"sign-in failed: {signed.status_code}")
verifier = secrets.token_urlsafe(48)
challenge = (
    base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
)
auth = web.get(
    "/oauth/authorize",
    params={
        "response_type": "code",
        "client_id": CLIENT,
        "redirect_uri": REDIRECT,
        "scope": SCOPES,
        "state": "s",
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    },
)
if auth.status_code not in (302, 303):
    raise SystemExit(f"no code from Core: {auth.status_code}")
loc = auth.headers["location"]
if "code=" not in loc:
    raise SystemExit(f"no code: {loc}")
code = parse_qs(urlparse(loc).query)["code"][0]
tok = web.post(
    "/oauth/token",
    data={
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIRECT,
        "code_verifier": verifier,
        "client_id": CLIENT,
    },
)
if tok.status_code != 200:
    raise SystemExit(f"no token from Core: {tok.status_code}")
print(json.dumps(tok.json()))
