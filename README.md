# NZ & AU Address Autocomplete and Validation API

Address search and verification for New Zealand and Australia, from the official open datasets:

- **New Zealand:** LINZ's *NZ Addresses* (LINZ Data Service layer 123113), refreshed weekly.
- **Australia:** Geoscape's *G-NAF Core* from data.gov.au, refreshed quarterly.

What it does:
- **Autocomplete:** forgiving. Words can come in any order, small typos are fine, macrons and capitals don't matter, and
  "St" and "Street" are the same.
- **Units, written any way:** "2/14", "Flat 2, 14", "Unit 2 14", "Apt 2 14".
- **Verify:** is this an address on the register?
- **Lookup by ID.**
- **API keys and plans:** per-key daily limits, counted in PostgreSQL, and paid plans through LimeStation.

The stack:
- **FastAPI** for the API: one small container, non-root and read-only.
- **PostgreSQL 17** with `pg_trgm`, for the data, the search and the per-key request counts. There's no Redis.
- **A Python importer**, for LINZ and G-NAF.
- **Next.js**, for an admin demo.

## Running it in production

The shape:
- **The API:** one container on an Ubuntu VM, behind a TLS edge (Caddy, nginx, or a platform's HTTPS edge). It listens
  only on `127.0.0.1:${API_PORT}`.
- **The data:** a managed PostgreSQL 17, reached over the private network with TLS.
- **The importer:** runs on demand from cron.

1. **Once, a database admin** creates the database and its user, then the one extension the API needs:
   ```sql
   CREATE ROLE address_api LOGIN PASSWORD '…';
   CREATE DATABASE addresses OWNER address_api;
   \c addresses
   CREATE EXTENSION IF NOT EXISTS pg_trgm;
   ```
   The API's user needs no superuser rights. It owns its tables, and creates, renames and drops them during refreshes.
   PostGIS, `unaccent`, `pgcrypto` and `uuid-ossp` aren't needed: search folds macrons with the built-in
   `translate()`, and IDs use the built-in `gen_random_uuid()`.
2. **On the VM:**
   ```bash
   git clone https://github.com/MSNFernando/NZ-Address-Autocomplete-Validation-API.git /srv/address-api && cd /srv/address-api
   cp deploy/production.env.example deploy/.env && chmod 600 deploy/.env    # DATABASE_URL, DATABASE_SSLMODE, ADMIN_TOKEN, …
   docker compose -f deploy/compose.production.yml --env-file deploy/.env up -d --build    # migrates on start
   docker compose -f deploy/compose.production.yml --env-file deploy/.env --profile tools run --rm importer nz
   docker compose -f deploy/compose.production.yml --env-file deploy/.env --profile tools run --rm importer au
   ```
3. **The edge** sends `https://addresses.example.nz` to `127.0.0.1:3001`. With Caddy:
   ```
   addresses.example.nz {
       reverse_proxy 127.0.0.1:3001
   }
   ```

The image has a healthcheck (`/api/status`).

**Local development:** `cp sample.env .env`, then `docker compose up -d --build`. This runs PostgreSQL 17 (PostGIS) in a
container, with `pg_trgm` created by `deploy/initdb/`. Then run `docker compose --profile tools run --rm importer nz
--file /data/…`.

### Settings

| Setting | |
|---|---|
| `DATABASE_URL` | The managed PostgreSQL: `postgresql://user:password@host:5432/addresses`. |
| `DATABASE_SSLMODE` | `require` (the default: encrypted), `verify-full` (encrypted, and the server's certificate and name are checked) or `disable` (local development only). |
| `DATABASE_SSLROOTCERT` | For `verify-full`: the database's CA certificate (put it in `deploy/certs/`, use `/certs/db-ca.pem`). |
| `ADMIN_TOKEN` | Required, at least 32 characters. Used for key management. |
| `ALLOWED_ORIGINS` | Sites allowed to call the API from a browser: comma-separated exact origins. Empty means none. `*` is refused. |
| `API_PORT` | Loopback port for the edge. Default 3001. |
| `LINZ_API_KEY` | A LINZ Data Service key with export access, for `importer nz`. |
| `GNAF_CORE_URL` | Optional. A specific G-NAF Core zip. By default, the newest is found on data.gov.au. |
| `BILLING_PROVIDER` | `none` (default: the admin manages keys) or `limestation`. |
| `LIMESTATION_URL` | LimeStation's API. Default: the sandbox, `https://sandbox-api.limestation.unicrongroup.com`. |
| `LIMESTATION_SECRET_KEY`, `LIMESTATION_WEBHOOK_SECRET`, `LIMESTATION_BRAND` | From LimeStation's dashboard: the secret key (`sk_test_…`), the signing secret of the webhook endpoint pointing at `/webhook/limestation` (`whsec_…`), and the brand (`brd_…`). |
| `SITE_URL` | Where customers come back to after paying (the website). |
| `PLAN_PRICES` | Plans for sale and their prices in cents, NZD, each period: `starter_monthly=1900,pro_monthly=3900,enterprise_monthly=6900,starter_annual=18240,pro_annual=37440,enterprise_annual=66240` (the current prices; yearly is 20% off). Unpriced plans aren't sold. |
| `BILLING_GRACE_DAYS`, `BILLING_RETRY_DAYS` | A failed renewal keeps the plan 30 days, retried after 1, 3, 7 and 14 days (the defaults). |

No credential is ever accepted in a URL. Any request with `admin_token`, `api_key`, `key`, `token` or `access_token` in
its query string is refused (`400 credentials_in_url`).

What's typed isn't logged either: the access log keeps each request's path and drops its query string (`q`,
`address`), and Docker keeps at most 3 × 10 MB of the API's log.

## Keys and plans

Keys look like `nza_live_…` or `nza_test_…`:
- each key is shown once, when it's created;
- only its SHA-256 hash is stored;
- key management needs the admin token, sent as `Authorization: Bearer <ADMIN_TOKEN>`.

```bash
A="Authorization: Bearer $ADMIN_TOKEN"
curl -s -X POST https://addresses.example.nz/api/admin/keys -H "$A" -H 'Content-Type: application/json' \
     -d '{"email": "dev@shop.example.nz", "plan": "starter_monthly", "name": "shop checkout"}'
curl -s "https://addresses.example.nz/api/admin/keys?email=dev@shop.example.nz" -H "$A"   # prefix, plan, last used: never the key
curl -s -X PUT https://addresses.example.nz/api/admin/keys/<id>/plan -H "$A" -H 'Content-Type: application/json' -d '{"plan": "pro_monthly"}'
curl -s -X DELETE https://addresses.example.nz/api/admin/keys/<id> -H "$A"                # revoke
curl -s https://addresses.example.nz/api/admin/usage -H "$A"                              # today's requests per key
```

Plans are rows in the `plans` table, which is the one list. The rate limiter reads each plan's `daily_limit`, and the
plans' prices come from `PLAN_PRICES`. Requests are counted in `usage_counts` (one row per key per UTC day, one
atomic upsert per request). Old days can be deleted whenever you like.

| Plan | Requests per day (UTC) |
|---|---|
| `free` | 100 |
| `starter_monthly`, `starter_annual` | 1,000 |
| `pro_monthly`, `pro_annual` | 10,000 |
| `enterprise_monthly`, `enterprise_annual` | 100,000 |

## Billing (LimeStation)

With `BILLING_PROVIDER=limestation`, customers pay for a plan through LimeStation, UG's payment platform. It works the
way NewTab's billing does:

1. **Checkout.** The customer calls `POST /api/billing/checkout {"plan": "pro_monthly"}` with their key, and is sent
   to the returned `url`. That's LimeStation's payment page. It takes the first period's payment and saves the card
   under a consent ("Charged NZ$… each month until cancelled").
2. **Confirmation.** LimeStation's signed webhook (`/webhook/limestation`) confirms the payment. If the webhook hasn't
   arrived yet, the customer's next `GET /api/billing` asks LimeStation. Then every key of the customer moves to the
   plan.
3. **Renewals** are charged here, server-side, every few minutes as they fall due. Each is a `POST /v1/payments` with
   the saved card, `reason: renewal_fixed` and its own `Idempotency-Key`, so a charge sent again after a timeout is
   still one charge.
4. **Failures:** the plan is kept through a 30-day grace period. The renewal is retried as LimeStation's
   `retry_advice` allows, after 1, 3, 7 and 14 days. When the grace runs out, the keys go back to free. A payment
   that's `in_doubt` is never charged again.
5. **Cancelling** (`POST /api/billing/cancel`) revokes the consent. The plan runs to the end of the period that's
   paid.
6. **Receipts** are LimeStation's. `GET /api/billing` lists them with their links.

Webhooks are verified as LimeStation's docs say: an HMAC-SHA256 of `{t}.{body}`, compared in constant time, and
refused if more than 5 minutes old. Each event is handled once.

To set it up:
1. In LimeStation, create the organisation and brand.
2. Add a webhook endpoint for `https://addresses.example.nz/webhook/limestation`, with these events:
   - `checkout_session.completed` and `checkout_session.expired`;
   - `payment.succeeded`, `payment.failed` and `payment.in_doubt`;
   - `consent.revoked` and `payment_method.removed`;
   - `receipt.created`.
3. Put its keys in `deploy/.env`.

## The API

Every address call takes the key as `Authorization: Bearer nza_live_…`, and `country` is `NZ` (the default) or `AU`.
Errors are always `{"error": {"code", "message"}}`. Every response to a keyed request carries `X-RateLimit-Limit`,
`X-RateLimit-Remaining` and `X-RateLimit-Reset`; over the day's allowance, `429 limited` with `Retry-After`.

**The description, for integrating:**

| | |
|---|---|
| [`openapi/address-api.yaml`](openapi/address-api.yaml) | OpenAPI 3.1, the public endpoints. Written by hand, it's the one source of truth: the API serves it at `/api/openapi.json` and `/api/openapi.yaml`, with Swagger UI at `/api/docs`, and the tests check it matches the code (every route, parameter and response schema). Linted with Spectral in CI. |
| [`openapi/address-api-admin.yaml`](openapi/address-api-admin.yaml) | Internal: key management and billing webhooks. Not served. |
| [`postman/address-api.postman_collection.json`](postman/address-api.postman_collection.json) | A Postman collection built from the spec (NZ and AU examples), with [`postman/address-api.postman_environment.json`](postman/address-api.postman_environment.json) for `{{baseUrl}}` and `{{apiKey}}`. After changing the spec: `cd postman && npm ci && npm run build`. CI fails if it's out of date. |

**Autocomplete:** `GET /api/autocomplete?q=2/14 smith st otahuhu&country=NZ&limit=10` (`limit` is 1 to 20).

```json
{"query": "2/14 smith st otahuhu", "country": "NZ", "results": [{
  "id": "NZ:1012", "country": "NZ", "full_address": "Flat 2, 14 Smith Street, Ōtāhuhu, Auckland",
  "building_name": null, "unit": "Flat 2", "level": null, "number": "2/14", "number_first": 14, "number_last": null,
  "number_prefix": null, "number_suffix": null, "road": "Smith Street", "road_name": "Smith", "road_type": "Street",
  "road_suffix": null, "suburb_locality": "Ōtāhuhu", "town_city": "Auckland", "territorial_authority": "Auckland",
  "state": null, "postcode": "1062", "latitude": -36.947, "longitude": 174.843}]}
```

How it searches:
- **Normalising:** what's typed and every address are normalised the same way:
  - lower case, with macrons and accents folded;
  - apostrophes and punctuation dropped;
  - road types abbreviated, so Street and St match either way, as do Mount and Mt;
  - units rewritten to `unit/number`.
- **Matching:** each word of 3 or more letters must be like a word in the address, in any order (trigram word
  similarity, indexed). Shorter words must start a word. `%` and `_` are never wildcards.
- **Typos:** if nothing matches, a forgiving pass runs. It's looser, and one word may miss, so "smtih st otahuhu" still
  finds Smith Street.
- **Ranking:**
  1. the exact unit and number;
  2. that number;
  3. addresses that start with what's typed;
  4. how alike the words are.

**Verify:** `GET /api/verify?address=Flat 2, 14 Smith Street, Otahuhu, Auckland`
- On the register: `{"valid": true, "address": {…}, "suggestions": []}`.
- Not on it: `{"valid": false, "address": null, "suggestions": [up to 3]}`.
- Case, macrons, punctuation, road-type spelling and the unit format don't matter, and a postcode on the end is allowed.

**Lookup:** `GET /api/address/NZ:1012` or `GET /api/address/AU:GAVIC411711441`. IDs are unique across countries:
`NZ:<LINZ address_id>` and `AU:<G-NAF ADDRESS_DETAIL_PID>`.

**Status (no key):** `GET /api/status` gives each country's address count, when it was last refreshed, and the release.

## Data, refresh and licences

The importer loads into `<table>_staging`, builds its indexes, then swaps it in within one short transaction, so the
API never sees half-loaded data. A load with under half the current rows is refused unless `--force` is given, which
guards against a truncated download. Every run is recorded in `data_refreshes`, and `/api/status` shows the latest.

- **NZ (LINZ NZ Addresses, layer 123113):** the LDS export API (`LINZ_API_KEY`) exports the layer as CSV. Only current
  addresses are loaded. Licence: CC BY 4.0. Attribution: *"Sourced from the LINZ Data Service and licensed for reuse
  under CC BY 4.0."*
- **AU (G-NAF Core):** the newest zip is found through data.gov.au's catalogue. Only principal addresses are loaded:
  aliases are other names for the same address, and retired ones are in a separate file. Licence: the Open G-NAF Core
  End User Licence Agreement, which is based on CC BY 4.0 **but restricts using the data to send mail**. Read it
  before offering AU verification for mailing. Attribution: *"Incorporates or developed using G-NAF Core © Geoscape
  Australia licensed by the Commonwealth of Australia under the Open G-NAF Core End User Licence Agreement."*
- **From a file:**
  1. Put the file in `./data` (it's ignored by git).
  2. Run `docker compose --profile tools run --rm importer nz --file /data/nz-addresses.csv` (CSV or zip). For
     Australia, use `importer au --file /data/G-NAF_Core.zip`.

**Schedule** (cron on the VM, as the user that runs compose):

```cron
C="docker compose -f deploy/compose.production.yml --env-file deploy/.env --profile tools run --rm importer"
# NZ weekly, Sunday 03:00
0 3 * * 0   cd /srv/address-api && $C nz >> /var/log/address-import.log 2>&1
# AU quarterly (G-NAF releases in Feb, May, Aug, Nov), the 20th of the month after, 03:30
30 3 20 3,6,9,12 *   cd /srv/address-api && $C au >> /var/log/address-import.log 2>&1
```

A failed run leaves the current data in place. Check `/api/status` (`refreshed_at`) from your monitoring.

## Sizing

Measured on PostgreSQL 17, on 2 million synthetic Australian-style addresses (a deliberately small vocabulary, which is
harder on a trigram index than real data):

**Sizes:** 365 bytes per address in all.

| | Per address |
|---|---|
| Table | 219 bytes |
| Trigram index | 64 bytes |
| Prefix index | 27 bytes |
| Primary key | 55 bytes |

**Search times** (`EXPLAIN ANALYZE`, best of 5). Every search uses the trigram or prefix index; none sorts all its
matches.

| Query | Time |
|---|---|
| Number, street and locality (pass 1) | 96 ms |
| With a typo (pass 2, which runs only when pass 1 finds nothing) | 95 ms |
| A single fuzzy word | 156 ms |
| A single common word | 62 ms |
| A short prefix | 3 ms |

**Loading:** 2 million rows took about 8 minutes to load and 1.5 minutes to index. Most of the load time goes on
normalising each address.

Estimated for the full data. Real addresses have more varied words, so their trigram index is larger: allow about
twice the synthetic size.

| | NZ (~2.4M current) | AU (~15.5M principal) | Both |
|---|---|---|---|
| Disk (table and indexes) | ~1 to 1.3 GB | ~6 to 8 GB | ~7 to 9 GB |
| Extra disk during a refresh (old and new side by side, plus the download) | +1.3 GB | +8 GB, plus ~2 GB zip | |
| Trigram indexes (keep these in memory) | ~0.3 GB | ~1.5 to 2.3 GB | ~2.5 GB |
| Import time | ~10 minutes | ~1 hour | |

**Recommended managed PostgreSQL:**
- **For NZ and AU:** 2 vCPU, 8 GB RAM (about 2 GB `shared_buffers` and an effective cache that holds the trigram
  indexes), 30 GB of storage, and `maintenance_work_mem` of 512 MB for the AU index build.
- **For NZ alone:** 2 GB of RAM and 5 GB of storage.

**Searches on AU:** expect roughly 0.1 to 0.5 s at the 95th percentile. Each search is capped by a 2 s statement
timeout.

**The API container** needs about 150 MB of RAM (limited to 512 MB in `deploy/compose.production.yml`).

## Development

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
pytest          # starts PostgreSQL in Docker (testcontainers); NZ and AU fixtures in tests/fixtures
```

CI (`.github/workflows/ci.yml`) runs the tests, builds the images and builds the demo frontend on every push and pull
request.
