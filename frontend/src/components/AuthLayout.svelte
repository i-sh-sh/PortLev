<!-- Shared frame for the login (עמית) and register (ישראל) screens: brand panel + tabs.
     Any other mode (the Moodle welcome step) gets the same frame without the tabs. -->
<script>
  import Icon from './Icon.svelte';
  import logo from '../assets/portlev-icon.png';

  let { mode, title, subtitle, children } = $props();
</script>

<div class="page">
  <div class="shell">
    <aside class="brand">
      <a class="logo" href="#/" aria-label="PortLev">
        <span>PortLev</span>
        <img src={logo} alt="" width="34" height="34" />
      </a>
      <div class="copy">
        <h2>כל הלימודים<br />במקום אחד</h2>
        <p>מערכת השעות, הקורסים והמטלות שלך, במבט אחד.</p>
      </div>
      <ul class="features">
        <li><span class="ic"><Icon name="calendar" size={16} /></span>מערכת שעות שבועית אישית</li>
        <li><span class="ic"><Icon name="tasks" size={16} /></span>מטלות ומועדי הגשה מהמודל</li>
        <li><span class="ic ic-violet"><Icon name="sparkles" size={16} /></span>עוזר אקדמי שמכיר את הלו"ז שלך</li>
      </ul>
    </aside>

    <section class="content">
      {#if mode === 'login' || mode === 'register'}
        <nav class="modes" aria-label="בחירת התחברות או הרשמה">
          <a href="#/login" aria-current={mode === 'login' ? 'page' : undefined}>התחברות</a>
          <a href="#/register" aria-current={mode === 'register' ? 'page' : undefined}>הרשמה</a>
        </nav>
      {/if}
      <header>
        <h1>{title}</h1>
        <p>{subtitle}</p>
      </header>
      {@render children()}
    </section>
  </div>
</div>

<style>
  .page {
    min-height: 100vh; min-height: 100dvh;
    display: grid; place-items: center;
    padding: clamp(16px, 4vw, 56px);
    background: radial-gradient(ellipse at 90% 5%, #e6efe3, transparent 52%), var(--bg);
  }
  .shell {
    width: min(100%, 1000px);
    display: grid; grid-template-columns: minmax(0, 0.9fr) minmax(0, 1.1fr);
    overflow: hidden;
    border: 1px solid #dce5d9; border-radius: 28px;
    background: #fff; box-shadow: 0 22px 65px #214a3b16;
  }

  /* brand panel (sits on the right in RTL) */
  .brand {
    position: relative; isolation: isolate; overflow: hidden;
    display: flex; flex-direction: column; justify-content: center; gap: 30px;
    padding: clamp(28px, 4vw, 48px);
    background: radial-gradient(ellipse at 96% 5%, #365c48, transparent 58%), var(--green-dark);
    color: #f7faf5;
  }
  .brand::after {
    content: ''; position: absolute; z-index: -1;
    inset-block-end: -170px; inset-inline-end: -150px;
    width: 390px; aspect-ratio: 1; border-radius: 50%;
    border: 1px solid #c5ddba28;
    box-shadow: 0 0 0 28px #c5ddba0b, 0 0 0 58px #c5ddba0a;
  }
  .logo { display: inline-flex; align-items: center; gap: 10px; font-size: 28px; font-weight: 800; letter-spacing: -0.5px; direction: ltr; }
  .logo img { border-radius: 8px; }
  .copy h2 { font-size: clamp(32px, 4vw, 46px); font-weight: 800; line-height: 1.12; color: #fff; }
  .copy p { margin-top: 12px; color: #d1e0d4; font-size: 15px; line-height: 1.65; }
  .features { list-style: none; margin: 0; padding: 14px; display: grid; gap: 8px; border: 1px solid #f5fff63d; border-radius: 16px; background: #ffffff12; max-width: 340px; }
  .features li { display: flex; align-items: center; gap: 10px; padding: 9px; border-radius: 9px; background: #f7faf5; color: var(--ink); font-size: 13px; font-weight: 500; }
  .ic { display: grid; place-items: center; width: 30px; height: 30px; border-radius: 8px; background: var(--green-soft); color: #2e624c; }
  .ic-violet { background: #ede9f3; color: #675985; }

  /* form side */
  .content { min-width: 0; display: flex; flex-direction: column; justify-content: center; gap: 22px; padding: clamp(24px, 4.4vw, 54px); }
  .modes { display: grid; grid-template-columns: 1fr 1fr; gap: 4px; padding: 4px; border: 1px solid #e1e8dd; border-radius: 12px; background: #f0f4ed; }
  .modes a { display: grid; place-items: center; min-height: 42px; border-radius: 8px; color: #4c6053; font-size: 14px; font-weight: 600; }
  .modes a[aria-current='page'] { background: #fff; color: #204638; box-shadow: 0 1px 4px #1e3c2d1c; }
  header h1 { font-size: clamp(28px, 3.2vw, 36px); font-weight: 800; color: var(--ink); line-height: 1.2; }
  header p { margin-top: 6px; color: var(--muted); font-size: 15px; }

  @media (max-width: 820px) {
    .shell { grid-template-columns: 1fr; }
    .brand { gap: 14px; padding: 24px; }
    .copy h2 { font-size: 28px; }
    .copy p, .features { display: none; }
  }
</style>
