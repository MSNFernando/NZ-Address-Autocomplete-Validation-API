"""API keys (hashed at rest, shown once) and the admin token. Both come only in the Authorization header."""
import hashlib
import secrets
import time
from datetime import datetime, timedelta, timezone

from fastapi import Request
from sqlalchemy import text

from .errors import ApiError

KEY_PREFIX = {"live": "nza_live_", "test": "nza_test_"}


def new_key(mode: str) -> str:
    return KEY_PREFIX[mode] + secrets.token_urlsafe(32)


def key_hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def display_prefix(key: str) -> str:
    """Enough to tell keys apart in a list; nowhere near enough to use one."""
    return key[: len(KEY_PREFIX["live"]) + 4]


def bearer(request: Request) -> str:
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise ApiError(401, "unauthorised", "Send your key as Authorization: Bearer <key>.", {"WWW-Authenticate": "Bearer"})
    return token.strip()


def require_admin(request: Request) -> None:
    token = bearer(request)
    if not secrets.compare_digest(token.encode(), request.app.state.settings.admin_token.encode()):
        raise ApiError(403, "forbidden", "That isn't the admin token.")


class Limits:
    """Daily request counts per key, in PostgreSQL (one row per key per day, counted with an atomic upsert), against
    the key's plan (read from the plans table, kept a minute)."""

    def __init__(self, db):
        self.db = db
        self._plans: dict[str, int] = {}
        self._loaded = 0.0

    async def daily_limit(self, plan: str) -> int:
        if time.monotonic() - self._loaded > 60 or plan not in self._plans:
            async with self.db.connect() as conn:
                rows = (await conn.execute(text("SELECT name, daily_limit FROM plans"))).all()
            self._plans = {r[0]: r[1] for r in rows}
            self._loaded = time.monotonic()
        return self._plans.get(plan, 0)

    async def check(self, conn, key_id: str, plan: str) -> dict[str, str]:
        """Counts the request; returns the X-RateLimit-* headers for the response, or raises 429 with them."""
        now = datetime.now(timezone.utc)
        count = (await conn.execute(text("""
            INSERT INTO usage_counts (key_id, day, requests) VALUES (CAST(:id AS uuid), :day, 1)
            ON CONFLICT (key_id, day) DO UPDATE SET requests = usage_counts.requests + 1
            RETURNING requests"""), {"id": key_id, "day": now.date()})).scalar_one()
        limit = await self.daily_limit(plan)
        reset = int((now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)).timestamp())
        headers = {"X-RateLimit-Limit": str(limit), "X-RateLimit-Remaining": str(max(0, limit - count)),
                   "X-RateLimit-Reset": str(reset)}
        if count > limit:
            raise ApiError(429, "limited", f"This key has used its {limit} requests for today (UTC). The count starts again at "
                           "midnight UTC.", {**headers, "Retry-After": str(max(1, reset - int(now.timestamp())))})
        return headers


async def require_key(request: Request) -> dict:
    """The calling key's id and plan, after the rate limit; 401/403/429 otherwise."""
    token = bearer(request)
    db = request.app.state.db
    async with db.begin() as conn:
        row = (await conn.execute(text(
            "SELECT id::text, plan, is_active, revoked_at FROM api_keys WHERE key_hash = :h"), {"h": key_hash(token)})).first()
        if row is None:
            raise ApiError(401, "unauthorised", "Unknown API key.", {"WWW-Authenticate": "Bearer"})
        if not row.is_active or row.revoked_at is not None:
            raise ApiError(403, "forbidden", "This API key isn't active.")
        await conn.execute(text("UPDATE api_keys SET last_used_at = now() WHERE id = CAST(:id AS uuid) "
                                "AND (last_used_at IS NULL OR last_used_at < now() - interval '5 minutes')"), {"id": row.id})
        try:
            request.state.ratelimit = await request.app.state.limits.check(conn, row.id, row.plan)
        except ApiError as e:
            if e.status == 429:
                # Keep the count (it's how usage is measured) even though this request is refused.
                await conn.commit()
            raise
    return {"id": row.id, "plan": row.plan}
