<script lang="ts">
  import { listProjects, thumbUrl } from '../lib/api';
  import { ago, dateTime } from '../lib/format';
  import { param, refine } from '../lib/router.svelte';
  import type { ProjectSummary } from '../lib/types';

  let projects = $state<ProjectSummary[] | null>(null);
  let error = $state('');

  // the search and the tag filter live in the URL, so a filtered view can be bookmarked and shared
  const query = $derived(param('q'));
  const activeTags = $derived(param('tag').split(',').filter(Boolean));

  async function load() {
    error = '';
    projects = null;
    try {
      projects = await listProjects();
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    }
  }
  load();

  $effect(() => {
    document.title = 'modelshop';
  });

  const tags = $derived.by(() => {
    const count = new Map<string, number>();
    for (const p of projects ?? []) for (const t of p.tags) count.set(t, (count.get(t) ?? 0) + 1);
    return [...count.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  });

  const shown = $derived.by(() => {
    const words = query.toLowerCase().split(/\s+/).filter(Boolean);
    return (projects ?? [])
      .filter((p) => activeTags.every((t) => p.tags.includes(t)))
      .filter((p) => {
        const hay = `${p.title} ${p.slug} ${p.description} ${p.tags.join(' ')}`.toLowerCase();
        return words.every((w) => hay.includes(w));
      })
      .sort((a, b) => (a.updated < b.updated ? 1 : a.updated > b.updated ? -1 : 0));
  });

  const filtered = $derived(query !== '' || activeTags.length > 0);

  function toggleTag(t: string) {
    const next = activeTags.includes(t) ? activeTags.filter((x) => x !== t) : [...activeTags, t];
    refine({ tag: next.join(',') || null });
  }

  let searchBox = $state<HTMLInputElement>();
  function shortcut(e: KeyboardEvent) {
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test((e.target as Element | null)?.tagName ?? '');
    if (e.key === '/' && !typing && !e.metaKey && !e.ctrlKey) {
      e.preventDefault();
      searchBox?.focus();
    }
  }
</script>

<svelte:window onkeydown={shortcut} />

<div class="tools">
  <div class="find">
    <input
      class="input"
      type="search"
      placeholder="Search projects"
      aria-label="Search projects"
      autocomplete="off"
      bind:this={searchBox}
      value={query}
      oninput={(e) => refine({ q: e.currentTarget.value || null })}
    />
    {#if projects?.length}
      <p class="count muted num" aria-live="polite">
        {filtered ? `${shown.length} of ${projects.length}` : projects.length}
        {projects.length === 1 ? 'project' : 'projects'}
      </p>
    {/if}
  </div>
  {#if tags.length}
    <div class="tags" role="group" aria-label="Filter by tag">
      {#each tags as [t, n] (t)}
        <button class="tag" class:on={activeTags.includes(t)} aria-pressed={activeTags.includes(t)} onclick={() => toggleTag(t)}>
          {t}<span class="n num">{n}</span>
        </button>
      {/each}
    </div>
  {/if}
</div>

{#if error}
  <div class="state error">
    <p>Could not load the projects: {error}</p>
    <button class="btn" onclick={load}>Try again</button>
  </div>
{:else if projects === null}
  <div class="state"><div class="spinner"></div></div>
{:else if projects.length === 0}
  <div class="state">
    <p>No projects yet.</p>
    <p>Connect an agent to this server over MCP and ask it to model something; it will appear here.</p>
  </div>
{:else if shown.length === 0}
  <div class="state">
    <p>No project matches this search.</p>
    <button class="btn" onclick={() => refine({ q: null, tag: null })}>Show all projects</button>
  </div>
{:else}
  <ul class="grid">
    {#each shown as p (p.slug)}
      <li>
        <a class="card" href="/p/{encodeURIComponent(p.slug)}">
          <div class="cover">
            {#if p.cover}
              <img src={thumbUrl(p.slug, p.cover, 640)} alt="" loading="lazy" />
            {:else}
              <span class="none">No preview yet</span>
            {/if}
          </div>
          <div class="body">
            <h2>{p.title || p.slug}</h2>
            {#if p.description}<p class="desc">{p.description}</p>{/if}
            <p class="meta muted num">
              {#if p.status === 'draft'}<span class="badge draft">Draft</span>{/if}
              <span>{p.model_count} {p.model_count === 1 ? 'model' : 'models'}</span>
              <span title={dateTime(p.updated)}>{ago(p.updated)}</span>
              {#if p.tags.length}<span class="card-tags">{p.tags.join(', ')}</span>{/if}
            </p>
          </div>
        </a>
      </li>
    {/each}
  </ul>
{/if}

<style>
  .tools {
    display: grid;
    gap: 0.6rem;
    margin-bottom: 1.1rem;
  }
  .find {
    display: flex;
    align-items: center;
    gap: 0.9rem;
  }
  .find .input {
    max-width: 420px;
  }
  .count {
    font-size: 0.87rem;
    white-space: nowrap;
  }
  .tags {
    display: flex;
    flex-wrap: wrap;
    gap: 0.35rem;
  }
  /* quiet until one is active: the filter that is on is the only thing in colour */
  .tag {
    display: inline-flex;
    align-items: baseline;
    gap: 0.35em;
    min-height: 32px;
    padding: 0 0.5rem;
    border: 0;
    border-radius: var(--radius-sm);
    background: var(--surface-2);
    color: var(--muted);
    font-size: 0.9rem;
    cursor: pointer;
  }
  @media (pointer: coarse) {
    .tag {
      min-height: var(--tap);
      padding: 0 0.7rem;
    }
  }
  .tag .n {
    font-size: 0.78rem;
    opacity: 0.7;
  }
  .tag:hover {
    color: var(--text);
    background: var(--surface-3);
  }
  .tag.on {
    background: var(--primary);
    color: var(--on-primary);
    font-weight: 600;
  }
  .tag.on .n {
    opacity: 0.8;
  }

  .grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(min(100%, 264px), 1fr));
    gap: 1.5rem 1.1rem;
    margin: 0;
    padding: 0;
    list-style: none;
  }
  .grid li {
    display: grid;
  }
  /* the meta line sits on the bottom edge, so it lines up across a row whatever the title length */
  .card {
    display: grid;
    grid-template-rows: auto 1fr;
    gap: 0.6rem;
    color: inherit;
    border-radius: var(--radius);
  }
  .card:hover {
    text-decoration: none;
  }
  /* every cover is the same 4:3 sheet of paper, whatever the shape of the render on it */
  .cover {
    display: grid;
    place-items: center;
    aspect-ratio: 4 / 3;
    overflow: hidden;
    border-radius: var(--radius);
    background: var(--paper);
    outline: 1px solid color-mix(in srgb, var(--border) 60%, transparent);
    outline-offset: -1px;
    transition: outline-color 0.12s;
  }
  .card:hover .cover,
  .card:focus-visible .cover {
    outline: 2px solid var(--primary);
    outline-offset: -2px;
  }
  .cover img {
    width: 100%;
    height: 100%;
    object-fit: contain;
    /* white render backgrounds melt into the paper instead of sitting on it as a box */
    mix-blend-mode: multiply;
  }
  .cover .none {
    color: #63636e;
    font-size: 0.87rem;
  }
  .body {
    display: grid;
    grid-template-rows: auto 1fr auto;
    align-content: start;
    gap: 0.2rem;
    padding-inline: 0.15rem;
  }
  h2 {
    font-size: 1rem;
    font-weight: 650;
    line-height: 1.3;
    overflow-wrap: anywhere;
  }
  .desc {
    display: -webkit-box;
    -webkit-box-orient: vertical;
    -webkit-line-clamp: 2;
    line-clamp: 2;
    overflow: hidden;
    color: var(--muted);
    font-size: 0.9rem;
    line-height: 1.4;
  }
  .meta {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.1rem 0.75rem;
    margin-top: 0.15rem;
    font-size: 0.82rem;
  }
  .card-tags {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
</style>
