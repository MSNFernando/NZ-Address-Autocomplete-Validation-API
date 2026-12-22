// llms-full.txt: every docs page in one plain-text file, for agents that want it all at once.
import type { APIContext } from 'astro';
import { docs, docUrl } from '../lib/docs';
import { site } from '../lib/site';

export function GET({ site: base }: APIContext) {
  const text = [`# ${site.name}: documentation\n\n> ${site.tagline}\n`, ...docs.map((d) => `\n---\n\n# ${d.title}\n\nSource: ${docUrl(base, d.slug)}\n\n${d.body}\n`)].join('');
  return new Response(text, { headers: { 'Content-Type': 'text/plain; charset=utf-8' } });
}
