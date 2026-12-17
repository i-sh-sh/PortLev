<script>
  import { onMount } from 'svelte';
  import { session } from '../lib/session.svelte.js';
  import { loadMoodle, saveMoodle, completed } from '../lib/moodleData.js';
  import { assignmentsInRange } from '../lib/assignmentDates.js';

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
  let visible = $derived(days ? assignmentsInRange(assignments, days, now) : assignments);
</script>

<section class="card imported">
  <h2>{filterable ? 'מטלות והגשות' : 'הקורסים והמטלות שלי'}</h2>
  {#if snapshot}
    <p>{snapshot.courses.map(c => c.fullname).join(' · ')}</p>
    <p>{assignments.filter(a => !completed(a, snapshot.preferences)).length} מטלות פתוחות</p>
    {#if snapshot.partial}<p role="status">הייבוא חלקי. אפשר לנסות לעדכן אותו דרך חיבור Moodle.</p>{/if}
    {#if filterable}
      <div class="filters" role="group" aria-label="סינון לפי מועד הגשה">
        {#each ranges as range (range.days)}
          <button type="button" aria-pressed={days === range.days} onclick={() => { now = new Date(); days = range.days; }}>
            {range.label}
          </button>
        {/each}
      </div>
    {/if}
    {#each visible as a (a.id)}
      <article>
        <a href={a.url} target="_blank" rel="noopener noreferrer">{a.name}</a>
        <span>{a.due ? new Date(a.due * 1000).toLocaleString('he-IL', { dateStyle: 'short', timeStyle: 'short' }) : 'ללא מועד הגשה'}</span>
        <span>{completed(a, snapshot.preferences) ? 'הושלמה' : a.status === 'unknown' && snapshot.preferences?.[a.id]?.completed === undefined ? 'מצב הגשה לא ידוע' : 'לא הושלמה'}</span>
        <button onclick={() => update(a, { completed: !completed(a, snapshot.preferences) })}>{completed(a, snapshot.preferences) ? 'פתיחה מחדש' : 'סימון כהושלמה'}</button>
        <button onclick={() => update(a, { hidden: true })}>הסתרה</button>
      </article>
    {:else}<p>{days ? 'אין מטלות בטווח שנבחר.' : 'אין מטלות להצגה.'}</p>{/each}
    <small>הסימון וההסתרה משפיעים על האתר בלבד.</small>
  {:else}<p>אפשר להשתמש באתר ללא Moodle.</p>{/if}
  <a href="#/moodle">{snapshot ? 'עדכון הייבוא' : 'חיבור Moodle'}</a>
</section>
<style>
  .imported { padding: 24px; display: grid; gap: 16px; }
  .filters { display: flex; flex-wrap: wrap; gap: 8px; }
  .filters [aria-pressed="true"] { background: var(--green-tint); border-color: var(--green); color: var(--green); }
  article { display: flex; flex-wrap: wrap; align-items: center; gap: 16px; padding: 14px; border-bottom: 1px solid var(--line); }
  article a { flex: 1; min-width: 160px; color: var(--green); }
  button { padding: 8px; border: 1px solid var(--line); border-radius: 8px; }
</style>
