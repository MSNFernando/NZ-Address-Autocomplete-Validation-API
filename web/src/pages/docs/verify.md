---
layout: ../../layouts/Docs.astro
title: Verify
description: GET /api/verify checks an address against the official register before you save it.
---

```
GET /api/verify?country=NZ&address=Flat+2,+14+Kauri+Street,+Te+Aro,+Wellington+6011
Authorization: Bearer <key>
```

The answer always has `valid`, `address` and `suggestions`. When it matches:

```json
{ "query": "…", "country": "NZ", "valid": true, "address": { "id": "NZ:2093847", "full_address": "…", "...": "…" }, "suggestions": [] }
```

When it doesn't, `address` is `null` and up to three of the closest addresses come back as suggestions:

```json
{ "query": "…", "country": "NZ", "valid": false, "address": null, "suggestions": [ { "id": "NZ:2093847", "full_address": "…" } ] }
```

## Verify before you save

Check on your **server**, when the form is submitted, not only in the browser:

1. If the person chose from autocomplete, you have the `id`. Read it with [address by ID](/docs/addresses/) and compare it with what was submitted.
2. Otherwise verify the typed address. If it's `valid`, save the returned parts and `id`.
3. If it isn't, show the suggestions ("Did you mean…?") and let the person confirm their own address anyway: new builds and rural addresses can take time to reach the register.

Never block a sale or a sign-up only because an address didn't verify.
