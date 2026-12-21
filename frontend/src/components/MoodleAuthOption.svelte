<!-- עמית: optional Moodle connection inside the login and register forms.
     The link or token stays in this form's memory, and the Moodle page checks it
     with the server right after the PortLev account is ready. -->
<script>
  import Icon from './Icon.svelte';
  import { openMoodleLogin } from '../lib/moodleLogin.js';

  // after: when the connection happens, e.g. 'יצירת החשבון' or 'ההתחברות'.
  let { token = $bindable(''), disabled = false, after = 'ההתחברות' } = $props();
  let open = $state(false);

  function close() {
    open = false;
    token = '';
  }
</script>

{#if !open}
  <button type="button" class="moodle-toggle" onclick={() => (open = true)} {disabled}>
    <Icon name="school" size={18} />
    <span>חיבור Moodle כבר עכשיו <small>(רשות)</small></span>
  </button>
{:else}
  <div class="moodle-box">
    <div class="head">
      <strong><Icon name="school" size={18} /> חיבור Moodle</strong>
      <button type="button" class="close" onclick={close} aria-label="ביטול חיבור Moodle" {disabled}>
        <Icon name="x" size={16} />
      </button>
    </div>

    <ol>
      <li>לוחצים על "פתיחת Moodle" ומזדהים שם.</li>
      <li>מעתיקים את הקישור שמתחיל ב־<bdi dir="ltr">moodlemobile://</bdi> ומדביקים כאן.</li>
    </ol>

    <button type="button" class="open-moodle" onclick={openMoodleLogin} {disabled}>
      <Icon name="link" size={16} /> פתיחת Moodle
    </button>

    <label class="field">
      <span>קישור Moodle Mobile או טוקן</span>
      <div class="input">
        <Icon name="lock" />
        <input type="password" dir="ltr" autocomplete="off" spellcheck="false"
          placeholder="moodlemobile://token=..." bind:value={token} {disabled} />
      </div>
    </label>

    <p class="hint">
      <Icon name="info" size={14} />
      החיבור יתבצע מיד אחרי {after}, ואז בוחרים קורסים. הסיסמה של Moodle לא מגיעה ל־PortLev.
    </p>
  </div>
{/if}

<style>
  .moodle-toggle {
    display: flex; align-items: center; justify-content: center; gap: 8px;
    min-height: 44px; border: 1px dashed #b9cdbd; border-radius: 12px;
    background: var(--green-tint); color: var(--green); font-weight: 600; font-size: 14px;
  }
  .moodle-toggle:hover:not(:disabled) { background: var(--green-soft); }
  .moodle-toggle small { color: var(--muted); font-weight: 400; }

  .moodle-box {
    display: grid; gap: 12px; padding: 14px;
    border: 1px solid #cfdfd2; border-radius: 12px; background: #fbfdfa;
  }
  .head { display: flex; align-items: center; justify-content: space-between; }
  .head strong { display: flex; align-items: center; gap: 8px; color: var(--ink); font-size: 15px; }
  .close { display: grid; place-items: center; padding: 4px; border-radius: 6px; color: var(--muted); }
  .close:hover:not(:disabled) { background: var(--green-soft); }

  ol { margin: 0; padding-inline-start: 20px; display: grid; gap: 4px; color: #4c6053; font-size: 13px; line-height: 1.5; }

  .open-moodle {
    justify-self: start; display: inline-flex; align-items: center; gap: 6px;
    min-height: 38px; padding: 0 14px; border: 1px solid var(--green); border-radius: 10px;
    color: var(--green); font-weight: 600; font-size: 14px;
  }
  .open-moodle:hover:not(:disabled) { background: var(--green-tint); }

  .hint { display: flex; align-items: flex-start; gap: 6px; color: var(--muted); font-size: 12px; line-height: 1.5; }
</style>
