---
name: address-api
description: Add New Zealand or Australian address autocomplete and address verification to a form using the NZ Address API. Use when building or changing a checkout, sign-up, delivery or contact form that collects a physical address in NZ or AU, or when the user mentions the NZ Address API, LINZ addresses, G-NAF, or address autocomplete/validation for NZ or Australia.
---

# Adding address autocomplete and verification with the NZ Address API

The API finds NZ and AU addresses as people type (`GET /api/autocomplete`), checks an address (`GET /api/verify`) and reads one by ID (`GET /api/address/{address_id}`). Every address comes back in parts. Full reference: `references/api.md`. Spec: `/openapi/address-api.yaml` on the docs site.

## Rules (follow all of them)

1. **The key never goes in browser code or in a URL** (the API refuses keys in URLs with `400 credentials_in_url`). Add a small server route that adds `Authorization: Bearer ${process.env.ADDRESS_API_KEY}` and passes the search on. Read the key from the environment; never write it into source, tests, logs or chat. If there's no key yet, tell the user to create one in their account and add `ADDRESS_API_KEY` to their environment.
2. **Debounce**: search 250 ms after typing stops, only from 2 characters, and stop once an address is chosen. Ignore answers to older searches (keep a counter or abort the previous request).
3. **Country**: send `country=NZ` or `country=AU`. Pick it from the form's country field if there is one; default to NZ only when the form is NZ-only.
4. **Fill the form's own fields** from the chosen result's parts and keep them editable: street line = `unit` present ? `"{unit_type} {unit}, {number} {road}"` ("Flat 2, 14 Kauri Street") : `"{number} {road}"` (`unit` is just "2", `unit_type` "Flat", `number` the street number only); then `suburb_locality`, `town_city` (NZ) or `state` (AU), `postcode`. Save the address `id` in a hidden field and store it with the address.
5. **Accessible combobox**: `role="combobox"`, `aria-autocomplete="list"`, `aria-expanded`, `aria-controls`, `aria-activedescendant`; a `role="listbox"` of `role="option"` items with `aria-selected`; ArrowUp/ArrowDown move, Enter chooses, Escape closes. Prevent `mousedown` default on options so the input keeps focus.
6. **Never block the form**: on any error (network, 429, 5xx) close the list and let people type the address themselves. An empty result list is not an error.
7. **Verify on the server before saving**: if an `id` was chosen, read it with `/api/address/{address_id}`; otherwise call `/api/verify`. If not valid, offer the `suggestions` and still let the person confirm their own address (new and rural addresses can lag the register). Don't reject a sale or sign-up only for that.
8. **Don't log or store what people type** beyond the chosen address.
9. **Australian results (G-NAF Core) mustn't be used to send mail** (a licence condition): fine for entering and checking addresses, not for mailing lists.

## Steps

1. Find the form and its address fields; note the framework (plain HTML, React, Vue, server-rendered) and where server routes live.
2. Add the server route that passes searches on (rule 1). Example in `references/api.md`.
3. Add the autocomplete input above the existing fields, following rules 2 to 6. Reuse the examples in `references/api.md` (plain JS and React), adapted to the project's style and components.
4. Add verification where the form is handled on the server (rule 7). Handle `429 limited` (daily allowance, resets midnight UTC) like any error: fall back to manual entry.
5. Test: typing "2/14 kauri st" lists units at 14 Kauri Street; arrow keys and Enter choose; the fields fill; with the API unreachable the form still submits; the key appears nowhere in the browser bundle (search the build output for `nza_`).
