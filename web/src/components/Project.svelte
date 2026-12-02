<script lang="ts">
  import { ApiError, archiveUrl, Cancelled, deleteFile, getProject, rawUrl, thumbUrl, uploadFiles } from '../lib/api';
  import { auth } from '../lib/auth.svelte';
  import { ago, basename, bytes, date, dateTime, dims, dirname, duration, volume } from '../lib/format';
  import { param, refine, route } from '../lib/router.svelte';
  import { openInSlicer, slicerName } from '../lib/slicer';
  import type { FileEntry, ProjectDetail } from '../lib/types';
  import EditDialog from './EditDialog.svelte';
  import Lightbox from './Lightbox.svelte';
  import Markdown from './Markdown.svelte';
  import ModelList from './ModelList.svelte';
  import Viewer from './Viewer.svelte';

  let { slug }: { slug: string } = $props();

  const TABS = ['description', 'spec', 'printing', 'prints', 'checks', 'previews', 'refs', 'files', 'activity'] as const;
  type Tab = (typeof TABS)[number];

  let project = $state<ProjectDetail | null>(null);
  let error = $state('');
  let missing = $state(false);
  let selected = $state(0);
  let editing = $state(false);
  let lightbox = $state<{ images: { src: string; path: string }[]; index: number } | null>(null);
  let stageImage = $state(0);

  let uploading = $state(false);
  let actionError = $state('');
  let confirming = $state<string | null>(null);
  let deleting = $state<string | null>(null);
  let dragging = $state(false);

  async function load(quiet = false) {
    if (!quiet) {
      project = null;
      error = '';
      missing = false;
    }
    try {
      const p = await getProject(slug);
      project = p;
      if (!quiet || selected >= p.models.length) {
        // open on the model named in the URL, else on one the viewer can show
        const named = p.models.findIndex((m) => m.name === param('m'));
        selected = named >= 0 ? named : Math.max(0, p.models.findIndex((m) => m.view_path));
      }
      if (stageImage >= p.previews.length) stageImage = 0;
    } catch (e) {
      if (quiet) return;
      missing = e instanceof ApiError && e.status === 404;
      error = e instanceof Error ? e.message : String(e);
    }
  }
  // svelte-ignore state_referenced_locally
  load();

  $effect(() => {
    document.title = project ? `${project.title || project.slug} · modelshop` : 'modelshop';
  });

  const model = $derived(project?.models[selected] ?? null);
  const viewFormat = $derived.by(() => {
    const path = model?.view_path;
    if (!path) return null;
    const ext = path.slice(path.lastIndexOf('.') + 1).toLowerCase();
    return ext === 'stl' || ext === '3mf' ? ext : null;
  });

  // the open tab and the model on show are part of the address: reload, back and shared links keep them
  const tab = $derived.by<Tab>(() => {
    const wanted = route.hash.slice(1) as Tab;
    return TABS.includes(wanted) && tabs.some((t) => t.id === wanted) ? wanted : 'description';
  });
  const showTab = (id: Tab) => refine({}, id === 'description' ? '' : id);
  function choose(index: number) {
    selected = index;
    const name = project?.models[index]?.name;
    refine({ m: index === 0 || !name ? null : name });
  }

  const slicer = $derived(auth.info ? slicerName() : null);
  /** The file a slicer should get: a 3MF keeps parts and colours, STL is the fallback. */
  const sendFile = $derived(
    model ? (['3mf', 'stl', 'step'] as const).map((f) => model.files.find((x) => x.format === f)).find(Boolean) : undefined,
  );

  const verdict = $derived.by(() => {
    const r = project?.report;
    if (!r) return null;
    const c = r.counts;
    const claims = c.claims ?? 0;
    const failed = c.failed ?? 0;
    const warnings = c.open_warnings ?? 0;
    if (r.crashed) return { ok: false, text: 'The last run stopped on an error' };
    if (failed) return { ok: false, text: `${failed} of ${claims} ${claims === 1 ? 'claim' : 'claims'} ${failed === 1 ? 'fails' : 'fail'}` };
    if (warnings) return { ok: false, text: `${warnings} open ${warnings === 1 ? 'warning' : 'warnings'}` };
    const parts = c.checked ?? 0;
    const bits = [];
    if (claims) bits.push(`${claims} ${claims === 1 ? 'claim holds' : 'claims hold'}`);
    if (parts) bits.push(`${parts} ${parts === 1 ? 'part' : 'parts'} checked`);
    return bits.length ? { ok: true, text: bits.join(', ') } : null;
  });
  const shown = (value: unknown) => (value == null || typeof value === 'object' ? '' : String(value));

  let stage = $state<HTMLElement>();
  $effect(() => {
    const el = stage;
    if (!el) return;
    const place = () => el.style.setProperty('--stick', `${Math.min(68, window.innerHeight - el.offsetHeight - 16)}px`);
    const observer = new ResizeObserver(place);
    observer.observe(el);
    window.addEventListener('resize', place);
    place();
    return () => {
      observer.disconnect();
      window.removeEventListener('resize', place);
    };
  });

  const tabs = $derived.by(() => {
    const p = project;
    if (!p) return [];
    const list: { id: Tab; label: string; count?: number }[] = [{ id: 'description', label: 'Description' }];
    if (p.spec) list.push({ id: 'spec', label: 'Spec' });
    if (p.printing) list.push({ id: 'printing', label: 'Printing' });
    if (p.prints) list.push({ id: 'prints', label: 'Print log' });
    if (p.report) list.push({ id: 'checks', label: 'Checks' });
    list.push(
      { id: 'previews', label: 'Previews', count: p.previews.length },
      { id: 'refs', label: 'References', count: p.refs.length },
      { id: 'files', label: 'Files', count: p.files.length },
      { id: 'activity', label: 'Activity' },
    );
    return list;
  });

  // grids load small thumbnails, the stage and the lightbox a screen-sized one, "Open" the original
  const image = (path: string) => ({
    path,
    src: thumbUrl(slug, path, 1600),
    thumb: thumbUrl(slug, path, 320),
    full: rawUrl(slug, path),
  });
  const previewImages = $derived((project?.previews ?? []).map((path) => image(path)));
  const refImages = $derived(
    (project?.refs ?? []).filter((f) => f.kind === 'image').map((f) => image(f.path)),
  );
  const refOthers = $derived((project?.refs ?? []).filter((f) => f.kind !== 'image'));

  const fileGroups = $derived.by(() => {
    const groups = new Map<string, FileEntry[]>();
    for (const f of project?.files ?? []) {
      const dir = dirname(f.path);
      if (!groups.has(dir)) groups.set(dir, []);
      groups.get(dir)!.push(f);
    }
    return [...groups.entries()]
      .sort((a, b) => a[0].localeCompare(b[0]))
      .map(([dir, files]) => ({
        dir,
        files: files.sort((a, b) => a.path.localeCompare(b.path)),
        size: files.reduce((n, f) => n + f.size, 0),
      }));
  });
  const totalSize = $derived((project?.files ?? []).reduce((n, f) => n + f.size, 0));

  async function upload(list: FileList | File[] | null | undefined) {
    const files = [...(list ?? [])];
    if (!files.length || uploading) return;
    uploading = true;
    actionError = '';
    try {
      await uploadFiles(slug, files, 'refs');
      await load(true);
    } catch (e) {
      if (!(e instanceof Cancelled)) actionError = `Upload failed: ${e instanceof Error ? e.message : e}`;
    } finally {
      uploading = false;
    }
  }

  function picked(e: Event) {
    const input = e.currentTarget as HTMLInputElement;
    upload(input.files).finally(() => (input.value = ''));
  }

  async function remove(path: string) {
    if (confirming !== path) {
      confirming = path;
      return;
    }
    confirming = null;
    deleting = path;
    actionError = '';
    try {
      await deleteFile(slug, path);
      await load(true);
    } catch (e) {
      if (!(e instanceof Cancelled)) actionError = `Could not delete ${basename(path)}: ${e instanceof Error ? e.message : e}`;
    } finally {
      deleting = null;
    }
  }
</script>

{#if error}
  <div class="state" class:error={!missing}>
    {#if missing}
      <p>There is no project called <span class="mono">{slug}</span>.</p>
    {:else}
      <p>Could not load the project: {error}</p>
      <button class="btn" onclick={() => load()}>Try again</button>
    {/if}
    <a class="btn" href="/">All projects</a>
  </div>
{:else if !project}
  <div class="state"><div class="spinner"></div></div>
{:else}
  {@const p = project}
  <div class="page">
    <section class="head">
      <a class="back" href="/">‹ All projects</a>
      <div class="title-row">
        <h1>{p.title || p.slug}</h1>
        {#if p.status === 'draft'}<span class="badge draft">Draft</span>{/if}
        <span class="grow"></span>
        <button class="btn small" onclick={() => (editing = true)}>Edit</button>
      </div>
      {#if p.description}<p class="desc">{p.description}</p>{/if}
      <p class="meta muted num">
        <span title={dateTime(p.updated)}>Updated {ago(p.updated)}</span>
        {#if p.published_at}<span title={dateTime(p.published_at)}>published {date(p.published_at)}</span>{/if}
        {#each p.tags as t (t)}<a class="tag" href="/?tag={encodeURIComponent(t)}">{t}</a>{/each}
      </p>
    </section>

    <section class="stage" bind:this={stage}>
      {#if p.models.length}
        <div class="frame">
          {#if model?.view_path && viewFormat}
            <Viewer url={rawUrl(slug, model.view_path)} format={viewFormat} name={model.name} />
          {:else}
            <div class="state">
              <p>No 3D preview for <b>{model?.name}</b>.</p>
              <p>Only STL and 3MF files can be shown here; download the file to open it.</p>
            </div>
          {/if}
        </div>
        {#if model}
          <!-- the title block of the drawing: what is on show, its size, and the way to the printer -->
          <div class="block">
            {#if verdict}
              <a class="verdict" class:bad={!verdict.ok} href="#checks">
                <span aria-hidden="true">{verdict.ok ? '✓' : '✕'}</span>
                {verdict.text}
              </a>
            {/if}
            <div class="what">
              <h2 class="part">{model.name}</h2>
              <p class="size num">
                {#if model.dims}<span>{dims(model.dims)}</span>{/if}
                {#if model.volume_cm3 != null}<span class="muted">{volume(model.volume_cm3)}</span>{/if}
              </p>
              {#if model.note}<p class="note">{model.note}</p>{/if}
            </div>
            <div class="send">
              {#if slicer && sendFile}
                <button class="btn" class:primary={!verdict || verdict.ok} onclick={() => openInSlicer(slug, sendFile.path).catch(() => {})}>
                  Open in {slicer}
                </button>
              {/if}
              <p class="get">
                <span class="muted">Download</span>
                {#each model.files as f (f.path)}
                  <a href={rawUrl(slug, f.path, true)} download>{f.format.toUpperCase()} <span class="muted num kb">{bytes(f.size)}</span></a>
                {/each}
              </p>
            </div>
          </div>
        {/if}
        {#if p.models.length > 1}
          <ModelList
            models={p.models}
            bind:selected={() => selected, (i) => choose(i)}
          />
        {/if}
      {:else if previewImages.length}
        <div class="frame">
          <button
            class="stage-image"
            onclick={() => (lightbox = { images: previewImages, index: stageImage })}
            aria-label="Open the preview full screen"
          >
            <img src={previewImages[stageImage].src} alt={basename(previewImages[stageImage].path)} />
          </button>
        </div>
        {#if previewImages.length > 1}
          <div class="strip">
            {#each previewImages as img, i (img.path)}
              <button class:on={i === stageImage} onclick={() => (stageImage = i)} title={img.path}>
                <img src={img.thumb} alt={basename(img.path)} loading="lazy" />
              </button>
            {/each}
          </div>
        {/if}
        <p class="muted note">This project has no exported models yet; these are its preview renders.</p>
      {:else}
        <div class="frame">
          <div class="state">
            <p>No models or previews yet.</p>
            <p>They appear here once the agent exports parts into <span class="mono">out/</span>.</p>
          </div>
        </div>
      {/if}
    </section>

    <section class="info">
      <div class="tabs" role="tablist">
        {#each tabs as t (t.id)}
          <button role="tab" aria-selected={tab === t.id} class:on={tab === t.id} onclick={() => showTab(t.id)}>
            {t.label}{#if t.count}<span class="count">{t.count}</span>{/if}
          </button>
        {/each}
      </div>

      <div class="panel" role="tabpanel">
        {#if actionError && (tab === 'refs' || tab === 'files')}
          <p class="form-error banner" role="alert">{actionError}</p>
        {/if}

        {#if tab === 'description'}
          {#if p.readme}
            <Markdown source={p.readme} {slug} file="README.md" skipTitle={p.title} />
          {:else}
            <div class="state">
              <p>No README yet.</p>
              {#if p.description}<p>{p.description}</p>{/if}
            </div>
          {/if}
        {:else if tab === 'printing' && p.printing}
          <Markdown source={p.printing} {slug} file="PRINTING.md" />
        {:else if tab === 'spec' && p.spec}
          <Markdown source={p.spec} {slug} file="SPEC.md" />
        {:else if tab === 'prints' && p.prints}
          <Markdown source={p.prints} {slug} file="PRINTS.md" />
        {:else if tab === 'checks' && p.report}
          {@const r = p.report}
          <p class="checked muted num">
            What the last run of the model scripts verified{#if r.time}, <span title={dateTime(r.time)}>{ago(r.time)}</span>{/if}.
          </p>
          {#if r.crashed}<p class="form-error">The run stopped on an error, so this list is incomplete.</p>{/if}
          <h3 class="section">Claims</h3>
          {#if r.claims.length}
            <ul class="claims">
              {#each r.claims as c (c.id)}
                <li class:bad={!c.ok}>
                  <span class="mark">{c.ok ? 'holds' : 'fails'}</span>
                  <span class="id mono">{c.id}</span>
                  <span class="val num">{#if !c.ok && c.detail}{c.detail}{:else}{shown(c.value) || c.detail}{#if c.expected}<span class="muted">{' · '}expected {c.expected}</span>{/if}{/if}</span>
                </li>
              {/each}
            </ul>
          {:else}
            <p class="muted">The scripts state no claims about how the parts fit together.</p>
          {/if}
          <h3 class="section">Printability</h3>
          {#if r.checks.length}
            <ul class="claims">
              {#each r.checks as c (c.name)}
                {#each c.warnings as w (w.code)}
                  <li class:bad={!w.accepted}>
                    <span class="mark">{w.accepted ? 'accepted' : 'warning'}</span>
                    <span class="id mono">{c.name}</span>
                    <span class="val">{w.message}{#if w.accepted}<span class="muted">{' · '}{w.accepted}</span>{/if}</span>
                  </li>
                {:else}
                  <li>
                    <span class="mark">clean</span>
                    <span class="id mono">{c.name}</span>
                    <span class="val muted">no warnings</span>
                  </li>
                {/each}
              {/each}
            </ul>
          {:else}
            <p class="muted">No part went through the printability check.</p>
          {/if}
        {:else if tab === 'previews'}
          {#if previewImages.length}
            <div class="thumbs">
              {#each previewImages as img, i (img.path)}
                <button class="thumb" onclick={() => (lightbox = { images: previewImages, index: i })} title={img.path}>
                  <img src={img.thumb} alt={basename(img.path)} loading="lazy" />
                  <span>{basename(img.path)}</span>
                </button>
              {/each}
            </div>
          {:else}
            <div class="state"><p>No preview renders yet.</p></div>
          {/if}
        {:else if tab === 'refs'}
          <div
            class="drop"
            class:dragging
            role="group"
            aria-label="Reference files"
            ondragover={(e) => {
              e.preventDefault();
              dragging = true;
            }}
            ondragleave={() => (dragging = false)}
            ondrop={(e) => {
              e.preventDefault();
              dragging = false;
              upload(e.dataTransfer?.files);
            }}
          >
            <div class="toolbar">
              <label class="btn primary" class:busy={uploading}>
                {uploading ? 'Uploading…' : 'Add files'}
                <input type="file" multiple hidden disabled={uploading} onchange={picked} />
              </label>
              <label class="btn camera" class:busy={uploading}>
                Take photo
                <input type="file" accept="image/*" capture="environment" hidden disabled={uploading} onchange={picked} />
              </label>
              <span class="muted hint">Photos, measurements and reference meshes go to <span class="mono">refs/</span>.</span>
            </div>

            {#if !p.refs.length}
              <div class="state"><p>No reference files yet.</p></div>
            {/if}
            {#if refImages.length}
              <div class="thumbs">
                {#each refImages as img, i (img.path)}
                  <div class="thumb-wrap">
                    <button class="thumb" onclick={() => (lightbox = { images: refImages, index: i })} title={img.path}>
                      <img src={img.thumb} alt={basename(img.path)} loading="lazy" />
                      <span>{basename(img.path)}</span>
                    </button>
                    <button
                      class="del"
                      class:confirm={confirming === img.path}
                      disabled={deleting === img.path}
                      onclick={() => remove(img.path)}
                      onblur={() => confirming === img.path && (confirming = null)}
                      aria-label="Delete {basename(img.path)}"
                    >
                      {confirming === img.path ? 'Delete?' : '✕'}
                    </button>
                  </div>
                {/each}
              </div>
            {/if}
            {#if refOthers.length}
              <ul class="filelist">
                {#each refOthers as f (f.path)}
                  <li>
                    <a href={rawUrl(slug, f.path, true)} download class="fname mono">{f.path.replace(/^refs\//, '')}</a>
                    <span class="muted size">{bytes(f.size)}</span>
                    <button
                      class="btn small ghost danger"
                      disabled={deleting === f.path}
                      onclick={() => remove(f.path)}
                      onblur={() => confirming === f.path && (confirming = null)}
                    >
                      {confirming === f.path ? 'Delete?' : '✕'}
                    </button>
                  </li>
                {/each}
              </ul>
            {/if}
          </div>
        {:else if tab === 'files'}
          <div class="toolbar">
            <a class="btn" href={archiveUrl(slug)} download>Download all (.zip)</a>
            <span class="muted hint">{p.files.length} files, {bytes(totalSize)}</span>
          </div>
          {#if !p.files.length}
            <div class="state"><p>The project folder is empty.</p></div>
          {/if}
          {#each fileGroups as g (g.dir)}
            <details class="group" open={g.dir === '' || fileGroups.length <= 4}>
              <summary>
                <span class="mono">{g.dir ? g.dir + '/' : '/'}</span>
                <span class="muted size">{g.files.length} · {bytes(g.size)}</span>
              </summary>
              <ul class="filelist">
                {#each g.files as f (f.path)}
                  <li>
                    <a href={rawUrl(slug, f.path)} target="_blank" rel="noopener" class="fname mono">{basename(f.path)}</a>
                    <span class="muted size" title={dateTime(f.mtime)}>{bytes(f.size)}</span>
                    <a class="btn small ghost" href={rawUrl(slug, f.path, true)} download aria-label="Download {basename(f.path)}">↓</a>
                  </li>
                {/each}
              </ul>
            </details>
          {/each}
        {:else if tab === 'activity'}
          <h3 class="section">Runs</h3>
          {#if p.runs.length}
            <ul class="log">
              {#each p.runs as r (r.id)}
                <li>
                  <span class="badge {r.exit_code === 0 ? 'ok' : 'err'}">{r.exit_code === 0 ? 'ok' : `exit ${r.exit_code}`}</span>
                  <span class="what">{r.label || r.id}</span>
                  <span class="muted when" title={dateTime(r.started)}>{duration(r.duration)} · {ago(r.started)}</span>
                </li>
              {/each}
            </ul>
          {:else}
            <p class="muted">No runs recorded.</p>
          {/if}
          <h3 class="section">History</h3>
          {#if p.history.length}
            <ul class="log">
              {#each p.history as h (h.hash)}
                <li>
                  <span class="mono hash">{h.hash.slice(0, 7)}</span>
                  <span class="what">{h.message}</span>
                  <span class="muted when" title={dateTime(h.date)}>{ago(h.date)}</span>
                </li>
              {/each}
            </ul>
          {:else}
            <p class="muted">No published versions yet.</p>
          {/if}
        {/if}
      </div>
    </section>
  </div>

  {#if editing}
    <EditDialog
      project={p}
      onclose={() => (editing = false)}
      onsaved={() => {
        editing = false;
        load(true);
      }}
    />
  {/if}
  {#if lightbox}
    <Lightbox images={lightbox.images} bind:index={lightbox.index} onclose={() => (lightbox = null)} />
  {/if}
{/if}

<style>
  .page {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    grid-template-areas: 'head' 'stage' 'info';
    gap: 1rem;
  }
  .head {
    grid-area: head;
    display: grid;
    gap: 0.45rem;
  }
  .stage {
    grid-area: stage;
    min-width: 0;
  }
  .info {
    grid-area: info;
    min-width: 0;
  }
  @media (min-width: 980px) {
    .page {
      grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr);
      grid-template-areas: 'stage head' 'stage info';
      grid-template-rows: auto 1fr;
      gap: 1rem 1.5rem;
      align-items: start;
    }
    .stage {
      position: sticky;
      /* set from its height: a stage taller than the window sticks by its bottom edge instead of its top */
      top: var(--stick, 68px);
    }
  }

  .back {
    display: inline-flex;
    align-items: center;
    justify-self: start;
    min-height: 28px;
    color: var(--muted);
    font-size: 0.87rem;
  }
  .title-row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.6rem;
  }
  h1 {
    font-size: 1.45rem;
    line-height: 1.2;
    overflow-wrap: anywhere;
  }
  .grow {
    flex: 1;
  }
  .desc {
    color: var(--muted);
  }
  .meta {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.1rem 0.85rem;
    font-size: 0.85rem;
  }
  .meta .tag {
    display: inline-flex;
    align-items: center;
    min-height: 28px;
    color: var(--muted);
    text-decoration: underline;
    text-decoration-color: color-mix(in srgb, var(--muted) 45%, transparent);
    text-underline-offset: 3px;
  }
  .meta .tag:hover {
    color: var(--text);
  }

  .frame {
    display: grid;
    height: min(62dvh, 640px);
    min-height: 300px;
    overflow: hidden;
    border: 1px solid var(--border);
    border-radius: var(--radius);
    background: var(--stage);
  }
  @media (max-width: 979px) {
    .frame {
      /* under half the screen: a finger on the model turns it, so the page needs room to be scrolled */
      height: min(46dvh, 100vw);
      margin-inline: calc(-1 * max(1rem, env(safe-area-inset-left)));
      border-inline: 0;
      border-radius: 0;
    }
  }
  .stage-image {
    padding: 0;
    border: 0;
    background: none;
    cursor: zoom-in;
    min-height: 0;
  }
  .stage-image img {
    width: 100%;
    height: 100%;
    object-fit: contain;
  }
  .strip {
    display: flex;
    gap: 0.4rem;
    margin-top: 0.5rem;
    overflow-x: auto;
    padding-bottom: 0.2rem;
  }
  .strip button {
    flex: none;
    width: 76px;
    height: 58px;
    padding: 0;
    overflow: hidden;
    border: 2px solid var(--border);
    border-radius: var(--radius-sm);
    background: var(--stage);
    cursor: pointer;
  }
  .strip button.on {
    border-color: var(--primary);
  }
  .strip img {
    width: 100%;
    height: 100%;
    object-fit: cover;
  }
  .note {
    margin-top: 0.5rem;
    font-size: 0.85rem;
  }
  .section {
    margin: 1.4rem 0 0.4rem;
    font-size: 0.95rem;
    font-weight: 650;
  }

  /* title block */
  .block {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    align-items: start;
    gap: 0.75rem 1.25rem;
    padding: 0.75rem 0.1rem 1rem;
  }
  .part {
    font-size: 1.15rem;
    line-height: 1.25;
    overflow-wrap: anywhere;
  }
  .size {
    display: flex;
    flex-wrap: wrap;
    gap: 0 0.9rem;
    margin-top: 0.15rem;
    font-family: var(--mono);
    font-size: 0.95rem;
  }
  .block .note {
    margin-top: 0.3rem;
    color: var(--muted);
    font-size: 0.87rem;
  }
  .send {
    display: grid;
    justify-items: end;
    gap: 0.45rem;
  }
  .get {
    display: flex;
    flex-wrap: wrap;
    justify-content: flex-end;
    gap: 0 0.85rem;
    font-size: 0.87rem;
  }
  .get a {
    display: inline-flex;
    align-items: center;
    gap: 0.35em;
    min-height: 28px;
    font-weight: 600;
  }
  .get .kb {
    font-weight: 400;
  }
  /* the state of the checks is read before the way to the printer */
  .verdict {
    grid-column: 1 / -1;
    display: flex;
    align-items: center;
    gap: 0.5em;
    min-height: 36px;
    padding: 0.3rem 0.75rem;
    border-radius: var(--radius-sm);
    background: color-mix(in srgb, var(--ok) 12%, transparent);
    color: var(--ok);
    font-weight: 600;
  }
  .verdict.bad {
    background: color-mix(in srgb, var(--err) 14%, transparent);
    color: var(--err);
  }
  .verdict::after {
    content: 'Details';
    margin-left: auto;
    font-size: 0.85rem;
    font-weight: 500;
    text-decoration: underline;
    text-underline-offset: 3px;
  }
  .verdict:hover {
    text-decoration: none;
  }
  @media (max-width: 560px) {
    .block {
      grid-template-columns: minmax(0, 1fr);
    }
    .send {
      justify-items: stretch;
    }
    .get {
      justify-content: flex-start;
    }
  }
  @media (pointer: coarse) {
    .get a,
    .verdict {
      min-height: var(--tap);
    }
  }

  /* checks tab */
  .checked {
    font-size: 0.9rem;
  }
  .claims {
    margin: 0;
    padding: 0;
    list-style: none;
    border-top: 1px solid var(--border);
  }
  .claims li {
    display: grid;
    grid-template-columns: 5.2em minmax(0, 1fr);
    gap: 0 0.75rem;
    padding: 0.45rem 0.1rem;
    border-bottom: 1px solid var(--border);
    font-size: 0.9rem;
  }
  .claims .mark {
    grid-row: span 2;
    color: var(--ok);
    font-weight: 600;
  }
  .claims li.bad .mark {
    color: var(--err);
  }
  .claims .id {
    overflow-wrap: anywhere;
  }
  .claims .val {
    grid-column: 2;
    color: var(--muted);
    overflow-wrap: anywhere;
  }
  .claims li.bad .val {
    color: var(--text);
  }
  .panel > .section:first-child {
    margin-top: 0;
  }

  .tabs {
    display: flex;
    gap: 0.15rem;
    overflow-x: auto;
    border-bottom: 1px solid var(--border);
    scrollbar-width: none;
    /* more tabs than fit: the row scrolls, and the fading edge says so */
    mask-image: linear-gradient(to right, #000 calc(100% - 2.5rem), transparent);
    padding-right: 2rem;
  }
  .tabs::-webkit-scrollbar {
    display: none;
  }
  .tabs button {
    flex: none;
    min-height: var(--tap);
    padding: 0 0.8rem;
    border: 0;
    border-bottom: 2px solid transparent;
    background: none;
    color: var(--muted);
    font-weight: 550;
    cursor: pointer;
  }
  .tabs button:hover {
    color: var(--text);
  }
  .tabs button.on {
    border-bottom-color: var(--primary);
    color: var(--text);
  }
  .count {
    margin-left: 0.4em;
    padding: 0 0.45em;
    border-radius: 999px;
    background: var(--surface-2);
    color: var(--muted);
    font-size: 0.75rem;
    font-weight: 600;
  }
  .panel {
    padding-top: 1rem;
  }
  .panel .state {
    padding: 2rem 1rem;
  }
  .banner {
    margin-bottom: 0.75rem;
  }

  .toolbar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.5rem 0.75rem;
    margin-bottom: 0.9rem;
  }
  .toolbar .hint {
    font-size: 0.85rem;
  }
  .busy {
    opacity: 0.6;
    pointer-events: none;
  }
  /* the camera shortcut only makes sense on a phone or tablet */
  .camera {
    display: none;
  }
  @media (pointer: coarse) {
    .camera {
      display: inline-flex;
    }
  }
  .drop {
    border-radius: var(--radius);
    outline: 2px dashed transparent;
    outline-offset: 6px;
  }
  .drop.dragging {
    outline-color: var(--primary);
  }

  .thumbs {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(130px, 1fr));
    gap: 0.5rem;
    margin-bottom: 1rem;
  }
  .thumb-wrap {
    position: relative;
  }
  .thumb {
    display: grid;
    grid-template-rows: auto auto;
    width: 100%;
    padding: 0;
    overflow: hidden;
    border: 1px solid var(--border);
    border-radius: var(--radius-sm);
    background: var(--surface);
    cursor: zoom-in;
  }
  .thumb:hover {
    border-color: var(--primary);
  }
  .thumb img {
    width: 100%;
    aspect-ratio: 4 / 3;
    object-fit: cover;
    background: var(--stage);
  }
  .thumb span {
    padding: 0.25rem 0.45rem;
    overflow: hidden;
    color: var(--muted);
    font-size: 0.75rem;
    text-align: left;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .del {
    position: absolute;
    top: 4px;
    right: 4px;
    min-width: 32px;
    height: 32px;
    padding: 0 0.5rem;
    border: 0;
    border-radius: 6px;
    background: rgb(20 20 24 / 0.72);
    color: #fff;
    font-size: 0.8rem;
    cursor: pointer;
  }
  .del.confirm {
    background: var(--err);
    color: #fff;
    font-weight: 600;
  }
  @media (pointer: coarse) {
    .del {
      min-width: var(--tap);
      height: var(--tap);
    }
  }

  .filelist {
    margin: 0;
    padding: 0;
    list-style: none;
  }
  .filelist li {
    display: flex;
    align-items: center;
    gap: 0.6rem;
    min-height: 34px;
    padding-left: 0.6rem;
    border-top: 1px solid color-mix(in srgb, var(--border) 60%, transparent);
  }
  @media (pointer: coarse) {
    .filelist li {
      min-height: var(--tap);
    }
  }
  .fname {
    flex: 1;
    min-width: 0;
    padding: 0.3rem 0;
    color: var(--text);
    overflow-wrap: anywhere;
  }
  .fname:hover {
    color: var(--link);
  }
  .size {
    flex: none;
    font-size: 0.82rem;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }
  .group {
    margin-bottom: 0.5rem;
    border: 1px solid var(--border);
    border-radius: var(--radius-sm);
    background: var(--surface);
    overflow: hidden;
  }
  .group summary {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.75rem;
    min-height: var(--tap);
    padding: 0 0.75rem;
    cursor: pointer;
    font-weight: 600;
    list-style: none;
  }
  .group summary::-webkit-details-marker {
    display: none;
  }
  .group summary::before {
    content: '▸';
    color: var(--muted);
  }
  .group[open] summary::before {
    content: '▾';
  }
  .group summary .mono {
    flex: 1;
    overflow-wrap: anywhere;
  }

  .log {
    margin: 0;
    padding: 0;
    list-style: none;
  }
  .log li {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    gap: 0.2rem 0.6rem;
    padding: 0.45rem 0;
    border-top: 1px solid color-mix(in srgb, var(--border) 60%, transparent);
  }
  .what {
    flex: 1;
    min-width: 12ch;
    overflow-wrap: anywhere;
  }
  .when {
    font-size: 0.82rem;
    white-space: nowrap;
  }
  .hash {
    color: var(--accent-text);
  }
</style>
