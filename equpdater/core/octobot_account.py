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

#: The account service address. EQU3_ACCOUNTS_URL overrides it (another deployment, a local one, or "off"). To switch accounts
#: off in a build, set this back to "": accounts are optional and nothing else depends on them.
ACCOUNTS_URL = "https://accounts.equadis.dev"


def accounts_url(env=None) -> str:
    env = os.environ if env is None else env
    given = (env.get("EQU3_ACCOUNTS_URL") or "").strip().rstrip("/")
    if given.lower() in ("off", "none", "0"):
        return ""
    if not given and (env.get("EQU3_SOCIAL_URL") or env.get("EQU3_OFFLINE") == "1" or env.get("EQUPDATER_OFFLINE")):
        return ""                      # a named test backend wins over the built-in address; an offline run asks nobody
    url = given or ACCOUNTS_URL
    return url if devsocial.url_ok(url) else ""


#: The account service's own addresses. It answers on all of them and builds picture links from its configured public address
#: (accounts.equadis.dev) whichever of them a launcher was pointed at, so a picture on one of these hosts is the service's own.
OFFICIAL_HOSTS = ("accounts.equadis.dev", "octobot-accounts-staging.eqvoice.workers.dev")

#: Where people manage their account (sign-in, profile, picture, password). The service itself stays at accounts.equadis.dev.
ACCOUNT_PAGE = "https://equadis.dev/account"


def account_page(base: str, register: bool = False) -> str:
    """The page where people sign in, register and manage their account: equadis.dev/account for the official service, the service's own
    /account for any other (a local test server)."""
    host = urllib.parse.urlsplit(base).hostname or ""
    page = ACCOUNT_PAGE if host in OFFICIAL_HOSTS else base + "/account"
    return page + ("#register" if register else "")


def provider_config(base: str) -> dict:
    host = urllib.parse.urlsplit(base).hostname or ""
    official = host in OFFICIAL_HOSTS
    # Pictures are only loaded from a host the service named. A launcher pointed at the workers.dev address was refusing every
    # picture (the placeholder letter forever) because the service now links them on accounts.equadis.dev.
    hosts = list(OFFICIAL_HOSTS) if official else [host]
    return {
        "authorize_url": base + "/oauth/authorize", "token_url": base + "/oauth/token", "userinfo_url": base + "/oauth/userinfo",
        "revoke_url": base + "/oauth/revoke", "client_id": "equpdater", "scopes": ["profile", "social"],
        "avatar_hosts": hosts, "profile_url": ACCOUNT_PAGE if official else base + "/account",
        "capabilities": ["publish", "game_presence", "launcher_presence"],
    }
