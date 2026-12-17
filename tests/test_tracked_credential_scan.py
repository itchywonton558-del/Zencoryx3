"""Regression coverage for the tracked-file private-key material check."""
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]


def test_private_key_scan_detects_parseable_key_and_ignores_pem_shaped_code():
    script = r'''
      import { generateKeyPairSync } from 'node:crypto';
      import { hasPrivateKeyMaterial } from './scripts/check-site.mjs';
      const { privateKey } = generateKeyPairSync('ed25519');
      const pem = privateKey.export({ type: 'pkcs8', format: 'pem' });
      if (!hasPrivateKeyMaterial(pem)) throw new Error('valid private key was not detected');
      const header = ['-----BEGIN ', 'PRIVATE KEY-----'].join('');
      const footer = ['-----END ', 'PRIVATE KEY-----'].join('');
      const fixture = `${header}\n${'A'.repeat(80)}\n${footer}`;
      if (hasPrivateKeyMaterial(fixture)) throw new Error('invalid PEM-shaped fixture was flagged');
      if (hasPrivateKeyMaterial('public data only')) throw new Error('plain text was flagged');
    '''
    subprocess.run(
        ["node", "--input-type=module", "-e", script],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
