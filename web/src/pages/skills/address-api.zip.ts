// The address-api Claude skill as a zip, built from public/skills/address-api at build time.
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative, resolve } from 'node:path';
import { zipSync } from 'fflate';

const dir = resolve(process.cwd(), 'public/skills/address-api');

function files(path: string, out: Record<string, Uint8Array> = {}): Record<string, Uint8Array> {
  for (const name of readdirSync(path).sort()) {
    const full = join(path, name);
    if (statSync(full).isDirectory()) files(full, out);
    else out[`address-api/${relative(dir, full)}`] = new Uint8Array(readFileSync(full));
  }
  return out;
}

export function GET() {
  const zip = zipSync(files(dir), { level: 9, mtime: new Date('2026-01-01T00:00:00Z') });
  return new Response(new Blob([zip as Uint8Array<ArrayBuffer>]), { headers: { 'Content-Type': 'application/zip' } });
}
