import { ensureSession, ensureToken, forgetToken } from './auth.svelte';
import type { FileEntry, ProjectDetail, ProjectPatch, ProjectSummary } from './types';

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

/** Thrown when the user closes the token dialog; callers ignore it silently. */
export class Cancelled extends Error {}

const seg = (path: string) => path.split('/').map(encodeURIComponent).join('/');

export const projectUrl = (slug: string) => `/api/projects/${encodeURIComponent(slug)}`;
export const rawUrl = (slug: string, path: string, download = false) =>
  `${projectUrl(slug)}/raw/${seg(path)}${download ? '?download=1' : ''}`;
/** Downscaled WebP of a project image; width is one of 320, 640, 1600. */
export const thumbUrl = (slug: string, path: string, w: 320 | 640 | 1600 = 640) =>
  `${projectUrl(slug)}/thumb/${seg(path)}?w=${w}`;
export const archiveUrl = (slug: string) => `${projectUrl(slug)}/archive.zip`;

async function fail(r: Response): Promise<never> {
  let message = `HTTP ${r.status}`;
  try {
    const body = await r.json();
    if (typeof body?.detail === 'string') message = body.detail;
    else if (body?.detail) message = JSON.stringify(body.detail);
  } catch {
    // not JSON
  }
  throw new ApiError(r.status, message);
}

export async function get<T>(url: string): Promise<T> {
  for (let attempt = 0; ; attempt++) {
    let r: Response;
    try {
      r = await fetch(url);
    } catch {
      throw new ApiError(0, 'Could not reach the server.');
    }
    // private server: sign in once, then repeat the request with the session cookie
    if (r.status === 401 && attempt === 0 && (await ensureSession())) continue;
    if (!r.ok) await fail(r);
    return r.json();
  }
}

/** URL of one file that works without a session for a few hours (for slicers). */
export const fileLink = (slug: string, path: string) =>
  get<{ url: string }>(`${projectUrl(slug)}/link/${seg(path)}`).then((r) => r.url);

/** A write call. Asks for the token when needed and once more if the stored one is rejected. */
async function write(url: string, init: RequestInit): Promise<Response> {
  for (let attempt = 0; ; attempt++) {
    const token = await ensureToken();
    if (token === null) throw new Cancelled('cancelled');
    const headers = new Headers(init.headers);
    if (token) headers.set('Authorization', `Bearer ${token}`);
    let r: Response;
    try {
      r = await fetch(url, { ...init, headers });
    } catch {
      throw new ApiError(0, 'Could not reach the server.');
    }
    if (r.status === 401 && token && attempt === 0) {
      forgetToken();
      continue;
    }
    if (!r.ok) await fail(r);
    return r;
  }
}

export const listProjects = () => get<ProjectSummary[]>('/api/projects');
export const getProject = (slug: string) => get<ProjectDetail>(projectUrl(slug));

export async function patchProject(slug: string, patch: ProjectPatch): Promise<ProjectSummary> {
  const r = await write(projectUrl(slug), {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(patch),
  });
  return r.json();
}

export async function uploadFiles(slug: string, files: File[], dir = 'refs'): Promise<FileEntry[]> {
  const body = new FormData();
  for (const f of files) body.append('files', f, f.name);
  const r = await write(`${projectUrl(slug)}/upload?dir=${encodeURIComponent(dir)}`, { method: 'POST', body });
  return r.json();
}

export async function deleteFile(slug: string, path: string): Promise<void> {
  await write(rawUrl(slug, path), { method: 'DELETE' });
}
