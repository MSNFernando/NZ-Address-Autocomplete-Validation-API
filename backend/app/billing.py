"""Paid plans through LimeStation, UG's payment platform (BILLING_PROVIDER=limestation; "none" leaves keys to the admin).

How it goes, as NewTab does it:
1. A customer, with their API key, asks for a plan: POST /api/billing/checkout. A subscription row is made, and a
   LimeStation checkout session that takes the first period's payment and saves the card under a consent to charge
   the plan's price each month (or year). The customer pays on LimeStation's page and comes back to SITE_URL.
2. LimeStation's signed webhook (or the customer's next GET /api/billing, which asks LimeStation) says the payment
   succeeded: the subscription is active and every key of the customer moves to the plan.
3. Renewals are charged here, server-side, with the saved card: POST /v1/payments, reason renewal_fixed, one
   Idempotency-Key per charge. A failure keeps the plan through the grace period and is retried as LimeStation's retry
   advice allows (BILLING_RETRY_DAYS); when the grace runs out the subscription ends and the keys go back to free.
4. Cancelling revokes the consent: the plan runs to the end of the period paid.
Receipts are LimeStation's: each charge keeps its receipt's link."""
import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone

from fastapi import Depends, FastAPI, Request
from sqlalchemy import text

from .auth import require_key
from .config import Settings
from .errors import ApiError
from .limestation import LimeStation, Refused, signature_ok

log = logging.getLogger("billing")
SUB_REF = "nza-sub-"
_LOCK = 72_345_119  # one instance runs renewals at a time


def mount(app: FastAPI, settings: Settings) -> None:
    if settings.billing_provider == "limestation":
        _routes(app)


async def start(app: FastAPI) -> None:
    settings: Settings = app.state.settings
    if settings.billing_provider != "limestation":
        return
    app.state.limestation = LimeStation(settings.limestation_url, settings.limestation_secret_key,
                                        transport=getattr(app.state, "limestation_transport", None))
    async with app.state.db.begin() as conn:
        for plan, cents in settings.plan_prices.items():
            await conn.execute(text("UPDATE plans SET price_cents = :c WHERE name = :n"), {"c": cents, "n": plan})
    if settings.renewal_interval > 0:
        app.state.renewals = asyncio.create_task(_renew_forever(app))


async def stop(app: FastAPI) -> None:
    task = getattr(app.state, "renewals", None)
    if task:
        task.cancel()
    if getattr(app.state, "limestation", None):
        await app.state.limestation.close()


async def _renew_forever(app: FastAPI) -> None:
    while True:
        try:
            await run_due(app)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - logged, tried again next round
            log.exception("renewal round failed")
        await asyncio.sleep(app.state.settings.renewal_interval)


# ── the customer's side (their API key) ─────────────────────────────────────────────────────────────────────────

def _routes(app: FastAPI) -> None:
    @app.get("/api/billing")
    async def billing_status(request: Request, key: dict = Depends(require_key)):
        user = await _user_of(request, key)
        # Back from checkout before the webhook arrived (or it can't reach us): ask LimeStation.
        async with request.app.state.db.connect() as conn:
            pending = (await conn.execute(text("""
                SELECT checkout_session FROM subscriptions WHERE user_id = :u AND status = 'pending' AND checkout_session IS NOT NULL
                ORDER BY created_at DESC LIMIT 1"""), {"u": user})).scalar()
        if pending:
            await confirm_checkout(request.app, pending)
        return await summary(request.app, user)

    @app.post("/api/billing/checkout", status_code=201)
    async def checkout(request: Request, key: dict = Depends(require_key)):
        body = await _json(request)
        user = await _user_of(request, key)
        return await start_checkout(request.app, user, body.get("plan"))

    @app.post("/api/billing/cancel")
    async def cancel(request: Request, key: dict = Depends(require_key)):
        user = await _user_of(request, key)
        return await cancel_subscription(request.app, user)

    @app.post("/webhook/limestation")
    async def webhook(request: Request):
        raw = await request.body()
        if not signature_ok(raw, request.headers.get("LimeStation-Signature"), request.app.state.settings.limestation_webhook_secret):
            raise ApiError(400, "invalid_signature", "The LimeStation-Signature doesn't match, or is too old.")
        try:
            event = json.loads(raw)
        except ValueError:
            raise ApiError(400, "invalid", "The body isn't JSON.")
        await handle_event(request.app, event)
        return {"received": True}


async def _json(request: Request) -> dict:
    try:
        body = await request.json()
    except ValueError:
        raise ApiError(400, "invalid", "Send a JSON body.")
    if not isinstance(body, dict):
        raise ApiError(400, "invalid", "Send a JSON object.")
    return body


async def _user_of(request: Request, key: dict) -> str:
    async with request.app.state.db.connect() as conn:
        return str((await conn.execute(text("SELECT user_id FROM api_keys WHERE id = CAST(:id AS uuid)"), {"id": key["id"]})).scalar_one())


def _money(cents: int) -> str:
    return f"{cents / 100:,.2f}"


async def start_checkout(app: FastAPI, user: str, plan: str | None) -> dict:
    settings: Settings = app.state.settings
    async with app.state.db.begin() as conn:
        p = (await conn.execute(text("SELECT name, price_cents, period FROM plans WHERE name = :n"), {"n": plan})).first()
        if p is None or p.price_cents is None or p.period is None:
            names = [r[0] for r in (await conn.execute(text(
                "SELECT name FROM plans WHERE price_cents IS NOT NULL AND period IS NOT NULL ORDER BY price_cents"))).all()]
            raise ApiError(400, "invalid", f"plan is one of {', '.join(names) or '(none for sale yet)'}.")
        live = (await conn.execute(text(
            "SELECT plan FROM subscriptions WHERE user_id = :u AND status IN ('active', 'past_due', 'cancelled')"), {"u": user})).scalar()
        if live:
            raise ApiError(409, "already_subscribed", f"You're already on {live}. Cancel it first, and subscribe again when it ends.")
        u = (await conn.execute(text("SELECT email, billing_customer FROM users WHERE id = :u"), {"u": user})).first()
        # One unfinished checkout at a time: an earlier one is abandoned.
        await conn.execute(text("UPDATE subscriptions SET status = 'abandoned', updated_at = now() WHERE user_id = :u AND status = 'pending'"),
                           {"u": user})
        sub = str((await conn.execute(text(
            "INSERT INTO subscriptions (user_id, plan, amount_cents, period) VALUES (:u, :p, :a, :per) RETURNING id"),
                                      {"u": user, "p": p.name, "a": p.price_cents, "per": p.period})).scalar_one())
    every = "month" if p.period == "month" else "year"
    body = {
        "mode": "payment",
        "brand": settings.limestation_brand,
        "amount": p.price_cents,
        "currency": "NZD",
        "reference": SUB_REF + sub,
        "description": f"Address API, {p.name.replace('_', ' ')}",
        "return_url": f"{settings.site_url}/billing/done?subscription={sub}",
        "cancel_url": f"{settings.site_url}/billing",
        "save_payment_method": {
            "purpose": "subscription",
            "frequency": "monthly" if p.period == "month" else "yearly",
            "amount_basis": "fixed",
            "amount": p.price_cents,
            "consent_text": f"Address API {p.name.replace('_', ' ')} for {u.email}. Charged NZ${_money(p.price_cents)} "
                            f"each {every} until cancelled.",
        },
        "metadata": {"subscription": sub},
    }
    if u.billing_customer:
        body["customer"] = u.billing_customer
    else:
        body["customer_details"] = {"email": u.email, "reference": f"nza-user-{user}"}
    session = await app.state.limestation.create_checkout_session(body, idempotency_key=f"nza-checkout-{sub}")
    async with app.state.db.begin() as conn:
        await conn.execute(text("UPDATE subscriptions SET checkout_session = :s, checkout_url = :url, updated_at = now() WHERE id = :id"),
                           {"s": session.get("id"), "url": session.get("url"), "id": sub})
    return {"subscription": sub, "url": session.get("url"), "plan": p.name, "amount_cents": p.price_cents, "currency": "NZD",
            "period": p.period}


async def cancel_subscription(app: FastAPI, user: str) -> dict:
    async with app.state.db.connect() as conn:
        sub = (await conn.execute(text(
            "SELECT id::text, status, ls_consent FROM subscriptions WHERE user_id = :u AND status IN ('active', 'past_due')"),
                                  {"u": user})).first()
    if sub is None:
        raise ApiError(409, "not_subscribed", "There's no subscription to cancel.")
    if sub.ls_consent:
        try:
            await app.state.limestation.revoke_consent(sub.ls_consent, idempotency_key=f"nza-revoke-{sub.id}")
        except Refused as e:
            if e.code != "consent_ended":
                raise ApiError(502, "billing_refused", "The payment platform didn't accept the cancellation. Try again.")
    async with app.state.db.begin() as conn:
        if sub.status == "past_due":
            await _end(conn, sub.id, "cancelled while a renewal was failing")
        else:
            await conn.execute(text("UPDATE subscriptions SET status = 'cancelled', updated_at = now() WHERE id = :id"), {"id": sub.id})
    return await summary(app, user)


async def summary(app: FastAPI, user: str) -> dict:
    async with app.state.db.connect() as conn:
        plan = (await conn.execute(text("SELECT plan FROM api_keys WHERE user_id = :u AND revoked_at IS NULL ORDER BY created_at LIMIT 1"),
                                   {"u": user})).scalar()
        sub = (await conn.execute(text("""
            SELECT id::text, plan, status, amount_cents, currency, period, current_period_end, next_attempt_at, grace_until,
                   last_failure, checkout_url
            FROM subscriptions WHERE user_id = :u ORDER BY created_at DESC LIMIT 1"""), {"u": user})).first()
        receipts = (await conn.execute(text("""
            SELECT c.reason, c.amount_cents, c.resolved_at, c.receipt_url FROM subscription_charges c
            JOIN subscriptions s ON s.id = c.subscription_id
            WHERE s.user_id = :u AND c.status = 'succeeded' ORDER BY c.resolved_at DESC LIMIT 24"""), {"u": user})).all()
        for_sale = (await conn.execute(text("""
            SELECT name, price_cents, period, daily_limit FROM plans WHERE price_cents IS NOT NULL AND period IS NOT NULL
            ORDER BY price_cents"""))).all()

    def iso(v):
        return v.isoformat() if v else None

    return {
        "plan": plan,
        "subscription": None if sub is None else {
            "id": sub.id, "plan": sub.plan, "status": sub.status, "amount_cents": sub.amount_cents, "currency": sub.currency,
            "period": sub.period, "current_period_end": iso(sub.current_period_end), "renews": sub.status == "active",
            "next_attempt_at": iso(sub.next_attempt_at), "grace_until": iso(sub.grace_until), "last_failure": sub.last_failure,
            "checkout_url": sub.checkout_url if sub.status == "pending" else None,
        },
        "receipts": [{"reason": r.reason, "amount_cents": r.amount_cents, "paid_at": iso(r.resolved_at), "url": r.receipt_url}
                     for r in receipts],
        "plans": [{"plan": r.name, "amount_cents": r.price_cents, "currency": "NZD", "period": r.period, "daily_limit": r.daily_limit}
                  for r in for_sale],
    }


# ── what LimeStation tells us ───────────────────────────────────────────────────────────────────────────────────

async def handle_event(app: FastAPI, event: dict) -> None:
    """One webhook event, its signature already checked. Each is handled once (deliveries repeat, in any order)."""
    event_id, kind = str(event.get("id") or ""), str(event.get("type") or "")
    if not event_id:
        raise ApiError(400, "invalid", "The event has no id.")
    async with app.state.db.begin() as conn:
        first = (await conn.execute(text("INSERT INTO billing_events (event_id, type) VALUES (:i, :t) ON CONFLICT DO NOTHING RETURNING 1"),
                                    {"i": event_id, "t": kind})).scalar()
    if not first:
        return
    obj = (event.get("data") or {}).get("object") or {}
    if kind == "checkout_session.completed":
        await _checkout_completed(app, obj)
    elif kind in ("payment.succeeded", "payment.failed", "payment.in_doubt"):
        await apply_payment(app, obj)
    elif kind == "checkout_session.expired":
        async with app.state.db.begin() as conn:
            await conn.execute(text("UPDATE subscriptions SET status = 'abandoned', updated_at = now() WHERE checkout_session = :s AND status = 'pending'"),
                               {"s": obj.get("id")})
    elif kind in ("consent.revoked", "payment_method.removed"):
        column = "ls_consent" if kind.startswith("consent") else "ls_payment_method"
        async with app.state.db.begin() as conn:
            await conn.execute(text(f"UPDATE subscriptions SET status = 'cancelled', updated_at = now() WHERE {column} = :v AND status = 'active'"),
                               {"v": obj.get("id")})
    elif kind == "receipt.created":
        async with app.state.db.begin() as conn:
            await conn.execute(text("UPDATE subscription_charges SET receipt_id = :r, receipt_url = coalesce(:url, receipt_url) WHERE ls_payment = :p"),
                               {"r": obj.get("id"), "url": obj.get("url"), "p": obj.get("payment")})


async def confirm_checkout(app: FastAPI, session_id: str) -> None:
    """Asks LimeStation how a checkout went (the customer came back before the webhook)."""
    try:
        session = await app.state.limestation.checkout_session(session_id)
    except (ApiError, Refused):
        return
    await _checkout_completed(app, session)


async def _checkout_completed(app: FastAPI, session: dict) -> None:
    sub = _sub_from_reference(session.get("reference"))
    if sub is None:
        return
    async with app.state.db.begin() as conn:
        await conn.execute(text("""
            UPDATE subscriptions SET ls_customer = coalesce(:c, ls_customer), ls_payment_method = coalesce(:pm, ls_payment_method),
                ls_consent = coalesce(:con, ls_consent), updated_at = now()
            WHERE id = CAST(:id AS uuid)"""), {"c": session.get("customer"), "pm": session.get("payment_method"),
                                               "con": session.get("consent"), "id": sub})
        if session.get("customer"):
            await conn.execute(text("""
                UPDATE users SET billing_customer = :c WHERE id = (SELECT user_id FROM subscriptions WHERE id = CAST(:id AS uuid))
                  AND billing_customer IS NULL"""), {"c": session["customer"], "id": sub})
    payment = session.get("payment")
    if session.get("status") == "complete" and payment:
        # Whatever order the events come in, the payment's own state decides.
        try:
            await apply_payment(app, await app.state.limestation.payment(payment))
        except (ApiError, Refused):
            pass


def _sub_from_reference(reference) -> str | None:
    if isinstance(reference, str) and reference.startswith(SUB_REF):
        return reference[len(SUB_REF):len(SUB_REF) + 36]
    return None


async def apply_payment(app: FastAPI, payment: dict) -> None:
    """A payment's outcome, from a webhook, a GET or the answer to a renewal charge."""
    pay_id, status = payment.get("id"), payment.get("status")
    if not pay_id or status not in ("succeeded", "failed", "in_doubt"):
        return
    receipt_url = None
    if status == "succeeded" and payment.get("receipt"):
        try:
            receipt_url = (await app.state.limestation.receipt(payment["receipt"])).get("url")
        except (ApiError, Refused):
            receipt_url = None
    async with app.state.db.begin() as conn:
        charge = (await conn.execute(text("""
            SELECT id::text, subscription_id::text AS sub, reason, status, period_end
            FROM subscription_charges WHERE ls_payment = :p FOR UPDATE"""), {"p": pay_id})).first()
        if charge is None:
            # The checkout's own payment: its reference names the subscription. It becomes the signup charge.
            sub = _sub_from_reference(payment.get("reference"))
            if sub is None or not (await conn.execute(text("SELECT 1 FROM subscriptions WHERE id = CAST(:id AS uuid)"), {"id": sub})).scalar():
                return
            charge = (await conn.execute(text("""
                INSERT INTO subscription_charges (subscription_id, reason, amount_cents, idempotency_key, ls_payment)
                VALUES (CAST(:s AS uuid), 'signup', :a, :k, :p)
                ON CONFLICT (idempotency_key) DO UPDATE SET ls_payment = EXCLUDED.ls_payment
                RETURNING id::text, subscription_id::text AS sub, reason, status, period_end"""),
                                      {"s": sub, "a": payment.get("amount") or 0, "k": f"nza-signup-{sub}", "p": pay_id})).first()
        if charge.status in ("succeeded", "failed"):
            return  # already settled
        failure = payment.get("failure") or {}
        await conn.execute(text("""
            UPDATE subscription_charges SET status = :st, failure_code = :code, retry_advice = :advice,
                receipt_id = coalesce(:rid, receipt_id), receipt_url = coalesce(:rurl, receipt_url),
                resolved_at = CASE WHEN :st IN ('succeeded', 'failed') THEN now() END
            WHERE id = CAST(:id AS uuid)"""), {"st": status, "code": failure.get("code"), "advice": failure.get("retry_advice"),
                                               "rid": payment.get("receipt"), "rurl": receipt_url, "id": charge.id})
        if status == "succeeded":
            await _paid(conn, charge, payment)
        elif status == "failed":
            await _failed(app, conn, charge, failure)
        # in_doubt: don't charge again; payment.succeeded or payment.failed follows (LimeStation's docs).


async def _paid(conn, charge, payment: dict) -> None:
    sub = (await conn.execute(text("SELECT id::text, user_id::text, plan, period, status FROM subscriptions "
                                   "WHERE id = CAST(:id AS uuid) FOR UPDATE"), {"id": charge.sub})).first()
    step = "1 month" if sub.period == "month" else "1 year"
    if charge.reason == "signup":
        if sub.status not in ("pending", "abandoned"):
            return
        await conn.execute(text(f"""
            UPDATE subscriptions SET status = 'active', current_period_end = now() + interval '{step}',
                ls_payment_method = coalesce(:pm, ls_payment_method), ls_customer = coalesce(:c, ls_customer),
                failed_attempts = 0, next_attempt_at = NULL, grace_until = NULL, last_failure = NULL, updated_at = now()
            WHERE id = CAST(:id AS uuid)"""), {"pm": payment.get("payment_method"), "c": payment.get("customer"), "id": sub.id})
    else:
        await conn.execute(text(f"""
            UPDATE subscriptions SET status = CASE WHEN status = 'cancelled' THEN 'cancelled' ELSE 'active' END,
                current_period_end = coalesce(CAST(:end AS timestamptz), current_period_end) + interval '{step}',
                failed_attempts = 0, next_attempt_at = NULL, grace_until = NULL, last_failure = NULL, updated_at = now()
            WHERE id = CAST(:id AS uuid)"""), {"end": charge.period_end, "id": sub.id})
    await conn.execute(text("UPDATE api_keys SET plan = :p WHERE user_id = CAST(:u AS uuid) AND revoked_at IS NULL"),
                       {"p": sub.plan, "u": sub.user_id})


async def _failed(app: FastAPI, conn, charge, failure: dict) -> None:
    if charge.reason == "signup":
        return  # the customer is still on LimeStation's page, or will start again; nothing to retry
    settings: Settings = app.state.settings
    sub = (await conn.execute(text("""
        SELECT id::text, failed_attempts, grace_until, current_period_end FROM subscriptions WHERE id = CAST(:id AS uuid) FOR UPDATE"""),
                              {"id": charge.sub})).first()
    now = datetime.now(timezone.utc)
    attempts = sub.failed_attempts + 1
    grace = sub.grace_until or ((sub.current_period_end or now) + timedelta(days=settings.billing_grace_days))
    advice = failure.get("retry_advice") or "may_retry"
    next_at = None
    if advice == "may_retry" and attempts <= len(settings.billing_retry_days):
        next_at = now + timedelta(days=settings.billing_retry_days[attempts - 1])
        earliest = failure.get("retry_after")
        if earliest:
            try:
                next_at = max(next_at, datetime.fromisoformat(earliest.replace("Z", "+00:00")))
            except ValueError:
                pass
        if next_at >= grace:
            next_at = None
    await conn.execute(text("""
        UPDATE subscriptions SET status = 'past_due', failed_attempts = :n, grace_until = :g, next_attempt_at = :next,
            last_failure = :why, updated_at = now() WHERE id = CAST(:id AS uuid)"""),
                       {"n": attempts, "g": grace, "next": next_at, "why": failure.get("code") or "declined", "id": sub.id})


async def _end(conn, sub_id: str, why: str) -> None:
    """The subscription is over: every key of the customer goes back to free."""
    user = (await conn.execute(text("""
        UPDATE subscriptions SET status = 'ended', next_attempt_at = NULL, last_failure = coalesce(last_failure, :why), updated_at = now()
        WHERE id = CAST(:id AS uuid) RETURNING user_id"""), {"id": sub_id, "why": why})).scalar()
    if user:
        await conn.execute(text("UPDATE api_keys SET plan = 'free' WHERE user_id = :u AND revoked_at IS NULL"), {"u": user})


# ── renewals (here, server-side) ────────────────────────────────────────────────────────────────────────────────

async def run_due(app: FastAPI, now: datetime | None = None) -> dict:
    """One round: subscriptions whose grace or paid period is over end; renewals and retries that are due are charged.
    Returns what it did, for logs and tests."""
    now = now or datetime.now(timezone.utc)
    done = {"charged": 0, "ended": 0}
    async with app.state.db.connect() as lock_conn:
        if not (await lock_conn.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": _LOCK})).scalar():
            return done
        try:
            async with app.state.db.begin() as conn:
                ending = (await conn.execute(text("""
                    SELECT id::text, status FROM subscriptions
                    WHERE (status = 'past_due' AND grace_until <= :now) OR (status = 'cancelled' AND current_period_end <= :now)"""),
                                              {"now": now})).all()
                for sub in ending:
                    await _end(conn, sub.id, "grace period over" if sub.status == "past_due" else "cancelled")
                    done["ended"] += 1
            async with app.state.db.connect() as conn:
                due = (await conn.execute(text("""
                    SELECT s.id::text, s.status, s.amount_cents, s.currency, s.current_period_end, s.failed_attempts,
                           s.ls_payment_method, s.ls_customer
                    FROM subscriptions s
                    WHERE s.ls_payment_method IS NOT NULL
                      AND ((s.status = 'active' AND s.current_period_end <= :now)
                           OR (s.status = 'past_due' AND s.next_attempt_at <= :now AND s.grace_until > :now))
                      AND NOT EXISTS (SELECT 1 FROM subscription_charges c WHERE c.subscription_id = s.id AND c.status = 'in_doubt')"""),
                                         {"now": now})).all()
            for sub in due:
                await _charge(app, sub)
                done["charged"] += 1
        finally:
            await lock_conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": _LOCK})
            await lock_conn.commit()
    return done


async def _charge(app: FastAPI, sub) -> None:
    retry = sub.status == "past_due"
    key = (f"nza-retry-{sub.id}-{sub.failed_attempts}" if retry
           else f"nza-renewal-{sub.id}-{sub.current_period_end.astimezone(timezone.utc):%Y%m%d%H%M%S}")
    async with app.state.db.begin() as conn:
        # The row first, with its key: sending it again (after a timeout) is the same charge.
        charge = (await conn.execute(text("""
            INSERT INTO subscription_charges (subscription_id, reason, amount_cents, period_end, idempotency_key)
            VALUES (CAST(:s AS uuid), :r, :a, :end, :k)
            ON CONFLICT (idempotency_key) DO UPDATE SET idempotency_key = EXCLUDED.idempotency_key
            RETURNING id::text, status"""), {"s": sub.id, "r": "retry" if retry else "renewal_fixed", "a": sub.amount_cents,
                                             "end": sub.current_period_end, "k": key})).first()
        failed_before = (await conn.execute(text("""
            SELECT ls_payment FROM subscription_charges WHERE subscription_id = CAST(:s AS uuid) AND status = 'failed'
              AND ls_payment NOT LIKE 'refused-%' ORDER BY created_at DESC LIMIT 1"""), {"s": sub.id})).scalar()
    if charge.status != "pending":
        return
    body = {"payment_method": sub.ls_payment_method, "amount": sub.amount_cents, "currency": sub.currency,
            "reason": "retry" if retry and failed_before else "renewal_fixed", "reference": f"{SUB_REF}{sub.id}-{key.rsplit('-', 1)[-1]}"}
    if sub.ls_customer:
        body["customer"] = sub.ls_customer
    if retry and failed_before:
        body["retry_of"] = failed_before
    try:
        payment = await app.state.limestation.create_payment(body, idempotency_key=key)
    except Refused as e:
        # Refused outright (the consent ended, or a retry the card scheme doesn't allow): a failure, not one to resend.
        payment = {"id": f"refused-{key}", "status": "failed", "failure": {"code": e.code, "retry_advice": "do_not_retry"}}
    except ApiError:
        return  # LimeStation didn't answer: the same key is sent again next round
    async with app.state.db.begin() as conn:
        await conn.execute(text("UPDATE subscription_charges SET ls_payment = :p WHERE id = CAST(:id AS uuid) AND ls_payment IS NULL"),
                           {"p": payment.get("id"), "id": charge.id})
    await apply_payment(app, payment)
