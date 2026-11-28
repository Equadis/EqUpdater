"""EqUpdater's sign-in with an OctoBot account. Qt-free.

One central account service (cloudflare/social with accounts on) serves OctoBot's website and EqUpdater. EqUpdater signs in
the standard way for a desktop app (RFC 8252): the player's own browser opens OctoBot's sign-in page, the player types the
password THERE, and EqUpdater receives only a one-time code, which it trades for a revocable session token using a PKCE
verifier (RFC 7636). The token is kept in the operating system's credential manager (core/credstore.py), never in a file and
never in a log. EqUpdater never sees a password, so there is nothing for it to store or leak.

This module only says WHERE the service is. The flow itself is ``account.OAuthProvider`` (authorization code + PKCE with a
loopback redirect, refresh with rotation, revocation) and ``devsocial.DevPresenceProvider`` (the WebSocket presence link, the
same protocol as before: the session token is the Bearer token).
"""

from __future__ import annotations

import os
import urllib.parse

from . import devsocial

#: The account service address. Empty until the service is opened to everyone: until then a build uses the temporary
#: test login. Set EQU3_ACCOUNTS_URL to try an account service (the staging Worker, or a local one).
ACCOUNTS_URL = ""


def accounts_url(env=None) -> str:
    env = os.environ if env is None else env
    given = (env.get("EQU3_ACCOUNTS_URL") or "").strip().rstrip("/")
    if given.lower() in ("off", "none", "0"):
        return ""
    url = given or ACCOUNTS_URL
    return url if devsocial.url_ok(url) else ""


def provider_config(base: str) -> dict:
    host = urllib.parse.urlsplit(base).hostname or ""
    return {
        "authorize_url": base + "/oauth/authorize", "token_url": base + "/oauth/token", "userinfo_url": base + "/oauth/userinfo",
        "revoke_url": base + "/oauth/revoke", "client_id": "equpdater", "scopes": ["profile", "social"],
        "avatar_hosts": [host], "profile_url": base + "/account", "capabilities": ["publish", "game_presence", "launcher_presence"],
    }
