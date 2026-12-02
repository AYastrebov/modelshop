import DOMPurify from 'dompurify';
import { marked } from 'marked';
import { rawUrl, thumbUrl } from './api';

const ABSOLUTE = /^(?:[a-z][a-z0-9+.-]*:|\/\/|#)/i;

/** Resolve `rel` against the directory of the markdown file, as a project-relative path. */
function resolve(baseDir: string, rel: string): { path: string; suffix: string } | null {
  try {
    const u = new URL(rel, `http://x/${baseDir ? baseDir + '/' : ''}`);
    const path = decodeURIComponent(u.pathname.replace(/^\/+/, ''));
    return path ? { path, suffix: u.hash } : null;
  } catch {
    return null;
  }
}

/**
 * Markdown -> sanitized HTML. Relative images and links point at the project's raw files;
 * external links open in a new tab.
 */
export function renderMarkdown(source: string, slug: string, file = 'README.md'): string {
  const html = marked.parse(source, { gfm: true, async: false }) as string;
  const tpl = document.createElement('template');
  tpl.innerHTML = DOMPurify.sanitize(html, { USE_PROFILES: { html: true } });
  const baseDir = file.includes('/') ? file.slice(0, file.lastIndexOf('/')) : '';

  for (const el of tpl.content.querySelectorAll<HTMLElement>('img[src], a[href], source[src], video[src]')) {
    const attr = el.hasAttribute('src') ? 'src' : 'href';
    const value = el.getAttribute(attr) ?? '';
    if (ABSOLUTE.test(value)) {
      if (el.tagName === 'A' && !value.startsWith('#')) {
        el.setAttribute('target', '_blank');
        el.setAttribute('rel', 'noopener noreferrer');
      }
      continue;
    }
    const r = resolve(baseDir, value);
    if (!r) continue;
    // inline pictures load as screen-sized WebP; links still point at the original file
    const picture = el.tagName === 'IMG' && /\.(png|jpe?g|webp)$/i.test(r.path);
    el.setAttribute(attr, picture ? thumbUrl(slug, r.path, 1600) : rawUrl(slug, r.path) + r.suffix);
    if (el.tagName === 'A') el.setAttribute('target', '_blank');
  }
  for (const img of tpl.content.querySelectorAll('img')) img.setAttribute('loading', 'lazy');
  for (const table of tpl.content.querySelectorAll('table')) {
    const wrap = document.createElement('div');
    wrap.className = 'table-wrap';
    table.replaceWith(wrap);
    wrap.append(table);
  }
  return tpl.innerHTML;
}
