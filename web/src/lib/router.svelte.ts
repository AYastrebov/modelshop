// Minimal history-API router: one reactive location, links are intercepted globally.
export const route = $state({ path: location.pathname, search: location.search, hash: location.hash });

function sync(): void {
  route.path = location.pathname;
  route.search = location.search;
  route.hash = location.hash;
}

export function navigate(to: string, replace = false): void {
  if (to === location.pathname + location.search + location.hash) return;
  const before = location.pathname;
  if (replace) history.replaceState(null, '', to);
  else history.pushState(null, '', to);
  sync();
  if (location.pathname !== before) window.scrollTo(0, 0);
}

/** Change query parameters or the hash of the current page without adding a history entry. */
export function refine(params: Record<string, string | null>, hash?: string): void {
  const query = new URLSearchParams(location.search);
  for (const [key, value] of Object.entries(params)) {
    if (value) query.set(key, value);
    else query.delete(key);
  }
  const text = query.toString();
  navigate(location.pathname + (text ? `?${text}` : '') + (hash === undefined ? location.hash : hash ? `#${hash}` : ''), true);
}

export const param = (name: string): string => new URLSearchParams(route.search).get(name) ?? '';

window.addEventListener('popstate', sync);
window.addEventListener('hashchange', sync);

document.addEventListener('click', (e) => {
  if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
  const a = (e.target as Element | null)?.closest?.('a');
  if (!a || !a.href || a.target || a.hasAttribute('download')) return;
  const url = new URL(a.href);
  if (url.origin !== location.origin || url.pathname.startsWith('/api/')) return;
  e.preventDefault();
  navigate(url.pathname + url.search + url.hash);
});

/** "/p/:slug" -> slug, otherwise null. */
export function projectSlug(path: string): string | null {
  const m = /^\/p\/([^/]+)\/?$/.exec(path);
  return m ? decodeURIComponent(m[1]) : null;
}
