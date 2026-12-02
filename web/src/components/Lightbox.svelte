<script lang="ts">
  import { basename } from '../lib/format';

  let {
    images,
    index = $bindable(),
    onclose,
  }: { images: { src: string; path: string; full?: string }[]; index: number; onclose: () => void } = $props();

  const current = $derived(images[index]);
  const many = $derived(images.length > 1);
  let startX = 0;

  const step = (d: number) => (index = (index + d + images.length) % images.length);

  function key(e: KeyboardEvent) {
    if (e.key === 'Escape') onclose();
    else if (e.key === 'ArrowLeft' && many) step(-1);
    else if (e.key === 'ArrowRight' && many) step(1);
  }

  $effect(() => {
    const prev = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => (document.body.style.overflow = prev);
  });
</script>

<svelte:window onkeydown={key} />

{#if current}
  <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
  <div
    class="lightbox"
    role="dialog"
    aria-modal="true"
    aria-label="Image viewer"
    tabindex="-1"
    onclick={(e) => e.target === e.currentTarget && onclose()}
    ontouchstart={(e) => (startX = e.touches[0].clientX)}
    ontouchend={(e) => {
      const dx = e.changedTouches[0].clientX - startX;
      if (many && Math.abs(dx) > 60) step(dx < 0 ? 1 : -1);
    }}
  >
    <img src={current.src} alt={basename(current.path)} />
    <div class="top">
      <span class="name mono">{current.path}{many ? `  ·  ${index + 1} / ${images.length}` : ''}</span>
      <a class="btn small" href={current.full ?? current.src} target="_blank" rel="noopener">Open</a>
      <button class="btn small" onclick={onclose} aria-label="Close">✕</button>
    </div>
    {#if many}
      <button class="nav prev" onclick={() => step(-1)} aria-label="Previous image">‹</button>
      <button class="nav next" onclick={() => step(1)} aria-label="Next image">›</button>
    {/if}
  </div>
{/if}

<style>
  .lightbox {
    position: fixed;
    inset: 0;
    z-index: 100;
    display: grid;
    place-items: center;
    padding: 3.5rem 0.5rem 1rem;
    background: rgb(0 0 0 / 0.9);
  }
  img {
    max-width: 100%;
    max-height: 100%;
    min-height: 0;
    object-fit: contain;
    border-radius: 4px;
  }
  .top {
    position: absolute;
    top: 0;
    right: 0;
    left: 0;
    display: flex;
    align-items: center;
    gap: 0.5rem;
    padding: 0.5rem max(0.6rem, env(safe-area-inset-right)) 0.5rem max(0.75rem, env(safe-area-inset-left));
    color: #e6e6ea;
  }
  .name {
    flex: 1;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: pre;
  }
  .nav {
    position: absolute;
    top: 50%;
    width: 48px;
    height: 64px;
    margin-top: -32px;
    border: 0;
    border-radius: 8px;
    background: rgb(40 40 46 / 0.7);
    color: #fff;
    font-size: 2rem;
    line-height: 1;
    cursor: pointer;
  }
  .nav:hover {
    background: var(--primary);
    color: var(--on-primary);
  }
  .prev {
    left: 0.5rem;
  }
  .next {
    right: 0.5rem;
  }
</style>
