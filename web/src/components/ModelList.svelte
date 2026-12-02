<script lang="ts">
  import { rawUrl } from '../lib/api';
  import { auth } from '../lib/auth.svelte';
  import { openInSlicer, slicerName } from '../lib/slicer';
  import { bytes, dims, volume } from '../lib/format';
  import type { Model } from '../lib/types';

  let { slug, models, selected = $bindable() }: { slug: string; models: Model[]; selected: number } = $props();

  // depends on the server settings, which arrive with /api/info
  const slicer = $derived(auth.info ? slicerName() : null);
</script>

<ul class="models">
  {#each models as m, i (m.name + i)}
    <li class:on={i === selected}>
      <button class="row" aria-expanded={i === selected} onclick={() => (selected = i)}>
        <span class="name">{m.name}</span>
        <span class="facts muted">
          {#if m.dims}<span>{dims(m.dims)}</span>{/if}
          {#if m.volume_cm3 != null}<span>{volume(m.volume_cm3)}</span>{/if}
          {#if !m.dims && m.volume_cm3 == null}
            <span>{m.files.map((f) => f.format.toUpperCase()).join(' · ')}</span>
          {/if}
        </span>
        {#if m.note}<span class="note">{m.note}</span>{/if}
      </button>
      {#if i === selected}
        <ul class="files">
          {#each m.files as f (f.path)}
            <li>
              <span class="fmt" title={f.path}>
                <b>{f.format.toUpperCase()}</b> <span class="muted">{bytes(f.size)}</span>
              </span>
              <a class="btn small" href={rawUrl(slug, f.path, true)} download>Download</a>
              {#if slicer}
                <button class="btn small bambu" onclick={() => openInSlicer(slug, f.path).catch(() => {})}>
                  Open in {slicer}
                </button>
              {/if}
            </li>
          {:else}
            <li class="muted">No files.</li>
          {/each}
        </ul>
      {/if}
    </li>
  {/each}
</ul>
{#if slicer}
  <p class="hint muted">
    {slicer} downloads the file from this server and may ask you to confirm a site that is not on its trusted list.
  </p>
{/if}

<style>
  .models {
    display: grid;
    gap: 0.4rem;
    margin: 0;
    padding: 0;
    list-style: none;
  }
  .models > li {
    border: 1px solid var(--border);
    border-radius: var(--radius-sm);
    background: var(--surface);
    overflow: hidden;
  }
  .models > li.on {
    border-color: var(--primary);
  }
  .row {
    display: flex;
    flex-wrap: wrap;
    gap: 0.1rem 0.75rem;
    align-items: baseline;
    justify-content: space-between;
    width: 100%;
    min-height: var(--tap);
    padding: 0.5rem 0.75rem;
    border: 0;
    background: none;
    text-align: left;
    cursor: pointer;
  }
  .row:hover {
    background: var(--surface-2);
  }
  .on .row {
    cursor: default;
  }
  .on .row:hover {
    background: none;
  }
  .name {
    font-weight: 600;
    overflow-wrap: anywhere;
  }
  .on .name {
    color: var(--accent-text);
  }
  .facts {
    display: flex;
    flex-wrap: wrap;
    gap: 0 0.75rem;
    font-size: 0.85rem;
    font-variant-numeric: tabular-nums;
  }
  .note {
    flex-basis: 100%;
    color: var(--muted);
    font-size: 0.88rem;
  }
  .files {
    display: grid;
    gap: 0.4rem;
    margin: 0;
    padding: 0.1rem 0.75rem 0.65rem;
    list-style: none;
  }
  .files li {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.4rem;
  }
  .fmt {
    flex: 1;
    min-width: 6.5rem;
    font-size: 0.88rem;
  }
  .bambu {
    border-color: color-mix(in srgb, var(--primary) 55%, var(--border));
    color: var(--accent-text);
  }
  .hint {
    margin-top: 0.5rem;
    font-size: 0.8rem;
    line-height: 1.4;
  }
</style>
