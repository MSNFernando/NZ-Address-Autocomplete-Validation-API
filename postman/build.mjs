// Builds address-api.postman_collection.json from ../openapi/address-api.yaml (the one description of the API).
// Run after changing the spec: `npm ci && npm run build` here. CI rebuilds it and fails if the committed copy differs,
// and a test checks the spec's SHA-256 recorded in the collection. Don't edit the collection by hand.
import { createHash } from 'node:crypto';
import { readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import Converter from 'openapi-to-postmanv2';

const here = dirname(fileURLToPath(import.meta.url));
const specPath = join(here, '..', 'openapi', 'address-api.yaml');
const outPath = join(here, 'address-api.postman_collection.json');
const spec = readFileSync(specPath, 'utf8');
const sha256 = createHash('sha256').update(spec).digest('hex');

const collection = await new Promise((resolve, reject) =>
  Converter.convert({ type: 'string', data: spec }, {
    folderStrategy: 'Tags', requestParametersResolution: 'Example', exampleParametersResolution: 'Example',
    includeAuthInfoInExample: false, optimizeConversion: false,
  }, (err, result) => (err || !result.result ? reject(err ?? new Error(result.reason)) : resolve(result.output[0].data))));

// Ids are random on every run: dropped, so the same spec always gives the same file.
const strip = (node) => {
  if (Array.isArray(node)) return node.map(strip);
  if (node && typeof node === 'object') {
    return Object.fromEntries(Object.entries(node).filter(([k]) => k !== 'id' && k !== '_postman_id').map(([k, v]) => [k, strip(v)]));
  }
  return node;
};
const out = strip(collection);

out.info = {
  name: 'NZ & AU Address API',
  description: `Generated from openapi/address-api.yaml (sha256: ${sha256}) by postman/build.mjs. Don't edit by hand.\n\n`
    + 'Set {{baseUrl}} and {{apiKey}} in the environment (postman/address-api.postman_environment.json). '
    + 'Each address request is here for New Zealand and for Australia.',
  schema: 'https://schema.getpostman.com/json/collection/v2.1.0/collection.json',
};
out.auth = { type: 'bearer', bearer: [{ key: 'token', value: '{{apiKey}}', type: 'string' }] };
out.variable = [{ key: 'baseUrl', value: 'https://addresses.example.nz', type: 'string' }];

// One request per country for the address calls: NZ as the spec's examples give it, AU alongside.
const au = {
  autocomplete: { q: 'Unit 2, 14 Smith Street', country: 'AU' },
  verify: { address: '101 Collins Street, Melbourne VIC 3000', country: 'AU' },
};
const auPath = { 'Look up one address by its ID': 'AU:GAVIC400000010' };
const nzPath = { 'Look up one address by its ID': 'NZ:1012' };
const setQuery = (request, values) => {
  for (const q of request.url.query ?? []) if (q.key in values) { q.value = values[q.key]; q.disabled = false; }
};
const byCountry = (item) => {
  const name = item.name;
  const op = name.startsWith('Suggest') ? 'autocomplete' : name.startsWith('Check') ? 'verify' : name.startsWith('Look up') ? 'lookup' : null;
  if (!op) return [item];
  const nz = structuredClone(item);
  const auItem = structuredClone(item);
  nz.name = `${name} (NZ)`;
  auItem.name = `${name} (AU)`;
  if (op === 'lookup') {
    nz.request.url.variable = (nz.request.url.variable ?? []).map((v) => ({ ...v, value: nzPath[name] }));
    auItem.request.url.variable = (auItem.request.url.variable ?? []).map((v) => ({ ...v, value: auPath[name] }));
  } else {
    setQuery(nz.request, { country: 'NZ' });
    setQuery(auItem.request, au[op]);
  }
  for (const it of [nz, auItem]) {
    it.request.auth = undefined; // the collection's bearer {{apiKey}}
    it.request.header = (it.request.header ?? []).filter((h) => h.key.toLowerCase() !== 'authorization');
  }
  return [nz, auItem];
};
out.item = out.item.map((folder) => (folder.item ? { ...folder, item: folder.item.flatMap(byCountry) } : folder));

writeFileSync(outPath, JSON.stringify(out, null, 2) + '\n');
console.log(`Wrote ${outPath} (spec sha256 ${sha256.slice(0, 12)}…)`);
