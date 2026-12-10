// The landing page's live search: an ARIA combobox (WAI-ARIA 1.2 list autocomplete). It searches 250 ms after typing
// stops, cancels the request before, and shows only the newest answer. Arrow keys move through results, Enter picks,
// Escape closes (or clears, when closed). The chosen address is shown in its parts, as the API returns it.
import { useEffect, useId, useRef, useState } from 'react';
import { ApiError, autocomplete as realSearch, type Address, type Country } from '../lib/api';
import { site } from '../lib/site';

type Search = (q: string, country: Country, o?: { signal?: AbortSignal; key?: string }) => Promise<{ results: Address[] }>;

export const DEBOUNCE_MS = 250;

export default function AddressSearch({ search = realSearch, initialCountry = 'NZ' }: { search?: Search; initialCountry?: Country }) {
  const id = useId();
  const listId = `${id}-list`;
  const [country, setCountry] = useState<Country>(initialCountry);
  const [q, setQ] = useState('');
  const [results, setResults] = useState<Address[]>([]);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const [picked, setPicked] = useState<Address | null>(null);
  const [status, setStatus] = useState<'idle' | 'searching' | 'done' | 'error'>('idle');
  const [error, setError] = useState<string | null>(null);
  const latest = useRef(0);

  useEffect(() => {
    const query = q.trim();
    if (query.length < 2) {
      setResults([]);
      setStatus('idle');
      return;
    }
    const ticket = ++latest.current;
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      setStatus('searching');
      try {
        const { results: found } = await search(query, country, { signal: controller.signal, key: site.demoKey || undefined });
        if (ticket !== latest.current) return;
        setResults(found);
        setActive(found.length ? 0 : -1);
        setOpen(true);
        setStatus('done');
        setError(null);
      } catch (e) {
        if (ticket !== latest.current || controller.signal.aborted) return;
        setStatus('error');
        setOpen(false);
        setError(e instanceof ApiError && e.status === 429 ? 'The demo has had its lookups for today. Get a free key to keep trying.' : "Can't reach the address service just now. Try again in a moment.");
      }
    }, DEBOUNCE_MS);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [q, country, search]);

  const choose = (a: Address) => {
    setPicked(a);
    setQ(a.full_address);
    setOpen(false);
    latest.current++; // the chosen text needn't be searched again
  };

  const onKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      if (!open && results.length) setOpen(true);
      setActive((i) => (results.length ? (i + 1) % results.length : -1));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setActive((i) => (results.length ? (i - 1 + results.length) % results.length : -1));
    } else if (e.key === 'Enter') {
      if (open && active >= 0 && results[active]) {
        e.preventDefault();
        choose(results[active]);
      }
    } else if (e.key === 'Escape') {
      if (open) setOpen(false);
      else {
        setQ('');
        setPicked(null);
      }
    }
  };

  const expanded = open && results.length > 0;
  const parts = picked ? describe(picked, country) : [];

  return (
    <div className="ug-card demo">
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, alignItems: 'center', justifyContent: 'space-between', marginBottom: 10 }}>
        <label htmlFor={`${id}-q`} className="ug-label">
          Try an address
        </label>
        <div className="ug-segmented" role="group" aria-label="Country">
          {(['NZ', 'AU'] as const).map((c) => (
            <button key={c} type="button" aria-pressed={country === c} onClick={() => { setCountry(c); setPicked(null); }}>
              {c === 'NZ' ? 'New Zealand' : 'Australia'}
            </button>
          ))}
        </div>
      </div>
      <div style={{ position: 'relative' }}>
        <input
          id={`${id}-q`}
          className="ug-input"
          role="combobox"
          aria-autocomplete="list"
          aria-expanded={expanded}
          aria-controls={listId}
          aria-activedescendant={expanded && active >= 0 ? `${id}-opt-${active}` : undefined}
          aria-describedby={`${id}-hint`}
          autoComplete="off"
          spellCheck={false}
          value={q}
          placeholder={country === 'NZ' ? '2/14 kauri st te aro' : 'unit 2 14 smith st'}
          onChange={(e) => { setQ(e.target.value); setPicked(null); }}
          onKeyDown={onKeyDown}
          onBlur={() => setTimeout(() => setOpen(false), 120)}
          onFocus={() => results.length && !picked && setOpen(true)}
        />
        <ul id={listId} role="listbox" aria-label="Matching addresses" hidden={!expanded} className="demo__list">
          {results.map((a, i) => (
            <li
              key={a.id}
              id={`${id}-opt-${i}`}
              role="option"
              aria-selected={i === active}
              className={i === active ? 'is-active' : undefined}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => choose(a)}
            >
              {a.full_address}
            </li>
          ))}
        </ul>
      </div>
      <p id={`${id}-hint`} className="ug-hint" style={{ marginTop: 6 }}>
        Words in any order, typos, macrons and units like 2/14 all work. Arrow keys to move, Enter to choose.
      </p>
      <p role="status" aria-live="polite" className="sr-only">
        {status === 'searching' ? 'Searching' : status === 'done' ? `${results.length} ${results.length === 1 ? 'address' : 'addresses'} found` : ''}
      </p>
      {status === 'done' && results.length === 0 && <p className="muted small" style={{ marginTop: 10 }}>No address matches that yet. Keep typing, or check the spelling.</p>}
      {error && <p className="notice notice--warn" style={{ marginTop: 10 }}>{error}</p>}
      {picked && (
        <dl className="demo__parts">
          {parts.map(([k, v]) => (
            <div key={k}>
              <dt>{k}</dt>
              <dd>{v}</dd>
            </div>
          ))}
        </dl>
      )}
    </div>
  );
}

function describe(a: Address, country: Country): [string, string][] {
  const rows: [string, string | null | undefined][] = [
    ['ID', a.id],
    ['Unit', a.unit ? [a.unit_type, a.unit].filter(Boolean).join(' ') : null],
    ['Level', a.level],
    ['Number', a.number],
    ['Road', a.road],
    ['Suburb or locality', a.suburb_locality],
    [country === 'AU' ? 'State' : 'Town or city', country === 'AU' ? a.state : a.town_city],
    ['Postcode', a.postcode],
    ['Location', a.latitude != null && a.longitude != null ? `${a.latitude.toFixed(5)}, ${a.longitude.toFixed(5)}` : null],
  ];
  return rows.filter((r): r is [string, string] => !!r[1]);
}
