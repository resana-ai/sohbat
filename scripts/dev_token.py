"""Sign a person in on Resana Core v2 and print a token for a Sohbat client (local development).

    uv run python scripts/dev_token.py --create-demo   # print just the new workspace ID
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
import time
from urllib.parse import parse_qs, urlparse

import httpx

CORE = os.environ.get("DEV_CORE", "http://core.localhost:8080")
EMAIL = os.environ.get("DEV_EMAIL", "negar@diginow.example")
PASSWORD = os.environ.get("DEV_PASSWORD", "Resana-Demo-2026!")
NEW_DEMO = sys.argv[1:] == ["--create-demo"]
CLIENT = sys.argv[1] if len(sys.argv) > 1 and not NEW_DEMO else "sohbat-web"
SCOPES = " ".join(sys.argv[2:]) or (
    "openid profile email offline_access core.me:read sohbat.practice:write sohbat.kits:read sohbat.kits:write sohbat.interviews:write sohbat.interviews:read sohbat.reports:read sohbat.reviews:write sohbat.live:write sohbat.org:admin"
)
REDIRECT = os.environ.get("DEV_REDIRECT", "http://sohbat.localhost:3800/api/auth/callback")


def csrf(html: str) -> str:
    m = re.search(r'name="csrf" value="([^"]+)"', html)
    if not m:
        raise SystemExit("no csrf field")
    return m.group(1)


def confirm_demo(web: httpx.Client) -> httpx.Response:
    """Use the development stack's mail sink for a new, isolated test user."""
    inbox = os.getenv("DEV_MAILPIT", "http://127.0.0.1:8025")
    for url in (CORE, inbox):
        parts = urlparse(url)
        if parts.scheme != "http" or parts.hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise SystemExit("Demo enrollment requires loopback Core and Mailpit.")
    if not re.fullmatch(r"[a-z0-9.-]+@resana\.test", EMAIL) or not os.getenv("DEV_PASSWORD"):
        raise SystemExit("Set DEV_EMAIL to a fresh @resana.test account and set DEV_PASSWORD.")
    page = web.get("/signup")
    sent = web.post(
        "/signup",
        data={
            "email": EMAIL,
            "password": PASSWORD,
            "name": "Sohbat Demo",
            "accept": "yes",
            "csrf": csrf(page.text),
        },
    )
    sent.raise_for_status()
    with httpx.Client(base_url=inbox, timeout=5, trust_env=False) as mail:
        for _ in range(80):
            found = mail.get("/api/v1/search", params={"query": f"to:{EMAIL}"}).raise_for_status()
            for entry in found.json().get("messages") or []:
                if not any(to.get("Address") == EMAIL for to in entry["To"]):
                    continue
                msg = mail.get(f"/api/v1/message/{entry['ID']}").raise_for_status()
                match = re.search(r"\b(\d{6})\b", msg.json().get("Text") or "")
                if match:
                    return web.post(
                        "/signin/code/verify",
                        data={
                            "email": EMAIL,
                            "code": match[1],
                            "purpose": "verify",
                            "csrf": csrf(sent.text),
                        },
                    )
            time.sleep(0.5)
    raise SystemExit("No verification email from Core. Check the worker and Mailpit.")


web = httpx.Client(base_url=CORE, follow_redirects=False, trust_env=False, timeout=30)
if NEW_DEMO:
    signed = confirm_demo(web)
else:
    page = web.get("/signin")
    signed = web.post(
        "/signin", data={"email": EMAIL, "password": PASSWORD, "csrf": csrf(page.text)}
    )
if signed.status_code not in (302, 303):
    raise SystemExit(f"sign-in failed: {signed.status_code}")
if NEW_DEMO:
    # An owner manages installations through Core. Sohbat never needs core.orgs:write.
    create = web.post(
        "/orgs/new",
        data={"name": "Sohbat Interviews", "csrf": csrf(web.get("/orgs/new").text)},
    )
    match = re.fullmatch(r"/orgs/([\w-]+)", urlparse(create.headers.get("location", "")).path)
    if not match or create.status_code != 303:
        raise SystemExit(f"WorkspaceError: creation returned {create.status_code}")
    products = f"/orgs/{match[1]}/products"
    install = web.post(
        products + "/sohbat",
        data={"action": "install", "csrf": csrf(web.get(products).text)},
    )
    if install.status_code != 303 or urlparse(install.headers["location"]).path != products:
        raise SystemExit(f"WorkspaceError: installation returned {install.status_code}")
    print(match[1])
    raise SystemExit(0)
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
    raise SystemExit("Core declined authorization. Check the client, scope and redirect URI.")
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
