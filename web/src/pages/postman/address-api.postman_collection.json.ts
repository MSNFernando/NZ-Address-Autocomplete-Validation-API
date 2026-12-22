import { POSTMAN_COLLECTION, repoFile } from '../../lib/files';
export function GET() {
  return new Response(repoFile(POSTMAN_COLLECTION) ?? JSON.stringify({ note: `${POSTMAN_COLLECTION} isn't in this build yet.` }), { headers: { 'Content-Type': 'application/json' } });
}
