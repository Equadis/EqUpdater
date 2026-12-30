"""Expected Cloudflare usage and monthly cost of the account service and the server-status endpoint.

    python tools/socialserver/cost_model.py [--open-hours 3] [--friends 8] [--uploaded 0.5]

``3.0`` is the released launcher and server; ``now`` is this tree, with the server deployed and every player updated.
The result is an ESTIMATE from the assumptions in ``Use`` (guesses about players) and the constants marked MEASURED.
Prices: Cloudflare's pages, read on 2026-12-30 (links in docs/v3/SOCIAL_COSTS.md). Check them before relying on a figure.
"""

import argparse
import math
from dataclasses import dataclass

DAYS = 30
GB = 0.125                                  # a Durable Object is billed as 128 MB
PLAN = 5.00                                 # Workers Paid, a month
#: metric -> (included a month, price of one more)
PAID = {"worker requests": (10e6, 0.30 / 1e6), "worker cpu ms": (30e6, 0.02 / 1e6), "object requests": (1e6, 0.15 / 1e6),
        "object GB-s": (400e3, 12.50 / 1e6), "rows read": (25e9, 0.001 / 1e6), "rows written": (50e6, 1.00 / 1e6),
        "backup GB": (10, 0.0185)}

ALARMS = 86400 / 45                         # a day, while anybody is connected
SLEEP_S = 10                                # quiet time after which the object leaves memory and must start again
HASH_MS = 277                               # MEASURED: CPU time of one password hash, on a desktop computer
#: MEASURED in workerd with 8 friends: rows read, rows written
CONNECT, STATE, SENT, TAKEN, ALARM = (47, 0), (11, 0), (4, 3), (1, 1), (2, 2)
#: How a day's traffic is spread over its 24 hours (a guess: an evening peak, a quiet night).
HOURS = (3, 2, 1, 1, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 5, 6, 7, 8, 9, 9, 8, 6, 4, 3)


@dataclass
class Use:
    """One player's day."""
    open_hours: float = 3.0                 # launcher open, half an hour of it in front, the rest behind the game
    front_hours: float = 0.5
    returns: int = 5                        # times the launcher gets the focus back after more than three minutes
    launches: int = 2
    handovers: int = 1                      # closed while the game runs: the background process connects
    reconnects: int = 1
    friends: int = 8
    uploaded: float = 0.5                   # friends with a picture of their own (the others cost nothing: static files)
    changes: int = 18                       # status or realm changes
    messages: int = 10                      # sent, and as many received
    edits: int = 1
    unverified: float = 0.02                # players who leave the launcher open without having verified their address
    accounts_per_user: float = 2.0          # registered accounts for one daily user


def day(users: int, now: bool, u: Use) -> dict:
    """One day's billable usage. Every daily user is taken to be signed in."""
    behind = u.open_hours - u.front_hours
    status = u.front_hours * 20 + behind * 6 + u.returns if now else u.front_hours * 60 + behind * 12
    connects = u.launches + u.handovers + u.reconnects
    pictures = 0.5 if now else u.launches * (1 + u.friends * u.uploaded)
    refused = u.unverified * u.open_hours * (15 if now else 61)       # connection attempts answered "verify your address first"
    http = u.launches + u.handovers + u.edits + pictures + refused
    incoming = connects + u.changes + 2 * u.messages                  # WebSocket messages: 20 are billed as one request
    pings = u.open_hours * 80                                         # answered without waking the object; counted as billed to be safe

    object_requests = users * (http + connects + (incoming + pings) / 20) + ALARMS
    events = users * (http + 2 * connects + incoming) + ALARMS
    starts = sum(n * math.exp(-SLEEP_S * n / 3600) for n in (events * h / sum(HOURS) for h in HOURS))
    accounts = users * u.accounts_per_user

    def rows(i):
        return (users * (connects * CONNECT[i] + (connects + u.changes) * STATE[i] + u.messages * (SENT[i] + TAKEN[i])) + ALARMS * ALARM[i])
    return {
        "worker requests": users * (status + http + connects),
        "worker cpu ms": users * (status + http + connects) + users * HASH_MS * 2 / DAYS,      # 1 ms each (a guess); two sign-ins a month
        "object requests": object_requests,
        "object GB-s": events * 0.010 * GB,                           # 10 ms an event, as in Cloudflare's own example
        "rows read": rows(0) + users * 2 * http + starts * (3 if now else 33 * accounts + 2),    # MEASURED at 100, 1,000 and 10,000 accounts
        "rows written": rows(1) + users * 6 + starts,
        "backup GB": accounts * 30e3 * 30 / 1e9 / DAYS,              # 30 KB an account (one in five with a picture), 30 copies kept
        "counted by the daily limit": users * (http + connects),
        "object starts": starts,
    }


def month(d: dict) -> dict:
    m = {k: v * DAYS for k, v in d.items()}
    m["cost"] = PLAN + sum(max(0.0, m[k] - included) * price for k, (included, price) in PAID.items())
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--open-hours", type=float, default=Use.open_hours)
    ap.add_argument("--friends", type=int, default=Use.friends)
    ap.add_argument("--uploaded", type=float, default=Use.uploaded, help="share of friends with a picture of their own")
    a = ap.parse_args()
    u = Use(open_hours=a.open_hours, friends=a.friends, uploaded=a.uploaded)
    print(u, "\n")
    columns = [k for k in PAID] + ["cost"]
    print("| Daily users | Version | " + " | ".join(c + (" $" if c == "cost" else "") for c in columns) + " |")
    print("|---:|---|" + "---:|" * len(columns))
    for users in (100, 1000, 10000):
        for now in (False, True):
            m = month(day(users, now, u))
            cells = [f"{m[c]:,.2f}" if c in ("cost", "backup GB") else f"{m[c]:,.0f}" for c in columns]
            print(f"| {users:,} | {'now' if now else '3.0'} | " + " | ".join(cells) + " |")
    for users in (100, 1000, 10000):
        for now in (False, True):
            d = day(users, now, u)
            print(f"\n{users:,} users, {'now' if now else '3.0'}: {d['counted by the daily limit']:,.0f} a day toward DAILY_REQUEST_CAP; "
                  f"the object starts {d['object starts']:,.0f} times a day", end="")
    print()


if __name__ == "__main__":
    main()
