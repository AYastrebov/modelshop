import type { Info } from './types';

const KEY = 'modelshop.token';

function stored(): string {
  try {
    return localStorage.getItem(KEY) ?? '';
  } catch {
    return '';
  }
}

export const auth = $state({
  info: null as Info | null,
  token: stored(),
  asking: false,
  checking: false,
  error: '',
});

let pending: ((token: string | null) => void) | null = null;
let infoPromise: Promise<Info> | null = null;

export function loadInfo(): Promise<Info> {
  infoPromise ??= fetch('/api/info')
    .then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      return r.json() as Promise<Info>;
    })
    .then((info) => {
      auth.info = info;
      return info;
    })
    .catch((e) => {
      infoPromise = null;
      throw e;
    });
  return infoPromise;
}

/** Trades the token for a session cookie, which lets the browser load pages, images and files. */
const login = (token: string) =>
  fetch('/api/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ token }),
  });

/**
 * Called when a read was refused (private server, no session). Signs in with the stored
 * token, or asks for one. Resolves to false when the user cancels.
 */
export async function ensureSession(): Promise<boolean> {
  if (auth.token) {
    try {
      if ((await login(auth.token)).ok) return true;
    } catch {
      return false;
    }
    forgetToken();
  }
  return (await ensureToken()) !== null && auth.token !== '';
}

/** Token for a write call: '' when the server needs none, null when the user cancelled. */
export async function ensureToken(): Promise<string | null> {
  let required = true;
  try {
    required = (await loadInfo()).auth_required;
  } catch {
    // unknown: fall through and behave as if a token is needed
  }
  if (!required) return '';
  if (auth.token) return auth.token;
  if (pending) return null;
  auth.error = '';
  auth.asking = true;
  return new Promise((resolve) => (pending = resolve));
}

export async function submitToken(token: string): Promise<void> {
  token = token.trim();
  if (!token) {
    auth.error = 'Enter the token.';
    return;
  }
  auth.checking = true;
  auth.error = '';
  try {
    const r = await login(token);
    if (r.status === 401 || r.status === 403) {
      auth.error = 'The server rejected this token.';
      return;
    }
    if (!r.ok) {
      auth.error = `Could not verify the token (HTTP ${r.status}).`;
      return;
    }
    auth.token = token;
    try {
      localStorage.setItem(KEY, token);
    } catch {
      // private mode: keep it for this page only
    }
    auth.asking = false;
    pending?.(token);
    pending = null;
  } catch {
    auth.error = 'Could not reach the server.';
  } finally {
    auth.checking = false;
  }
}

export function cancelToken(): void {
  auth.asking = false;
  pending?.(null);
  pending = null;
}

export function forgetToken(): void {
  auth.token = '';
  try {
    localStorage.removeItem(KEY);
  } catch {
    // nothing stored
  }
  fetch('/api/auth/logout', { method: 'POST' }).catch(() => {});
}
