// Everything the site says about the product in one place. The name is a working name until the owner chooses one.
export const site = {
  name: 'NZ Address API',
  tagline: 'Address autocomplete and checking for New Zealand and Australia.',
  company: 'Unicron Group',
  legalName: 'JDS Ultimate Holdings Limited',
  email: 'hello@[YOUR DOMAIN]',
  /** Where the API answers. Set PUBLIC_API_BASE at build time; empty means the same origin. */
  apiBase: (import.meta.env.PUBLIC_API_BASE ?? '').replace(/\/+$/, ''),
  /** The landing page demo's key: a browser key limited to this site's origin and a small daily allowance. */
  demoKey: import.meta.env.PUBLIC_DEMO_KEY ?? '',
};

export type Plan = {
  id: 'free' | 'starter' | 'pro' | 'enterprise';
  name: string;
  /** Lookups a day. */
  daily: number;
  /** NZD a month, excluding GST. null: not set yet (shown as a placeholder). */
  monthly: number | null;
  /** NZD a year, excluding GST: 20% off twelve months (owner, 11 Dec 2026). */
  yearly: number | null;
  features: string[];
  cta: { label: string; href: string };
  featured?: boolean;
};

/** The plans, matching the API's plan limits. Prices NZD excl. GST, set by the owner (11 Dec 2026); paying yearly is 20% off twelve months. */
export const plans: Plan[] = [
  { id: 'free', name: 'Free', daily: 100, monthly: 0, yearly: 0, features: ['Autocomplete, verify and lookups', 'One API key', 'No card needed'], cta: { label: 'Get a free key', href: '/account/' } },
  { id: 'starter', name: 'Starter', daily: 1000, monthly: 19, yearly: 182.4, features: ['Everything in Free', 'Up to 5 API keys', 'Usage by key'], cta: { label: 'Choose Starter', href: '/account/?plan=starter' } },
  { id: 'pro', name: 'Pro', daily: 10000, monthly: 39, yearly: 374.4, features: ['Everything in Starter', 'Keys limited to your websites', 'Email support'], cta: { label: 'Choose Pro', href: '/account/?plan=pro' }, featured: true },
  { id: 'enterprise', name: 'Enterprise', daily: 100000, monthly: 69, yearly: 662.4, features: ['Everything in Pro', 'Bulk checking of address lists', 'Invoice billing on request'], cta: { label: 'Choose Enterprise', href: '/account/?plan=enterprise' } },
];

export const nav = [
  { href: '/#demo', label: 'Try it' },
  { href: '/pricing/', label: 'Pricing' },
  { href: '/docs/', label: 'Docs' },
];

export const docsNav = [
  { href: '/docs/', label: 'Quickstart' },
  { href: '/docs/autocomplete/', label: 'Autocomplete' },
  { href: '/docs/verify/', label: 'Verify' },
  { href: '/docs/addresses/', label: 'Address by ID' },
  { href: '/docs/errors/', label: 'Errors' },
  { href: '/docs/rate-limits/', label: 'Rate limits' },
  { href: '/docs/data/', label: 'Data sources' },
];

export const formatNumber = (n: number) => new Intl.NumberFormat('en-NZ').format(n);

/** Dollars as shown: whole dollars bare, cents to two places ($182.40). */
export const formatDollars = (n: number) =>
  n === 0 ? '$0' : `$${new Intl.NumberFormat('en-NZ', Number.isInteger(n) ? {} : { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(n)}`;
