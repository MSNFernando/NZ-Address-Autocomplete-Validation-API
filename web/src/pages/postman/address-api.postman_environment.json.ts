import { POSTMAN_ENVIRONMENT, repoFile } from '../../lib/files';
export function GET() {
  return new Response(repoFile(POSTMAN_ENVIRONMENT) ?? JSON.stringify({ note: `${POSTMAN_ENVIRONMENT} isn't in this build yet.` }), { headers: { 'Content-Type': 'application/json' } });
}
