<script lang="ts">
  import { renderMarkdown } from '../lib/markdown';

  let {
    source,
    slug,
    file = 'README.md',
    skipTitle = '',
  }: { source: string; slug: string; file?: string; skipTitle?: string } = $props();

  // A README usually opens with the project's name, which the page already shows as its heading.
  const body = $derived.by(() => {
    const match = /^\s*#\s+(.+?)\s*#*\s*(\r?\n|$)/.exec(source);
    const same = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase();
    return skipTitle && match && same(match[1], skipTitle) ? source.slice(match[0].length) : source;
  });
  const html = $derived(renderMarkdown(body, slug, file));
</script>

<div class="md">{@html html}</div>

<style>
  .md {
    overflow-wrap: anywhere;
    line-height: 1.6;
  }
  .md :global(> :first-child) {
    margin-top: 0;
  }
  .md :global(> :last-child) {
    margin-bottom: 0;
  }
  .md :global(h1),
  .md :global(h2),
  .md :global(h3),
  .md :global(h4) {
    margin: 1.5em 0 0.5em;
    line-height: 1.25;
  }
  .md :global(h1) {
    font-size: 1.45rem;
  }
  .md :global(h2) {
    padding-bottom: 0.25em;
    border-bottom: 1px solid var(--border);
    font-size: 1.2rem;
  }
  .md :global(h3) {
    font-size: 1.05rem;
  }
  .md :global(h4) {
    font-size: 0.97rem;
  }
  .md :global(p),
  .md :global(ul),
  .md :global(ol),
  .md :global(pre),
  .md :global(blockquote),
  .md :global(.table-wrap) {
    margin: 0 0 0.9em;
  }
  .md :global(ul),
  .md :global(ol) {
    padding-left: 1.4em;
  }
  .md :global(li + li) {
    margin-top: 0.2em;
  }
  .md :global(img) {
    height: auto;
    border-radius: var(--radius-sm);
    outline: 1px solid color-mix(in srgb, var(--border) 70%, transparent);
    outline-offset: -1px;
  }
  /* renders are drawn on white: take the glare off them on a dark page */
  @media (prefers-color-scheme: dark) {
    .md :global(img) {
      filter: brightness(0.86);
    }
  }
  .md :global(code) {
    padding: 0.1em 0.35em;
    border-radius: 4px;
    background: var(--surface-2);
    font-family: var(--mono);
    font-size: 0.88em;
  }
  .md :global(pre) {
    overflow-x: auto;
    padding: 0.75em 0.9em;
    border: 1px solid var(--border);
    border-radius: var(--radius-sm);
    background: var(--surface-2);
    overflow-wrap: normal;
  }
  .md :global(pre code) {
    padding: 0;
    background: none;
  }
  .md :global(blockquote) {
    padding: 0.1em 0 0.1em 0.9em;
    border-left: 3px solid var(--primary);
    color: var(--muted);
  }
  .md :global(hr) {
    margin: 1.5em 0;
    border: 0;
    border-top: 1px solid var(--border);
  }
  .md :global(.table-wrap) {
    overflow-x: auto;
  }
  /* tables fit the column and wrap their text; only a table of long unbreakable values scrolls */
  .md :global(table) {
    width: 100%;
    border-collapse: collapse;
    font-size: 0.92rem;
    overflow-wrap: break-word;
  }
  .md :global(th),
  .md :global(td) {
    padding: 0.4em 0.7em;
    border: 1px solid var(--border);
    text-align: left;
    vertical-align: top;
  }
  .md :global(th) {
    background: var(--surface-2);
    font-weight: 600;
    white-space: nowrap;
  }
  .md :global(input[type='checkbox']) {
    margin-right: 0.4em;
    accent-color: var(--primary);
  }
</style>
