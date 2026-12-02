<script lang="ts">
  import { auth, cancelToken, submitToken } from '../lib/auth.svelte';

  let dialog = $state<HTMLDialogElement>();
  let value = $state('');

  $effect(() => {
    if (!dialog) return;
    if (auth.asking && !dialog.open) {
      value = '';
      dialog.showModal();
    } else if (!auth.asking && dialog.open) {
      dialog.close();
    }
  });

  function submit(e: SubmitEvent) {
    e.preventDefault();
    submitToken(value);
  }
</script>

<dialog class="modal" bind:this={dialog} oncancel={cancelToken} onclose={() => auth.asking && cancelToken()}>
  <form onsubmit={submit}>
    <h2>Access token</h2>
    <p class="muted">
      This server needs its access token (MODELSHOP_TOKEN) for this. It is kept in this browser only.
    </p>
    <label>
      Token
      <!-- svelte-ignore a11y_autofocus -->
      <input class="input mono" type="password" autocomplete="current-password" autofocus bind:value />
    </label>
    {#if auth.error}<p class="form-error" role="alert">{auth.error}</p>{/if}
    <div class="actions">
      <button class="btn" type="button" onclick={cancelToken}>Cancel</button>
      <button class="btn primary" type="submit" disabled={auth.checking}>
        {auth.checking ? 'Checking…' : 'Save'}
      </button>
    </div>
  </form>
</dialog>
