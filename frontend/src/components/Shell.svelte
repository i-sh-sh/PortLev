<!-- Frame for the internal pages: sidebar + top bar. Shared — change in coordination. -->
<script>
  import { onMount, untrack } from 'svelte';
  import Icon from './Icon.svelte';
  import logo from '../assets/portlev-icon.png';
  import { session, logout } from '../lib/session.svelte.js';
  import { loadMoodle } from '../lib/moodleData.js';
  import { canRefresh } from '../lib/moodleRefresh.js';
  import { moodleSync, refreshMoodle, autoRefreshMoodle, clearMoodleSync } from '../lib/moodleSync.svelte.js';
  import { requestRefresh } from '../lib/moodleAutoRefresh.js';
  import { loadPortalData, loadPortalSchedule } from '../lib/portalData.svelte.js';

  let { hash, title, backend, children } = $props();

  // Pages that aren't built yet are listed but disabled, so the menu already shows the plan.
  const nav = [
    { href: '#/dashboard', label: 'לוח הבקרה', icon: 'dashboard' },
    { href: '#/schedule', label: 'המערכת שלי', icon: 'calendar' },
    { href: '#/assignments', label: 'מטלות והגשות', icon: 'tasks' },
    { href: '#/assistant', label: 'העוזר האקדמי', icon: 'sparkles' },
  ];

  let initial = $derived((session.user?.email ?? '?')[0].toUpperCase());

  // The Moodle button changes with the connection state from the server (session.moodle).
  const moodleButtons = {
    none: { label: 'חיבור ל-Moodle', icon: 'link' },
    unknown: { label: 'חיבור ל-Moodle', icon: 'link' },
    connected: { label: 'ייבוא מ-Moodle', icon: 'link' },
    expired: { label: 'התחברות מחדש ל-Moodle', icon: 'alert' },
  };
  let moodleButton = $derived(moodleButtons[session.moodle] ?? moodleButtons.none);

  // Connected and already imported: the button refreshes the data in place (#222),
  // with no Moodle window. Otherwise it leads to the connection page.
  const hasImport = () => canRefresh(loadMoodle(session.user?.uid));
  let imported = $state(hasImport());
  let refreshable = $derived(session.moodle === 'connected' && imported);
  // Refresh by itself at login, every half hour, and on coming back to the tab (#223).
  // Not on the connection page, where the student may be choosing other courses.
  const CHECK_EVERY_MS = 60 * 1000;
  const autoRefresh = () => { if (hash !== '#/moodle') autoRefreshMoodle(); };
  onMount(() => {
    clearMoodleSync();
    if (session.freshLogin) {
      session.freshLogin = false;
      requestRefresh(session.user.uid);
    }
    const update = () => {
      imported = hasImport();
      const uid = session.user?.uid;
      if (uid) void loadPortalData(uid, 'courses', '/api/schedule/courses', true).catch(() => {});
    };
    const timer = setInterval(autoRefresh, CHECK_EVERY_MS);
    const ensureWeek = () => {
      const uid = session.user?.uid;
      if (uid) void loadPortalSchedule(uid).catch(() => {});
    };
    window.addEventListener('moodle-changed', update);
    document.addEventListener('visibilitychange', autoRefresh);
    window.addEventListener('focus', ensureWeek);
    return () => {
      clearInterval(timer);
      window.removeEventListener('moodle-changed', update);
      document.removeEventListener('visibilitychange', autoRefresh);
      window.removeEventListener('focus', ensureWeek);
    };
  });
  // The connection state arrives from the server a moment after the page opens.
  $effect(() => { if (refreshable && hash !== '#/moodle') untrack(autoRefresh); });

  // "Connection expired" banner. Closing it hides it for this tab only (logout clears it).
  const BANNER_KEY = 'portlev-moodle-banner-closed';
  let bannerClosed = $state(sessionStorage.getItem(BANNER_KEY) === '1');
  let showBanner = $derived(session.moodle === 'expired' && !bannerClosed && hash !== '#/moodle');

  function closeBanner() {
    bannerClosed = true;
    sessionStorage.setItem(BANNER_KEY, '1');
  }
</script>

<div class="app">
  <aside class="sidebar">
    <a class="logo" href="#/dashboard" aria-label="PortLev">
      <span>PortLev</span>
      <img src={logo} alt="" width="30" height="30" />
    </a>

    <div class="workspace">
      <span class="school"><Icon name="school" size={17} /></span>
      <div>
        <strong>המרכז האקדמי לב</strong>
        <small>סביבת הלמידה שלך</small>
      </div>
    </div>

    <p class="nav-label">הכלים שלי</p>
    <nav>
      {#each nav as item}
        {#if item.href}
          <a href={item.href} class="nav-item" aria-current={hash === item.href ? 'page' : undefined}>
            <Icon name={item.icon} />{item.label}
          </a>
        {:else}
          <span class="nav-item disabled" title="בקרוב">
            <Icon name={item.icon} />{item.label}<em>בקרוב</em>
          </span>
        {/if}
      {/each}
    </nav>

    <div class="bottom">
      {#if refreshable}
        <button type="button" class="moodle connected" disabled={moodleSync.busy} onclick={refreshMoodle}>
          <Icon name="refresh" /><span>{moodleSync.busy ? 'מעדכן נתונים…' : 'עדכון נתוני Moodle'}</span>
        </button>
      {:else}
        <a href="#/moodle" class="moodle" class:connected={session.moodle === 'connected'}
          class:expired={session.moodle === 'expired'} aria-current={hash === '#/moodle' ? 'page' : undefined}>
          <Icon name={moodleButton.icon} /><span>{moodleButton.label}</span>
        </a>
      {/if}
      {#if refreshable && moodleSync.error}
        <small class="moodle-state warn" role="alert">
          <span>{moodleSync.error}{#if moodleSync.reconnect}{' '}<a href="#/moodle">התחברות מחדש</a>{/if}</span>
        </small>
      {:else if refreshable && moodleSync.message}
        <small class="moodle-state ok" role="status"><span class="dot ok"></span>{moodleSync.message}</small>
      {:else if session.moodle === 'connected'}
        <small class="moodle-state ok"><span class="dot ok"></span>מחובר למודל</small>
      {:else if session.moodle === 'expired'}
        <small class="moodle-state warn"><span class="dot warn"></span>החיבור למודל פג</small>
      {/if}

      <div class="user">
        <span class="avatar">{initial}</span>
        <div>
          <strong dir="ltr">{session.user?.email}</strong>
          <small><span class="dot" class:ok={backend === 'מחובר'}></span>שרת: {backend}</small>
        </div>
        <button type="button" class="logout" onclick={logout} aria-label="התנתקות" title="התנתקות">
          <Icon name="logout" />
        </button>
      </div>
    </div>
  </aside>

  <div class="main">
    <header class="topbar">
      <span class="crumbs">סביבת הלמידה <span aria-hidden="true">‹</span> <strong>{title}</strong></span>
    </header>
    {#if showBanner}
      <div class="banner" role="alert">
        <Icon name="alert" />
        <span>החיבור למודל פג, ולכן הקורסים והמטלות לא מתעדכנים.</span>
        <a href="#/moodle">התחבר מחדש</a>
        <button type="button" class="banner-close" onclick={closeBanner} aria-label="סגירת ההודעה">
          <Icon name="x" size={16} />
        </button>
      </div>
    {/if}
    <main>{@render children()}</main>
  </div>
</div>

<style>
  .app { min-height: 100vh; display: grid; grid-template-columns: 250px minmax(0, 1fr); }

  .sidebar {
    min-width: 0;
    position: sticky; top: 0; height: 100vh;
    display: flex; flex-direction: column;
    padding: 30px 18px 18px; background: #fff; border-inline-end: 1px solid var(--line);
  }
  .logo { display: inline-flex; align-items: center; gap: 9px; align-self: flex-start; direction: ltr; font-size: 30px; font-weight: 800; letter-spacing: -0.6px; color: #214a3b; padding-inline: 8px; }
  .logo img { border-radius: 7px; }

  .workspace { display: flex; align-items: center; gap: 10px; margin-top: 26px; padding: 14px 8px; border-block: 1px solid #f0f1ed; }
  .school { display: grid; place-items: center; width: 34px; height: 34px; border-radius: 8px; background: #f4f4ee; border: 1px solid #e9e9e0; color: #7a836b; }
  .workspace strong { display: block; font-size: 13px; font-weight: 600; }
  .workspace small { display: block; font-size: 12px; color: var(--muted); }

  .nav-label { margin: 24px 10px 8px; font-size: 11px; font-weight: 600; color: #959c94; letter-spacing: 0.5px; }
  nav { display: grid; gap: 4px; }
  .nav-item { display: flex; align-items: center; gap: 11px; min-height: 42px; padding: 0 12px; border-radius: 10px; color: #4c5a52; font-size: 14px; font-weight: 500; }
  a.nav-item:hover { background: #f4f7f2; }
  .nav-item[aria-current='page'] { background: var(--green-tint); color: var(--green); font-weight: 700; }
  .nav-item.disabled { color: #a3aca6; cursor: default; }
  .nav-item em { margin-inline-start: auto; font-style: normal; font-size: 11px; padding: 2px 7px; border-radius: 99px; background: #f1f3ef; color: #8a938d; }

  .bottom { margin-top: auto; display: grid; grid-template-columns: minmax(0, 1fr); gap: 12px; min-width: 0; }
  .moodle { display: flex; align-items: center; justify-content: center; gap: 8px; width: 100%; min-width: 0; max-width: 100%; padding: 10px 8px; box-sizing: border-box; min-height: 44px; border-radius: 11px; background: var(--green); color: #fff; font-size: 13px; font-weight: 600; }
  .moodle span { min-width: 0; overflow-wrap: anywhere; text-align: center; }
  .moodle :global(svg) { flex-shrink: 0; }
  .moodle:hover, .moodle[aria-current='page'] { background: #1a4134; }
  .moodle.connected { background: var(--green-tint); color: var(--green); border: 1px solid #cfe0d2; }
  .moodle.connected:hover, .moodle.connected[aria-current='page'] { background: var(--green-soft); }
  .moodle:disabled { opacity: .7; cursor: wait; }
  .moodle.expired { background: #9a5b12; }
  .moodle.expired:hover, .moodle.expired[aria-current='page'] { background: #7f4a0e; }
  .moodle-state { display: flex; align-items: center; justify-content: center; gap: 6px; margin-top: -4px; font-size: 12px; }
  .moodle-state.ok { color: #2e6b4c; }
  .moodle-state.warn { color: #8a5210; text-align: center; }
  .moodle-state a { font-weight: 700; text-decoration: underline; }

  .user { display: flex; align-items: center; gap: 10px; padding-top: 12px; border-top: 1px solid #f0f1ed; }
  .user > div { flex: 1; min-width: 0; }
  .user strong { display: block; font-size: 12.5px; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; text-align: end; }
  .user small { display: flex; align-items: center; gap: 5px; font-size: 11.5px; color: var(--muted); }
  .avatar { display: grid; place-items: center; width: 34px; height: 34px; border-radius: 50%; background: #efe6d8; color: #6d5a3e; font-weight: 700; font-size: 14px; }
  .dot { width: 7px; height: 7px; border-radius: 50%; background: #c9a227; }
  .dot.ok { background: #3c9a63; }
  .dot.warn { background: #d08a2b; }

  .banner {
    display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
    margin: 20px 32px 0; padding: 12px 14px; border-radius: 12px;
    background: #fdf3e4; border: 1px solid #f0d9b5; color: #7a4a10; font-size: 14px; font-weight: 500;
  }
  .banner span { flex: 1; min-width: 200px; }
  .banner a { padding: 7px 14px; border-radius: 9px; background: #9a5b12; color: #fff; font-weight: 700; font-size: 13px; }
  .banner a:hover { background: #7f4a0e; }
  .banner-close { display: grid; place-items: center; width: 30px; height: 30px; border-radius: 8px; color: #8a5210; }
  .banner-close:hover { background: #f6e4c8; }
  .logout { display: grid; place-items: center; width: 34px; height: 34px; border-radius: 9px; color: #6b766f; }
  .logout:hover { background: #fbeced; color: var(--danger); }

  .main { min-width: 0; }
  .topbar { display: flex; align-items: center; height: 64px; padding: 0 32px; border-bottom: 1px solid var(--line); background: #ffffffb3; backdrop-filter: blur(6px); position: sticky; top: 0; z-index: 5; }
  .crumbs { font-size: 13px; color: var(--muted); }
  .crumbs strong { color: var(--ink); font-weight: 600; }
  main { padding: 28px 32px 48px; max-width: 1200px; }

  @media (max-width: 860px) {
    .app { grid-template-columns: 1fr; }
    .sidebar { position: static; height: auto; padding: 16px; gap: 12px; }
    .workspace, .nav-label { display: none; }
    nav { grid-template-columns: repeat(2, 1fr); }
    .nav-item { font-size: 13px; padding: 0 10px; }
    .nav-item em { display: none; }
    .topbar { padding: 0 16px; }
    main { padding: 20px 16px 40px; }
    .banner { margin: 16px 16px 0; }
  }
</style>
