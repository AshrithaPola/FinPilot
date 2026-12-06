""""Try the demo": sign a visitor in as one of the three demo customers, and the
per-user daily question cap.

POST /demo/sign-in {"customer_id": "cust-0036"} returns a Firebase custom
token; the frontend signs in with it (signInWithCustomToken) and from then on
it's an ordinary session: the ID token goes through auth.get_principal, and
the user row decides everything (role viewer, clearance 0, that customer's
data only, under the same RLS). Nothing about a demo session is special
after sign-in.

What keeps it narrow:
  - only the three demo customers in DEMO_CUSTOMERS (never staff or admin:
    demo-staff isn't in the list, and the user row is checked again before a
    token is minted: active, role viewer, clearance 0, the same customer, in
    an org);
  - the Firebase account is looked up by its reserved .test email
    (scripts/setup_demo_users.py), so no other account can be reached;
  - rate-limited per client and per instance (RateLimiter, in memory);
  - DEMO_SIGNIN_ENABLED=false turns it off (404).

The daily cap counts the caller's /ask requests today (UTC) in `traces`,
which gets one row per request, failures included, under the caller's own
RLS context. In the database, so it holds across Cloud Run instances and
restarts. A demo account is shared by every visitor who picks it, so its cap
is shared too: with 3 demo customers and the default 30, at most 90 demo
questions a day, under the deploy key's free daily limit.
"""
import threading
import time
from collections import deque
from datetime import datetime, timezone
from typing import Protocol

import sqlalchemy as sa

DEMO_CUSTOMERS = ("cust-0036", "cust-0019", "cust-0011")
DEMO_EMAIL = "demo-{customer}@finpilot.test"


class DemoAccounts(Protocol):
    def uid_for_email(self, email: str) -> str | None:
        """The Firebase uid of the account with this email, or None."""
        ...

    def custom_token(self, uid: str) -> str:
        """A Firebase custom token for uid (signed with the service account key)."""
        ...


class FirebaseDemoAccounts:
    """Firebase Admin SDK, on the app auth.FirebaseTokenChecker set up (same
    project and service account key)."""

    def __init__(self, app):
        self._app = app

    def uid_for_email(self, email: str) -> str | None:
        from firebase_admin import auth

        try:
            return auth.get_user_by_email(email, app=self._app).uid
        except auth.UserNotFoundError:
            return None

    def custom_token(self, uid: str) -> str:
        from firebase_admin import auth

        token = auth.create_custom_token(uid, app=self._app)
        return token.decode() if isinstance(token, bytes) else token


def refusal(customer_id: str, user: dict | None) -> str | None:
    """Why no token may be minted for this user row, or None if one may."""
    if customer_id not in DEMO_CUSTOMERS:
        return "not a demo customer"
    if user is None:
        return "no user row"
    if not user.get("active") or user.get("org_id") is None:
        return "not set up"
    if user.get("role") != "viewer" or user.get("clearance") != 0:
        return "not a read-only customer account"
    if user.get("customer_id") != customer_id:
        return "a different customer"
    return None


class RateLimiter:
    """Sliding windows in memory: at most `per_client` sign-ins per client in
    `window_s` seconds, and `per_instance` per instance in an hour. Per
    instance (Cloud Run runs at most 2): a backstop against scripted abuse,
    not an exact quota. The client key comes from X-Forwarded-For, which a
    caller can set, so the per-instance cap is the one that can't be dodged."""

    def __init__(self, per_client: int, window_s: float, per_instance: int, clock=time.monotonic):
        self.per_client, self.window_s, self.per_instance = per_client, window_s, per_instance
        self._clock = clock
        self._clients: dict[str, deque] = {}
        self._all: deque = deque()
        self._lock = threading.Lock()

    def allow(self, client: str) -> bool:
        now = self._clock()
        with self._lock:
            _trim(self._all, now - 3600)
            hits = self._clients.setdefault(client, deque())
            _trim(hits, now - self.window_s)
            if len(hits) >= self.per_client or len(self._all) >= self.per_instance:
                return False
            hits.append(now)
            self._all.append(now)
            if len(self._clients) > 10_000:  # forget idle clients
                self._clients = {k: v for k, v in self._clients.items() if v}
            return True


def _trim(hits: deque, before: float) -> None:
    while hits and hits[0] <= before:
        hits.popleft()


def client_key(forwarded_for: str | None, peer: str | None) -> str:
    """The first X-Forwarded-For address (Cloud Run's front end sets the
    header; the frontend's nginx passes it on), else the peer address."""
    first = (forwarded_for or "").split(",")[0].strip()
    return first or peer or "unknown"


def questions_today(engine: sa.Engine, access, user_id: str) -> int:
    """The caller's /ask requests since midnight UTC, from `traces`."""
    from db.access import set_access

    midnight = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    with engine.begin() as conn:
        set_access(conn, access)
        return conn.execute(sa.text(
            "SELECT count(*) FROM traces WHERE user_id = :u AND created_at >= :since"),
            {"u": user_id, "since": midnight}).scalar_one()


DAILY_LIMIT_MESSAGE = ("You've reached today's limit of {limit} questions for this account. "
                       "It resets at midnight UTC.")
