-- The original schema (db/init.sql before the overhaul), kept idempotent so an existing install upgrades in place.
-- Extensions aren't created here: on a managed database the application's user usually may not. An admin runs, once:
--   CREATE EXTENSION IF NOT EXISTS pg_trgm;
-- (pg_trgm is required; nothing here needs PostGIS, unaccent, pgcrypto or uuid-ossp: built-ins are used instead.)
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'pg_trgm') THEN
    RAISE EXCEPTION 'The pg_trgm extension is needed: have a database admin run CREATE EXTENSION pg_trgm; once (see README)';
  END IF;
END $$;

CREATE TABLE IF NOT EXISTS users (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  email TEXT UNIQUE NOT NULL,
  stripe_customer_id TEXT,
  created_at TIMESTAMP DEFAULT now()
);

CREATE TABLE IF NOT EXISTS api_keys (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID REFERENCES users(id) ON DELETE CASCADE,
  key TEXT UNIQUE NOT NULL,
  plan TEXT CHECK (plan IN ('free', 'pro_monthly', 'pro_annual')) NOT NULL DEFAULT 'free',
  stripe_subscription_id TEXT,
  is_active BOOLEAN DEFAULT true,
  created_at TIMESTAMP DEFAULT now()
);

CREATE TABLE IF NOT EXISTS addresses (
  address_id INTEGER PRIMARY KEY,
  source_dataset VARCHAR(20),
  change_id INTEGER,
  full_address_number VARCHAR(100),
  full_road_name VARCHAR(250),
  full_address TEXT NOT NULL,
  territorial_authority VARCHAR(80),
  unit_type VARCHAR(100),
  unit_value VARCHAR(70),
  level_type VARCHAR(100),
  level_value VARCHAR(70),
  address_number_prefix VARCHAR(26),
  address_number INTEGER,
  address_number_suffix VARCHAR(10),
  address_number_high INTEGER,
  road_name_prefix VARCHAR(100),
  road_name VARCHAR(100),
  road_type_name VARCHAR(100),
  road_suffix VARCHAR(100),
  water_name VARCHAR(100),
  water_body_name VARCHAR(100),
  suburb_locality TEXT,
  town_city TEXT,
  postcode TEXT,
  address_class VARCHAR(20),
  address_lifecycle VARCHAR(20),
  gd2000_xcoord NUMERIC(20, 8),
  gd2000_ycoord NUMERIC(20, 8)
);
