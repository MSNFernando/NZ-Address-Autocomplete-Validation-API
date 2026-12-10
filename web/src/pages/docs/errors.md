---
layout: ../../layouts/Docs.astro
title: Errors
description: What each error means, and what to do.
---

Errors always come back as JSON with a code and a message for a person to read:

```json
{ "error": { "code": "invalid", "message": "q needs at least 2 characters." } }
```

| Status | `code` | What to do |
|---|---|---|
| 400 | `invalid` | Fix the request: the message says which parameter. |
| 400 | `credentials_in_url` | A key was put in the URL. Send it in `Authorization: Bearer …` instead, and replace that key: URLs end up in logs. |
| 401 | `unauthorised` | Send a key in `Authorization: Bearer …`, or check it. |
| 403 | `forbidden` | The key is revoked or inactive. |
| 404 | `not_found` | No address with that ID. |
| 429 | `limited` | The key's daily allowance is used up. See [rate limits](/docs/rate-limits/). |
| 5xx | | Try again shortly; meanwhile let people type the address in. |

Whatever the error, the form should keep working: autocomplete helps people, it mustn't stop them.
