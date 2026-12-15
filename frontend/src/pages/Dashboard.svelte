<!-- ישראל: מונים #30. עמית: דחיפות #31, פרטי מטלה #32 -->
<!-- Layout from the prototype. The numbers and lists are empty until assignments are
     imported from Moodle (docs/firestore-schema.md, "assignments"). -->
<script>
  import MoodleAssignments from '../components/MoodleAssignments.svelte';
  import Icon from '../components/Icon.svelte';
  import { session } from '../lib/session.svelte.js';

  const today = new Intl.DateTimeFormat('he-IL', { weekday: 'long', day: 'numeric', month: 'long' }).format(new Date());

  const stats = [
    { label: 'שיעורים היום', icon: 'calendar', tone: 'green', hint: 'יופיע אחרי הגדרת המערכת' },
    { label: 'מטלות פתוחות', icon: 'tasks', tone: 'amber', hint: 'יופיע אחרי ייבוא מהמודל' },
    { label: 'הוגשו השבוע', icon: 'check', tone: 'violet', hint: 'יופיע אחרי ייבוא מהמודל' },
  ];
</script>

<section class="hello">
  <h1>שלום{session.user?.email ? `, ${session.user.email.split('@')[0]}` : ''} 👋</h1>
  <p>{today}</p>
</section>

<section class="stats">
  {#each stats as s}
    <article class="card stat">
      <div class="stat-head"><span>{s.label}</span><span class="badge {s.tone}"><Icon name={s.icon} size={16} /></span></div>
      <strong>—</strong>
      <small>{s.hint}</small>
    </article>
  {/each}
  <article class="card stat">
    <div class="stat-head"><span>היום</span><span class="badge blue"><Icon name="clock" size={16} /></span></div>
    <strong class="date">{today}</strong>
    <small>&nbsp;</small>
  </article>
</section>

<MoodleAssignments />
<section class="panels">
  <article class="card panel">
    <header><h2>המערכת להיום</h2><span class="soon">בקרוב</span></header>
    <div class="empty">
      <span class="empty-ic"><Icon name="calendar" size={22} /></span>
      <p>השיעורים של היום יופיעו כאן.</p>
      <small>המערכת השבועית נמצאת בפיתוח.</small>
    </div>
  </article>

  <article class="card panel">
    <header><h2>הצעדים הבאים שלך</h2><span class="soon">#31 · #32</span></header>
    <div class="empty">
      <span class="empty-ic"><Icon name="tasks" size={22} /></span>
      <p>המטלות הקרובות יופיעו כאן, מסודרות לפי דחיפות.</p>
      {#if session.moodle === 'connected'}
        <small>המודל מחובר. המטלות יופיעו כאן אחרי הסנכרון.</small>
      {:else}
        <small>קודם מחברים את חשבון המודל.</small>
        <a href="#/moodle" class="btn-primary small"><Icon name="link" size={16} />{session.moodle === 'expired' ? 'התחברות מחדש ל-Moodle' : 'חיבור ל-Moodle'}</a>
      {/if}
    </div>
  </article>
</section>

<style>
  .hello h1 { font-size: 26px; font-weight: 800; color: var(--ink); }
  .hello p { margin-top: 4px; color: var(--muted); }

  .stats { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 16px; margin-top: 22px; }
  .stat { padding: 18px; display: grid; gap: 10px; }
  .stat-head { display: flex; justify-content: space-between; align-items: center; font-size: 13px; color: var(--muted); font-weight: 500; }
  .stat strong { font-size: 32px; font-weight: 800; color: var(--ink); line-height: 1; }
  .stat strong.date { font-size: 18px; line-height: 1.3; }
  .stat small { font-size: 12px; color: #98a39b; }
  .badge { display: grid; place-items: center; width: 30px; height: 30px; border-radius: 8px; }
  .badge.green { background: var(--green-soft); color: #2e624c; }
  .badge.amber { background: #f8ecdc; color: #9a6620; }
  .badge.violet { background: #ede9f3; color: #675985; }
  .badge.blue { background: #e4edf6; color: #3b6590; }

  .panels { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; margin-top: 16px; }
  .panel { padding: 20px; min-height: 300px; display: flex; flex-direction: column; }
  .panel header { display: flex; justify-content: space-between; align-items: center; }
  .panel h2 { font-size: 17px; font-weight: 700; color: var(--ink); }
  .soon { font-size: 11.5px; padding: 3px 9px; border-radius: 99px; background: #f1f3ef; color: #7d877f; }
  .empty { flex: 1; display: grid; place-content: center; justify-items: center; gap: 6px; text-align: center; padding: 24px; }
  .empty-ic { display: grid; place-items: center; width: 48px; height: 48px; border-radius: 14px; background: var(--green-tint); color: var(--green); margin-bottom: 6px; }
  .empty p { font-weight: 600; color: var(--ink); }
  .empty small { color: var(--muted); }
  .btn-primary.small { min-height: 40px; font-size: 14px; margin-top: 10px; }

  @media (max-width: 1000px) { .stats { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
  @media (max-width: 700px) { .panels { grid-template-columns: 1fr; } }
</style>
