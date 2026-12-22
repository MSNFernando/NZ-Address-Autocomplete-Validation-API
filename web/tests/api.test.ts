import { describe, expect, it, vi } from 'vitest';
import { account, ApiError, autocomplete } from '../src/lib/api';

const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

describe('the API client', () => {
  it('searches with the country, a limit and the key, without cookies', async () => {
    const fetcher = vi.fn(async () => json(200, { results: [{ id: 'NZ:1', full_address: '14 Kauri Street' }] }));
    const r = await autocomplete('14 kauri st', 'NZ', { fetcher, base: 'https://api.test', key: 'nza_live_demo' });
    expect(r.results[0]!.id).toBe('NZ:1');
    const [url, init] = fetcher.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe('https://api.test/api/autocomplete?country=NZ&q=14+kauri+st&limit=8');
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer nza_live_demo');
    expect(init.credentials).toBe('omit');
  });

  it('turns error answers into ApiErrors with the code and message', async () => {
    const fetcher = vi.fn(async () => json(400, { error: { code: 'invalid', message: 'q needs at least 2 characters.' } }));
    await expect(autocomplete('k', 'AU', { fetcher, base: '' })).rejects.toMatchObject({ status: 400, code: 'invalid', message: 'q needs at least 2 characters.' });
  });

  it('a 429 without a body still says what happened', async () => {
    const fetcher = vi.fn(async () => new Response('', { status: 429 }));
    await expect(autocomplete('kauri', 'NZ', { fetcher, base: '' })).rejects.toMatchObject({ code: 'limited' });
  });

  it('a network failure is status 0', async () => {
    const fetcher = vi.fn(async () => { throw new TypeError('Failed to fetch'); });
    const e = await autocomplete('kauri', 'NZ', { fetcher, base: '' }).catch((x) => x);
    expect(e).toBeInstanceOf(ApiError);
    expect(e.status).toBe(0);
  });

  it('account calls send JSON with cookies', async () => {
    const fetcher = vi.fn(async () => new Response(null, { status: 204 }));
    await account.sendLink('aroha@kauri.example', { fetcher, base: '' });
    const [url, init] = fetcher.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe('/api/account/sign-in');
    expect(init.method).toBe('POST');
    expect(init.credentials).toBe('include');
    expect(JSON.parse(String(init.body))).toEqual({ email: 'aroha@kauri.example' });
  });
});
