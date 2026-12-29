<!-- Dashboard: live counters (#30), urgent assignments (#31/#32), today's schedule (#79) and Academic Assistant shortcut (#5/#10). -->
<script>
  import { onMount } from 'svelte';
  import MoodleAssignments from '../components/MoodleAssignments.svelte';
  import Icon from '../components/Icon.svelte';
  import { apiGet } from '../lib/api.js';
  import { session } from '../lib/session.svelte.js';
  import { loadMoodle } from '../lib/moodleData.js';
  import { loadHiddenIds } from '../lib/moodleHidden.js';
  import { applyOverrides } from '../lib/assignmentOverrides.js';
  import { assignmentStats } from '../lib/assignmentStats.js';
  import { currentSunday } from '../lib/scheduleLessons.js';
  import { lessonsForToday } from '../lib/todaySchedule.js';

  const uid = session.user.uid;
  const today = new Intl.DateTimeFormat('he-IL', { weekday: 'long', day: 'numeric', month: 'long' }).format(new Date());

  let snapshot = $state(loadMoodle(uid));
  let overrides = $state({});
  let hiddenIds = $state(loadHiddenIds(uid));

  let weekLessons = $state(null);
  let scheduleLoading = $state(true);
  let scheduleError = $state('');
  let mounted = false;

  async function loadSchedule() {
    scheduleLoading = true;
    scheduleError = '';
    try {
      const res = await apiGet(`/api/schedule?week_start=${currentSunday()}`);
      if (mounted && session.user?.uid === uid) {
        weekLessons = Array.isArray(res?.lessons) ? res.lessons : [];
      }
    } catch {
      if (mounted && session.user?.uid === uid) {
        scheduleError = 'לא ניתן לטעון את מערכת השעות כרגע.';
      }
    } finally {
      if (mounted && session.user?.uid === uid) {
        scheduleLoading = false;
      }
    }
  }

  onMount(() => {
    mounted = true;
    const refresh = () => snapshot = loadMoodle(uid);
    window.addEventListener('moodle-changed', refresh);
    void loadSchedule();
    return () => {
      mounted = false;
      window.removeEventListener('moodle-changed', refresh);
    };
  });

  let todayLessons = $derived(weekLessons ? lessonsForToday(weekLessons) : []);
  let counts = $derived(assignmentStats(applyOverrides(snapshot, overrides), new Date(), hiddenIds));
  const noImport = 'יופיע אחרי ייבוא מהמודל';

  let scheduleHint = $derived(
    scheduleLoading ? 'טוען מערכת...' :
    scheduleError ? 'שגיאה בטעינת המערכת' :
    todayLessons.length ? 'לפי המערכת השבועית שלך' : 'אין שיעורים היום'
  );

  let stats = $derived([
    { label: 'שיעורים היום', icon: 'calendar', tone: 'green', value: weekLessons ? todayLessons.length : null, hint: scheduleHint },
    { label: 'מטלות פתוחות', icon: 'tasks', tone: 'amber', value: snapshot && counts.open, hint: snapshot ? 'עוד לא הוגשו' : noImport },
    { label: 'מטלות דחופות', icon: 'clock', tone: 'blue', value: snapshot && counts.urgent, hint: snapshot ? 'להגשה ב-7 הימים הקרובים' : noImport },
    { label: 'מטלות שהוגשו', icon: 'check', tone: 'violet', value: snapshot && counts.submitted, hint: snapshot ? 'לפי Moodle' : noImport },
  ]);
</script>

<section class="hello">
  <h1>שלום{session.user?.name ? `, ${session.user.name}` : ''} 👋</h1>
  <p>{today}</p>
</section>

<section class="stats">
  {#each stats as s (s.label)}
    <article class="card stat">
      <div class="stat-head"><span>{s.label}</span><span class="badge {s.tone}"><Icon name={s.icon} size={16} /></span></div>
      <strong>{s.value ?? '—'}</strong>
      <small>{s.hint}</small>
    </article>
  {/each}
</section>

<MoodleAssignments onHiddenChange={ids => { hiddenIds = ids; }} onOverridesChange={values => { overrides = values; }} />

<section class="panels">
  <article class="card panel">
    <header>
      <h2>המערכת להיום</h2>
      <a class="panel-link" href="#/schedule">למערכת המלאה</a>
    </header>
    {#if scheduleLoading}
      <div class="empty">
        <small>טוען את שיעורי היום...</small>
      </div>
    {:else if scheduleError}
      <div class="empty">
        <span class="empty-ic warn"><Icon name="alert" size={22} /></span>
        <p>{scheduleError}</p>
        <button type="button" class="btn-outline small" onclick={() => void loadSchedule()}>נסה שוב</button>
      </div>
    {:else if todayLessons.length}
      <ul class="today-list">
        {#each todayLessons as lesson (`${lesson.id}-${lesson.start_time}`)}
          <li class="today-item">
            <span class="lesson-time"><bdi dir="ltr">{lesson.start_time}–{lesson.end_time}</bdi></span>
            <div class="lesson-info">
              <strong>{lesson.title}</strong>
              <small>{lesson.roomDisplay}</small>
            </div>
          </li>
        {/each}
      </ul>
    {:else}
      <div class="empty">
        <span class="empty-ic"><Icon name="calendar" size={22} /></span>
        <p>אין לך שיעורים מתוכננים להיום.</p>
        <small>ניתן להוסיף או לערוך שיעורים במערכת השבועית.</small>
        <a href="#/schedule" class="btn-outline small">פתיחת המערכת השבועית</a>
      </div>
    {/if}
  </article>

  <article class="card panel">
    <header>
      <h2>העוזר האקדמי</h2>
      <a class="panel-link" href="#/assistant">פתיחת צ׳אט</a>
    </header>
    <div class="empty">
      <span class="empty-ic"><Icon name="sparkles" size={22} /></span>
      <p>לא בטוח מאיזו מטלה להתחיל?</p>
      <small>העוזר האקדמי מדרג את המטלות הקרובות שלך ועונה על שאלות לגבי סדר היום והשיעורים.</small>
      <a href="#/assistant" class="btn-primary small">
        <Icon name="sparkles" size={16} />
        התייעצות עם העוזר האקדמי
      </a>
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
  .stat small { font-size: 12px; color: #98a39b; }
  .badge { display: grid; place-items: center; width: 30px; height: 30px; border-radius: 8px; }
  .badge.green { background: var(--green-soft); color: #2e624c; }
  .badge.amber { background: #f8ecdc; color: #9a6620; }
  .badge.violet { background: #ede9f3; color: #675985; }
  .badge.blue { background: #e4edf6; color: #3b6590; }

  .panels { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; margin-top: 16px; }
  .panel { padding: 20px; min-height: 280px; display: flex; flex-direction: column; gap: 14px; }
  .panel header { display: flex; justify-content: space-between; align-items: center; gap: 10px; }
  .panel h2 { font-size: 17px; font-weight: 700; color: var(--ink); }
  .panel-link { font-size: 13px; font-weight: 600; color: var(--green); text-decoration: none; }
  .panel-link:hover { text-decoration: underline; }

  .today-list { list-style: none; padding: 0; margin: 0; display: grid; gap: 10px; }
  .today-item {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 10px 12px;
    border-radius: 10px;
    background: #f7f9f6;
    border: 1px solid var(--border);
  }
  .lesson-time {
    padding: 4px 9px;
    border-radius: 8px;
    background: var(--green-tint);
    color: var(--green);
    font-weight: 700;
    font-size: 12.5px;
    white-space: nowrap;
  }
  .lesson-info { display: grid; gap: 2px; min-width: 0; }
  .lesson-info strong { font-size: 14.5px; color: var(--ink); }
  .lesson-info small { font-size: 12.5px; color: var(--muted); }

  .empty { flex: 1; display: grid; place-content: center; justify-items: center; gap: 6px; text-align: center; padding: 18px; }
  .empty-ic { display: grid; place-items: center; width: 48px; height: 48px; border-radius: 14px; background: var(--green-tint); color: var(--green); margin-bottom: 6px; }
  .empty-ic.warn { background: #fdeaea; color: #a61e22; }
  .empty p { font-weight: 600; color: var(--ink); }
  .empty small { color: var(--muted); max-width: 340px; line-height: 1.5; }
  .btn-primary.small { min-height: 40px; font-size: 14px; margin-top: 10px; }
  .btn-outline.small {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-height: 36px;
    padding: 0 14px;
    margin-top: 8px;
    border-radius: 10px;
    border: 1px solid var(--border);
    background: #fff;
    color: var(--ink);
    font: inherit;
    font-size: 13.5px;
    font-weight: 600;
    text-decoration: none;
    cursor: pointer;
  }
  .btn-outline.small:hover { border-color: var(--green); color: var(--green); background: var(--green-tint); }

  @media (max-width: 1000px) { .stats { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
  @media (max-width: 700px) { .panels { grid-template-columns: 1fr; } }
</style>
