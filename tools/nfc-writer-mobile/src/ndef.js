// Pure NDEF helpers (no React Native imports) so they can be tested with `node --test`.

// NFC Forum URI prefix codes, longest first so "https://www." wins over "https://".
const PREFIXES = [
  [0x02, 'https://www.'],
  [0x01, 'http://www.'],
  [0x04, 'https://'],
  [0x03, 'http://'],
];

export const SITE = 'https://me.alaahady.com';

// Size of one TLV-wrapped NDEF message holding a single short URI record.
export function ndefSize(url) {
  const [, prefix] = PREFIXES.find(([, p]) => url.startsWith(p)) || [0, ''];
  const payload = 1 + new TextEncoder().encode(url.slice(prefix.length)).length;
  const record = 3 + 1 + payload; // header, type length, payload length (short record), type "U"
  const tlvHeader = record < 0xff ? 2 : 4;
  return tlvHeader + record + 1; // + terminator TLV
}

// Usable NDEF bytes of common NTAG chips.
export const CHIPS = { NTAG213: 144, NTAG215: 504, NTAG216: 888 };

export function normalizeUrl(input) {
  let url = (input || '').trim();
  if (!url) return { ok: false, error: 'Enter a link.' };
  if (!/^https?:\/\//i.test(url)) url = 'https://' + url;
  try {
    const u = new URL(url);
    if (!u.hostname.includes('.')) return { ok: false, error: 'That link has no domain.' };
    let out = u.toString();
    if (u.pathname === '/' && !u.search && !u.hash && !url.endsWith('/')) out = out.slice(0, -1);
    return { ok: true, url: out };
  } catch {
    return { ok: false, error: 'That is not a valid link.' };
  }
}

// Turn the record list that react-native-nfc-manager returns into the text it holds.
export function recordToText(record, decodeUri, decodeText) {
  if (!record) return '';
  const type = String.fromCharCode(...(record.type || []));
  if (record.tnf === 1 && type === 'U') return decodeUri(record.payload);
  if (record.tnf === 1 && type === 'T') return decodeText(record.payload);
  return `(${type || 'unknown'} record, ${record.payload?.length || 0} bytes)`;
}

export function sameUrl(a, b) {
  const clean = (s) => (s || '').trim().replace(/\/+$/, '').toLowerCase();
  return clean(a) === clean(b);
}
