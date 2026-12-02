<script lang="ts">
  import { thumbUrl, Cancelled, patchProject, rawUrl } from '../lib/api';
  import { basename } from '../lib/format';
  import type { ProjectDetail, Status } from '../lib/types';

  let { project, onclose, onsaved }: { project: ProjectDetail; onclose: () => void; onsaved: () => void } = $props();

  let dialog = $state<HTMLDialogElement>();
  // svelte-ignore state_referenced_locally
  let title = $state(project.title);
  // svelte-ignore state_referenced_locally
  let description = $state(project.description);
  // svelte-ignore state_referenced_locally
  let tags = $state(project.tags.join(', '));
  // svelte-ignore state_referenced_locally
  let status = $state<Status>(project.status);
  // svelte-ignore state_referenced_locally
  let cover = $state<string | null>(project.cover);
  let saving = $state(false);
  let error = $state('');

  // the current cover stays selectable even when it is not one of the previews
  const covers = $derived(
    project.cover && !project.previews.includes(project.cover) ? [project.cover, ...project.previews] : project.previews,
  );

  $effect(() => {
    if (dialog && !dialog.open) dialog.showModal();
  });

  async function save(e: SubmitEvent) {
    e.preventDefault();
    saving = true;
    error = '';
    try {
      await patchProject(project.slug, {
        title: title.trim(),
        description: description.trim(),
        tags: [...new Set(tags.split(',').map((t) => t.trim()).filter(Boolean))],
        status,
        cover,
      });
      onsaved();
    } catch (err) {
      if (!(err instanceof Cancelled)) error = err instanceof Error ? err.message : String(err);
    } finally {
      saving = false;
    }
  }
</script>

<dialog class="modal" bind:this={dialog} onclose={onclose}>
  <form onsubmit={save}>
    <h2>Edit project</h2>
    <label>
      Title
      <input class="input" bind:value={title} required />
    </label>
    <label>
      Description
      <textarea class="input" rows="3" bind:value={description}></textarea>
    </label>
    <label>
      Tags, comma-separated
      <input class="input" bind:value={tags} placeholder="bike, petg" autocapitalize="off" />
    </label>
    <label>
      Status
      <select class="input" bind:value={status}>
        <option value="draft">Draft</option>
        <option value="published">Published</option>
      </select>
    </label>
    <fieldset>
      <legend>Cover</legend>
      {#if covers.length}
        <div class="covers">
          <label class="cover none" class:on={cover === null}>
            <input type="radio" name="cover" checked={cover === null} onchange={() => (cover = null)} />
            <span>None</span>
          </label>
          {#each covers as p (p)}
            <label class="cover" class:on={cover === p} title={p}>
              <input type="radio" name="cover" checked={cover === p} onchange={() => (cover = p)} />
              <img src={thumbUrl(project.slug, p, 320)} alt={basename(p)} />
            </label>
          {/each}
        </div>
      {:else}
        <p class="muted">This project has no preview images to choose from yet.</p>
      {/if}
    </fieldset>
    {#if error}<p class="form-error" role="alert">{error}</p>{/if}
    <div class="actions">
      <button class="btn" type="button" onclick={() => dialog?.close()}>Cancel</button>
      <button class="btn primary" type="submit" disabled={saving}>{saving ? 'Saving…' : 'Save'}</button>
    </div>
  </form>
</dialog>

<style>
  fieldset {
    min-width: 0;
    margin: 0;
    padding: 0;
    border: 0;
  }
  legend {
    padding: 0 0 0.3rem;
    color: var(--muted);
    font-size: 0.87rem;
  }
  .covers {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(84px, 1fr));
    gap: 0.4rem;
    max-height: 220px;
    overflow-y: auto;
  }
  .cover {
    position: relative;
    display: grid;
    place-items: center;
    aspect-ratio: 4 / 3;
    overflow: hidden;
    border: 2px solid var(--border);
    border-radius: var(--radius-sm);
    background: var(--stage);
    cursor: pointer;
  }
  .cover.on {
    border-color: var(--primary);
  }
  .cover input {
    position: absolute;
    opacity: 0;
  }
  .cover:has(:focus-visible) {
    outline: 2px solid var(--primary);
    outline-offset: 2px;
  }
  .cover img {
    width: 100%;
    height: 100%;
    object-fit: cover;
  }
</style>
