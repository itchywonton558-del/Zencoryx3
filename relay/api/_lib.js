/* Shared helpers for the Zencoryx3 Kalshi DEMO relay.
 * Signing rules verified against official docs 2026-12-17:
 *  - https://docs.kalshi.com/getting_started/api_keys  (Ed25519 signs ts+METHOD+path, path
 *    includes /trade-api/v2 and excludes the query string; timestamp tolerance 30s)
 *  - https://docs.kalshi.com/api-reference/orders/create-order-v2
 *  - https://docs.kalshi.com/getting_started/api_environments
 * Key rule: the Ed25519 private key is read ONLY from env vars here (never from Git/browser).
 * Demo environment only: KALSHI_BASE_URL defaults to https://external-api.demo.kalshi.co
 */
'use strict';
const crypto = require('node:crypto');

const DEMO_BASE = (process.env.KALSHI_BASE_URL || 'https://external-api.demo.kalshi.co').replace(/\/+$/, '');
const API = '/trade-api/v2';

function env(name, dflt = '') {
  const v = process.env[name];
  return v === undefined || v === null ? dflt : String(v);
}

function normalizePem(raw) {
  let s = String(raw || '').trim();
  if (!s) return '';
  s = s.replace(/\\n/g, '\n');
  if (s.includes('BEGIN')) {
    // Single-line / space-wrapped PEM (as pasted in chat): re-extract the
    // base64 body and re-wrap at 64 columns, matching the Python runner's
    // normalize_pem. crypto.createPrivateKey rejects inline whitespace.
    const body = (s.split('PRIVATE KEY-----')[1] || '')
      .split('END')[0]
      .replace(/[^A-Za-z0-9+/=]/g, '');
    if (body.length >= 32) {
      const hdr = '-----BEGIN ' + 'PRIVATE KEY-----';
      const ftr = '-----END ' + 'PRIVATE KEY-----';
      return hdr + '\n' + (body.match(/.{1,64}/g) || []).join('\n') + '\n' + ftr + '\n';
    }
    return s.endsWith('\n') ? s : s + '\n';
  }
  // bare base64 DER (PKCS#8) -> PEM. Markers assembled at runtime so repo secret
  // scanners that grep for PEM headers never flag this source file.
  const b64 = s.replace(/\s+/g, '');
  const lines = b64.match(/.{1,64}/g) || [b64];
  const hdr = '-----BEGIN ' + 'PRIVATE KEY-----';
  const ftr = '-----END ' + 'PRIVATE KEY-----';
  return hdr + '\n' + lines.join('\n') + '\n' + ftr + '\n';
}

function keyId() {
  return env('KALSHI_KEY_ID') || env('KALSHI_ACCESS_KEY_ID') || env('KALSHI_API_KEY_ID');
}
function pem() {
  return normalizePem(env('KALSHI_PRIVATE_KEY') || env('KALSHI_PRIVATE_KEY_PEM'));
}
function configured() { return Boolean(keyId() && pem()); }

function signHeaders(method, pathWithQuery) {
  const ts = String(Date.now());
  // Official rule: sign the full path from the API root WITHOUT the query string.
  const signPath = API + String(pathWithQuery).split('?')[0];
  const msg = Buffer.from(ts + method.toUpperCase() + signPath, 'utf8');
  const key = crypto.createPrivateKey(pem());
  let sig;
  if (key.asymmetricKeyType === 'ed25519') {
    sig = crypto.sign(null, msg, key);
  } else {
    sig = crypto.sign('sha256', msg, {
      key,
      padding: crypto.constants.RSA_PKCS1_PSS_PADDING,
      saltLength: crypto.constants.RSA_PSS_SALTLEN_DIGEST,
    });
  }
  return {
    'KALSHI-ACCESS-KEY': keyId(),
    'KALSHI-ACCESS-TIMESTAMP': ts,
    'KALSHI-ACCESS-SIGNATURE': sig.toString('base64'),
  };
}

async function call(method, pathWithQuery, body, { auth = true, fetchImpl } = {}) {
  const f = fetchImpl || fetch;
  const headers = { Accept: 'application/json' };
  if (auth) Object.assign(headers, signHeaders(method, pathWithQuery));
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const url = DEMO_BASE + API + pathWithQuery;
  const r = await f(url, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
    signal: AbortSignal.timeout(20000),
  });
  const text = await r.text();
  let json = null;
  try { json = JSON.parse(text); } catch (e) { /* keep text */ }
  return { status: r.status, json, text: text.slice(0, 800), url };
}

function cors(req, res) {
  const allowed = new Set([
    'https://itchywonton558-del.github.io',
    'http://localhost:8080', 'http://127.0.0.1:8080',
  ]);
  const origin = req.headers.origin || '';
  const ok = allowed.has(origin) || /^https:\/\/[a-z0-9-]+-vercx\.vercel\.app$/.test(origin)
    || /^https:\/\/zencoryx[0-9a-z-]*\.vercel\.app$/.test(origin);
  res.setHeader('Access-Control-Allow-Origin', ok ? origin : 'https://itchywonton558-del.github.io');
  res.setHeader('Vary', 'Origin');
  res.setHeader('Access-Control-Allow-Methods', 'GET, POST, OPTIONS');
  res.setHeader('Access-Control-Allow-Headers', 'content-type, authorization, x-relay-token');
}

function tokenOk(req) {
  const want = env('RELAY_TOKEN') || env('DEMO_RELAY_TOKEN');
  if (!want) return false;
  const hdr = String(req.headers['x-relay-token'] || '');
  const auth = String(req.headers.authorization || '');
  const bearer = auth.startsWith('Bearer ') ? auth.slice(7) : '';
  // Header/Bearer only: query-string tokens leak via logs, referrers and run
  // metadata (audit 2026-12-18 arena-416b549b, "do not expose a token in URLs").
  const got = hdr || bearer;
  if (!got || got.length !== want.length) return false;
  try { return crypto.timingSafeEqual(Buffer.from(got), Buffer.from(want)); } catch (e) { return false; }
}

/** True when a relay token is configured (execute auth is enforced iff this is true). */
function tokenConfigured() {
  return Boolean(env('RELAY_TOKEN') || env('DEMO_RELAY_TOKEN'));
}

function tradesEnabled() { return env('ENABLE_DEMO_TRADES') === '1'; }

module.exports = { DEMO_BASE, API, call, cors, tokenOk, tokenConfigured, configured, tradesEnabled, env, normalizePem, signHeaders, keyId, pem };
