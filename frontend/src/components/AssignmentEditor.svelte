<script>
  import { onMount } from 'svelte';
  import { apiPost } from '../lib/api.js';
  import { session } from '../lib/session.svelte.js';
  import { changedFields, localDateTime } from '../lib/assignmentOverrides.js';

  let { original, assignment, onSaved, onClose } = $props();
  const uid = session.user.uid;
  let name = $state('');
  let due = $state('');
  let busy = $state(false);
  let error = $state('');
  let dialog;
  let source;
  let active = true;
  onMount(() => {
    source = { ...original };
    name = assignment.name;
    due = localDateTime(assignment.due);
    dialog.showModal();
    return () => { active = false; };
  });

  async function save(event) {
    event.preventDefault();
    if (busy || !name.trim()) return;
    busy = true;
    error = '';
    try {
      const result = await apiPost(`/api/moodle/preferences/overrides/${assignment.id}`, changedFields(source, name, due));
      if (active && session.user?.uid === uid) onSaved(assignment.id, result.override);
    } catch {
      if (active) error = 'לא ניתן לשמור את העריכה. נסו שוב.';
    } finally {
      busy = false;
    }
  }
</script>

<dialog bind:this={dialog} oncancel={event => { if (busy) event.preventDefault(); else onClose(); }} aria-labelledby="edit-title">
  <form onsubmit={save}>
    <h2 id="edit-title">עריכת מטלה</h2>
    <p>השינויים נשמרים עבורך בלבד.</p>
    <label>שם המטלה<input bind:value={name} required maxlength="500" disabled={busy} /></label>
    <label>מועד הגשה<input type="datetime-local" bind:value={due} max="9999-12-31T23:59" disabled={busy} /></label>
    <small>אפשר להשאיר את מועד ההגשה ריק.</small>
    {#if error}<p role="alert">{error}</p>{/if}
    <div class="buttons">
      <button class="btn-primary" disabled={busy || !name.trim()}>{busy ? 'שומר…' : 'שמירה'}</button>
      <button type="button" disabled={busy} onclick={onClose}>ביטול</button>
    </div>
  </form>
</dialog>

<style>
  dialog { width: min(440px, calc(100% - 32px)); padding: 24px; border: 1px solid var(--line); border-radius: 16px; color: var(--ink); box-shadow: var(--shadow); }
  dialog::backdrop { background: #10251c66; }
  form { display: grid; gap: 14px; }
  h2 { font-size: 20px; }
  p, small { color: var(--muted); font-size: 13px; }
  label { display: grid; gap: 6px; font-size: 14px; }
  input { width: 100%; padding: 10px; border: 1px solid var(--line); border-radius: 8px; background: white; }
  .buttons { display: flex; gap: 10px; }
  .buttons button { padding: 8px 18px; }
  [role=alert] { color: var(--danger); }
</style>
