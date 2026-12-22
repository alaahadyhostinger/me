// NFC tag actions: write a link, read it back, lock. Works on Android and iPhone (CoreNFC).
import { Platform } from 'react-native';
import NfcManager, { Ndef, NdefStatus, NfcError, NfcTech } from 'react-native-nfc-manager';

import { ndefSize, recordToText, sameUrl } from './ndef';

export async function nfcState() {
  const supported = await NfcManager.isSupported().catch(() => false);
  if (!supported) return 'unsupported';
  await NfcManager.start();
  if (Platform.OS === 'android' && !(await NfcManager.isEnabled())) return 'off';
  return 'ready';
}

export const openNfcSettings = () => NfcManager.goToNfcSetting();

function hex(bytes) {
  return (bytes || []).map((b) => b.toString(16).padStart(2, '0')).join(':').toUpperCase();
}

function readText(tag) {
  const record = tag?.ndefMessage?.[0];
  return recordToText(record, (p) => Ndef.uri.decodePayload(p), (p) => Ndef.text.decodePayload(p));
}

// One NFC session: hold the tag to the phone, `work` runs against it, the session always closes.
async function withTag(prompt, work) {
  try {
    await NfcManager.requestTechnology(NfcTech.Ndef, { alertMessage: prompt });
    const tag = await NfcManager.getTag();
    const result = await work(tag);
    if (Platform.OS === 'ios') {
      if (result.ok) await NfcManager.setAlertMessageIOS(result.message || 'Done');
      else await NfcManager.invalidateSessionWithErrorIOS(result.message).catch(() => {});
    }
    return result;
  } catch (e) {
    const msg = String(e?.message || e || '');
    if (e instanceof NfcError.UserCancel || /cancel/i.test(msg)) return { cancelled: true };
    if (Platform.OS === 'ios') await NfcManager.invalidateSessionWithErrorIOS(friendly(msg)).catch(() => {});
    return { ok: false, message: friendly(msg) };
  } finally {
    NfcManager.cancelTechnologyRequest().catch(() => {});
  }
}

function friendly(msg) {
  if (/read.?only|not writable/i.test(msg)) return 'This tag is locked, so it cannot be changed.';
  if (/lost|tag was lost|connection/i.test(msg)) return 'The tag moved away. Hold it still against the phone and try again.';
  if (/ndef.*not supported|unsupported/i.test(msg)) return 'This tag is not NDEF-formatted. Use NTAG213/215/216 tags.';
  return msg || 'Something went wrong with the tag. Try again.';
}

export function readTag() {
  return withTag('Hold the tag near the top of your phone', async (tag) => {
    const status = await NfcManager.ndefHandler.getNdefStatus().catch(() => null);
    return {
      ok: true,
      message: 'Tag read',
      id: hex(tag?.id ? (Array.isArray(tag.id) ? tag.id : String(tag.id).match(/../g)?.map((h) => parseInt(h, 16))) : []),
      text: readText(tag) || '(empty)',
      capacity: status?.capacity,
      locked: status?.status === NdefStatus.ReadOnly,
      tech: (tag?.techTypes || []).map((t) => t.split('.').pop()).join(', '),
    };
  });
}

// Write the link, read it back to check, then lock it if asked.
export function writeUrl(url, { lock = false } = {}) {
  return withTag('Hold the tag near the top of your phone', async () => {
    const status = await NfcManager.ndefHandler.getNdefStatus();
    if (status.status === NdefStatus.ReadOnly) return { ok: false, message: 'This tag is locked, so it cannot be changed.' };
    if (status.status === NdefStatus.NotSupported) return { ok: false, message: 'This tag cannot hold a link (not NDEF).' };
    const need = ndefSize(url);
    if (status.capacity && need > status.capacity) {
      return { ok: false, message: `The link needs ${need} bytes but this tag holds ${status.capacity}. Use a bigger tag or a shorter link.` };
    }
    await NfcManager.ndefHandler.writeNdefMessage(Ndef.encodeMessage([Ndef.uriRecord(url)]));
    const back = readText(await NfcManager.ndefHandler.getNdefMessage());
    if (!sameUrl(back, url)) return { ok: false, message: `Check failed: the tag reads "${back || 'nothing'}". Try again.` };
    if (lock) {
      await NfcManager.ndefHandler.makeReadOnly();
      return { ok: true, locked: true, message: 'Written, checked and locked' };
    }
    return { ok: true, message: 'Written and checked' };
  });
}

export const cancel = () => NfcManager.cancelTechnologyRequest().catch(() => {});
