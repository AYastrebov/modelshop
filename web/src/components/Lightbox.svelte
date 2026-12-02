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

  // A real dialog: the browser traps focus inside it, closes it on Escape and
  // returns focus to the thumbnail that opened it.
  let dialog = $state<HTMLDialogElement>();
  $effect(() => {
    if (dialog && !dialog.open) dialog.showModal();
  });

  function key(e: KeyboardEvent) {
    if (e.key === 'ArrowLeft' && many) step(-1);
    else if (e.key === 'ArrowRight' && many) step(1);
  }
</script>

{#if current}
  <dialog
    class="lightbox"
    aria-label="Image viewer"
    bind:this={dialog}
    onclose={onclose}
    onkeydown={key}
    onclick={(e) => e.target === e.currentTarget && dialog?.close()}
    ontouchstart={(e) => (startX = e.touches[0].clientX)}
    ontouchend={(e) => {
      const dx = e.changedTouches[0].clientX - startX;
      if (many && Math.abs(dx) > 60) step(dx < 0 ? 1 : -1);
    }}
  >
    <img src={current.src} alt={basename(current.path)} />
    <div class="top">
      <span class="name mono">{current.path}{many ? `  ·  ${index + 1} / ${images.length}` : ''}</span>
      <a class="btn small" href={current.full ?? current.src} target="_blank" rel="noopener">Open original</a>
      <button class="btn small" onclick={() => dialog?.close()}>Close</button>
    </div>
    {#if many}
      <button class="nav prev" onclick={() => step(-1)} aria-label="Previous image">‹</button>
      <button class="nav next" onclick={() => step(1)} aria-label="Next image">›</button>
    {/if}
  </dialog>
{/if}

<style>
  .lightbox {
    position: fixed;
    inset: 0;
    width: 100vw;
    max-width: none;
    height: 100dvh;
    max-height: none;
    margin: 0;
    padding: 3.5rem 0.5rem 1rem;
    border: 0;
    background: rgb(0 0 0 / 0.92);
  }
  .lightbox[open] {
    display: grid;
    place-items: center;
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
