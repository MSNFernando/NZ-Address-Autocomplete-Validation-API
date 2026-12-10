---
layout: ../../layouts/Docs.astro
title: Drop-in autocomplete
description: Add address autocomplete to a form, in plain HTML and JavaScript or in React.
---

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

**Always let people type the address in themselves.** If the service can't be reached, or their address is new, the form must still work: keep your own fields editable and [verify](/docs/verify/) on the server before you save.
