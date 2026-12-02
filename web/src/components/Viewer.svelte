<script lang="ts">
  import { onDestroy } from 'svelte';
  import type { ModelViewer, ViewFormat } from '../lib/viewer';

  import { auth } from '../lib/auth.svelte';

  let { url, format, name = 'model' }: { url: string; format: ViewFormat; name?: string } = $props();
  const bedSize = $derived(auth.info?.bed ? `${auth.info.bed[0]} × ${auth.info.bed[1]} mm` : 'print');

  let host = $state<HTMLDivElement>();
  let viewer: ModelViewer | null = null;
  let status = $state<'loading' | 'ready' | 'error'>('loading');
  let error = $state('');
  let progress = $state(0);
  let bed = $state(true);
  let seq = 0;

  $effect(() => {
    const target = host;
    const u = url;
    const f = format;
    if (!target) return;
    const mine = ++seq;
    status = 'loading';
    progress = 0;
    (async () => {
      try {
        if (!viewer) {
          const mod = await import('../lib/viewer');
          if (mine !== seq) return;
          viewer ??= new mod.ModelViewer(target);
        }
        await viewer.load(u, f, (p) => mine === seq && (progress = p));
        if (mine === seq) {
          status = 'ready';
          viewer.setLabel(`3D view of ${name}. Drag or use the arrow keys to turn it, plus and minus to zoom, 0 to reset.`);
        }
      } catch (e) {
        if (mine !== seq) return;
        status = 'error';
        error = e instanceof Error ? e.message : String(e);
      }
    })();
  });

  onDestroy(() => {
    seq++;
    viewer?.dispose();
    viewer = null;
  });

  function toggleBed() {
    bed = !bed;
    viewer?.setBedVisible(bed);
  }
</script>

<div class="viewer">
  <div class="canvas" bind:this={host}></div>
  {#if status === 'loading'}
    <div class="overlay">
      <div class="spinner"></div>
      {#if progress > 0 && progress < 1}<span>{Math.round(progress * 100)}%</span>{/if}
    </div>
  {:else if status === 'error'}
    <div class="overlay error">
      <p>Could not show this model.</p>
      <p class="detail">{error}</p>
    </div>
  {/if}
  <div class="controls">
    <button class="btn small" onclick={toggleBed} aria-pressed={bed} title="Show or hide the {bedSize} bed">Bed</button>
    <button class="btn small" onclick={() => viewer?.resetView()}>Reset view</button>
  </div>
</div>

<style>
  .viewer {
    position: relative;
    width: 100%;
    height: 100%;
    overflow: hidden;
    background: var(--stage);
  }
  .canvas {
    position: absolute;
    inset: 0;
  }
  .canvas :global(canvas:focus-visible) {
    outline: 2px solid var(--primary);
    outline-offset: -2px;
  }
  .overlay {
    position: absolute;
    inset: 0;
    display: grid;
    place-content: center;
    justify-items: center;
    gap: 0.5rem;
    padding: 1rem;
    color: var(--muted);
    text-align: center;
    pointer-events: none;
  }
  .overlay.error {
    background: color-mix(in srgb, var(--stage) 85%, transparent);
    color: var(--err);
  }
  .detail {
    max-width: 40ch;
    font-size: 0.85rem;
    color: var(--muted);
    overflow-wrap: anywhere;
  }
  .controls {
    position: absolute;
    right: 0.5rem;
    bottom: 0.5rem;
    display: flex;
    gap: 0.4rem;
  }
  .controls .btn {
    background: color-mix(in srgb, var(--surface-2) 85%, transparent);
    backdrop-filter: blur(6px);
  }
  .controls .btn[aria-pressed='false'] {
    color: var(--muted);
  }
</style>
