import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { build, OUT } from '../scripts/skill-reference.mjs';

describe('the Claude skill', () => {
  it('its API reference matches the docs (run node scripts/skill-reference.mjs after changing them)', () => {
    expect(readFileSync(OUT, 'utf8')).toBe(build());
  });

  it('has frontmatter with a name and a description', () => {
    const skill = readFileSync(resolve(dirname(OUT), '../SKILL.md'), 'utf8');
    expect(skill).toMatch(/^---\nname: address-api\ndescription: .{40,}\n---\n/);
  });
});
