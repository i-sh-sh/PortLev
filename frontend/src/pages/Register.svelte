<!-- ישראל: הרשמה #92, אימות שדות #94 -->
<script>
  import AuthLayout from '../components/AuthLayout.svelte';
  import Icon from '../components/Icon.svelte';
  import MoodleAuthOption from '../components/MoodleAuthOption.svelte';
  import { register } from '../lib/session.svelte.js';
  import { handOffMoodleToken } from '../lib/moodleHandoff.js';

  const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

  let name = $state('');
  let email = $state('');
  let password = $state('');
  let showPassword = $state(false);
  let error = $state('');
  let busy = $state(false);
  let moodleToken = $state('');

  function validateForm() {
    const cleanName = name.trim();
    const cleanEmail = email.trim();

    if (cleanName.length < 2) {
      return 'יש להזין שם מלא (לפחות 2 תווים)';
    }
    if (!cleanEmail || !EMAIL_RE.test(cleanEmail)) {
      return 'יש להזין כתובת דוא"ל תקינה';
    }
    if (password.length < 8) {
      return 'הסיסמה חייבת להכיל לפחות 8 תווים';
    }
    return '';
  }

  async function submit(event) {
    event.preventDefault();
    if (busy) return; // מניעת שליחה כפולה (#94, #165)

    error = '';
    const validationError = validateForm();
    if (validationError) {
      error = validationError;
      return;
    }

    busy = true;
    try {
      await register(name, email, password);
      password = '';
      // Optional Moodle step (עמית): the Moodle page checks the link and opens course selection.
      if (moodleToken.trim()) {
        handOffMoodleToken(moodleToken);
        moodleToken = '';
        window.location.hash = '#/moodle';
      } else {
        window.location.hash = '#/dashboard';
      }
    } catch (err) {
      error = err?.message || 'ההרשמה נכשלה. נסו שוב';
    } finally {
      busy = false;
    }
  }
</script>

<AuthLayout mode="register" title="יצירת חשבון" subtitle="אפשר לחבר את Moodle ולהתחיל עם הקורסים שלך.">
  <form onsubmit={submit} novalidate>
    <label class="field">
      <span>שם מלא</span>
      <div class="input">
        <Icon name="user" />
        <input
          type="text"
          placeholder="השם שלך"
          autocomplete="name"
          bind:value={name}
          disabled={busy}
          required
        />
      </div>
    </label>

    <label class="field">
      <span>דוא"ל</span>
      <div class="input">
        <Icon name="mail" />
        <input
          type="email"
          dir="ltr"
          placeholder="name@g.jct.ac.il"
          autocomplete="email"
          bind:value={email}
          disabled={busy}
          required
        />
      </div>
    </label>

    <label class="field">
      <span>סיסמה</span>
      <div class="input">
        <Icon name="lock" />
        <input
          type={showPassword ? 'text' : 'password'}
          dir="ltr"
          placeholder="לפחות 8 תווים"
          autocomplete="new-password"
          bind:value={password}
          disabled={busy}
          required
        />
        <button
          type="button"
          class="toggle"
          onclick={() => (showPassword = !showPassword)}
          aria-label={showPassword ? 'הסתרת סיסמה' : 'הצגת סיסמה'}
          disabled={busy}
        >
          <Icon name={showPassword ? 'eyeOff' : 'eye'} />
        </button>
      </div>
    </label>

    <MoodleAuthOption bind:token={moodleToken} disabled={busy} after="יצירת החשבון" />

    {#if error}
      <p class="form-error" role="alert"><Icon name="info" size={16} />{error}</p>
    {/if}

    <button type="submit" class="btn-primary" disabled={busy}>
      {busy ? 'יוצר חשבון...' : 'יצירת חשבון'}
      {#if !busy}<Icon name="arrowLeft" />{/if}
    </button>
  </form>

  <p class="switch">כבר יש לך חשבון? <a href="#/login">להתחברות</a></p>
</AuthLayout>

<style>
  form { display: grid; gap: 16px; }
  .switch { text-align: center; color: var(--muted); font-size: 14px; }
  .switch a { color: var(--green); font-weight: 700; }
</style>
