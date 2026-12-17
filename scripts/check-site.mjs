import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const errors = [];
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
const contentFiles = [...htmlFiles.map(f=>path.join(root,f)), path.join(root,'assets/app.js'), path.join(root,'README.md')];
for (const file of contentFiles) {
  const text = fs.readFileSync(file,'utf8');
  if (/-----BEGIN (?:EC |RSA |OPENSSH )?PRIVATE KEY-----/.test(text)) errors.push(`${path.relative(root,file)}: private key material must never be committed`);
}
if (errors.length) { console.error(errors.map(e=>`FAIL ${e}`).join('\n')); process.exit(1); }
console.log(`PASS: ${htmlFiles.length} pages, local links/assets, JSON fixtures and credential scan.`);
