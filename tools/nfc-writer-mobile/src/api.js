// Talks to me.alaahady.com through django-allauth's app API (session token, no cookies).
import * as SecureStore from 'expo-secure-store';

import { SITE } from './ndef';

const TOKEN_KEY = 'ams.sessionToken';
const APP = `${SITE}/_allauth/app/v1`;

export class ApiError extends Error {
  constructor(message, extra = {}) {
    super(message);
    Object.assign(this, extra);
  }
}

async function call(path, { method = 'GET', body, token } = {}) {
  const headers = { Accept: 'application/json' };
  if (body) headers['Content-Type'] = 'application/json';
  if (token) headers['X-Session-Token'] = token;
  let res;
  try {
    res = await fetch(path.startsWith('http') ? path : `${SITE}${path}`, {
      method,
      headers,
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError('No connection. Check your internet and try again.');
  }
  const data = await res.json().catch(() => ({}));
  return { status: res.status, data };
}

function firstError(data, fallback) {
  return data?.errors?.[0]?.message || fallback;
}

export const savedToken = () => SecureStore.getItemAsync(TOKEN_KEY);

// Returns { token } when signed in, or { mfaToken } when the account asks for an authenticator code.
export async function login(email, password) {
  const { status, data } = await call(`${APP}/auth/login`, { method: 'POST', body: { email, password } });
  const token = data?.meta?.session_token;
  if (status === 200 && token) {
    await SecureStore.setItemAsync(TOKEN_KEY, token);
    return { token };
  }
  const pending = data?.data?.flows?.find((f) => f.is_pending)?.id;
  if (status === 401 && pending === 'mfa_authenticate' && token) return { mfaToken: token };
  if (status === 401 && pending === 'verify_email') {
    throw new ApiError('Confirm your email first: open the link we sent you, then sign in again.');
  }
  if (status === 429) throw new ApiError('Too many tries. Wait a few minutes.');
  throw new ApiError(firstError(data, 'Email or password is not right.'));
}

export async function submitCode(mfaToken, code) {
  const { status, data } = await call(`${APP}/auth/2fa/authenticate`, {
    method: 'POST',
    body: { code: code.replace(/\s/g, '') },
    token: mfaToken,
  });
  const token = data?.meta?.session_token || mfaToken;
  if (status === 200) {
    await SecureStore.setItemAsync(TOKEN_KEY, token);
    return { token };
  }
  throw new ApiError(firstError(data, 'That code did not work.'));
}

export async function logout(token) {
  await SecureStore.deleteItemAsync(TOKEN_KEY);
  if (token) await call(`${APP}/auth/session`, { method: 'DELETE', token }).catch(() => {});
}

export async function myCards(token) {
  const { status, data } = await call('/api/me/cards', { token });
  if (status === 401) {
    await SecureStore.deleteItemAsync(TOKEN_KEY);
    throw new ApiError('Please sign in again.', { signedOut: true });
  }
  if (status !== 200) throw new ApiError('Could not load your cards.');
  return data;
}
