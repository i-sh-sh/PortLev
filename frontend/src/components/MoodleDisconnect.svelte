<script>
  import { apiDelete } from '../lib/api.js';
  import { session } from '../lib/session.svelte.js';
  import { moodleErrorMessage } from '../lib/moodleErrors.js';

  let { busy = $bindable(false) } = $props();
  let error = $state('');
  let disconnected = $state(false);

  async function disconnect() {
    if (busy || !session.user) return;
    const uid = session.user.uid;
    busy = true;
    error = '';
    disconnected = false;
    try {
      await apiDelete('/api/moodle/connection');
      // update the connection status only after the server deletes the token.
      if (session.user?.uid !== uid) return;
      session.moodle = 'none';
      disconnected = true;
    } catch (e) {
      if (session.user?.uid !== uid) return;
      error = e?.status === 503
        ? 'לא ניתן לנתק את חשבון Moodle כרגע. נסו שוב.'
        : moodleErrorMessage(e);
    } finally {
      busy = false;
    }
  }
</script>

{#if session.moodle === 'connected' || session.moodle === 'expired'}
  <button type="button" disabled={busy} onclick={disconnect}>ניתוק חשבון Moodle</button>
{/if}
{#if disconnected}<p role="status">חשבון Moodle נותק בהצלחה.</p>{/if}
{#if error}<p role="alert">{error}</p>{/if}

<style>
  button { padding: 10px; }
  button:disabled { opacity: .5; cursor: wait; }
  [role=alert] { color: var(--danger); }
</style>
