# Website

The NZ Address API's public site: landing page with a live search, pricing, docs (generated API reference from
`../openapi/address-api.yaml`), `llms.txt`, `llms-full.txt`, a Claude skill, and the account and admin screens.
Astro, static output, with React only for the interactive parts (the search demo, account, admin).

```sh
npm ci
npm run dev        # http://localhost:4321
npm test           # vitest: the API client, the search combobox, the skill
npm run check      # astro check (types)
npm run build      # dist/, ready for a bucket
```

Settings, read at build time:

| Variable | Meaning |
|---|---|
| `SITE` | The public address, for absolute links in llms.txt. |
| `PUBLIC_API_BASE` | Where the API answers. Empty: the same origin. |
| `PUBLIC_DEMO_KEY` | The landing demo's key: a key with a small allowance, used only for the demo. |

- The product's name, plans and navigation are in `src/lib/site.ts` (the name is a working name).
- Design: the Unicron Group Design System's tokens (`src/styles/tokens.css`, light and dark) with layout ideas from
  the Ferrow theme (planner-grid hero, mono eyebrows, tone bands, inverse footer). Fonts are self-hosted.
- After changing the docs, run `node scripts/skill-reference.mjs` so the skill's reference matches (a test checks).
- The OpenAPI spec and Postman collection are copied from `../openapi/` and `../postman/` at build time; when
  they're missing the pages say so and the build still passes.
