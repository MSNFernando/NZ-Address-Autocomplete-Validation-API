---
layout: ../../layouts/Docs.astro
title: Quickstart
description: Get a key and make your first address search in a few minutes.
---

The NZ Address API finds New Zealand and Australian addresses as people type, checks addresses before you save them, and returns each one in its parts: unit, number, street, suburb, city or state, postcode and coordinates.

## 1. Get a key

[Sign in](/account/) with your email address and create a key under **API keys**. Copy it when it's shown: it isn't shown again.

- Keys look like `nza_live_…` (or `nza_test_…`). Keep yours in your server's environment and send it in the `Authorization` header. Never put it in a URL (the API refuses it) or in a public web page.

## 2. Search

Send what the person typed, and the country (`NZ` or `AU`):

```sh
curl "https://api.[YOUR DOMAIN]/api/autocomplete?country=NZ&q=2/14+kauri+st" \
  -H "Authorization: Bearer $ADDRESS_API_KEY"
```

JavaScript (Node 18 or later, or a server route):

```js
const params = new URLSearchParams({ country: "NZ", q: "2/14 kauri st" });
const response = await fetch(`https://api.[YOUR DOMAIN]/api/autocomplete?${params}`, {
  headers: { Authorization: `Bearer ${process.env.ADDRESS_API_KEY}` },
});
if (!response.ok) throw new Error(`Address search failed: ${response.status}`);
const { results } = await response.json();
```

Python:

```python
import os, requests

r = requests.get(
    "https://api.[YOUR DOMAIN]/api/autocomplete",
    params={"country": "NZ", "q": "2/14 kauri st"},
    headers={"Authorization": f"Bearer {os.environ['ADDRESS_API_KEY']}"},
    timeout=5,
)
r.raise_for_status()
results = r.json()["results"]
```

## 3. Use the result

Each result looks like this:

```json
{
  "id": "NZ:2093847",
  "country": "NZ",
  "full_address": "Flat 2, 14 Kauri Street, Te Aro, Wellington 6011",
  "unit": "2", "unit_type": "Flat", "level": null, "number": "14",
  "road": "Kauri Street", "suburb_locality": "Te Aro", "town_city": "Wellington",
  "state": null, "postcode": "6011",
  "latitude": -41.2952, "longitude": 174.7756
}
```

(An illustration: the exact wording of `full_address` is the register's.)

Fill your form's own fields from the parts, and save the `id` beside them. Next:

- [Drop-in autocomplete](/docs/drop-in/) for a form, with debounce and keyboard handling.
- [Verify](/docs/verify/) an address before you save it.
- [NZ and AU fields](/docs/fields/): what differs between the countries.
