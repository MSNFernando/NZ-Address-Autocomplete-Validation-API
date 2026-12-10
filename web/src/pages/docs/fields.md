---
layout: ../../layouts/Docs.astro
title: NZ and AU fields
description: The fields each address has, and how New Zealand and Australian addresses differ.
---

Every field is always present; parts an address doesn't have, or that don't apply to its country, are `null`.

| Field | New Zealand | Australia |
|---|---|---|
| `id` | `NZ:` and the LINZ address ID | `AU:` and the G-NAF persistent identifier |
| `country` | `NZ` | `AU` |
| `full_address` | As the register writes it | Written out from its parts |
| `building_name` | When it has one | When it has one |
| `unit` | The unit's number or letter: "2" | The same |
| `unit_type` | "Flat", "Unit", "Apartment", "Shop" | The same |
| `level` | "Level 5" | "Level 5" |
| `number` | The street number only: "14", "12A", "7-9" (never the unit or level) | The same |
| `number_first`, `number_last` | The number, and the end of a range ("7-9") | The same |
| `number_prefix`, `number_suffix` | "A" in "12A" | The same |
| `road` | "Kauri Street" | "Smith Street" |
| `road_name`, `road_type`, `road_suffix` | The road's parts | The road's parts |
| `suburb_locality` | Suburb or locality ("Te Aro") | Locality |
| `town_city` | Town or city | `null` |
| `territorial_authority` | The council | `null` |
| `state` | `null` | NSW, VIC, QLD, WA, SA, TAS, NT, ACT or OT |
| `postcode` | Four digits | Four digits |
| `latitude`, `longitude` | WGS 84 | GDA (close to WGS 84) |

`full_address` is ready to show as it is. To fill a form's own fields:

- **Street line:** with a `unit`, "{unit_type} {unit}, {number} {road}" ("Flat 2, 14 Kauri Street"); without, "{number} {road}".
- Then `suburb_locality`, `town_city` (NZ) or `state` (AU), and `postcode`.
