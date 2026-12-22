// UG staff's console: sign in with email, password and an authenticator code (no admin token in the browser), then
// customers with their plan, today's use and billing state, and how fresh each country's address data is.
import { useEffect, useState } from 'react';
import { ApiError, admin as realAdmin, type AdminCustomer, type DataStatus } from '../lib/api';
import { formatNumber, plans } from '../lib/site';

type Client = typeof realAdmin;
const day = (iso: string | null) => (iso ? new Intl.DateTimeFormat('en-NZ', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }).format(new Date(iso)) : 'Not known');
const billingPill: Record<AdminCustomer['billing'], [string, string]> = { paid: ['pill pill--ok', 'Paid'], past_due: ['pill pill--warn', 'Renewal failed'], no_card: ['pill', 'No card'] };
const dataPill: Record<DataStatus['state'], [string, string]> = { current: ['pill pill--ok', 'Current'], stale: ['pill pill--warn', 'Out of date'], importing: ['pill pill--accent', 'Importing'], failed: ['pill pill--warn', 'Import failed'] };

export default function AdminApp({ client = realAdmin }: { client?: Client }) {
  const [who, setWho] = useState<{ name: string; email: string } | null>(null);
  const [state, setState] = useState<'loading' | 'signed-out' | 'ready'>('loading');
  useEffect(() => {
    client.me().then((w) => { setWho(w); setState('ready'); }).catch(() => setState('signed-out'));
  }, [client]);
  if (state === 'loading') return <p className="muted" style={{ padding: 32 }}>Loading…</p>;
  if (state === 'signed-out' || !who) return <SignIn client={client} onIn={(w) => { setWho(w); setState('ready'); }} />;
  return (
    <div className="app">
      <nav className="app__nav" aria-label="Admin">
        <a href="#customers" aria-current="page">Customers</a>
        <a href="#data">Address data</a>
        <div style={{ marginTop: 'auto', padding: '14px 10px 0', borderTop: '1px solid var(--border-subtle)', fontSize: 13 }}>
          <div style={{ fontWeight: 800 }}>{who.name}</div>
          <button type="button" className="ug-btn ug-btn--quiet" style={{ paddingLeft: 0 }} onClick={() => client.signOut().finally(() => setState('signed-out'))}>Sign out</button>
        </div>
      </nav>
      <div className="app__main">
        <Customers client={client} />
        <Data client={client} />
      </div>
    </div>
  );
}

function SignIn({ client, onIn }: { client: Client; onIn: (w: { name: string; email: string }) => void }) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [code, setCode] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  return (
    <div className="container--narrow" style={{ paddingBlock: 'var(--space-xl)', maxWidth: 420 }}>
      <h1 style={{ fontSize: 'var(--step-3)' }}>Staff sign-in</h1>
      <form
        style={{ display: 'flex', flexDirection: 'column', gap: 12, marginTop: 16 }}
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          setError(null);
          try {
            onIn(await client.signIn({ email: email.trim(), password, code: code.trim() }));
          } catch (err) {
            setError(err instanceof ApiError && err.status === 401 ? "That email, password and code don't match. After 5 tries, wait 15 minutes." : err instanceof Error ? err.message : 'Something went wrong.');
            setBusy(false);
          }
        }}
      >
        <div className="ug-field"><label className="ug-label" htmlFor="a-email">Email</label><input id="a-email" className="ug-input" type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} /></div>
        <div className="ug-field"><label className="ug-label" htmlFor="a-password">Password</label><input id="a-password" className="ug-input" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} /></div>
        <div className="ug-field"><label className="ug-label" htmlFor="a-code">Code from your authenticator app</label><input id="a-code" className="ug-input" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]*" maxLength={6} value={code} onChange={(e) => setCode(e.target.value)} /></div>
        {error && <p className="notice notice--danger">{error}</p>}
        <button className="ug-btn ug-btn--primary ug-btn--lg" type="submit" disabled={busy || !email || !password || code.length < 6}>{busy ? 'Signing in…' : 'Sign in'}</button>
      </form>
    </div>
  );
}

function Customers({ client }: { client: Client }) {
  const [q, setQ] = useState('');
  const [rows, setRows] = useState<AdminCustomer[] | null>(null);
  const [totals, setTotals] = useState<{ paying: number; lookups_today: number; past_due: number } | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    const t = setTimeout(() => {
      client.customers(q.trim()).then((r) => { setRows(r.data); setTotals(r.totals); setError(null); }).catch((e) => setError(e instanceof Error ? e.message : 'Something went wrong.'));
    }, 250);
    return () => clearTimeout(t);
  }, [client, q]);
  return (
    <>
      <h1 id="customers" style={{ fontSize: 28 }}>Customers</h1>
      {totals && (
        <div className="stat-grid">
          <div className="ug-card"><div className="stat__label">Paying customers</div><div className="stat__value">{formatNumber(totals.paying)}</div></div>
          <div className="ug-card"><div className="stat__label">Lookups today</div><div className="stat__value">{formatNumber(totals.lookups_today)}</div></div>
          <div className="ug-card"><div className="stat__label">Renewals that failed</div><div className="stat__value">{formatNumber(totals.past_due)}</div></div>
        </div>
      )}
      <section className="ug-card" aria-label="Customer list">
        <div className="ug-field" style={{ maxWidth: 420 }}>
          <label className="ug-label" htmlFor="find">Find a customer</label>
          <input id="find" className="ug-input" type="search" placeholder="Email, company or key ending" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        {error && <p className="notice notice--danger" style={{ marginTop: 12 }}>{error}</p>}
        <div className="table-wrap" style={{ marginTop: 12 }}>
          <table className="ug-table">
            <thead><tr><th>Customer</th><th>Plan</th><th>Today</th><th>Billing</th><th>LimeStation</th></tr></thead>
            <tbody>
              {rows === null && <tr><td colSpan={5} className="muted">Loading…</td></tr>}
              {rows?.length === 0 && <tr><td colSpan={5} className="muted">No customers match.</td></tr>}
              {rows?.map((c) => (
                <tr key={c.id}>
                  <td><div style={{ fontWeight: 700 }}>{c.company ?? c.email}</div>{c.company && <div className="small muted">{c.email}</div>}</td>
                  <td>{plans.find((p) => p.id === c.plan)?.name ?? c.plan}</td>
                  <td style={{ fontVariantNumeric: 'tabular-nums' }}>{formatNumber(c.today)} of {formatNumber(c.limit)}</td>
                  <td><span className={billingPill[c.billing][0]}>{billingPill[c.billing][1]}</span></td>
                  <td className="mono" style={{ fontSize: 13 }}>{c.limestation_customer ?? 'Not known'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}

function Data({ client }: { client: Client }) {
  const [rows, setRows] = useState<DataStatus[] | null>(null);
  useEffect(() => {
    client.data().then((r) => setRows(r.data)).catch(() => setRows([]));
  }, [client]);
  return (
    <section id="data" className="ug-card" aria-labelledby="data-title">
      <h2 id="data-title" style={{ fontSize: 18, marginBottom: 12 }}>Address data</h2>
      <div className="card-grid">
        {rows?.map((d) => (
          <div key={d.country} style={{ border: '1px solid var(--border-subtle)', borderRadius: 8, padding: 14 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}><strong>{d.country === 'NZ' ? 'New Zealand' : 'Australia'}: {d.source}</strong><span className={dataPill[d.state][0]}>{dataPill[d.state][1]}</span></div>
            <p className="small" style={{ marginTop: 8 }}>
              {d.release ? `${d.release} release. ` : ''}Imported {day(d.imported_at)}. {d.addresses != null ? `${formatNumber(d.addresses)} addresses.` : ''} {d.next_refresh ? `Next refresh ${day(d.next_refresh)}.` : ''}
            </p>
          </div>
        ))}
        {rows?.length === 0 && <p className="small muted">The data status isn't available.</p>}
      </div>
      <p className="small muted" style={{ marginTop: 12 }}>An import loads into a copy and is swapped in once it's checked, so searching never stops.</p>
    </section>
  );
}
