"""Which git hosts have a repository called ``owner/name``. Qt-free.

The custom mod and addon windows accept that short form as well as a full address. Every host is asked at the same time and
answers for itself: one that is slow, limits requests or shows its DDoS-protection check is reported as not checked, and is
not asked again another way.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from urllib.parse import quote

from ..gitcompare import GIT_HOSTS, GitHost, RepoRef, repo_ref
from ..i18n import N_, tr
from .addons import ADDON_FAILURES, addon_failure
from .errors import _api_json

#: Seconds one request may stall, and seconds the whole lookup may take.
HOST_TIMEOUT, TOTAL_TIMEOUT = 8, 12
#: The failures whose sentence (ADDON_FAILURES) is as true of a lookup as of a download.
_SAID_AS_IS = {"rate_limit", "server", "timeout", "dns", "tls", "connection", "network"}


@dataclass(frozen=True)
class Found:
    """A repository a host says it has, under the name the host gives it."""

    ref: RepoRef
    renamed: bool = False                # the host answered with another name than the one asked for
    description: str = ""
    updated: str = ""                    # YYYY-MM-DD
    fork_of: str = ""

    @property
    def name(self) -> str:
        return f"{self.ref.owner}/{self.ref.repo}"


@dataclass
class Result:
    name: str
    found: list = field(default_factory=list)          # [Found], in the order of the hosts
    absent: list = field(default_factory=list)         # hosts that answered: no such repository
    unchecked: list = field(default_factory=list)      # sentences, one for each host that gave no usable answer


def shorthand(text: str) -> str | None:
    """``owner/name`` when that is all ``text`` is, else None. ``github.com/name`` is half an address, not an owner."""
    name = (text or "").strip().rstrip("/")
    owner = name.split("/")[0].lower().removeprefix("www.")
    ref = repo_ref("https://github.com/" + name)
    if ref is None or name.count("/") != 1 or owner in {h.host for h in GIT_HOSTS}:
        return None
    return f"{ref.owner}/{ref.repo}"


def _api_url(host: GitHost, name: str) -> str:
    if host.kind == "gitlab":
        return f"{host.api}/projects/{quote(name, safe='')}"
    return f"{host.api}/repos/{quote(name)}"


def _read(host: GitHost, asked: str, data: dict) -> Found:
    """A host's answer. The address is built from its name for the repository, never taken from a link in the answer."""
    ref = repo_ref(f"{host.root}/{data.get('full_name') or data['path_with_namespace']}")
    if ref is None:
        raise ValueError("not a repository name")
    parent = data.get("parent") or data.get("forked_from_project") or {}
    return Found(
        ref=ref,
        renamed=f"{ref.owner}/{ref.repo}".lower() != asked.lower(),
        description=" ".join(str(data.get("description") or "").split())[:300],
        updated=str(data.get("pushed_at") or data.get("last_activity_at") or data.get("updated_at") or "")[:10],
        fork_of=str(parent.get("full_name") or parent.get("path_with_namespace") or ""))


def _why(host: GitHost, error: Exception) -> str:
    category, template, values = addon_failure(error, host.root)
    if category not in _SAID_AS_IS:
        template = N_("{host} could not be checked.")
    return tr(template, **{**values, "host": host.name})


def search(name: str, hosts=GIT_HOSTS, fetch=None, limit: float = TOTAL_TIMEOUT) -> Result:
    """Ask every host for ``name`` (owner/name). Blocks for at most ``limit`` seconds."""
    fetch = fetch or _api_json
    answers = {}

    def ask(host):
        try:
            answers[host] = _read(host, name, fetch(_api_url(host, name), HOST_TIMEOUT))
        except Exception as e:
            answers[host] = e

    threads = [threading.Thread(target=ask, args=(h,), daemon=True, name="equ-repo-lookup") for h in hosts]
    for t in threads:
        t.start()
    end = time.monotonic() + limit
    for t in threads:
        t.join(max(0.0, end - time.monotonic()))

    result = Result(name)
    for host in hosts:
        answer = answers.get(host) or TimeoutError()
        if isinstance(answer, Found):
            result.found.append(answer)
        elif getattr(answer, "code", None) == 404:
            result.absent.append(host)
        else:
            result.unchecked.append(_why(host, answer))
    return result
