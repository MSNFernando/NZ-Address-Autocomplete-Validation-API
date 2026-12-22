---
layout: ../../layouts/Docs.astro
title: Address by ID
description: GET /api/address/{address_id} reads one address again by its ID.
---

```
GET /api/address/NZ:2093847
Authorization: Bearer <key>
```

Answers with the address, in the same shape as autocomplete's results, or `404 not_found` when there's no such ID (an address retired from the register, say).

IDs start with the country: `NZ:` and the LINZ address ID, or `AU:` and the G-NAF persistent identifier. They stay the same while the address exists, so save the ID beside the address and read it again to see whether anything has changed.
