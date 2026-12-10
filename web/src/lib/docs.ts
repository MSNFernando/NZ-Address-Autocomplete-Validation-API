// The docs' markdown, in reading order, for llms.txt and llms-full.txt.
const raw = import.meta.glob('../pages/docs/*.md', { query: '?raw', import: 'default', eager: true }) as Record<string, string>;
const ORDER = ['index', 'autocomplete', 'drop-in', 'verify', 'addresses', 'fields', 'errors', 'rate-limits', 'data'];

export type Doc = { slug: string; title: string; description: string; body: string };

export const docs: Doc[] = ORDER.flatMap((slug) => {
  const text = raw[`../pages/docs/${slug}.md`];
  if (!text) return [];
  const m = text.match(/^---\n([\s\S]*?)\n---\n/);
  const meta = m?.[1] ?? '';
  return [{
    slug,
    title: meta.match(/title: (.*)/)?.[1] ?? slug,
    description: meta.match(/description: (.*)/)?.[1] ?? '',
    body: text.slice(m?.[0].length ?? 0).trim(),
  }];
});

export const docUrl = (site: URL | undefined, slug: string) => new URL(slug === 'index' ? '/docs/' : `/docs/${slug}/`, site ?? 'http://localhost').href;
