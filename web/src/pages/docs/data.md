---
layout: ../../layouts/Docs.astro
title: Data sources
description: Where the addresses come from, how fresh they are, and the licences.
---

## New Zealand: LINZ

Addresses come from Land Information New Zealand's **NZ Addresses** dataset, the official register of physical addresses, maintained with councils. It's refreshed weekly. Only current addresses are searched. LINZ holds physical addresses only, so PO Boxes and Private Bags aren't included.

> Sourced from the LINZ Data Service and licensed for reuse under the Creative Commons Attribution 4.0 International licence (CC BY 4.0).

## Australia: G-NAF Core

Australian addresses come from **G-NAF Core**, Geoscape Australia's open edition of the Geocoded National Address File, released quarterly and refreshed with each release.

> Incorporates or developed using G-NAF Core © Geoscape Australia licensed by the Commonwealth of Australia under the Open G-NAF Core End User Licence Agreement.

**G-NAF Core's licence restricts using it to send mail.** Use Australian results to help people enter and check addresses, not to build mailing lists or address mail.

## Freshness

Each refresh loads into a copy and is swapped in once it's checked, so searching never stops. `GET /api/status` says when each country was last refreshed.
