-- Plans are rows, the one source of truth: the rate limiter reads daily_limit, the Stripe webhook maps a price to a
-- plan by stripe_price_id, and api_keys.plan must name one. (Before, the table's CHECK said free/pro_monthly/pro_annual
-- while the limiter knew only av_api_* names, so every key fell back to 100 a day.)
CREATE TABLE plans (
  name            TEXT PRIMARY KEY,
  daily_limit     INTEGER NOT NULL CHECK (daily_limit > 0),
  stripe_price_id TEXT UNIQUE
);
INSERT INTO plans (name, daily_limit) VALUES
  ('free', 100),
  ('starter_monthly', 1000), ('starter_annual', 1000),
  ('pro_monthly', 10000), ('pro_annual', 10000),
  ('enterprise_monthly', 100000), ('enterprise_annual', 100000);

ALTER TABLE api_keys DROP CONSTRAINT IF EXISTS api_keys_plan_check;
ALTER TABLE api_keys ADD CONSTRAINT api_keys_plan_fkey FOREIGN KEY (plan) REFERENCES plans (name);

-- Keys are stored as SHA-256 hashes; the key itself is shown once, when it's made. Existing keys keep working: they're
-- hashed here and the plain text dropped. key_prefix is what's shown to identify a key (never enough to use it).
ALTER TABLE api_keys ADD COLUMN key_hash TEXT;
ALTER TABLE api_keys ADD COLUMN key_prefix TEXT;
ALTER TABLE api_keys ADD COLUMN mode TEXT NOT NULL DEFAULT 'live' CHECK (mode IN ('live', 'test'));
ALTER TABLE api_keys ADD COLUMN name TEXT;
ALTER TABLE api_keys ADD COLUMN revoked_at TIMESTAMPTZ;
ALTER TABLE api_keys ADD COLUMN last_used_at TIMESTAMPTZ;
UPDATE api_keys SET key_hash = encode(sha256(convert_to(key, 'UTF8')), 'hex'), key_prefix = left(key, 8);
ALTER TABLE api_keys ALTER COLUMN key_hash SET NOT NULL;
ALTER TABLE api_keys ALTER COLUMN key_prefix SET NOT NULL;
ALTER TABLE api_keys ADD CONSTRAINT api_keys_key_hash_key UNIQUE (key_hash);
ALTER TABLE api_keys DROP COLUMN key;

-- Each import from LINZ: when, how many current addresses, and from where. /api/status shows the latest.
CREATE TABLE data_refreshes (
  id          BIGSERIAL PRIMARY KEY,
  source      TEXT NOT NULL,
  started_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  finished_at TIMESTAMPTZ,
  rows        BIGINT,
  ok          BOOLEAN NOT NULL DEFAULT false,
  detail      TEXT
);

-- Requests per key per UTC day: the rate limit and the usage figures. One upsert per request
-- (INSERT … ON CONFLICT DO UPDATE SET requests = requests + 1 RETURNING requests). Old days can be deleted any time.
CREATE TABLE usage_counts (
  key_id   UUID NOT NULL REFERENCES api_keys (id) ON DELETE CASCADE,
  day      DATE NOT NULL,
  requests INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (key_id, day)
);
CREATE INDEX usage_counts_day ON usage_counts (day);
