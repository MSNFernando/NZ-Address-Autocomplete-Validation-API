"""Paid plans through LimeStation, against a stand-in LimeStation (an httpx transport that answers as its API does)."""
import json
import time
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import psycopg
import pytest
from fastapi.testclient import TestClient

from app import billing
from app.config import DatabaseSsl, Settings
from app.limestation import sign
from app.main import create_app
from conftest import ADMIN

SECRET = "whsec_test_standin_0123456789"
PRICE = 4900


class FakeLimeStation:
    def __init__(self):
        self.tag = uuid.uuid4().hex[:8]  # ids unique across tests (the database keeps rows between them)
        self.sessions, self.payments, self.calls, self.revoked = {}, {}, [], []
        self.by_key: dict[str, dict] = {}
        self.next = "succeeded"  # how the next POST /v1/payments goes: succeeded, may_retry, do_not_retry

    def handler(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else None
        key = request.headers.get("Idempotency-Key")
        self.calls.append({"method": request.method, "path": request.url.path, "body": body, "key": key,
                           "auth": request.headers.get("Authorization")})
        path = request.url.path
        if request.method == "POST" and key in self.by_key:
            return httpx.Response(200, json=self.by_key[key])
        if request.method == "POST" and path == "/v1/checkout-sessions":
            n = len(self.sessions) + 1
            s = {"id": f"cs_{self.tag}{n}", "object": "checkout_session", "status": "open", "url": f"https://pay.example/c/{n}",
                 "reference": body["reference"], "customer": f"cus_{self.tag}{n}", "payment_method": None, "consent": None, "payment": None,
                 "amount": body["amount"]}
            self.sessions[s["id"]] = s
            self.by_key[key] = s
            return httpx.Response(201, json=s)
        if request.method == "GET" and path.startswith("/v1/checkout-sessions/"):
            return httpx.Response(200, json=self.sessions[path.rsplit("/", 1)[1]])
        if request.method == "GET" and path.startswith("/v1/payments/"):
            return httpx.Response(200, json=self.payments[path.rsplit("/", 1)[1]])
        if request.method == "GET" and path.startswith("/v1/receipts/"):
            rid = path.rsplit("/", 1)[1]
            return httpx.Response(200, json={"id": rid, "object": "receipt", "url": f"https://sandbox-api.example/r/{rid}"})
        if request.method == "POST" and path == "/v1/payments":
            n = len(self.payments) + 1
            ok = self.next == "succeeded"
            p = {"id": f"pay_{self.tag}{n}", "object": "payment", "status": "succeeded" if ok else "failed", "amount": body["amount"],
                 "reference": body["reference"], "payment_method": body["payment_method"], "receipt": f"rcpt_{self.tag}{n}" if ok else None,
                 "failure": None if ok else {"code": "card_declined", "retry_advice": self.next}}
            self.payments[p["id"]] = p
            self.by_key[key] = p
            return httpx.Response(201, json=p)
        if request.method == "POST" and path.startswith("/v1/consents/"):
            self.revoked.append(path.split("/")[3])
            return httpx.Response(200, json={"id": path.split("/")[3], "status": "revoked"})
        return httpx.Response(404, json={"code": "not_found", "detail": path})

    def last_session(self) -> str:
        return list(self.sessions)[-1]

    def complete(self, session_id: str) -> dict:
        """The customer paid on LimeStation's page."""
        s = self.sessions[session_id]
        n = len(self.payments) + 1
        p = {"id": f"pay_{self.tag}{n}", "object": "payment", "status": "succeeded", "amount": s["amount"], "reference": s["reference"],
             "payment_method": f"pm_{session_id}", "customer": s["customer"], "receipt": f"rcpt_{self.tag}{n}", "failure": None}
        self.payments[p["id"]] = p
        s.update(status="complete", payment=p["id"], payment_method=p["payment_method"], consent=f"con_{session_id}")
        return s


@pytest.fixture
def ls():
    return FakeLimeStation()


@pytest.fixture
def paid(dsn, ls, client):  # client: the database is migrated and loaded
    settings = Settings(database_url=dsn.replace("postgresql://", "postgresql+asyncpg://"), admin_token=ADMIN,
                        database_ssl=DatabaseSsl("disable"), billing_provider="limestation",
                        limestation_url="https://ls.test", limestation_secret_key="sk_test_standin",
                        limestation_webhook_secret=SECRET, limestation_brand="brd_test", site_url="https://addresses.example.nz",
                        plan_prices={"pro_monthly": PRICE}, renewal_interval=0)
    with TestClient(create_app(settings, limestation_transport=httpx.MockTransport(ls.handler))) as c:
        yield c


def a_customer(paid, email):
    r = paid.post("/api/admin/keys", headers={"Authorization": f"Bearer {ADMIN}"}, json={"email": email})
    return {"Authorization": f"Bearer {r.json()['key']}"}, r.json()["id"]


def webhook(paid, event, secret=SECRET, t=None):
    raw = json.dumps(event).encode()
    return paid.post("/webhook/limestation", content=raw, headers={"LimeStation-Signature": sign(raw, secret, t), "Content-Type": "application/json"})


def plan_of(dsn, key_id):
    with psycopg.connect(dsn) as conn:
        return conn.execute("SELECT plan FROM api_keys WHERE id = %s", (key_id,)).fetchone()[0]


def run_due(paid, now=None):
    return paid.portal.call(billing.run_due, paid.app, now)


def subscribe(paid, ls, email):
    key, key_id = a_customer(paid, email)
    r = paid.post("/api/billing/checkout", headers=key, json={"plan": "pro_monthly"})
    assert r.status_code == 201, r.text
    session = ls.complete(next(iter(s for s in ls.sessions if ls.sessions[s]["reference"].endswith(r.json()["subscription"]))))
    assert webhook(paid, {"id": f"evt_{session['id']}", "type": "checkout_session.completed", "data": {"object": session}}).status_code == 200
    return key, key_id, r.json()["subscription"]


def test_signing_up_saves_the_card_under_a_consent_and_moves_the_key_to_the_plan(paid, ls, dsn):
    key, key_id = a_customer(paid, "signup@example.nz")
    assert paid.get("/api/billing", headers=key).json()["plans"] == [
        {"plan": "pro_monthly", "amount_cents": PRICE, "currency": "NZD", "period": "month", "daily_limit": 10000}]
    r = paid.post("/api/billing/checkout", headers=key, json={"plan": "pro_monthly"})
    assert r.status_code == 201 and r.json()["url"].startswith("https://pay.example/c/")
    sub = r.json()["subscription"]
    call = next(c for c in ls.calls if c["path"] == "/v1/checkout-sessions")
    assert call["auth"] == "Bearer sk_test_standin" and call["key"] == f"nza-checkout-{sub}"
    body = call["body"]
    assert (body["mode"], body["amount"], body["currency"], body["brand"]) == ("payment", PRICE, "NZD", "brd_test")
    assert body["save_payment_method"] == {"purpose": "subscription", "frequency": "monthly", "amount_basis": "fixed",
                                           "amount": PRICE, "consent_text": body["save_payment_method"]["consent_text"]}
    assert "NZ$49.00 each month until cancelled" in body["save_payment_method"]["consent_text"]
    assert body["customer_details"]["email"] == "signup@example.nz" and body["return_url"].startswith("https://addresses.example.nz/billing")
    assert plan_of(dsn, key_id) == "free"

    session = ls.complete(ls.last_session())
    event = {"id": "evt_signup", "type": "checkout_session.completed", "data": {"object": session}}
    assert webhook(paid, event).status_code == 200
    assert plan_of(dsn, key_id) == "pro_monthly"
    status = paid.get("/api/billing", headers=key).json()
    assert status["plan"] == "pro_monthly" and status["subscription"]["status"] == "active" and status["subscription"]["renews"]
    assert status["receipts"][0]["url"].startswith("https://sandbox-api.example/r/rcpt_")
    # A delivery repeated is handled once.
    assert webhook(paid, event).status_code == 200
    with psycopg.connect(dsn) as conn:
        assert conn.execute("SELECT count(*) FROM subscription_charges WHERE subscription_id = %s", (sub,)).fetchone()[0] == 1
    assert paid.post("/api/billing/checkout", headers=key, json={"plan": "pro_monthly"}).status_code == 409


def test_coming_back_before_the_webhook_asks_limestation(paid, ls, dsn):
    key, key_id = a_customer(paid, "noweb@example.nz")
    paid.post("/api/billing/checkout", headers=key, json={"plan": "pro_monthly"})
    ls.complete(ls.last_session())
    assert paid.get("/api/billing", headers=key).json()["subscription"]["status"] == "active"
    assert plan_of(dsn, key_id) == "pro_monthly"


def test_a_renewal_is_charged_once_with_the_saved_card(paid, ls, dsn):
    key, key_id, sub = subscribe(paid, ls, "renew@example.nz")
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute("UPDATE subscriptions SET current_period_end = now() - interval '1 minute' WHERE id = %s", (sub,))
    before = len(ls.calls)
    assert run_due(paid)["charged"] == 1
    charge = [c for c in ls.calls[before:] if c["path"] == "/v1/payments"]
    assert len(charge) == 1 and charge[0]["body"]["reason"] == "renewal_fixed" and charge[0]["body"]["amount"] == PRICE
    assert charge[0]["body"]["payment_method"].startswith("pm_cs_") and charge[0]["key"].startswith(f"nza-renewal-{sub}-")
    with psycopg.connect(dsn) as conn:
        end = conn.execute("SELECT current_period_end FROM subscriptions WHERE id = %s", (sub,)).fetchone()[0]
    assert end > datetime.now(timezone.utc) + timedelta(days=25)
    assert run_due(paid)["charged"] == 0  # nothing due until next month
    assert plan_of(dsn, key_id) == "pro_monthly"


def test_a_declined_renewal_keeps_the_plan_through_the_grace_then_goes_back_to_free(paid, ls, dsn):
    key, key_id, sub = subscribe(paid, ls, "declined@example.nz")
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute("UPDATE subscriptions SET current_period_end = now() - interval '1 minute' WHERE id = %s", (sub,))
    ls.next = "may_retry"
    run_due(paid)
    status = paid.get("/api/billing", headers=key).json()["subscription"]
    assert status["status"] == "past_due" and status["last_failure"] == "card_declined" and status["next_attempt_at"]
    assert plan_of(dsn, key_id) == "pro_monthly"  # kept through the grace
    # The retry, a day later: LimeStation now says not to try again.
    ls.next = "do_not_retry"
    before = len(ls.calls)
    run_due(paid, datetime.now(timezone.utc) + timedelta(days=1, hours=1))
    retry = [c for c in ls.calls[before:] if c["path"] == "/v1/payments"]
    assert len(retry) == 1 and retry[0]["body"]["reason"] == "retry" and retry[0]["body"]["retry_of"].startswith("pay_")
    status = paid.get("/api/billing", headers=key).json()["subscription"]
    assert status["status"] == "past_due" and status["next_attempt_at"] is None
    assert run_due(paid, datetime.now(timezone.utc) + timedelta(days=10))["charged"] == 0  # no more tries
    # When the grace runs out, the plan goes.
    run_due(paid, datetime.now(timezone.utc) + timedelta(days=31))
    assert paid.get("/api/billing", headers=key).json()["subscription"]["status"] == "ended"
    assert plan_of(dsn, key_id) == "free"


def test_a_webhook_without_a_good_signature_is_refused(paid, ls, dsn):
    key, key_id = a_customer(paid, "forged@example.nz")
    paid.post("/api/billing/checkout", headers=key, json={"plan": "pro_monthly"})
    session = ls.complete(ls.last_session())
    event = {"id": "evt_forged", "type": "checkout_session.completed", "data": {"object": session}}
    assert webhook(paid, event, secret="whsec_wrong").status_code == 400
    assert webhook(paid, event, t=int(time.time()) - 3600).status_code == 400  # replayed an hour later
    raw = json.dumps(event).encode()
    assert paid.post("/webhook/limestation", content=raw).status_code == 400
    assert paid.post("/webhook/limestation", content=raw + b" ", headers={"LimeStation-Signature": sign(raw, SECRET)}).status_code == 400
    assert plan_of(dsn, key_id) == "free"
    with psycopg.connect(dsn) as conn:
        assert conn.execute("SELECT count(*) FROM billing_events WHERE event_id = 'evt_forged'").fetchone()[0] == 0


def test_cancelling_revokes_the_consent_and_the_plan_runs_to_the_end_of_the_period(paid, ls, dsn):
    key, key_id, sub = subscribe(paid, ls, "cancel@example.nz")
    r = paid.post("/api/billing/cancel", headers=key)
    assert r.status_code == 200 and r.json()["subscription"]["status"] == "cancelled" and not r.json()["subscription"]["renews"]
    assert ls.revoked and ls.revoked[-1].startswith("con_cs_")
    assert plan_of(dsn, key_id) == "pro_monthly"
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute("UPDATE subscriptions SET current_period_end = now() - interval '1 minute' WHERE id = %s", (sub,))
    before = len(ls.calls)
    run_due(paid)
    assert not [c for c in ls.calls[before:] if c["path"] == "/v1/payments"]  # not renewed
    assert plan_of(dsn, key_id) == "free"


def test_only_priced_plans_are_for_sale(paid):
    key, _ = a_customer(paid, "unpriced@example.nz")
    r = paid.post("/api/billing/checkout", headers=key, json={"plan": "enterprise_monthly"})
    assert r.status_code == 400 and "pro_monthly" in r.json()["error"]["message"]


def test_billing_routes_are_described_and_answers_match(paid, ls):
    import test_openapi as spec
    in_code = spec.routes(paid.app)
    described = spec.operations(spec.PUBLIC) | spec.operations(spec.ADMIN)
    assert in_code == described
    key, _ = a_customer(paid, "spec@example.nz")
    spec.check(paid.get("/api/billing", headers=key), "/api/billing")
    spec.check(paid.post("/api/billing/checkout", headers=key, json={"plan": "pro_monthly"}), "/api/billing/checkout", "post")
    spec.check(paid.post("/api/billing/checkout", headers=key, json={"plan": "nope"}), "/api/billing/checkout", "post")
    spec.check(paid.post("/api/billing/cancel", headers=key), "/api/billing/cancel", "post")
    ls.complete(ls.last_session())
    spec.check(paid.get("/api/billing", headers=key), "/api/billing")
    spec.check(paid.post("/api/billing/cancel", headers=key), "/api/billing/cancel", "post")
