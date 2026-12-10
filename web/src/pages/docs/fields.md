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
| `unit` | With its type: "Flat 2", "Unit 12" | With its type |
| `level` | "Level 5" | "Level 5" |
| `number` | As written: "14", "2/14", "12A", "7-9" | As written |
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

- **Street line:** with a `unit`, "{unit}, {number_first}{number_suffix} {road}" ("Flat 2, 14 Kauri Street"); without, "{number} {road}". (`number` is as written, so for a flat it already says "2/14".)
- Then `suburb_locality`, `town_city` (NZ) or `state` (AU), and `postcode`.
