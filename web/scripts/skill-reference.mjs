// Builds public/skills/address-api/references/api.md from the docs, so the skill and the site say the same thing.
// `node scripts/skill-reference.mjs` writes it; tests/skill.test.ts fails when it's out of date.
import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
export const OUT = resolve(here, '../public/skills/address-api/references/api.md');
const DOCS = resolve(here, '../src/pages/docs');
const PAGES = ['autocomplete.md', 'verify.md', 'addresses.md', 'fields.md', 'errors.md', 'drop-in.md'];

export function build() {
  const parts = PAGES.map((file) => {
    const text = readFileSync(resolve(DOCS, file), 'utf8');
    const m = text.match(/^---\n([\s\S]*?)\n---\n/);
    const title = m[1].match(/title: (.*)/)[1];
    const body = text.slice(m[0].length).trim().replace(/\]\(\/docs\/([a-z-]*)\/?\)/g, '](#$1)');
    return `## ${title}\n\n${body}\n`;
  });
  return `# NZ Address API reference (for the address-api skill)\n\nBase URL: https://api.[YOUR DOMAIN]. Auth: \`Authorization: Bearer <key>\`.\n\n${parts.join('\n')}`;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  writeFileSync(OUT, build());
  console.log(`wrote ${OUT}`);
}
