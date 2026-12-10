import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import AddressSearch, { DEBOUNCE_MS } from '../src/islands/AddressSearch';
import { ApiError, type Address } from '../src/lib/api';

const a = (id: string, full_address: string, more: Partial<Address> = {}): Address => ({ id, country: 'NZ', full_address, ...more });
const results = [
  a('NZ:2', '2/14 Kauri Street, Te Aro, Wellington 6011', { unit: '2', unit_type: 'Flat', number: '14', road: 'Kauri Street', suburb_locality: 'Te Aro', town_city: 'Wellington', postcode: '6011' }),
  a('NZ:1', '1/14 Kauri Street, Te Aro, Wellington 6011'),
];

describe('the address search', () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => { cleanup(); vi.useRealTimers(); });

  const type = async (box: HTMLElement, value: string) => {
    fireEvent.change(box, { target: { value } });
  };
  const settle = async () => {
    await act(async () => { vi.advanceTimersByTime(DEBOUNCE_MS); });
    await act(async () => { await Promise.resolve(); });
  };

  it('searches once, after the pause, and only from two characters', async () => {
    const search = vi.fn(async (_q: string, _c: 'NZ' | 'AU', _o?: unknown) => ({ results }));
    render(<AddressSearch search={search} />);
    const box = screen.getByRole('combobox');
    await type(box, 'k');
    await type(box, '2/14 ka');
    await type(box, '2/14 kauri');
    expect(search).not.toHaveBeenCalled();
    await settle();
    expect(search).toHaveBeenCalledTimes(1);
    expect(search.mock.calls[0]![0]).toBe('2/14 kauri');
    expect(search.mock.calls[0]![1]).toBe('NZ');
    expect(box.getAttribute('aria-expanded')).toBe('true');
    expect(screen.getAllByRole('option')).toHaveLength(2);
  });

  it('moves with the arrow keys and chooses with Enter, showing the parts', async () => {
    const search = vi.fn(async (_q: string, _c: 'NZ' | 'AU', _o?: unknown) => ({ results }));
    render(<AddressSearch search={search} />);
    const box = screen.getByRole('combobox');
    await type(box, 'kauri');
    await settle();
    const first = screen.getAllByRole('option')[0]!;
    expect(box.getAttribute('aria-activedescendant')).toBe(first.id);
    fireEvent.keyDown(box, { key: 'ArrowDown' });
    fireEvent.keyDown(box, { key: 'ArrowDown' });
    expect(box.getAttribute('aria-activedescendant')).toBe(first.id); // wraps round
    fireEvent.keyDown(box, { key: 'Enter' });
    expect((box as HTMLInputElement).value).toBe('2/14 Kauri Street, Te Aro, Wellington 6011');
    expect(box.getAttribute('aria-expanded')).toBe('false');
    expect(screen.getByText('Te Aro')).toBeTruthy();
    expect(screen.getByText('Flat 2')).toBeTruthy();
    expect(screen.getByText('14')).toBeTruthy();
    expect(screen.getByText('6011')).toBeTruthy();
  });

  it('Escape closes the list, and a second Escape clears it', async () => {
    render(<AddressSearch search={async () => ({ results })} />);
    const box = screen.getByRole('combobox');
    await type(box, 'kauri');
    await settle();
    fireEvent.keyDown(box, { key: 'Escape' });
    expect(box.getAttribute('aria-expanded')).toBe('false');
    fireEvent.keyDown(box, { key: 'Escape' });
    expect((box as HTMLInputElement).value).toBe('');
  });

  it('switches country', async () => {
    const search = vi.fn(async (_q: string, _c: 'NZ' | 'AU', _o?: unknown) => ({ results: [] as Address[] }));
    render(<AddressSearch search={search} />);
    fireEvent.click(screen.getByRole('button', { name: 'Australia' }));
    await type(screen.getByRole('combobox'), 'smith st');
    await settle();
    expect(search.mock.calls[0]![1]).toBe('AU');
    expect(screen.getByText(/No address matches that yet/)).toBeTruthy();
  });

  it("says so when the service can't be reached, and when the demo's allowance is used", async () => {
    let fail: Error = new ApiError(0, 'network', 'down');
    render(<AddressSearch search={async () => { throw fail; }} />);
    const box = screen.getByRole('combobox');
    await type(box, 'kauri');
    await settle();
    expect(screen.getByText(/Can't reach the address service/)).toBeTruthy();
    fail = new ApiError(429, 'limited', 'used');
    await type(box, 'kauri st');
    await settle();
    expect(screen.getByText(/had its lookups for today/)).toBeTruthy();
  });
});
