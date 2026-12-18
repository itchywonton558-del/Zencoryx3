import fs from 'node:fs';
import path from 'node:path';
import { createPrivateKey } from 'node:crypto';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
const scriptPath = fileURLToPath(import.meta.url);
const root = path.resolve(path.dirname(scriptPath), '..');
const errors = [];

// Assemble the header so this scanner does not match its own implementation.
const privateKeyHeader = ['-----BEGIN ', '(?:EC |RSA |OPENSSH )?', 'PRIVATE KEY-----'].join('');
const privateKeyFooter = ['-----END ', '(?:EC |RSA |OPENSSH )?', 'PRIVATE KEY-----'].join('');
const privateKeyPattern = new RegExp(`${privateKeyHeader}[\\s\\S]{20,10000}?${privateKeyFooter}`, 'g');

export function hasPrivateKeyMaterial(text) {
  for (const match of text.matchAll(privateKeyPattern)) {
    try {
      createPrivateKey({ key: match[0], format: 'pem' });
      return true;
    } catch {
      // Ignore malformed examples and code that assembles PEM-like strings.
    }
  }
  return false;
}
const htmlFiles = fs.readdirSync(root).filter(name => name.endsWith('.html'));
for (const name of htmlFiles) {
  const html = fs.readFileSync(path.join(root, name), 'utf8');
  for (const match of html.matchAll(/(?:href|src)="([^"]+)"/g)) {
    const target = match[1];
    if (target.includes("${") || /^(https?:|mailto:|#|data:)/i.test(target)) continue;
    const localPath = target.split(/[?#]/)[0];
    if (!localPath) continue;
    const resolved = path.resolve(root, path.dirname(name), localPath);
    if (!resolved.startsWith(root + path.sep) && resolved !== root) errors.push(`${name}: path escapes site root: ${target}`);
    else if (!fs.existsSync(resolved)) errors.push(`${name}: missing local link/asset: ${target}`);
  }
  if (!/<title>[^<]+<\/title>/.test(html)) errors.push(`${name}: missing page title`);
}
for (const file of ['events','picks','ledger','schedules','results','injuries','player-logs','team-stats','source-register']) {
  try { JSON.parse(fs.readFileSync(path.join(root,'data',`${file}.json`),'utf8')); }
  catch (err) { errors.push(`data/${file}.json: invalid JSON (${err.message})`); }
}
// Audit every tracked regular text file, not a hand-picked set of pages. The scanner
// intentionally checks private-key PEM blocks; it does not claim to detect every
// possible credential format. Binary files are skipped by their NUL-byte marker.
const trackedFiles = execFileSync('git', ['ls-files', '-z'], { cwd: root, encoding: 'buffer' })
  .toString('utf8').split('\0').filter(Boolean);
for (const relativePath of trackedFiles) {
  const file = path.resolve(root, relativePath);
  if (!file.startsWith(root + path.sep) || !fs.existsSync(file)) continue;
  const stat = fs.lstatSync(file);
  if (!stat.isFile()) continue;
  const content = fs.readFileSync(file);
  if (content.includes(0)) continue;
  if (hasPrivateKeyMaterial(content.toString('utf8'))) {
    errors.push(`${relativePath}: private key material must never be committed`);
  }
}
if (errors.length) { console.error(errors.map(e=>`FAIL ${e}`).join('\n')); process.exit(1); }
console.log(`PASS: ${htmlFiles.length} pages, local links/assets, JSON fixtures and tracked-file private-key scan.`);
