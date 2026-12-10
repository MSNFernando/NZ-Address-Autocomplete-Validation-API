// The OpenAPI spec, copied from the repository at build time (or a note saying it isn't there yet).
import { repoFile, SPEC_PATH } from '../../lib/files';
export function GET() {
  const text = repoFile(SPEC_PATH) ?? `# The OpenAPI spec (${SPEC_PATH}) isn't in this build yet.\n`;
  return new Response(text, { headers: { 'Content-Type': 'application/yaml; charset=utf-8' } });
}
