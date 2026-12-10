"""Billing, behind one small interface so the provider can change without touching the API: a provider mounts its
own routes (checkout, webhooks) and runs its start-up work. BILLING_PROVIDER picks one: "none" (the default: keys are
managed by the admin only) or "stripe". Whatever the provider, the result is the same: a key's plan, a row of plans."""
from fastapi import FastAPI
from sqlalchemy import text

from .config import Settings
from .errors import ApiError


def mount(app: FastAPI, settings: Settings) -> None:
    if settings.billing_provider == "stripe":
        _mount_stripe(app)


async def start(app: FastAPI) -> None:
    settings: Settings = app.state.settings
    if settings.billing_provider == "stripe":
        import stripe

        stripe.api_key = settings.stripe_secret_key
        await _sync_stripe_prices(app)


async def set_plan_for_customer(conn, customer_ref: str, plan: str, subscription_ref: str | None) -> int:
    """Every live key of the customer (by the provider's customer reference) onto the plan. Returns how many."""
    return (await conn.execute(text("""
        UPDATE api_keys SET plan = :plan, stripe_subscription_id = coalesce(:sid, stripe_subscription_id)
        WHERE user_id = (SELECT id FROM users WHERE stripe_customer_id = :cid) AND revoked_at IS NULL"""),
                               {"plan": plan, "sid": subscription_ref, "cid": customer_ref})).rowcount


# ── Stripe ─────────────────────────────────────────────────────────────────────────────────────────────────────

def _mount_stripe(app: FastAPI) -> None:
    import stripe
    from fastapi import Request

    @app.post("/webhook/stripe")
    async def stripe_webhook(request: Request):
        payload = await request.body()
        try:
            event = stripe.Webhook.construct_event(payload, request.headers.get("stripe-signature", ""),
                                                   request.app.state.settings.stripe_webhook_secret)
        except ValueError:
            raise ApiError(400, "invalid", "Invalid payload.")
        except stripe.SignatureVerificationError:
            raise ApiError(400, "invalid", "Invalid signature.")
        if event["type"] in ("customer.subscription.created", "customer.subscription.updated", "customer.subscription.deleted"):
            sub = event["data"]["object"]
            items = sub["items"]["data"] if sub.get("items") else []
            price = items[0]["price"]["id"] if items else None
            paying = event["type"] != "customer.subscription.deleted" and sub["status"] in ("active", "trialing")
            async with request.app.state.db.begin() as conn:
                plan = (await conn.execute(text("SELECT name FROM plans WHERE stripe_price_id = :p"), {"p": price})).scalar()
                # Paying for a known price: that plan. Not paying (cancelled, unpaid, past due): back to free, so the key
                # keeps working within the free limit. Paying for a price we don't know: left as it is.
                new_plan = plan if paying and plan else ("free" if not paying else None)
                if new_plan:
                    await set_plan_for_customer(conn, sub["customer"], new_plan, sub["id"])
        return {"status": "success"}


async def _sync_stripe_prices(app: FastAPI) -> None:
    """STRIPE_PRICE_<PLAN> settings onto the plans rows, so the webhook can map a price to a plan."""
    prices = app.state.settings.stripe_prices
    if not prices:
        return
    async with app.state.db.begin() as conn:
        for plan, price in prices.items():
            await conn.execute(text("UPDATE plans SET stripe_price_id = NULL WHERE stripe_price_id = :p AND name <> :n"), {"p": price, "n": plan})
            await conn.execute(text("UPDATE plans SET stripe_price_id = :p WHERE name = :n"), {"p": price, "n": plan})
