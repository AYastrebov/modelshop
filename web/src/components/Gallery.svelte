<script lang="ts">
  import { listProjects, thumbUrl } from '../lib/api';
  import { ago, dateTime } from '../lib/format';
  import type { ProjectSummary } from '../lib/types';

  let projects = $state<ProjectSummary[] | null>(null);
  let error = $state('');
  let query = $state('');
  let activeTags = $state<string[]>([]);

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
    return [...count.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([t]) => t);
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

  function toggleTag(t: string) {
    activeTags = activeTags.includes(t) ? activeTags.filter((x) => x !== t) : [...activeTags, t];
  }
</script>

<div class="tools">
  <input class="input search" type="search" placeholder="Search projects" aria-label="Search projects" bind:value={query} />
  {#if tags.length}
    <div class="tags" role="group" aria-label="Filter by tag">
      {#each tags as t (t)}
        <button class="chip tag" class:on={activeTags.includes(t)} aria-pressed={activeTags.includes(t)} onclick={() => toggleTag(t)}>
          {t}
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
    <p>Nothing matches.</p>
    <button class="btn" onclick={() => ((query = ''), (activeTags = []))}>Clear filters</button>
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
              <svg viewBox="0 0 32 32" width="56" height="56" aria-hidden="true">
                <path d="M16 4.500 26 10.200v11.600L16 27.500 6 21.800V10.200z" fill="none" stroke="currentColor" stroke-width="1.400" stroke-linejoin="round" />
                <path d="M6.400 10.500 16 16l9.600-5.500M16 16v11" fill="none" stroke="currentColor" stroke-width="1.400" stroke-linejoin="round" />
              </svg>
            {/if}
            <span class="badge {p.status}">{p.status}</span>
          </div>
          <div class="body">
            <h2>{p.title || p.slug}</h2>
            {#if p.description}<p class="desc">{p.description}</p>{/if}
            {#if p.tags.length}
              <div class="card-tags">
                {#each p.tags as t (t)}<span class="chip">{t}</span>{/each}
              </div>
            {/if}
            <p class="meta muted">
              <span>{p.model_count} {p.model_count === 1 ? 'model' : 'models'}</span>
              <span title={dateTime(p.updated)}>updated {ago(p.updated)}</span>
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
    margin-bottom: 1rem;
  }
  .search {
    max-width: 420px;
  }
  .tags {
    display: flex;
    flex-wrap: wrap;
    gap: 0.4rem;
  }
  .tag {
    min-height: 30px;
    cursor: pointer;
  }
  @media (pointer: coarse) {
    .tag {
      min-height: var(--tap);
      padding-inline: 0.9em;
    }
  }
  .tag:hover {
    color: var(--text);
  }
  .tag.on {
    background: var(--primary);
    border-color: var(--primary);
    color: var(--on-primary);
    font-weight: 600;
  }
  .grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
    gap: 1rem;
    margin: 0;
    padding: 0;
    list-style: none;
  }
  .card {
    display: flex;
    flex-direction: column;
    height: 100%;
    overflow: hidden;
    border: 1px solid var(--border);
    border-radius: var(--radius);
    background: var(--surface);
    color: var(--text);
    transition:
      border-color 0.12s,
      transform 0.12s;
  }
  .card:hover {
    border-color: var(--primary);
    text-decoration: none;
    transform: translateY(-2px);
  }
  .cover {
    position: relative;
    display: grid;
    place-items: center;
    aspect-ratio: 4 / 3;
    background: var(--stage);
    color: var(--surface-3);
  }
  .cover img {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: contain;
  }
  .cover .badge {
    position: absolute;
    top: 0.5rem;
    left: 0.5rem;
    backdrop-filter: blur(6px);
  }
  .cover .badge.draft {
    background: color-mix(in srgb, var(--surface-3) 85%, transparent);
  }
  .cover .badge.published {
    background: var(--primary);
    color: var(--on-primary);
  }
  .body {
    display: flex;
    flex: 1;
    flex-direction: column;
    gap: 0.45rem;
    padding: 0.75rem 0.85rem 0.8rem;
  }
  h2 {
    font-size: 1.02rem;
    line-height: 1.3;
  }
  .desc {
    display: -webkit-box;
    overflow: hidden;
    color: var(--muted);
    font-size: 0.9rem;
    line-height: 1.4;
    -webkit-box-orient: vertical;
    -webkit-line-clamp: 3;
    line-clamp: 3;
  }
  .card-tags {
    display: flex;
    flex-wrap: wrap;
    gap: 0.3rem;
  }
  .meta {
    display: flex;
    justify-content: space-between;
    gap: 0.5rem;
    margin-top: auto;
    padding-top: 0.2rem;
    font-size: 0.8rem;
  }
  @media (max-width: 560px) {
    .grid {
      grid-template-columns: 1fr;
    }
    .search {
      max-width: none;
    }
    .cover {
      aspect-ratio: 16 / 9;
    }
  }
</style>
