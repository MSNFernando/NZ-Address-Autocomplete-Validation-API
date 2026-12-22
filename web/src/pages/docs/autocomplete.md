---
layout: ../../layouts/Docs.astro
title: Autocomplete
description: GET /api/autocomplete returns ranked addresses for what someone has typed.
---

```
GET /api/autocomplete?country=NZ&q=2/14+kauri+st&limit=10
Authorization: Bearer <key>
```

| Parameter | Required | Meaning |
|---|---|---|
| `q` | yes | What the person typed, 2 to 200 characters. |
| `country` | no | `NZ` (the default) or `AU`. |
| `limit` | no | How many results, 1 to 20. The default is 10. |

The search is forgiving:

- **Any order:** "kauri st 12 te aro" finds 12 Kauri Street, Te Aro.
- **Typos and macrons:** "Otahuhu" finds Ōtāhuhu; a letter wrong still matches.
- **Abbreviations both ways:** St and Street, Rd and Road, Ave and Avenue, and so on.
- **Units:** "2/14 Smith St", "Flat 2, 14 Smith Street" and "Unit 2 14 Smith St" find unit 2 at number 14, and the exact unit comes first.

The answer:

```json
{ "query": "2/14 kauri st", "country": "NZ", "results": [ { "id": "NZ:2093847", "full_address": "…", "...": "…" } ] }
```

Results are ranked: exact unit and number matches first, then by how closely the words match. An empty `results` is not an error: the person may still be typing.

**Keep lookups low.** Search only after the person pauses (250 ms works well), and not again once they've chosen. The [drop-in example](/docs/drop-in/) does both.
