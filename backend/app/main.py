"""NZ and Australian address autocomplete and verification. Address data: LINZ (NZ) and G-NAF (AU), see README."""
from contextlib import asynccontextmanager
from datetime import datetime, timezone

import redis.asyncio as aioredis
from fastapi import Body, Depends, FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from . import billing, errors, search
from .auth import Limits, display_prefix, key_hash, new_key, require_admin, require_key
from .config import Settings
from .db import engine, migrate
from .errors import ApiError

# Query parameters that look like credentials are refused outright: credentials go in the Authorization header,
# because URLs end up in logs, histories and referrers.
CREDENTIAL_PARAMS = {"admin_token", "api_key", "apikey", "key", "token", "access_token"}


def create_app(settings: Settings | None = None, redis=None) -> FastAPI:
    """The app (uvicorn app.main:create_app --factory). Settings come from the environment unless given (tests)."""
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.settings = settings
        app.state.db = engine(app.state.settings.database_url)
        await migrate(app.state.db)
        app.state.redis = redis or aioredis.from_url(app.state.settings.redis_url, decode_responses=True)
        app.state.limits = Limits(app.state.redis, app.state.db)
        await billing.start(app)
        yield
        await app.state.db.dispose()

    app = FastAPI(title="NZ & AU Address API", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json")
    errors.install(app)
    origins = settings.allowed_origins
    if origins:
        app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=False,
                           allow_methods=["GET", "POST", "PUT", "DELETE"], allow_headers=["Authorization", "Content-Type"])

    @app.middleware("http")
    async def no_credentials_in_urls(request: Request, call_next):
        if CREDENTIAL_PARAMS & {k.lower() for k in request.query_params.keys()}:
            return JSONResponse(errors.body("credentials_in_url", "Send credentials in the Authorization header, never in the URL."),
                                status_code=400)
        return await call_next(request)

    # ── public ────────────────────────────────────────────────────────────────────────────────────────────────

    @app.get("/api/status")
    async def status(request: Request):
        out = {"status": "ok", "countries": {}}
        async with request.app.state.db.connect() as conn:
            for country, t in search.TABLES.items():
                approx = (await conn.execute(text("SELECT greatest(reltuples, 0)::bigint FROM pg_class WHERE relname = :t"), {"t": t})).scalar()
                last = (await conn.execute(text("""
                    SELECT finished_at, rows, release, source FROM data_refreshes
                    WHERE country = :c AND ok ORDER BY finished_at DESC LIMIT 1"""), {"c": country})).first()
                out["countries"][country] = {
                    "addresses": int(approx or 0),
                    "refreshed_at": last.finished_at.isoformat() if last else None,
                    "release": last.release if last else None,
                    "source": last.source if last else None,
                }
        return out

    # ── addresses (an API key) ────────────────────────────────────────────────────────────────────────────────

    @app.get("/api/autocomplete")
    async def autocomplete(request: Request, q: str = "", country: str = "NZ", limit: int = Query(10, ge=1, le=search.MAX_LIMIT),
                           _key: dict = Depends(require_key)):
        async with request.app.state.db.connect() as conn:
            results = await search.autocomplete(conn, country, q, limit)
        return {"query": q, "country": country.upper(), "results": results}

    @app.get("/api/verify")
    async def verify(request: Request, address: str, country: str = "NZ", _key: dict = Depends(require_key)):
        async with request.app.state.db.connect() as conn:
            result = await search.verify(conn, country, address)
        return {"query": address, "country": country.upper(), **result}

    @app.get("/api/address/{address_id}")
    async def address(request: Request, address_id: str, _key: dict = Depends(require_key)):
        async with request.app.state.db.connect() as conn:
            found = await search.by_id(conn, address_id)
        if found is None:
            raise ApiError(404, "not_found", f"There's no address {address_id}.")
        return found

    # ── admin (the admin token) ───────────────────────────────────────────────────────────────────────────────

    @app.post("/api/admin/keys", status_code=201, dependencies=[Depends(require_admin)])
    async def create_key(request: Request, email: str = Body(..., embed=True), plan: str = Body("free", embed=True),
                         mode: str = Body("live", embed=True), name: str | None = Body(None, embed=True),
                         stripe_customer_id: str | None = Body(None, embed=True)):
        if mode not in ("live", "test"):
            raise ApiError(400, "invalid", "mode is live or test.")
        key = new_key(mode)
        async with request.app.state.db.begin() as conn:
            await _require_plan(conn, plan)
            user_id = (await conn.execute(text("""
                INSERT INTO users (email, stripe_customer_id) VALUES (lower(:email), :cid)
                ON CONFLICT (email) DO UPDATE SET stripe_customer_id = coalesce(EXCLUDED.stripe_customer_id, users.stripe_customer_id)
                RETURNING id"""), {"email": email.strip(), "cid": stripe_customer_id})).scalar_one()
            key_id = (await conn.execute(text("""
                INSERT INTO api_keys (user_id, key_hash, key_prefix, plan, mode, name) VALUES (:u, :h, :p, :plan, :mode, :name)
                RETURNING id::text"""), {"u": user_id, "h": key_hash(key), "p": display_prefix(key), "plan": plan, "mode": mode,
                                         "name": name})).scalar_one()
        # The key is shown here once. Only its hash is kept.
        return {"id": key_id, "key": key, "prefix": display_prefix(key), "plan": plan, "mode": mode, "email": email.strip().lower()}

    @app.get("/api/admin/keys", dependencies=[Depends(require_admin)])
    async def list_keys(request: Request, email: str | None = None):
        async with request.app.state.db.connect() as conn:
            rows = (await conn.execute(text("""
                SELECT k.id::text, k.key_prefix, k.name, k.plan, k.mode, k.is_active AND k.revoked_at IS NULL AS active,
                       k.created_at, k.last_used_at, u.email
                FROM api_keys k JOIN users u ON u.id = k.user_id
                WHERE CAST(:email AS text) IS NULL OR u.email = lower(:email)
                ORDER BY k.created_at DESC"""), {"email": email})).all()
        return {"data": [{"id": r.id, "prefix": r.key_prefix, "name": r.name, "plan": r.plan, "mode": r.mode, "active": r.active,
                          "email": r.email, "created_at": _iso(r.created_at), "last_used_at": _iso(r.last_used_at)} for r in rows]}

    @app.delete("/api/admin/keys/{key_id}", dependencies=[Depends(require_admin)])
    async def revoke_key(request: Request, key_id: str):
        async with request.app.state.db.begin() as conn:
            done = (await conn.execute(text("""
                UPDATE api_keys SET is_active = false, revoked_at = coalesce(revoked_at, now())
                WHERE id::text = :id RETURNING id"""), {"id": key_id})).first()
        if done is None:
            raise ApiError(404, "not_found", f"There's no key {key_id}.")
        return {"id": key_id, "active": False}

    @app.put("/api/admin/keys/{key_id}/plan", dependencies=[Depends(require_admin)])
    async def change_key_plan(request: Request, key_id: str, plan: str = Body(..., embed=True)):
        async with request.app.state.db.begin() as conn:
            await _require_plan(conn, plan)
            done = (await conn.execute(text("UPDATE api_keys SET plan = :plan WHERE id::text = :id RETURNING id"),
                                       {"plan": plan, "id": key_id})).first()
        if done is None:
            raise ApiError(404, "not_found", f"There's no key {key_id}.")
        return {"id": key_id, "plan": plan}

    @app.put("/api/admin/plan", dependencies=[Depends(require_admin)])
    async def change_user_plan(request: Request, email: str = Body(..., embed=True), plan: str = Body(..., embed=True)):
        async with request.app.state.db.begin() as conn:
            await _require_plan(conn, plan)
            n = (await conn.execute(text("""
                UPDATE api_keys SET plan = :plan WHERE user_id = (SELECT id FROM users WHERE email = lower(:email))"""),
                                    {"plan": plan, "email": email.strip()})).rowcount
        if not n:
            raise ApiError(404, "not_found", f"No keys for {email}.")
        return {"email": email.strip().lower(), "plan": plan, "keys": n}

    @app.get("/api/admin/usage", dependencies=[Depends(require_admin)])
    async def usage(request: Request):
        day = datetime.now(timezone.utc).strftime("%Y%m%d")
        counts: dict[str, int] = {}
        async for counter in request.app.state.redis.scan_iter(match=f"ratelimit:*:{day}", count=500):
            counts[counter.split(":")[1]] = int(await request.app.state.redis.get(counter) or 0)
        if not counts:
            return {"date": day, "keys": []}
        async with request.app.state.db.connect() as conn:
            rows = (await conn.execute(text("""
                SELECT k.id::text, k.key_prefix, k.plan, p.daily_limit, u.email FROM api_keys k
                JOIN plans p ON p.name = k.plan JOIN users u ON u.id = k.user_id
                WHERE k.id::text = ANY(:ids)"""), {"ids": list(counts)})).all()
        return {"date": day, "keys": sorted(({"id": r.id, "prefix": r.key_prefix, "email": r.email, "plan": r.plan,
                                              "requests": counts[r.id], "daily_limit": r.daily_limit} for r in rows),
                                             key=lambda k: -k["requests"])}

    # ── billing ───────────────────────────────────────────────────────────────────────────────────────────────
    billing.mount(app, settings)

    return app


async def _require_plan(conn, plan: str) -> None:
    if (await conn.execute(text("SELECT 1 FROM plans WHERE name = :p"), {"p": plan})).first() is None:
        names = [r[0] for r in (await conn.execute(text("SELECT name FROM plans ORDER BY daily_limit, name"))).all()]
        raise ApiError(400, "invalid", f"plan is one of {', '.join(names)}.")


def _iso(value):
    return value.isoformat() if value else None

