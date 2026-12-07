<!-- Frame for the internal pages: sidebar + top bar. Shared — change in coordination. -->
<script>
  import Icon from './Icon.svelte';
  import logo from '../assets/portlev-icon.png';
  import { session, logout } from '../lib/session.svelte.js';

  let { hash, title, backend, children } = $props();

  // Pages that aren't built yet are listed but disabled, so the menu already shows the plan.
  const nav = [
    { href: '#/dashboard', label: 'לוח הבקרה', icon: 'dashboard' },
    { href: null, label: 'המערכת שלי', icon: 'calendar' },
    { href: null, label: 'מטלות והגשות', icon: 'tasks' },
    { href: null, label: 'העוזר האקדמי', icon: 'sparkles' },
  ];

  let initial = $derived((session.user?.email ?? '?')[0].toUpperCase());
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
      <a href="#/moodle" class="moodle" aria-current={hash === '#/moodle' ? 'page' : undefined}>
        <Icon name="link" />חיבור ל-Moodle
      </a>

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
    <main>{@render children()}</main>
  </div>
</div>

<style>
  .app { min-height: 100vh; display: grid; grid-template-columns: 250px minmax(0, 1fr); }

  .sidebar {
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

  .bottom { margin-top: auto; display: grid; gap: 12px; }
  .moodle { display: flex; align-items: center; justify-content: center; gap: 9px; min-height: 44px; border-radius: 11px; background: var(--green); color: #fff; font-size: 14px; font-weight: 700; }
  .moodle:hover, .moodle[aria-current='page'] { background: #1a4134; }

  .user { display: flex; align-items: center; gap: 10px; padding-top: 12px; border-top: 1px solid #f0f1ed; }
  .user > div { flex: 1; min-width: 0; }
  .user strong { display: block; font-size: 12.5px; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; text-align: end; }
  .user small { display: flex; align-items: center; gap: 5px; font-size: 11.5px; color: var(--muted); }
  .avatar { display: grid; place-items: center; width: 34px; height: 34px; border-radius: 50%; background: #efe6d8; color: #6d5a3e; font-weight: 700; font-size: 14px; }
  .dot { width: 7px; height: 7px; border-radius: 50%; background: #c9a227; }
  .dot.ok { background: #3c9a63; }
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
  }
</style>
