// AMS NFC Writer: write a me.alaahady.com hologram card link onto an NFC tag, check it, lock it.
import { StatusBar } from 'expo-status-bar';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';
import { useCallback, useEffect, useState } from 'react';
import {
  ActivityIndicator, Alert, Image, Linking, Pressable, ScrollView, Share,
  StyleSheet, Switch, Text, TextInput, View,
} from 'react-native';

import { ApiError, login, logout, myCards, savedToken, submitCode } from './src/api';
import { CHIPS, ndefSize, normalizeUrl, SITE } from './src/ndef';
import { cancel, nfcState, openNfcSettings, readTag, writeUrl } from './src/nfc';

const C = { bg: '#0b1016', card: '#141c26', line: '#263241', text: '#e8eef5', dim: '#8a99aa', mint: '#5cffc8', yellow: '#ffd23f', red: '#ff6b6b' };

export default function App() {
  return (
    <SafeAreaProvider>
      <Main />
    </SafeAreaProvider>
  );
}

function Main() {
  const [tab, setTab] = useState('write');
  const [nfc, setNfc] = useState('checking');
  const [token, setToken] = useState(null);
  const [account, setAccount] = useState(null);
  const [url, setUrl] = useState(`${SITE}/`);

  const refreshNfc = useCallback(() => nfcState().then(setNfc), []);
  useEffect(() => { refreshNfc(); return () => { cancel(); }; }, [refreshNfc]);

  const loadCards = useCallback(async (t) => {
    try {
      const data = await myCards(t);
      setAccount(data);
      if (data.cards?.[0]) setUrl(data.cards[0].url);
    } catch (e) {
      if (e.signedOut) { setToken(null); setAccount(null); }
      Alert.alert('Your cards', e.message);
    }
  }, []);

  useEffect(() => {
    savedToken().then((t) => { if (t) { setToken(t); loadCards(t); } });
  }, [loadCards]);

  return (
    <SafeAreaView style={s.screen}>
      <StatusBar style="light" />
      <View style={s.header}>
        <View style={s.dot} />
        <Text style={s.brand}>AMS NFC Writer</Text>
      </View>
      <NfcBanner state={nfc} onRetry={refreshNfc} />
      <ScrollView contentContainerStyle={s.body} keyboardShouldPersistTaps="handled">
        {tab === 'write' && (
          <WriteTab url={url} setUrl={setUrl} nfc={nfc} token={token} account={account}
            onSignedIn={(t) => { setToken(t); loadCards(t); }}
            onSignOut={async () => { await logout(token); setToken(null); setAccount(null); }}
            onReload={() => loadCards(token)} />
        )}
        {tab === 'read' && <ReadTab nfc={nfc} />}
        {tab === 'qr' && <QrTab url={url} />}
      </ScrollView>
      <View style={s.tabs}>
        {[['write', 'Write'], ['read', 'Read'], ['qr', 'QR code']].map(([key, label]) => (
          <Pressable key={key} style={[s.tab, tab === key && s.tabOn]} onPress={() => setTab(key)}
            accessibilityRole="tab" accessibilityState={{ selected: tab === key }}>
            <Text style={[s.tabText, tab === key && s.tabTextOn]}>{label}</Text>
          </Pressable>
        ))}
      </View>
    </SafeAreaView>
  );
}

function NfcBanner({ state, onRetry }) {
  if (state === 'ready' || state === 'checking') return null;
  const text = state === 'off' ? 'NFC is turned off.' : 'This phone has no NFC, so it cannot write tags. You can still show QR codes.';
  return (
    <View style={s.banner}>
      <Text style={s.bannerText}>{text}</Text>
      {state === 'off' && (
        <View style={s.row}>
          <Btn small label="Turn on NFC" onPress={openNfcSettings} />
          <Btn small ghost label="Check again" onPress={onRetry} />
        </View>
      )}
    </View>
  );
}

function WriteTab({ url, setUrl, nfc, token, account, onSignedIn, onSignOut, onReload }) {
  const [lock, setLock] = useState(false);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const [batch, setBatch] = useState(0);
  const check = normalizeUrl(url);
  const size = check.ok ? ndefSize(check.url) : 0;

  const write = async () => {
    if (!check.ok) return setResult({ ok: false, message: check.error });
    const go = async () => {
      setBusy(true); setResult(null);
      const r = await writeUrl(check.url, { lock });
      setBusy(false);
      if (r.cancelled) return;
      setResult(r);
      if (r.ok) setBatch((n) => n + 1);
    };
    if (!lock) return go();
    Alert.alert('Lock this tag forever?', 'After locking, nobody can change or erase this tag, including you. This cannot be undone.', [
      { text: 'Cancel', style: 'cancel' },
      { text: 'Write and lock', style: 'destructive', onPress: go },
    ]);
  };

  return (
    <View>
      <Account token={token} account={account} onSignedIn={onSignedIn} onSignOut={onSignOut} onReload={onReload}
        onPick={(u) => { setUrl(u); setResult(null); }} current={check.url} />

      <Text style={s.label}>Link to write</Text>
      <TextInput style={s.input} value={url} onChangeText={(t) => { setUrl(t); setResult(null); }}
        autoCapitalize="none" autoCorrect={false} keyboardType="url" placeholder={`${SITE}/yourname`}
        placeholderTextColor={C.dim} accessibilityLabel="Link to write" />
      <Text style={s.hint}>
        {check.ok
          ? `${size} bytes. Fits NTAG213 (${CHIPS.NTAG213}), 215 (${CHIPS.NTAG215}) and 216 (${CHIPS.NTAG216})${size > CHIPS.NTAG213 ? ': too big for NTAG213' : '.'}`
          : check.error}
      </Text>

      <View style={[s.row, s.lockRow]}>
        <View style={{ flex: 1 }}>
          <Text style={s.text}>Lock after writing</Text>
          <Text style={s.hint}>Permanent. Use for cards you hand out.</Text>
        </View>
        <Switch value={lock} onValueChange={setLock} trackColor={{ true: C.red }} accessibilityLabel="Lock after writing" />
      </View>

      <Btn label={busy ? 'Hold the tag to your phone…' : lock ? 'Write, check and lock' : 'Write and check'}
        onPress={write} disabled={busy || nfc !== 'ready' || !check.ok} />
      {busy && <Btn ghost label="Cancel" onPress={() => { cancel(); setBusy(false); }} />}

      {result && (
        <View style={[s.result, { borderColor: result.ok ? C.mint : C.red }]} accessibilityLiveRegion="polite">
          <Text style={[s.resultTitle, { color: result.ok ? C.mint : C.red }]}>{result.ok ? '✓ ' : '✕ '}{result.message}</Text>
          {result.ok && <Text style={s.hint}>Tap the next tag to write the same link again.</Text>}
        </View>
      )}
      {batch > 0 && <Text style={s.hint}>Tags written this session: {batch}</Text>}
    </View>
  );
}

function Account({ token, account, onSignedIn, onSignOut, onReload, onPick, current }) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [mfa, setMfa] = useState(null);
  const [code, setCode] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [open, setOpen] = useState(false);

  const run = async (fn) => {
    setBusy(true); setError('');
    try { await fn(); } catch (e) { setError(e instanceof ApiError ? e.message : 'Something went wrong.'); }
    setBusy(false);
  };

  if (token && account) {
    return (
      <View style={s.box}>
        <View style={s.row}>
          <Text style={[s.text, { flex: 1 }]} numberOfLines={1}>{account.email} · {account.plan}</Text>
          <Pressable onPress={onReload} hitSlop={8}><Text style={s.link}>Reload</Text></Pressable>
          <Pressable onPress={onSignOut} hitSlop={8}><Text style={s.link}>Sign out</Text></Pressable>
        </View>
        {account.cards.length === 0 && <Text style={s.hint}>No cards yet. Make one at {SITE}/dashboard/</Text>}
        {account.cards.map((c) => (
          <Pressable key={c.slug} onPress={() => onPick(c.url)} style={[s.cardRow, current === c.url && s.cardOn]}
            accessibilityRole="radio" accessibilityState={{ selected: current === c.url }}>
            <Text style={s.text}>{c.name || c.slug}{c.published ? '' : ' (hidden)'}</Text>
            <Text style={s.hint}>{c.url.replace('https://', '')}</Text>
          </Pressable>
        ))}
      </View>
    );
  }

  if (!open) {
    return (
      <Pressable style={s.box} onPress={() => setOpen(true)} accessibilityRole="button">
        <Text style={s.text}>Sign in to pick one of your cards</Text>
        <Text style={s.hint}>Or type any link below. Email and password accounts; Google and other sign-ins: set a password on the website first.</Text>
      </Pressable>
    );
  }

  return (
    <View style={s.box}>
      {!mfa ? (
        <>
          <TextInput style={s.input} value={email} onChangeText={setEmail} placeholder="Email" placeholderTextColor={C.dim}
            autoCapitalize="none" keyboardType="email-address" autoComplete="email" textContentType="username" />
          <TextInput style={s.input} value={password} onChangeText={setPassword} placeholder="Password" placeholderTextColor={C.dim}
            secureTextEntry autoComplete="password" textContentType="password" />
          <Btn label={busy ? 'Signing in…' : 'Sign in'} disabled={busy || !email || !password}
            onPress={() => run(async () => {
              const r = await login(email.trim(), password);
              setPassword('');
              if (r.mfaToken) setMfa(r.mfaToken); else onSignedIn(r.token);
            })} />
        </>
      ) : (
        <>
          <Text style={s.text}>Enter the 6-digit code from your authenticator app (or a recovery code).</Text>
          <TextInput style={s.input} value={code} onChangeText={setCode} placeholder="123456" placeholderTextColor={C.dim}
            keyboardType="number-pad" autoComplete="one-time-code" textContentType="oneTimeCode" />
          <Btn label={busy ? 'Checking…' : 'Continue'} disabled={busy || code.length < 6}
            onPress={() => run(async () => { const r = await submitCode(mfa, code); setMfa(null); setCode(''); onSignedIn(r.token); })} />
        </>
      )}
      {!!error && <Text style={[s.hint, { color: C.red }]}>{error}</Text>}
      <Pressable onPress={() => Linking.openURL(`${SITE}/?login=signup`)}><Text style={s.link}>No account? Sign up on the website</Text></Pressable>
    </View>
  );
}

function ReadTab({ nfc }) {
  const [busy, setBusy] = useState(false);
  const [tag, setTag] = useState(null);
  const read = async () => {
    setBusy(true);
    const r = await readTag();
    setBusy(false);
    if (!r.cancelled) setTag(r);
  };
  return (
    <View>
      <Text style={s.title}>Check a tag</Text>
      <Text style={s.hint}>See what a tag holds, how much space it has, and whether it is locked.</Text>
      <Btn label={busy ? 'Hold the tag to your phone…' : 'Read a tag'} onPress={read} disabled={busy || nfc !== 'ready'} />
      {tag && (
        tag.ok ? (
          <View style={s.box}>
            <Field k="Holds" v={tag.text} />
            {!!tag.capacity && <Field k="Space" v={`${tag.capacity} bytes`} />}
            <Field k="Locked" v={tag.locked ? 'Yes (cannot be changed)' : 'No'} />
            {!!tag.id && <Field k="Tag ID" v={tag.id} />}
            {!!tag.tech && <Field k="Type" v={tag.tech} />}
            {/^https?:\/\//.test(tag.text) && <Btn ghost label="Open the link" onPress={() => Linking.openURL(tag.text)} />}
          </View>
        ) : <Text style={[s.hint, { color: C.red }]}>{tag.message}</Text>
      )}
    </View>
  );
}

function QrTab({ url }) {
  const check = normalizeUrl(url);
  const isCard = check.ok && check.url.startsWith(`${SITE}/`) && check.url.length > SITE.length + 1;
  const png = isCard ? `${check.url.replace(/\/$/, '')}/qr.png` : null;
  return (
    <View style={{ alignItems: 'center' }}>
      <Text style={s.title}>QR code</Text>
      {png ? (
        <>
          <View style={s.qr}><Image source={{ uri: png }} style={{ width: 260, height: 260 }} accessibilityLabel={`QR code for ${check.url}`} /></View>
          <Text style={s.hint}>{check.url}</Text>
          <Btn label="Share link" onPress={() => Share.share({ message: check.url, url: check.url })} />
          <Btn ghost label="Download QR (PNG)" onPress={() => Linking.openURL(`${png}?download=1`)} />
        </>
      ) : (
        <Text style={s.hint}>Pick or type a {SITE.replace('https://', '')}/yourname link on the Write tab to see its QR code.</Text>
      )}
    </View>
  );
}

function Field({ k, v }) {
  return (
    <View style={s.field}>
      <Text style={s.hint}>{k}</Text>
      <Text style={s.text} selectable>{v}</Text>
    </View>
  );
}

function Btn({ label, onPress, disabled, ghost, small }) {
  return (
    <Pressable onPress={onPress} disabled={disabled} accessibilityRole="button" accessibilityState={{ disabled: !!disabled }}
      style={({ pressed }) => [s.btn, ghost && s.btnGhost, small && s.btnSmall, (disabled || pressed) && { opacity: disabled ? 0.4 : 0.8 }]}>
      {/…$/.test(label) && !ghost ? <ActivityIndicator color={C.bg} style={{ marginRight: 8 }} /> : null}
      <Text style={[s.btnText, ghost && { color: C.mint }]}>{label}</Text>
    </Pressable>
  );
}

const s = StyleSheet.create({
  screen: { flex: 1, backgroundColor: C.bg },
  header: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 20, paddingTop: 16, paddingBottom: 8 },
  dot: { width: 10, height: 10, borderRadius: 5, backgroundColor: C.mint, marginRight: 8 },
  brand: { color: C.text, fontSize: 18, fontWeight: '700' },
  body: { padding: 20, paddingBottom: 40 },
  banner: { backgroundColor: '#3a2a12', padding: 12, marginHorizontal: 20, borderRadius: 10 },
  bannerText: { color: C.yellow, marginBottom: 4 },
  title: { color: C.text, fontSize: 20, fontWeight: '700', marginBottom: 6 },
  label: { color: C.dim, marginTop: 16, marginBottom: 6, fontSize: 13 },
  text: { color: C.text, fontSize: 15 },
  hint: { color: C.dim, fontSize: 13, marginTop: 4 },
  link: { color: C.mint, fontSize: 14, marginLeft: 14, marginTop: 8 },
  input: { backgroundColor: C.card, color: C.text, borderColor: C.line, borderWidth: 1, borderRadius: 10, padding: 12, fontSize: 16, marginBottom: 8 },
  row: { flexDirection: 'row', alignItems: 'center' },
  lockRow: { marginVertical: 14 },
  box: { backgroundColor: C.card, borderRadius: 12, padding: 14, borderWidth: 1, borderColor: C.line, marginTop: 12 },
  cardRow: { paddingVertical: 10, paddingHorizontal: 10, borderRadius: 8, marginTop: 6, borderWidth: 1, borderColor: 'transparent' },
  cardOn: { borderColor: C.mint, backgroundColor: '#10261f' },
  btn: { backgroundColor: C.mint, borderRadius: 12, paddingVertical: 15, alignItems: 'center', justifyContent: 'center', flexDirection: 'row', marginTop: 10, minHeight: 48 },
  btnGhost: { backgroundColor: 'transparent', borderWidth: 1, borderColor: C.mint },
  btnSmall: { paddingVertical: 8, paddingHorizontal: 12, marginRight: 8, minHeight: 40 },
  btnText: { color: C.bg, fontWeight: '700', fontSize: 16 },
  result: { borderWidth: 1, borderRadius: 12, padding: 14, marginTop: 14 },
  resultTitle: { fontSize: 16, fontWeight: '700' },
  field: { marginBottom: 10 },
  qr: { backgroundColor: '#fff', padding: 12, borderRadius: 12, marginVertical: 12 },
  tabs: { flexDirection: 'row', borderTopWidth: 1, borderTopColor: C.line, backgroundColor: C.card },
  tab: { flex: 1, paddingVertical: 14, alignItems: 'center' },
  tabOn: { borderTopWidth: 2, borderTopColor: C.mint },
  tabText: { color: C.dim, fontWeight: '600' },
  tabTextOn: { color: C.mint },
});
