#!/usr/bin/env node
/* Build the single-file Supabase Edge Function bundle from committed sources.
 * Source of truth: supabase/functions/zencoryx3-demo/{index.ts,map.ts,noble_ed25519.ts}
 * Output: supabase/functions/zencoryx3-demo/bundle.ts (deployed verbatim via connector)
 * Run: node scripts/build_edge_function.mjs
 */
import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const dir = join(root, 'supabase/functions/zencoryx3-demo');

let index = readFileSync(join(dir, 'index.ts'), 'utf8');
const map = readFileSync(join(dir, 'map.ts'), 'utf8');
const noble = readFileSync(join(dir, 'noble_ed25519.ts'), 'utf8');

const importMap = 'import { DK_EVENT_MAP } from "./map.ts";';
const importNoble = 'import { sign as ed25519Sign } from "./noble_ed25519.ts";';
if (!index.includes(importMap) || !index.includes(importNoble)) {
  console.error('expected import lines not found in index.ts');
  process.exit(1);
}

const mapConst = map
  .replace(/^\/\*[\s\S]*?\*\//, '')          // drop leading comment
  .replace('export const DK_EVENT_MAP', 'const DK_EVENT_MAP');

// noble_ed25519.ts is a proper module; strip `export ` so it can be inlined,
// then alias the sign function to the name index.ts uses.
const nobleInline = noble
  .replace(/^export /gm, '')
  + '\nconst ed25519Sign = sign;\n';

index = index.replace(importMap, mapConst.trim());
index = index.replace(importNoble, nobleInline.trimEnd());

const bundle = index;
writeFileSync(join(dir, 'bundle.ts'), bundle);
console.log(`bundle.ts written (${bundle.length} bytes)`);
