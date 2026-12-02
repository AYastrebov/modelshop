import { fileLink, rawUrl } from './api';
import { auth } from './auth.svelte';

type Platform = 'mac' | 'desktop' | 'mobile';

function platform(): Platform {
  const ua = navigator.userAgent;
  // iPadOS reports itself as a Mac; the touch points give it away
  const touchMac = /Macintosh/.test(ua) && navigator.maxTouchPoints > 1;
  if (/Android|iPhone|iPad|iPod/.test(ua) || touchMac) return 'mobile';
  return /Macintosh|Mac OS X/.test(ua) ? 'mac' : 'desktop';
}

/** Name of the slicer the server is set up for, or null when there is nothing to offer. */
export function slicerName(): string | null {
  const slicer = auth.info?.slicer ?? 'bambu';
  if (slicer === 'none' || platform() === 'mobile') return null;
  return slicer === 'orca' ? 'OrcaSlicer' : 'Bambu Studio';
}

/**
 * Hands a file to the slicer through its URL scheme. The slicer downloads the file itself,
 * so it gets an absolute URL that ends in the file name; on a private server that is a
 * time-limited link, because the slicer has no session.
 */
export async function openInSlicer(slug: string, path: string): Promise<void> {
  const local = auth.info?.public_read === false ? await fileLink(slug, path) : rawUrl(slug, path);
  const url = encodeURIComponent(location.origin + local);
  if (auth.info?.slicer === 'orca') location.href = `orcaslicer://open?file=${url}`;
  else location.href = platform() === 'mac' ? `bambustudioopen://${url}` : `bambustudio://open?file=${url}`;
}
