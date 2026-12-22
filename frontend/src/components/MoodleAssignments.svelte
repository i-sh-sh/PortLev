<script>
  import { onMount } from 'svelte';
  import Icon from './Icon.svelte';
  import { session } from '../lib/session.svelte.js';
  import { loadMoodle, saveMoodle, completed } from '../lib/moodleData.js';
  import { assignmentsInRange } from '../lib/assignmentDates.js';
  import { canRefresh } from '../lib/moodleRefresh.js';
  import { moodleSync, refreshMoodle } from '../lib/moodleSync.svelte.js';

  let { filterable = false } = $props();
  const ranges = [
    { days: 0, label: 'הכול' },
    { days: 1, label: 'היום' },
    { days: 2, label: 'יומיים' },
    { days: 7, label: 'השבוע הקרוב' },
    { days: 14, label: 'השבועיים הקרובים' },
  ];
  let days = $state(0);
  let now = $state(new Date());
  let snapshot = $state(loadMoodle(session.user.uid));
  onMount(() => {
    const refresh = () => snapshot = loadMoodle(session.user.uid);
    window.addEventListener('moodle-changed', refresh);
    return () => window.removeEventListener('moodle-changed', refresh);
  });
  function update(a, change) {
    const preferences = { ...snapshot.preferences, [a.id]: { ...snapshot.preferences?.[a.id], ...change } };
    const next = { ...snapshot, preferences };
    saveMoodle(session.user.uid, next); snapshot = next;
  }
  let assignments = $derived((snapshot?.assignments || []).filter(a => !snapshot.preferences?.[a.id]?.hidden)
    .sort((a, b) => (a.due || Infinity) - (b.due || Infinity)));
  let courseNames = $derived(new Map((snapshot?.courses ?? []).map(
    course => [String(course.id), course.fullname || course.shortname]
  )));
  let visible = $derived(days ? assignmentsInRange(assignments, days, now) : assignments);
</script>

<section class="card imported">
  <h2>{filterable ? 'מטלות והגשות' : 'הקורסים והמטלות שלי'}</h2>
  {#if snapshot}
    <p>{assignments.filter(a => !completed(a, snapshot.preferences)).length} מטלות פתוחות</p>
    {#if snapshot.partial}<p role="status">הייבוא חלקי. אפשר לנסות שוב עם "עדכון נתונים".</p>{/if}
    {#if filterable}
      <div class="filters" role="group" aria-label="סינון לפי מועד הגשה">
        {#each ranges as range (range.days)}
          <button type="button" aria-pressed={days === range.days} onclick={() => { now = new Date(); days = range.days; }}>
            {range.label}
          </button>
        {/each}
      </div>
    {/if}
    {#if visible.length}
      <div class="assignment-grid">
        {#each visible as a (a.id)}
          {@const isComplete = completed(a, snapshot.preferences)}
          {@const statusUnknown = a.status === 'unknown' && snapshot.preferences?.[a.id]?.completed === undefined}
          {@const due = a.due ? new Date(a.due * 1000) : null}
          <article class="assignment-card">
            <div class="assignment-heading">
              <p class="course-name">{courseNames.get(String(a.courseId)) || 'קורס Moodle'}</p>
              <h3><a href={a.url} target="_blank" rel="noopener noreferrer">{a.name}</a></h3>
            </div>
            <div class="assignment-details">
              <div class="due-date">
                <Icon name="calendar" size={14} />
                {#if due}
                  <time datetime={due.toISOString()}>{due.toLocaleString('he-IL', { dateStyle: 'short', timeStyle: 'short' })}</time>
                {:else}
                  <span>ללא מועד הגשה</span>
                {/if}
              </div>
              <span class="status" class:done={isComplete} class:unknown={statusUnknown}>
                {isComplete ? 'הושלמה' : statusUnknown ? 'מצב הגשה לא ידוע' : 'לא הושלמה'}
              </span>
            </div>
            <footer class="assignment-actions">
              <button type="button" class="complete" onclick={() => update(a, { completed: !isComplete })}>
                <Icon name={isComplete ? 'refresh' : 'check'} size={14} />
                {isComplete ? 'פתיחה מחדש' : 'סימון כהושלמה'}
              </button>
              <button type="button" class="hide" onclick={() => update(a, { hidden: true })}>
                <Icon name="eyeOff" size={14} />
                הסתרה
              </button>
            </footer>
          </article>
        {/each}
      </div>
    {:else}
      <p>{days ? 'אין מטלות בטווח שנבחר.' : 'אין מטלות להצגה.'}</p>
    {/if}
    <small>הסימון וההסתרה משפיעים על האתר בלבד.</small>
  {:else}<p>אפשר להשתמש באתר ללא Moodle.</p>{/if}
  {#if canRefresh(snapshot)}
    <div class="refresh">
      <button type="button" class="refresh-button" disabled={moodleSync.busy} onclick={refreshMoodle}>
        <Icon name="refresh" size={14} />{moodleSync.busy ? 'מעדכן נתונים…' : 'עדכון נתונים'}
      </button>
      <a href="#/moodle">החלפת קורסים</a>
      {#if moodleSync.error}
        <span class="refresh-error">{moodleSync.error}{#if moodleSync.reconnect}{' '}<a href="#/moodle">התחברות מחדש</a>{/if}</span>
      {:else if moodleSync.message}<span>{moodleSync.message}</span>{/if}
    </div>
  {:else}
    <a href="#/moodle">חיבור Moodle</a>
  {/if}
</section>
<style>
  .imported { padding: 20px; display: grid; gap: 12px; }
  .filters { display: flex; flex-wrap: wrap; gap: 8px; }
  .filters button { padding: 5px 10px; border: 1px solid var(--line); border-radius: 8px; font-size: 13px; }
  .filters [aria-pressed="true"] { background: var(--green-tint); border-color: var(--green); color: var(--green); }
  .assignment-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(min(100%, 230px), 1fr));
    gap: 10px;
  }
  .assignment-card {
    min-width: 0;
    display: flex;
    flex-direction: column;
    gap: 9px;
    padding: 12px;
    background: var(--card);
    border: 1px solid var(--line);
    border-radius: 12px;
  }
  .assignment-heading { overflow-wrap: anywhere; }
  .course-name { color: var(--muted); font-size: 12px; line-height: 1.35; }
  h3 { margin-top: 3px; color: var(--ink); font-size: 15px; line-height: 1.4; }
  h3 a:hover { text-decoration: underline; }
  .assignment-details { display: flex; align-items: center; flex-wrap: wrap; gap: 6px 10px; }
  .due-date { display: inline-flex; align-items: center; gap: 5px; color: var(--muted); font-size: 12px; }
  .status { padding: 2px 7px; border-radius: 12px; background: #f8efd9; color: #68480d; font-size: 11px; font-weight: 600; }
  .status.done { background: var(--green-soft); color: var(--green-dark); }
  .status.unknown { background: var(--bg); color: var(--muted); }
  .assignment-actions { display: flex; flex-wrap: wrap; gap: 4px 8px; margin-top: auto; padding-top: 5px; border-top: 1px solid var(--line); }
  .assignment-actions button { display: inline-flex; align-items: center; gap: 5px; min-height: 30px; padding: 3px 5px; border-radius: 6px; font-size: 12px; }
  .assignment-actions button:hover { background: var(--green-tint); }
  .complete { color: var(--green); font-weight: 600; }
  .hide { color: var(--muted); }
  .refresh { display: flex; align-items: center; flex-wrap: wrap; gap: 8px 14px; font-size: 13px; color: var(--muted); }
  .refresh a { color: var(--green); text-decoration: underline; }
  .refresh-button { display: inline-flex; align-items: center; gap: 6px; padding: 7px 12px; border: 1px solid #cfe0d2; border-radius: 9px; background: var(--green-tint); color: var(--green); font-weight: 700; }
  .refresh-button:disabled { opacity: .7; cursor: wait; }
  .refresh-error { color: #8a5210; }
</style>
