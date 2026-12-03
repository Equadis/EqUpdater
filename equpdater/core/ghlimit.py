"""One gate for every call to GitHub's REST API.

GitHub allows an address 60 anonymous requests an hour. Every part of the launcher goes through ``net.secure_urlopen``,
which sends api.github.com requests here, so that they share one view of that allowance:

* the same request made twice at once, or again within a minute, is asked once;
* once GitHub says the allowance is spent, nothing more is sent until it resets;
* a limit answered as 403 is raised as 429, so a 403 that remains really is a refusal.

Nothing is stored on disk and no token is used.
"""

import io
import threading
import time
import urllib.error

HOST = "api.github.com"
#: How long an answer is reused.
REUSE = 60
#: First wait when GitHub names no time itself; doubled each time, to an hour.
BACKOFF, BACKOFF_MAX = 60, 3600

_lock = threading.Lock()
_url_locks: dict = {}
_answers: dict = {}          # url -> (time, body, headers)
_until = 0.0
_strikes = 0


def reset():
    """Forget everything (tests)."""
    global _until, _strikes
    with _lock:
        _url_locks.clear()
        _answers.clear()
        _until, _strikes = 0.0, 0


def blocked_until() -> float:
    """When requests may be sent again, or 0 when they may be now."""
    return _until if _until > time.time() else 0.0


class _Answer(io.BytesIO):
    def __init__(self, url, body, headers):
        super().__init__(body)
        self.url, self.headers, self.status = url, headers, 200

    def geturl(self):
        return self.url


def _limit_error(url, until):
    headers = {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": str(int(until))}
    return urllib.error.HTTPError(url, 429, "rate limit exceeded", headers, io.BytesIO())


def _number(headers, name):
    try:
        return float((headers or {}).get(name))
    except (TypeError, ValueError):
        return None


def _block_for(headers, body: bytes, code: int):
    """When to try again after a refusal, or None when it was not a rate limit."""
    global _strikes
    now = time.time()
    retry = _number(headers, "Retry-After")
    spent = _number(headers, "X-RateLimit-Remaining") == 0
    if not (code == 429 or retry is not None or spent or b"rate limit" in body.lower()):
        return None
    if retry is not None:
        return now + max(retry, 1)
    reset_at = _number(headers, "X-RateLimit-Reset")
    if spent and reset_at:
        return max(reset_at, now + 1)
    _strikes += 1
    return now + min(BACKOFF * 2 ** (_strikes - 1), BACKOFF_MAX)


def fetch(url: str, send):
    """``send()`` performs the request. Returns a response, or raises as urllib would."""
    global _until, _strikes
    with _lock:
        one = _url_locks.setdefault(url, threading.Lock())
    with one:
        hit = _answers.get(url)
        if hit and time.time() - hit[0] < REUSE:
            return _Answer(url, hit[1], hit[2])
        until = blocked_until()
        if until:
            raise _limit_error(url, until)
        try:
            with send() as response:
                body, headers = response.read(), response.headers
        except urllib.error.HTTPError as e:
            if e.code not in (403, 429):
                raise
            said = e.read() if e.fp else b""
            until = _block_for(e.headers, said, e.code)
            if until is None:
                raise urllib.error.HTTPError(e.filename, e.code, e.msg, e.headers, io.BytesIO(said)) from None
            _until = max(_until, until)
            raise _limit_error(url, _until) from None
        _strikes = 0
        if _number(headers, "X-RateLimit-Remaining") == 0:          # that was the last one
            _until = max(_until, _number(headers, "X-RateLimit-Reset") or 0)
        _answers[url] = (time.time(), body, headers)
        return _Answer(url, body, headers)
