-- Billing through LimeStation (UG's payment platform) instead of Stripe. A customer subscribes with their API key:
-- LimeStation's checkout saves their card under a consent for the plan's price each month (or year); the API charges
-- each renewal itself with that card, retrying a failed one inside a grace period, then the plan goes back to free.
-- Receipts are LimeStation's (linked, never made here).

-- Stripe goes. The customer's reference at the billing provider stays, under a provider-neutral name.
ALTER TABLE users RENAME COLUMN stripe_customer_id TO billing_customer;
ALTER TABLE api_keys DROP COLUMN stripe_subscription_id;
ALTER TABLE plans DROP COLUMN stripe_price_id;

-- Prices, in cents (NZD), and how often they're charged: set from PLAN_PRICES at start-up. A plan with no price
-- isn't for sale (free, and any plan the owner hasn't priced yet).
ALTER TABLE plans ADD COLUMN price_cents INTEGER CHECK (price_cents > 0);
ALTER TABLE plans ADD COLUMN period TEXT CHECK (period IN ('month', 'year'));
UPDATE plans SET period = CASE WHEN name LIKE '%\_monthly' THEN 'month' WHEN name LIKE '%\_annual' THEN 'year' END;

CREATE TABLE subscriptions (
  id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id            UUID NOT NULL REFERENCES users (id) ON DELETE CASCADE,
  plan               TEXT NOT NULL REFERENCES plans (name),
  amount_cents       INTEGER NOT NULL CHECK (amount_cents > 0),
  currency           TEXT NOT NULL DEFAULT 'NZD',
  period             TEXT NOT NULL CHECK (period IN ('month', 'year')),
  -- pending: checkout started; active: paid; past_due: a renewal failed, inside the grace period; cancelled: won't
  -- renew, the plan runs to the end of the period paid; ended; abandoned: checkout never finished.
  status             TEXT NOT NULL DEFAULT 'pending'
                     CHECK (status IN ('pending', 'active', 'past_due', 'cancelled', 'ended', 'abandoned')),
  checkout_session   TEXT UNIQUE,
  checkout_url       TEXT,
  ls_customer        TEXT,
  ls_payment_method  TEXT,
  ls_consent         TEXT,
  current_period_end TIMESTAMPTZ,
  failed_attempts    INTEGER NOT NULL DEFAULT 0,
  next_attempt_at    TIMESTAMPTZ,
  grace_until        TIMESTAMPTZ,
  last_failure       TEXT,
  created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- One live subscription per customer.
CREATE UNIQUE INDEX subscriptions_one_live ON subscriptions (user_id) WHERE status IN ('active', 'past_due', 'cancelled');
CREATE INDEX subscriptions_due ON subscriptions (status, current_period_end);

-- Each charge is a row first, with its Idempotency-Key, so sending it again after a timeout can't charge twice.
CREATE TABLE subscription_charges (
  id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  subscription_id  UUID NOT NULL REFERENCES subscriptions (id) ON DELETE CASCADE,
  reason           TEXT NOT NULL CHECK (reason IN ('signup', 'renewal_fixed', 'retry')),
  amount_cents     INTEGER NOT NULL,
  period_end       TIMESTAMPTZ,
  idempotency_key  TEXT NOT NULL UNIQUE,
  ls_payment       TEXT UNIQUE,
  status           TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'succeeded', 'failed', 'in_doubt')),
  failure_code     TEXT,
  retry_advice     TEXT,
  receipt_id       TEXT,
  receipt_url      TEXT,
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
  resolved_at      TIMESTAMPTZ
);
CREATE INDEX subscription_charges_subscription ON subscription_charges (subscription_id, created_at DESC);

-- LimeStation delivers events at least once: each is handled once.
CREATE TABLE billing_events (
  event_id    TEXT PRIMARY KEY,
  type        TEXT NOT NULL,
  received_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
