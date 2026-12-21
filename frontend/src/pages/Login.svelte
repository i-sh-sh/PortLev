<!-- עמית: כניסה #93, התנתקות #95 -->
<script>
  import AuthLayout from '../components/AuthLayout.svelte';
  import Icon from '../components/Icon.svelte';
  import MoodleAuthOption from '../components/MoodleAuthOption.svelte';
  import { login } from '../lib/session.svelte.js';
  import { handOffMoodleToken, clearMoodleHandoff } from '../lib/moodleHandoff.js';

  let email = $state('');
  let password = $state('');
  let showPassword = $state(false);
  let error = $state('');
  let busy = $state(false);
  let moodleToken = $state('');

  async function submit(event) {
    event.preventDefault();
    error = '';
    if (!email.trim() || !password) {
      error = 'יש למלא דוא"ל וסיסמה';
      return;
    }
    busy = true;
    // Hand the Moodle link over before signing in: the moment Firebase reports the login,
    // App.svelte leaves this page, and it opens the Moodle page instead of the dashboard.
    const withMoodle = moodleToken.trim() !== '';
    if (withMoodle) handOffMoodleToken(moodleToken);
    try {
      await login(email, password);
      password = '';
      moodleToken = '';
      window.location.hash = withMoodle ? '#/moodle' : '#/dashboard';
    } catch (err) {
      clearMoodleHandoff();
      error = err.message;
    } finally {
      busy = false;
    }
  }
</script>

<AuthLayout mode="login" title="טוב שחזרת" subtitle="התחברות למרחב הלימודים האישי שלך.">
  <form onsubmit={submit} novalidate>
    <label class="field">
      <span>דוא"ל</span>
      <div class="input">
        <Icon name="mail" />
        <input type="email" dir="ltr" placeholder="name@g.jct.ac.il" autocomplete="username"
          bind:value={email} disabled={busy} required />
      </div>
    </label>

    <label class="field">
      <span>סיסמה</span>
      <div class="input">
        <Icon name="lock" />
        <input type={showPassword ? 'text' : 'password'} dir="ltr" placeholder="הזנת סיסמה"
          autocomplete="current-password" bind:value={password} disabled={busy} required />
        <button type="button" class="toggle" onclick={() => (showPassword = !showPassword)}
          aria-label={showPassword ? 'הסתרת סיסמה' : 'הצגת סיסמה'}>
          <Icon name={showPassword ? 'eyeOff' : 'eye'} />
        </button>
      </div>
    </label>

    <MoodleAuthOption bind:token={moodleToken} disabled={busy} after="ההתחברות" />

    {#if error}
      <p class="form-error" role="alert"><Icon name="info" size={16} />{error}</p>
    {/if}

    <button type="submit" class="btn-primary" disabled={busy}>
      {busy ? 'מתחבר...' : 'התחברות'}
      {#if !busy}<Icon name="arrowLeft" />{/if}
    </button>
  </form>

  <p class="switch">אין לך חשבון עדיין? <a href="#/register">להרשמה</a></p>
</AuthLayout>

<style>
  form { display: grid; gap: 16px; }
  .switch { text-align: center; color: var(--muted); font-size: 14px; }
  .switch a { color: var(--green); font-weight: 700; }
</style>
