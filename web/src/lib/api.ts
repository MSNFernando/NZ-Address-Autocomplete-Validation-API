// A small typed client for the address API. Searching uses a public demo key from the site's build (or none, when the
// API allows the site's origin); the account and admin areas use the session cookie the API sets at sign-in.
import { site, type Plan } from './site';

export type Country = 'NZ' | 'AU';

/** One address, as the API returns it (openapi/address-api.yaml, Address). Parts that don't apply are null. */
export interface Address {
  id: string;
  country: Country;
  full_address: string;
  building_name?: string | null;
  /** The unit's number or letter: "2" (its type is unit_type). */
  unit?: string | null;
  /** "Flat", "Unit", "Apartment", "Shop". */
  unit_type?: string | null;
  level?: string | null;
  /** The street number only: "14", "12A", "7-9" (never the unit or level). */
  number?: string | null;
  number_first?: number | null;
  number_last?: number | null;
  number_prefix?: string | null;
  number_suffix?: string | null;
  /** "Smith Street". */
  road?: string | null;
  road_name?: string | null;
  road_type?: string | null;
  road_suffix?: string | null;
  suburb_locality?: string | null;
  /** NZ only. */
  town_city?: string | null;
  /** NZ only: the council. */
  territorial_authority?: string | null;
  /** AU only. */
  state?: string | null;
  postcode?: string | null;
  latitude?: number | null;
  longitude?: number | null;
}

export class ApiError extends Error {
  constructor(readonly status: number, readonly code: string, message: string) {
    super(message);
    this.name = 'ApiError';
  }
}

type Fetch = typeof fetch;

async function request<T>(path: string, init: RequestInit & { fetcher?: Fetch; base?: string } = {}): Promise<T> {
  const { fetcher = fetch, base = site.apiBase, ...rest } = init;
  let response: Response;
  try {
    response = await fetcher(`${base}${path}`, { credentials: 'include', ...rest, headers: { Accept: 'application/json', ...(rest.body ? { 'Content-Type': 'application/json' } : {}), ...(rest.headers ?? {}) } });
  } catch {
    throw new ApiError(0, 'network', "Can't reach the address service just now.");
  }
  const text = await response.text();
  let body: unknown = undefined;
  try {
    body = text ? JSON.parse(text) : undefined;
  } catch {
    body = undefined;
  }
  if (!response.ok) {
    const e = (body as { error?: { code?: string; message?: string }; detail?: string } | undefined) ?? {};
    const code = e.error?.code ?? (response.status === 429 ? 'limited' : 'error');
    const message = e.error?.message ?? (typeof e.detail === 'string' ? e.detail : response.status === 429 ? "That's all the lookups for today on this key." : `Something went wrong (${response.status}).`);
    throw new ApiError(response.status, code, message);
  }
  return body as T;
}

export interface Options {
  fetcher?: Fetch;
  base?: string;
  signal?: AbortSignal;
  key?: string;
}

const auth = (key?: string): Record<string, string> => (key ? { Authorization: `Bearer ${key}` } : {});

export function autocomplete(q: string, country: Country, o: Options = {}): Promise<{ query: string; country: Country; results: Address[] }> {
  const params = new URLSearchParams({ country, q, limit: '8' });
  return request(`/api/autocomplete?${params}`, { fetcher: o.fetcher, base: o.base, signal: o.signal, headers: auth(o.key), credentials: 'omit' });
}

// ── Account (customer) ────────────────────────────────────────────────────────────────────────────────────────
export interface Account {
  email: string;
  company: string | null;
  plan: Plan['id'];
  usage: { today: number; limit: number; month: number; busiest_day: { date: string; lookups: number } | null };
  data: { nz_updated_at: string | null; au_release: string | null };
}
export interface ApiKey { id: string; name: string; last4: string; mode: 'live' | 'test'; allowed_origins: string[]; created_at: string; last_used_at: string | null }
export interface Billing {
  plan: Plan['id'];
  status: 'active' | 'past_due' | 'free';
  next_charge: { amount: number; currency: string; date: string } | null;
  card: { brand: string; last4: string } | null;
  receipts: { number: string; date: string; amount: number; currency: string; url: string }[];
}

export const account = {
  sendLink: (email: string, o: Options = {}) => request<void>('/api/account/sign-in', { method: 'POST', body: JSON.stringify({ email }), fetcher: o.fetcher, base: o.base }),
  confirm: (token: string, o: Options = {}) => request<Account>('/api/account/sign-in/confirm', { method: 'POST', body: JSON.stringify({ token }), fetcher: o.fetcher, base: o.base }),
  signOut: (o: Options = {}) => request<void>('/api/account/sign-out', { method: 'POST', fetcher: o.fetcher, base: o.base }),
  me: (o: Options = {}) => request<Account>('/api/account', { fetcher: o.fetcher, base: o.base }),
  keys: (o: Options = {}) => request<{ data: ApiKey[] }>('/api/account/keys', { fetcher: o.fetcher, base: o.base }),
  createKey: (body: { name: string; allowed_origins: string[] }, o: Options = {}) =>
    request<{ key: ApiKey; secret: string }>('/api/account/keys', { method: 'POST', body: JSON.stringify(body), fetcher: o.fetcher, base: o.base }),
  revokeKey: (id: string, o: Options = {}) => request<void>(`/api/account/keys/${encodeURIComponent(id)}/revoke`, { method: 'POST', fetcher: o.fetcher, base: o.base }),
  billing: (o: Options = {}) => request<Billing>('/api/account/billing', { fetcher: o.fetcher, base: o.base }),
  /** Starts LimeStation's hosted checkout for a plan, or for a new card; the browser goes to the returned url. */
  /** period: how often it's charged; yearly is 20% off twelve months (owner, 11 Dec 2026). The API's plan is `<plan>_monthly` or `<plan>_annual`. */
  checkout: (body: { plan?: Plan['id']; period?: 'month' | 'year'; update_card?: boolean }, o: Options = {}) =>
    request<{ url: string }>('/api/account/billing/checkout', { method: 'POST', body: JSON.stringify(body), fetcher: o.fetcher, base: o.base }),
};

// ── Admin (UG staff) ─────────────────────────────────────────────────────────────────────────────────────────
export interface AdminCustomer { id: string; company: string | null; email: string; plan: Plan['id']; today: number; limit: number; billing: 'paid' | 'past_due' | 'no_card'; limestation_customer: string | null }
export interface DataStatus { country: Country; source: string; release: string | null; imported_at: string | null; addresses: number | null; next_refresh: string | null; state: 'current' | 'stale' | 'importing' | 'failed' }

export const admin = {
  signIn: (body: { email: string; password: string; code: string }, o: Options = {}) =>
    request<{ name: string; email: string }>('/api/admin/session', { method: 'POST', body: JSON.stringify(body), fetcher: o.fetcher, base: o.base }),
  me: (o: Options = {}) => request<{ name: string; email: string }>('/api/admin/session', { fetcher: o.fetcher, base: o.base }),
  signOut: (o: Options = {}) => request<void>('/api/admin/session', { method: 'DELETE', fetcher: o.fetcher, base: o.base }),
  customers: (q: string, o: Options = {}) =>
    request<{ data: AdminCustomer[]; totals: { paying: number; lookups_today: number; past_due: number } }>(`/api/admin/customers?${new URLSearchParams({ q })}`, { fetcher: o.fetcher, base: o.base }),
  data: (o: Options = {}) => request<{ data: DataStatus[] }>('/api/admin/data', { fetcher: o.fetcher, base: o.base }),
};
