// llms.txt (llmstxt.org): what an AI agent needs to integrate the API correctly, with links to the rest.
import type { APIContext } from 'astro';
import { docs, docUrl } from '../lib/docs';
import { site } from '../lib/site';

export function GET({ site: base }: APIContext) {
  const url = (p: string) => new URL(p, base ?? 'http://localhost').href;
  const text = `# ${site.name}

> ${site.tagline} Find addresses as people type, check an address before saving it, and read one by ID. Every address comes back in parts (unit, number, street, suburb, city or state, postcode, coordinates) with a stable ID. Data: LINZ (New Zealand, weekly) and G-NAF (Australia, quarterly).

## Essentials

- Base URL: ${site.apiBase || 'https://api.[YOUR DOMAIN]'}
- Auth: \`Authorization: Bearer <key>\`. Keys start \`nza_live_\` (or \`nza_test_\`).
- Never put a key in browser code or in a URL. Call the API from a server route that reads the key from the environment (for example ADDRESS_API_KEY) and passes searches on.
- \`GET /api/autocomplete?country=NZ|AU&q=<typed text, 2-200 chars>&limit=1..20\` → \`{"query", "country", "results": [Address]}\`. Debounce 250 ms, from 2 characters; stop once an address is chosen.
- \`GET /api/verify?country=NZ|AU&address=<text>\` → \`{"query", "country", "valid", "address": Address|null, "suggestions": [Address] (up to 3)}\`.
- \`GET /api/address/{address_id}\` → Address, or 404. IDs: \`NZ:<LINZ id>\` or \`AU:<G-NAF PID>\`.
- \`GET /api/status\` → when each country's data was refreshed (no key needed).
- Address fields (all present, null when not applicable): id, country, full_address, building_name, unit ("2"), unit_type ("Flat"), level, number (the street number only: "14", "12A"), number_first, number_last, number_prefix, number_suffix, road ("Kauri Street"), road_name, road_type, road_suffix, suburb_locality, town_city (NZ), territorial_authority (NZ), state (AU), postcode, latitude, longitude.
- Street line for a form: unit present → "{unit_type} {unit}, {number} {road}" ("Flat 2, 14 Kauri Street"); otherwise "{number} {road}".
- Errors: \`{"error": {"code", "message"}}\`; 400 invalid, 400 credentials_in_url (never put a key in a URL), 401 unauthorised, 403 forbidden, 404 not_found, 429 limited (daily allowance, resets midnight UTC; see X-RateLimit-* and Retry-After headers).
- Australian data is G-NAF Core, whose licence restricts using it to send mail.
- Fill the form's own fields from the parts and keep them editable; save the id. On any error, let people type the address themselves. Verify on the server before saving, but never block a sale or sign-up because an address didn't verify.

## Docs

${docs.map((d) => `- [${d.title}](${docUrl(base, d.slug)}): ${d.description}`).join('\n')}
- [API reference](${url('/docs/reference/')}): every endpoint, from the OpenAPI spec

## Machine-readable

- [OpenAPI spec](${url('/openapi/address-api.yaml')})
- [Postman collection](${url('/postman/address-api.postman_collection.json')})
- [All docs in one file](${url('/llms-full.txt')})
- [Claude skill for adding autocomplete and verify to a form](${url('/skills/address-api.zip')})

## Optional

- [Pricing](${url('/pricing/')}): plans by lookups a day
- [Data sources and licences](${docUrl(base, 'data')})
`;
  return new Response(text, { headers: { 'Content-Type': 'text/plain; charset=utf-8' } });
}
