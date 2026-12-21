import assert from 'node:assert/strict';
import test from 'node:test';

import { CHIPS, ndefSize, normalizeUrl, sameUrl } from './ndef.js';

test('size of a card link fits every NTAG', () => {
  const n = ndefSize('https://me.alaahady.com/alaa');
  // TLV(2) + header(4) + prefix code(1) + "me.alaahady.com/alaa"(20) + terminator(1)
  assert.equal(n, 28);
  assert.ok(n <= CHIPS.NTAG213);
});

test('long links use the 3-byte TLV length', () => {
  const url = 'https://example.com/' + 'a'.repeat(300);
  assert.equal(ndefSize(url), 4 + 4 + 1 + (url.length - 'https://'.length) + 1);
  assert.ok(ndefSize(url) > CHIPS.NTAG213);
});

test('normalizeUrl adds https and rejects junk', () => {
  assert.deepEqual(normalizeUrl('me.alaahady.com/alaa'), { ok: true, url: 'https://me.alaahady.com/alaa' });
  assert.equal(normalizeUrl('https://me.alaahady.com').url, 'https://me.alaahady.com');
  assert.equal(normalizeUrl('').ok, false);
  assert.equal(normalizeUrl('hello').ok, false);
});

test('sameUrl ignores a trailing slash and case', () => {
  assert.ok(sameUrl('https://me.alaahady.com/Alaa/', 'https://me.alaahady.com/alaa'));
  assert.ok(!sameUrl('https://me.alaahady.com/alaa', 'https://me.alaahady.com/bob'));
});
