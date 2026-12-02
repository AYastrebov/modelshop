<script lang="ts">
  import Gallery from './components/Gallery.svelte';
  import Project from './components/Project.svelte';
  import TokenDialog from './components/TokenDialog.svelte';
  import { auth, forgetToken, loadInfo } from './lib/auth.svelte';
  import { projectSlug, route } from './lib/router.svelte';

  const slug = $derived(projectSlug(route.path));
  const known = $derived(route.path === '/' || slug !== null);

  loadInfo().catch(() => {});
</script>

<header class="bar">
  <a class="brand" href="/" aria-label="modelshop, all projects">
    <svg viewBox="0 0 32 32" width="26" height="26" aria-hidden="true">
      <path d="M16 4.500 26 10.200v11.600L16 27.500 6 21.800V10.200z" fill="none" stroke="var(--primary)" stroke-width="2.200" stroke-linejoin="round" />
      <path d="M6.400 10.500 16 16l9.600-5.500M16 16v11" fill="none" stroke="var(--primary-soft)" stroke-width="1.800" stroke-linejoin="round" />
    </svg>
    <span>modelshop</span>
  </a>
  <span class="grow"></span>
  {#if auth.token}
    <button class="btn ghost small" onclick={forgetToken} title="Remove the stored access token from this browser">
      Forget token
    </button>
  {/if}
</header>

<main>
  {#if slug !== null}
    {#key slug}
      <Project {slug} />
    {/key}
  {:else if known}
    <Gallery />
  {:else}
    <div class="state">
      <p>There is no page at <span class="mono">{route.path}</span>.</p>
      <a class="btn" href="/">All projects</a>
    </div>
  {/if}
</main>

<TokenDialog />

<style>
  .bar {
    position: sticky;
    top: 0;
    z-index: 20;
    display: flex;
    align-items: center;
    gap: 0.75rem;
    height: 52px;
    /* the bar's content lines up with the page column on wide screens */
    padding: 0 max(1rem, env(safe-area-inset-right), calc((100vw - 1500px) / 2 + 1rem)) 0
      max(1rem, env(safe-area-inset-left), calc((100vw - 1500px) / 2 + 1rem));
    border-bottom: 1px solid var(--border);
    background: color-mix(in srgb, var(--bg) 88%, transparent);
    backdrop-filter: blur(10px);
  }
  .brand {
    display: inline-flex;
    align-items: center;
    gap: 0.5rem;
    min-height: var(--tap);
    color: var(--text);
    font-weight: 650;
    font-size: 1.05rem;
    letter-spacing: 0.01em;
  }
  .brand:hover {
    text-decoration: none;
  }
  .grow {
    flex: 1;
  }
  main {
    max-width: 1500px;
    margin: 0 auto;
    padding: 1rem max(1rem, env(safe-area-inset-right)) 3rem max(1rem, env(safe-area-inset-left));
  }
</style>
