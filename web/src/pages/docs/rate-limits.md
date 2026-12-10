---
layout: ../../layouts/Docs.astro
title: Rate limits
description: Daily allowances by plan, and how to stay within them.
---

Each key has a daily allowance, reset at midnight UTC (noon or 1 pm in New Zealand). Every response says where you are:

| Header | Meaning |
|---|---|
| `X-RateLimit-Limit` | The day's allowance. |
| `X-RateLimit-Remaining` | What's left today. |
| `X-RateLimit-Reset` | When it resets. |

Over the allowance, requests are answered `429 limited` with `Retry-After` until the reset.

| Plan | Lookups a day |
|---|---|
| Free | 100 |
| Starter | 1,000 |
| Pro | 10,000 |
| Enterprise | 100,000 |

Every autocomplete, verify and address request counts as one lookup. To use fewer:

- **Wait for a pause** (250 ms) before searching, and search only from 2 characters.
- **Stop searching once an address is chosen.**
- **Cache** what your own server has already looked up for a few minutes.
