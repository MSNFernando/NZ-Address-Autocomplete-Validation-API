// Files from the rest of the repository, read at build time: the OpenAPI spec and the Postman collection the API
// publishes (openapi/, postman/ at the repository's root). Missing ones give null, and the pages say so.
import { existsSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { parse } from 'yaml';

const root = resolve(process.cwd(), '..');

export const SPEC_PATH = 'openapi/address-api.yaml';
export const POSTMAN_COLLECTION = 'postman/address-api.postman_collection.json';
export const POSTMAN_ENVIRONMENT = 'postman/address-api.postman_environment.json';

export function repoFile(path: string): string | null {
  const full = resolve(root, path);
  return existsSync(full) ? readFileSync(full, 'utf8') : null;
}

export type Operation = {
  method: string;
  path: string;
  summary: string;
  description: string;
  parameters: { name: string; in: string; required: boolean; description: string; schema: string }[];
  responses: { status: string; description: string }[];
  security: boolean;
};

/** The spec's operations, in its order, for the reference page. null when the spec isn't in the repository yet. */
export function operations(): { title: string; version: string; description: string; servers: string[]; ops: Operation[] } | null {
  const text = repoFile(SPEC_PATH);
  if (!text) return null;
  const spec = parse(text) as Record<string, any>;
  const ops: Operation[] = [];
  for (const [path, item] of Object.entries<Record<string, any>>(spec.paths ?? {})) {
    for (const method of ['get', 'post', 'put', 'patch', 'delete']) {
      const op = item[method];
      if (!op) continue;
      const params = [...(item.parameters ?? []), ...(op.parameters ?? [])].map((p: any) => (p.$ref ? resolveRef(spec, p.$ref) : p));
      ops.push({
        method: method.toUpperCase(),
        path,
        summary: op.summary ?? '',
        description: op.description ?? '',
        parameters: params.map((p: any) => ({
          name: p.name,
          in: p.in,
          required: !!p.required,
          description: p.description ?? '',
          schema: p.schema?.type ? `${p.schema.type}${p.schema.enum ? `: ${p.schema.enum.join(', ')}` : ''}` : '',
        })),
        responses: Object.entries<any>(op.responses ?? {}).map(([status, r]) => ({ status, description: (r.$ref ? resolveRef(spec, r.$ref) : r)?.description ?? '' })),
        security: (op.security ?? spec.security ?? []).length > 0,
      });
    }
  }
  return {
    title: spec.info?.title ?? 'API',
    version: spec.info?.version ?? '',
    description: spec.info?.description ?? '',
    servers: (spec.servers ?? []).map((s: any) => s.url),
    ops,
  };
}

function resolveRef(spec: Record<string, any>, ref: string): any {
  return ref.replace(/^#\//, '').split('/').reduce((node: any, key) => node?.[key], spec);
}
