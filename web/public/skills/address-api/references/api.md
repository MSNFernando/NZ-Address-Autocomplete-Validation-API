# NZ Address API reference (for the address-api skill)

Base URL: https://api.[YOUR DOMAIN]. Auth: `Authorization: Bearer <key>`.

## Autocomplete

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

**Keep lookups low.** Search only after the person pauses (250 ms works well), and not again once they've chosen. The [drop-in example](#drop-in) does both.

## Verify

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

1. If the person chose from autocomplete, you have the `id`. Read it with [address by ID](#addresses) and compare it with what was submitted.
2. Otherwise verify the typed address. If it's `valid`, save the returned parts and `id`.
3. If it isn't, show the suggestions ("Did you mean…?") and let the person confirm their own address anyway: new builds and rural addresses can take time to reach the register.

Never block a sale or a sign-up only because an address didn't verify.

## Address by ID

```
GET /api/address/NZ:2093847
Authorization: Bearer <key>
```

Answers with the address, in the same shape as autocomplete's results, or `404 not_found` when there's no such ID (an address retired from the register, say).

IDs start with the country: `NZ:` and the LINZ address ID, or `AU:` and the G-NAF persistent identifier. They stay the same while the address exists, so save the ID beside the address and read it again to see whether anything has changed.

## NZ and AU fields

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

## Errors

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
| 429 | `limited` | The key's daily allowance is used up. See [rate limits](#rate-limits). |
| 5xx | | Try again shortly; meanwhile let people type the address in. |

Whatever the error, the form should keep working: autocomplete helps people, it mustn't stop them.

## Drop-in autocomplete

These examples call **your own server**, which adds the key and passes the search on. That keeps your key out of the browser: never put it in a web page.

## Your server: pass searches on

```js
// Express. The key stays here, in the environment.
app.get("/address-search", async (req, res) => {
  const params = new URLSearchParams({ country: req.query.country ?? "NZ", q: String(req.query.q ?? "") });
  const r = await fetch(`https://api.[YOUR DOMAIN]/api/autocomplete?${params}`, {
    headers: { Authorization: `Bearer ${process.env.ADDRESS_API_KEY}` },
  });
  res.status(r.status).type("application/json").send(await r.text());
});
```

## Plain HTML and JavaScript

```html
<label for="address">Address</label>
<input id="address" role="combobox" aria-autocomplete="list" aria-expanded="false"
       aria-controls="address-list" autocomplete="off">
<ul id="address-list" role="listbox" hidden></ul>

<!-- Your form's own fields, filled from the chosen address -->
<input name="street" id="street"> <input name="suburb" id="suburb">
<input name="city" id="city"> <input name="postcode" id="postcode">
<input type="hidden" name="address_id" id="address_id">

<script>
const input = document.getElementById("address");
const list = document.getElementById("address-list");
const field = (id) => document.getElementById(id);
let results = [], active = -1, timer, latest = 0;

input.addEventListener("input", () => {
  clearTimeout(timer);
  const q = input.value.trim();
  if (q.length < 2) return close();
  timer = setTimeout(async () => {
    const ticket = ++latest;
    try {
      const r = await fetch(`/address-search?country=NZ&q=${encodeURIComponent(q)}`);
      if (!r.ok) throw new Error(r.status);
      const body = await r.json();
      if (ticket !== latest) return;           // a newer search has started
      results = body.results; active = results.length ? 0 : -1; render();
    } catch { close(); }                     // the form still works: people type it in
  }, 250);
});

input.addEventListener("keydown", (e) => {
  if (list.hidden) return;
  if (e.key === "ArrowDown") { e.preventDefault(); active = (active + 1) % results.length; render(); }
  if (e.key === "ArrowUp") { e.preventDefault(); active = (active - 1 + results.length) % results.length; render(); }
  if (e.key === "Enter" && active >= 0) { e.preventDefault(); choose(results[active]); }
  if (e.key === "Escape") close();
});

function render() {
  list.innerHTML = "";
  results.forEach((a, i) => {
    const li = document.createElement("li");
    li.id = `address-opt-${i}`; li.setAttribute("role", "option"); li.textContent = a.full_address;
    li.setAttribute("aria-selected", String(i === active));
    li.addEventListener("mousedown", (e) => { e.preventDefault(); choose(a); });
    list.append(li);
  });
  list.hidden = results.length === 0;
  input.setAttribute("aria-expanded", String(!list.hidden));
  input.setAttribute("aria-activedescendant", active >= 0 ? `address-opt-${active}` : "");
}

function choose(a) {
  input.value = a.full_address;
  // "number" is as written ("2/14" for a flat), so with a unit use number_first and the suffix
  field("street").value = a.unit
    ? `${a.unit}, ${a.number_first ?? ""}${a.number_suffix ?? ""} ${a.road ?? ""}`.trim()
    : `${a.number ?? ""} ${a.road ?? ""}`.trim();
  field("suburb").value = a.suburb_locality ?? "";
  field("city").value = a.town_city ?? a.state ?? "";
  field("postcode").value = a.postcode ?? "";
  field("address_id").value = a.id;
  latest++; close();
}

function close() { results = []; active = -1; render(); }
</script>
```

## React

```tsx
import { useEffect, useRef, useState } from "react";

type Address = { id: string; country: "NZ" | "AU"; full_address: string; unit: string | null; number: string | null;
  number_first: number | null; number_suffix: string | null; road: string | null; suburb_locality: string | null; town_city: string | null; state: string | null; postcode: string | null };

export function AddressField({ onChoose }: { onChoose: (a: Address) => void }) {
  const [q, setQ] = useState("");
  const [results, setResults] = useState<Address[]>([]);
  const [active, setActive] = useState(-1);
  const latest = useRef(0);

  useEffect(() => {
    if (q.trim().length < 2) return setResults([]);
    const ticket = ++latest.current;
    const timer = setTimeout(async () => {
      const r = await fetch(`/address-search?country=NZ&q=${encodeURIComponent(q.trim())}`).catch(() => null);
      if (!r?.ok || ticket !== latest.current) return;
      const body = await r.json();
      setResults(body.results); setActive(body.results.length ? 0 : -1);
    }, 250);
    return () => clearTimeout(timer);
  }, [q]);

  const choose = (a: Address) => { latest.current++; setQ(a.full_address); setResults([]); onChoose(a); };

  return (
    <div>
      <label htmlFor="address">Address</label>
      <input id="address" role="combobox" aria-autocomplete="list" aria-controls="address-list"
        aria-expanded={results.length > 0} autoComplete="off" value={q}
        aria-activedescendant={active >= 0 ? `address-opt-${active}` : undefined}
        onChange={(e) => setQ(e.target.value)}
        onKeyDown={(e) => {
          if (!results.length) return;
          if (e.key === "ArrowDown") { e.preventDefault(); setActive((i) => (i + 1) % results.length); }
          if (e.key === "ArrowUp") { e.preventDefault(); setActive((i) => (i - 1 + results.length) % results.length); }
          if (e.key === "Enter" && active >= 0) { e.preventDefault(); choose(results[active]); }
          if (e.key === "Escape") setResults([]);
        }} />
      <ul id="address-list" role="listbox" hidden={!results.length}>
        {results.map((a, i) => (
          <li key={a.id} id={`address-opt-${i}`} role="option" aria-selected={i === active}
            onMouseDown={(e) => { e.preventDefault(); choose(a); }}>{a.full_address}</li>
        ))}
      </ul>
    </div>
  );
}
```

**Always let people type the address in themselves.** If the service can't be reached, or their address is new, the form must still work: keep your own fields editable and [verify](#verify) on the server before you save.
