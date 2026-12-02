<script lang="ts">
  import { dims, volume } from '../lib/format';
  import type { Model } from '../lib/types';

  let { models, selected = $bindable() }: { models: Model[]; selected: number } = $props();
</script>

<!-- A parts list: choosing a row puts that part in the viewer and in the title block above. -->
<ul class="parts" aria-label="Models">
  {#each models as m, i (m.name + i)}
    <li>
      <button class="row" class:on={i === selected} aria-current={i === selected ? 'true' : undefined} onclick={() => (selected = i)}>
        <span class="name">{m.name}</span>
        <span class="size num">{m.dims ? dims(m.dims) : m.files.map((f) => f.format.toUpperCase()).join(', ')}</span>
        <span class="vol num">{m.volume_cm3 != null ? volume(m.volume_cm3) : ''}</span>
        {#if m.note}<span class="note">{m.note}</span>{/if}
      </button>
    </li>
  {/each}
</ul>

<style>
  .parts {
    margin: 0;
    padding: 0;
    list-style: none;
    border-top: 1px solid var(--border);
  }
  li {
    border-bottom: 1px solid var(--border);
  }
  .row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto 5.5em;
    align-items: baseline;
    gap: 0.1rem 1rem;
    width: 100%;
    min-height: var(--tap);
    padding: 0.5rem 0.6rem 0.5rem 0.75rem;
    border: 0;
    /* the bar marks the part on show; it is there for every row so nothing shifts */
    border-left: 3px solid transparent;
    background: none;
    text-align: left;
    cursor: pointer;
  }
  .row:hover {
    background: var(--surface-2);
  }
  .row.on {
    border-left-color: var(--primary);
    background: var(--surface);
  }
  .name {
    font-weight: 600;
    overflow-wrap: anywhere;
  }
  .row.on .name {
    color: var(--accent-text);
  }
  .size,
  .vol {
    color: var(--muted);
    font-family: var(--mono);
    font-size: 0.82rem;
    white-space: nowrap;
  }
  .vol {
    text-align: right;
  }
  .note {
    grid-column: 1 / -1;
    color: var(--muted);
    font-size: 0.85rem;
  }
  @media (max-width: 420px) {
    .row {
      grid-template-columns: minmax(0, 1fr) auto;
    }
    .vol {
      display: none;
    }
  }
</style>
