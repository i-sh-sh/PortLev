<!-- ישראל: הרשמה #92, אימות שדות #94 -->
<!-- The layout and fields are ready (styled to match the login screen, עמית).
     TODO ישראל: create the user with Firebase Auth (createUserWithEmailAndPassword),
     then POST the profile to /api/auth, validate fields (#94), and enable the button. -->
<script>
  import AuthLayout from '../components/AuthLayout.svelte';
  import Icon from '../components/Icon.svelte';

  let name = $state('');
  let email = $state('');
  let password = $state('');
  let showPassword = $state(false);
</script>

<AuthLayout mode="register" title="יצירת חשבון" subtitle="אפשר לחבר את Moodle ולהתחיל עם הקורסים שלך.">
  <form onsubmit={(e) => e.preventDefault()} novalidate>
    <label class="field">
      <span>שם מלא</span>
      <div class="input">
        <Icon name="user" />
        <input type="text" placeholder="השם שלך" autocomplete="name" bind:value={name} />
      </div>
    </label>

    <label class="field">
      <span>דוא"ל</span>
      <div class="input">
        <Icon name="mail" />
        <input type="email" dir="ltr" placeholder="name@g.jct.ac.il" autocomplete="email" bind:value={email} />
      </div>
    </label>

    <label class="field">
      <span>סיסמה</span>
      <div class="input">
        <Icon name="lock" />
        <input type={showPassword ? 'text' : 'password'} dir="ltr" placeholder="לפחות 8 תווים"
          autocomplete="new-password" bind:value={password} />
        <button type="button" class="toggle" onclick={() => (showPassword = !showPassword)}
          aria-label={showPassword ? 'הסתרת סיסמה' : 'הצגת סיסמה'}>
          <Icon name={showPassword ? 'eyeOff' : 'eye'} />
        </button>
      </div>
    </label>

    <button type="submit" class="btn-primary" disabled>
      יצירת חשבון <Icon name="arrowLeft" />
    </button>

    <p class="note"><Icon name="info" size={16} />ההרשמה עדיין בבנייה (#92). בינתיים אפשר להתחבר עם משתמש קיים.</p>
  </form>

  <p class="switch">כבר יש לך חשבון? <a href="#/login">להתחברות</a></p>
</AuthLayout>

<style>
  form { display: grid; gap: 16px; }
  .switch { text-align: center; color: var(--muted); font-size: 14px; }
  .switch a { color: var(--green); font-weight: 700; }
</style>
