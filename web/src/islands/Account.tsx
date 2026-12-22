// The customer's account: sign in with a link sent by email, then usage, API keys and billing. A new key is shown once.
// Billing (plans, card, receipts) goes through LimeStation: changing plan or card opens its hosted checkout.
import { useCallback, useEffect, useState } from 'react';
import { ApiError, account as realAccount, type Account, type ApiKey, type Billing } from '../lib/api';
import { formatNumber, plans } from '../lib/site';

type Client = typeof realAccount;
type Section = 'overview' | 'keys' | 'billing';

const date = (iso: string | null | undefined) =>
  iso ? new Intl.DateTimeFormat('en-NZ', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }).format(new Date(iso)) : 'Not yet';
const money = (amount: number, currency: string) => new Intl.NumberFormat('en-NZ', { style: 'currency', currency }).format(amount / 100);
const planName = (id: string) => plans.find((p) => p.id === id)?.name ?? id;

type Where = { search: string; assign: (url: string) => void };

export default function AccountApp({ client = realAccount, location = typeof window !== 'undefined' ? window.location : undefined }: { client?: Client; location?: Where }) {
  const [me, setMe] = useState<Account | null>(null);
  const [state, setState] = useState<'loading' | 'signed-out' | 'ready'>('loading');
  const [section, setSection] = useState<Section>('overview');
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const token = new URLSearchParams(location?.search ?? '').get('token');
    (token ? client.confirm(token) : client.me())
      .then((a) => {
        setMe(a);
        setState('ready');
        if (token) history.replaceState(null, '', '/account/');
      })
      .catch((e) => {
        setState('signed-out');
        if (token) setError(e instanceof ApiError && e.status !== 0 ? 'That sign-in link has expired or been used. Ask for a new one.' : messageOf(e));
      });
  }, [client, location]);

  if (state === 'loading') return <p className="muted" style={{ padding: 32 }}>Loading your account…</p>;
  if (state === 'signed-out' || !me) return <SignIn client={client} error={error} />;

  const params = new URLSearchParams(location?.search ?? '');
  const wanted = params.get('plan');
  const period: 'month' | 'year' = params.get('period') === 'year' ? 'year' : 'month';
  return (
    <div className="app">
      <nav className="app__nav" aria-label="Account">
        {(['overview', 'keys', 'billing'] as const).map((s) => (
          <button key={s} type="button" aria-current={section === s ? 'page' : undefined} onClick={() => setSection(s)}>
            {s === 'overview' ? 'Overview' : s === 'keys' ? 'API keys' : 'Billing'}
          </button>
        ))}
        <a href="/docs/">Docs</a>
        <div style={{ marginTop: 'auto', padding: '14px 10px 0', borderTop: '1px solid var(--border-subtle)', fontSize: 13 }}>
          <div style={{ fontWeight: 800, overflowWrap: 'anywhere' }}>{me.email}</div>
          {me.company && <div className="muted">{me.company}</div>}
          <button type="button" className="ug-btn ug-btn--quiet" style={{ paddingLeft: 0 }} onClick={() => client.signOut().finally(() => setState('signed-out'))}>
            Sign out
          </button>
        </div>
      </nav>
      <div className="app__main">
        {section === 'overview' && <Overview me={me} />}
        {section === 'keys' && <Keys client={client} />}
        {section === 'billing' && <BillingView client={client} wanted={wanted} period={period} assign={(u) => location?.assign(u)} />}
      </div>
    </div>
  );
}

function messageOf(e: unknown) {
  return e instanceof Error ? e.message : 'Something went wrong.';
}

function SignIn({ client, error }: { client: Client; error: string | null }) {
  const [email, setEmail] = useState('');
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(error);
  return (
    <div className="container--narrow" style={{ paddingBlock: 'var(--space-xl)', maxWidth: 460 }}>
      <h1 style={{ fontSize: 'var(--step-3)' }}>Sign in or get a free key</h1>
      {sent ? (
        <p className="notice notice--ok" style={{ marginTop: 16 }} role="status">
          Check your email. We've sent a sign-in link to {email}. It works once, for 15 minutes.
        </p>
      ) : (
        <form
          style={{ display: 'flex', flexDirection: 'column', gap: 12, marginTop: 16 }}
          onSubmit={async (e) => {
            e.preventDefault();
            setBusy(true);
            setProblem(null);
            try {
              await client.sendLink(email.trim());
              setSent(true);
            } catch (err) {
              setProblem(messageOf(err));
            } finally {
              setBusy(false);
            }
          }}
        >
          <p className="muted">We email you a link to sign in. A new email address gets a free account.</p>
          <div className="ug-field">
            <label className="ug-label" htmlFor="email">Email address</label>
            <input id="email" className="ug-input" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </div>
          {problem && <p className="notice notice--danger">{problem}</p>}
          <button className="ug-btn ug-btn--primary ug-btn--lg" type="submit" disabled={busy || !email.includes('@')}>
            {busy ? 'Sending…' : 'Email me a sign-in link'}
          </button>
        </form>
      )}
    </div>
  );
}

function Overview({ me }: { me: Account }) {
  const share = Math.min(100, Math.round((me.usage.today / Math.max(1, me.usage.limit)) * 100));
  return (
    <>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, alignItems: 'center', justifyContent: 'space-between' }}>
        <h1 style={{ fontSize: 28 }}>Overview</h1>
        <span className="pill pill--accent">{planName(me.plan)} plan</span>
      </div>
      <div className="stat-grid">
        <div className="ug-card">
          <div className="stat__label">Lookups today</div>
          <div className="stat__value">{formatNumber(me.usage.today)}</div>
          <div className="small">of {formatNumber(me.usage.limit)}. Resets at midnight NZ time.</div>
          <div className="meter" role="img" aria-label={`${share}% of today's allowance used`}><span style={{ width: `${share}%` }} /></div>
        </div>
        <div className="ug-card">
          <div className="stat__label">This month</div>
          <div className="stat__value">{formatNumber(me.usage.month)}</div>
          {me.usage.busiest_day && <div className="small">Busiest day: {formatNumber(me.usage.busiest_day.lookups)} on {new Intl.DateTimeFormat('en-NZ', { day: 'numeric', month: 'short' }).format(new Date(me.usage.busiest_day.date))}</div>}
        </div>
        <div className="ug-card">
          <div className="stat__label">Address data</div>
          <div style={{ fontWeight: 800, marginTop: 6 }}>NZ updated {me.data.nz_updated_at ? new Intl.DateTimeFormat('en-NZ', { day: 'numeric', month: 'short' }).format(new Date(me.data.nz_updated_at)) : 'Not known'}</div>
          <div className="small">Australia: {me.data.au_release ?? 'Not known'}</div>
        </div>
      </div>
    </>
  );
}

function Keys({ client }: { client: Client }) {
  const [keys, setKeys] = useState<ApiKey[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState('');
  const [origins, setOrigins] = useState('');
  const [secret, setSecret] = useState<string | null>(null);
  const [confirming, setConfirming] = useState<string | null>(null);
  const load = useCallback(() => client.keys().then((r) => setKeys(r.data)).catch((e) => setError(messageOf(e))), [client]);
  useEffect(() => {
    void load();
  }, [load]);

  return (
    <section className="ug-card" aria-labelledby="keys-title">
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, alignItems: 'center', justifyContent: 'space-between' }}>
        <div>
          <h1 id="keys-title" style={{ fontSize: 22 }}>API keys</h1>
          <p className="small muted">Use a key on your server. A key used in a web page must be limited to your websites.</p>
        </div>
        {!creating && !secret && <button className="ug-btn ug-btn--primary" type="button" onClick={() => setCreating(true)}>Create key</button>}
      </div>
      {creating && (
        <form
          style={{ display: 'grid', gap: 12, marginTop: 14, gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', alignItems: 'end' }}
          onSubmit={async (e) => {
            e.preventDefault();
            setError(null);
            try {
              const allowed = origins.split(/[\s,]+/).map((o) => o.trim()).filter(Boolean);
              const made = await client.createKey({ name: name.trim() || 'Key', allowed_origins: allowed });
              setSecret(made.secret);
              setCreating(false);
              setName('');
              setOrigins('');
              void load();
            } catch (err) {
              setError(messageOf(err));
            }
          }}
        >
          <div className="ug-field"><label className="ug-label" htmlFor="key-name">Name</label><input id="key-name" className="ug-input" value={name} onChange={(e) => setName(e.target.value)} placeholder="Checkout (server)" /></div>
          <div className="ug-field"><label className="ug-label" htmlFor="key-origins">Limit to websites (optional)</label><input id="key-origins" className="ug-input" value={origins} onChange={(e) => setOrigins(e.target.value)} placeholder="https://shop.example.nz" /></div>
          <div style={{ display: 'flex', gap: 8 }}><button className="ug-btn ug-btn--primary" type="submit">Create key</button><button className="ug-btn ug-btn--quiet" type="button" onClick={() => setCreating(false)}>Cancel</button></div>
        </form>
      )}
      {secret && (
        <div className="secret-once" style={{ marginTop: 14 }} role="status">
          <p style={{ fontWeight: 800 }}>Copy the new key now. It won't be shown again.</p>
          <code style={{ marginTop: 8 }}>{secret}</code>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginTop: 10 }}>
            <button className="ug-btn" type="button" onClick={() => navigator.clipboard?.writeText(secret).catch(() => undefined)}>Copy key</button>
            <button className="ug-btn ug-btn--inverse" type="button" onClick={() => setSecret(null)}>I've saved it</button>
          </div>
        </div>
      )}
      {error && <p className="notice notice--danger" style={{ marginTop: 12 }}>{error}</p>}
      <div className="table-wrap" style={{ marginTop: 12 }}>
        <table className="ug-table">
          <thead><tr><th>Name</th><th>Key</th><th>Limited to</th><th>Last used</th><th><span className="sr-only">Actions</span></th></tr></thead>
          <tbody>
            {keys === null && <tr><td colSpan={5} className="muted">Loading…</td></tr>}
            {keys?.length === 0 && <tr><td colSpan={5} className="muted">No keys yet.</td></tr>}
            {keys?.map((k) => (
              <tr key={k.id}>
                <td style={{ fontWeight: 700 }}>{k.name}</td>
                <td className="mono" style={{ fontSize: 13 }}>nza_{k.mode}_…{k.last4}</td>
                <td>{k.allowed_origins.length ? k.allowed_origins.join(', ') : 'Any (server only)'}</td>
                <td>{date(k.last_used_at)}</td>
                <td style={{ textAlign: 'right' }}>
                  {confirming === k.id ? (
                    <span style={{ display: 'inline-flex', gap: 6 }}>
                      <button className="ug-btn ug-btn--danger" type="button" onClick={() => client.revokeKey(k.id).then(load).catch((e) => setError(messageOf(e))).finally(() => setConfirming(null))}>Revoke {k.name}</button>
                      <button className="ug-btn ug-btn--quiet" type="button" onClick={() => setConfirming(null)}>Keep it</button>
                    </span>
                  ) : (
                    <button className="ug-btn ug-btn--quiet ug-btn--danger" type="button" onClick={() => setConfirming(k.id)}>Revoke</button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function BillingView({ client, wanted, period, assign }: { client: Client; wanted: string | null; period: 'month' | 'year'; assign: (url: string) => void }) {
  const [billing, setBilling] = useState<Billing | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    client.billing().then(setBilling).catch((e) => setError(messageOf(e)));
  }, [client]);
  const go = async (body: Parameters<Client['checkout']>[0]) => {
    setBusy(true);
    setError(null);
    try {
      assign((await client.checkout(body)).url);
    } catch (e) {
      setError(messageOf(e));
      setBusy(false);
    }
  };
  if (!billing) return error ? <p className="notice notice--danger">{error}</p> : <p className="muted">Loading billing…</p>;
  const choice = plans.find((p) => p.id === wanted && p.id !== billing.plan && p.id !== 'free');
  return (
    <section className="ug-card" aria-labelledby="billing-title" style={{ display: 'flex', flexWrap: 'wrap', gap: 24 }}>
      <div style={{ flex: '1 1 280px', minWidth: 0 }}>
        <h1 id="billing-title" style={{ fontSize: 22, marginBottom: 10 }}>Billing</h1>
        {billing.status === 'past_due' && <p className="notice notice--warn" style={{ marginBottom: 10 }}>Your last payment didn't go through. Update your card to keep your plan.</p>}
        <dl style={{ margin: 0, display: 'grid', gridTemplateColumns: 'auto 1fr', gap: '8px 16px', fontSize: 14 }}>
          <dt className="muted">Plan</dt><dd style={{ margin: 0, fontWeight: 700 }}>{planName(billing.plan)}</dd>
          <dt className="muted">Next charge</dt><dd style={{ margin: 0 }}>{billing.next_charge ? `${money(billing.next_charge.amount, billing.next_charge.currency)} on ${new Intl.DateTimeFormat('en-NZ', { day: 'numeric', month: 'short' }).format(new Date(billing.next_charge.date))}` : 'None'}</dd>
          <dt className="muted">Card</dt><dd style={{ margin: 0 }}>{billing.card ? `${billing.card.brand} •• ${billing.card.last4}` : 'None'}</dd>
        </dl>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginTop: 14 }}>
          {choice && <button className="ug-btn ug-btn--primary" type="button" disabled={busy} onClick={() => go({ plan: choice.id, period })}>Move to {choice.name}{period === 'year' ? ', paid yearly' : ''}</button>}
          <a className="ug-btn" href="/pricing/">Compare plans</a>
          {billing.card && <button className="ug-btn" type="button" disabled={busy} onClick={() => go({ update_card: true })}>Change card</button>}
        </div>
        {error && <p className="notice notice--danger" style={{ marginTop: 10 }}>{error}</p>}
        <p className="small muted" style={{ marginTop: 10 }}>Card payments are handled by LimeStation. We never see your card number.</p>
      </div>
      <div style={{ flex: '1 1 280px', minWidth: 0 }}>
        <h2 style={{ fontSize: 16, marginBottom: 8 }}>Receipts</h2>
        {billing.receipts.length === 0 ? <p className="small muted">No receipts yet.</p> : (
          <ul style={{ listStyle: 'none', margin: 0, padding: 0, fontSize: 14 }}>
            {billing.receipts.map((r) => (
              <li key={r.number} style={{ display: 'flex', justifyContent: 'space-between', gap: 12, padding: '8px 0', borderTop: '1px solid var(--border-subtle)' }}>
                <span>{new Intl.DateTimeFormat('en-NZ', { day: 'numeric', month: 'short', year: 'numeric' }).format(new Date(r.date))} · <span className="mono" style={{ fontSize: 13 }}>{r.number}</span></span>
                <a href={r.url}>View<span className="sr-only"> receipt {r.number}</span></a>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
