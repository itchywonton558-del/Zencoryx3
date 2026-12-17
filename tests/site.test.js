const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const html = fs.readFileSync('index.html','utf8');
const js = fs.readFileSync('app.js','utf8');
test('each navigation target has a view', () => {
  for (const [,name] of html.matchAll(/data-view="([^"]+)"/g)) assert.match(js, new RegExp(`\\b${name}:\\s*\\{name:`));
});
test('linked local files exist', () => {
  for (const [,path] of (html+js).matchAll(/(?:href|src)="((?:docs\/)?[\w.-]+\.(?:md|css|js))"/g)) assert.ok(fs.existsSync(path), path);
});
test('no private keys and no false live assertions', () => {
  for (const file of ['index.html','app.js','styles.css','README.md','docs/RESEARCH.md','docs/LIMITATIONS.md']) assert.doesNotMatch(fs.readFileSync(file,'utf8'), /-----BEGIN (?:RSA |EC )?PRIVATE KEY-----/);
  assert.match(html,/No verified live feed/); assert.match(js,/No bets published/);
});
test('outbound links use https',()=>{for(const [url] of js.matchAll(/https?:\/\/[^'"\s<>]+/g)) assert.ok(url.startsWith('https://'));});
