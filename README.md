# NZ & AU Address Autocomplete and Validation API

Address search and verification for New Zealand and Australia, from the official open datasets:

- **New Zealand:** LINZ's *NZ Addresses* (LINZ Data Service layer 105689), refreshed weekly.
- **Australia:** Geoscape's *G-NAF Core* from data.gov.au, refreshed quarterly.

What it does:
- **Autocomplete:** forgiving. Words can come in any order, small typos are fine, macrons and capitals don't matter, and
  "St" and "Street" are the same.
- **Units, written any way:** "2/14", "Flat 2, 14", "Unit 2 14", "Apt 2 14".
- **Verify:** is this an address on the register?
- **Lookup by ID.**
- **API keys and plans:** per-key daily limits, and optional billing.

The stack:
- **FastAPI** for the API.
- **PostgreSQL** with `pg_trgm`, for the data and search.
- **Redis**, for the daily request counts.
- **A Python importer**, for LINZ and G-NAF.
- **Next.js**, for an admin demo.

## Running it

It's built to run on one VM behind a TLS reverse proxy (Caddy, nginx, or a platform's HTTPS edge). Compose publishes
only the API, and only on `127.0.0.1:${API_PORT}`. PostgreSQL and Redis stay on the compose network.

```bash
git clone https://github.com/MSNFernando/NZ-Address-Autocomplete-Validation-API.git
cd NZ-Address-Autocomplete-Validation-API
cp sample.env .env && chmod 600 .env    # fill in the passwords, ADMIN_TOKEN, ALLOWED_ORIGINS, LINZ_API_KEY
docker compose up -d --build            # migrates the database on start
docker compose --profile tools run --rm importer nz    # LINZ
docker compose --profile tools run --rm importer au    # G-NAF Core (see Sizing for how long)
curl -s https://addresses.example.nz/api/status
```

A minimal Caddyfile:

```
addresses.example.nz {
    reverse_proxy 127.0.0.1:3001
}
```

### Settings (`.env`)

| Setting | |
|---|---|
| `POSTGRES_PASSWORD`, `REDIS_PASSWORD` | Required. Compose won't start without them. |
| `ADMIN_TOKEN` | Required, at least 32 characters. Used for key management. |
| `ALLOWED_ORIGINS` | Sites allowed to call the API from a browser: comma-separated exact origins. Empty means none. `*` is refused. |
| `API_PORT` | Loopback port for the proxy. Default 3001. |
| `LINZ_API_KEY` | A LINZ Data Service key with export access, for `importer nz`. |
| `GNAF_CORE_URL` | Optional. A specific G-NAF Core zip. By default, the newest is found on data.gov.au. |
| `BILLING_PROVIDER` | `none` (default: the admin manages keys) or `stripe`. |
| `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`, `STRIPE_PRICE_<PLAN>` | With `BILLING_PROVIDER=stripe`. Each price is mapped to its plan. |

No credential is ever accepted in a URL. Any request with `admin_token`, `api_key`, `key`, `token` or `access_token` in
its query string is refused (`400 credentials_in_url`).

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
billing provider maps prices onto plans.

| Plan | Requests per day (UTC) |
|---|---|
| `free` | 100 |
| `starter_monthly`, `starter_annual` | 1,000 |
| `pro_monthly`, `pro_annual` | 10,000 |
| `enterprise_monthly`, `enterprise_annual` | 100,000 |

## The API

Every address call takes the key as `Authorization: Bearer nza_live_…`, and `country` is `NZ` (the default) or `AU`.
Errors are always `{"error": {"code", "message"}}`. Interactive docs are at `/api/docs`.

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

- **NZ (LINZ NZ Addresses, layer 105689):** the LDS export API (`LINZ_API_KEY`) exports the layer as CSV. Only current
  addresses are loaded. Licence: CC BY 4.0. Attribution: *"Sourced from the LINZ Data Service and licensed for reuse
  under CC BY 4.0."*
- **AU (G-NAF Core):** the newest zip is found through data.gov.au's catalogue. Only principal addresses are loaded:
  aliases are other names for the same address, and retired ones are in a separate file. Licence: the Open G-NAF Core
  End User Licence Agreement, which is based on CC BY 4.0 **but restricts using the data to send mail**. Read it
  before offering AU verification for mailing. Attribution: *"Incorporates or developed using G-NAF Core © Geoscape
  Australia licensed by the Commonwealth of Australia under the Open G-NAF Core End User Licence Agreement."*
- **From a file:**
  1. Put the file in `./data`.
  2. Run `docker compose --profile tools run --rm importer nz --file /data/nz-addresses.csv` (CSV or zip). For
     Australia, use `importer au --file /data/G-NAF_Core.zip`.

**Schedule** (cron on the host, as the user that runs compose):

```cron
# NZ weekly, Sunday 03:00
0 3 * * 0   cd /srv/address-api && docker compose --profile tools run --rm importer nz >> /var/log/address-import.log 2>&1
# AU quarterly (G-NAF releases in Feb, May, Aug, Nov), the 20th of the month after, 03:30
30 3 20 3,6,9,12 *   cd /srv/address-api && docker compose --profile tools run --rm importer au >> /var/log/address-import.log 2>&1
```

A failed run leaves the current data in place. Check `/api/status` (`refreshed_at`) from your monitoring.

## Sizing

SIZING_PLACEHOLDER

## Development

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
pytest          # starts PostgreSQL in Docker (testcontainers); NZ and AU fixtures in tests/fixtures
```

CI (`.github/workflows/ci.yml`) runs the tests, builds the images and builds the demo frontend on every push and pull
request.
