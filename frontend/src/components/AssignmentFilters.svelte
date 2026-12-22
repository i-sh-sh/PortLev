<!-- Filter and sort bar of the assignments screen (עמית, #235). Starts with one row; the rest opens on demand. -->
<script>
  import Icon from './Icon.svelte';
  import { activeFilters, defaultView, inTerm, sorts, statusFilters, termOptions } from '../lib/assignmentView.js';
  import { courseTitle } from '../lib/moodleSemester.js';

  let { view = $bindable(), courses, onRestore = null } = $props();
  const ranges = [
    { days: 0, label: 'כל המועדים' },
    { days: 1, label: 'היום' },
    { days: 2, label: 'יומיים' },
    { days: 7, label: 'השבוע הקרוב' },
    { days: 14, label: 'השבועיים הקרובים' },
  ];
  const directions = {
    urgency: ['הדחופות קודם', 'הישנות קודם'],
    due: ['מהדחופה ביותר לפחות דחופה', 'מהפחות דחופה לדחופה ביותר'],
    course: ['א עד ת', 'ת עד א'],
  };
  let open = $state(false);
  let years = $derived(termOptions(courses));
  let termCourses = $derived(courses.filter(c => inTerm(c, view.term)));
  let count = $derived(activeFilters(view));

  const set = change => { view = { ...view, ...change }; };
  function setTerm(term) {
    const keep = courses.some(c => String(c.id) === view.courseId && inTerm(c, term));
    set({ term, courseId: keep ? view.courseId : '' });
  }
</script>

<div class="bar">
  <button type="button" aria-pressed={view.sort === 'urgency'} onclick={() => set({ sort: 'urgency', reverse: false })}>{sorts.urgency}</button>
  <button type="button" aria-pressed={view.sort === 'due'} onclick={() => set({ sort: 'due', reverse: false })}>כל המטלות</button>
  <button type="button" aria-expanded={open} aria-controls="assignment-filters" onclick={() => { open = !open; }}>
    סינון ומיון{count ? ` (${count})` : ''}<span class="chevron" class:open><Icon name="chevron" size={14} /></span>
  </button>
  {#if onRestore}
    <button type="button" class="clear" onclick={onRestore}>חזרה לתצוגה הקודמת</button>
  {/if}
  {#if count}
    <button type="button" class="clear" onclick={() => { view = { ...defaultView, sort: view.sort, reverse: view.reverse }; }}>ניקוי הסינון</button>
  {/if}
</div>
{#if open}
  <div class="panel" id="assignment-filters">
    <label class="wide">חיפוש
      <input type="search" placeholder="שם מטלה או קורס" value={view.query} oninput={e => set({ query: e.currentTarget.value })} />
    </label>
    {#if years.length}
      <label>שנה וסמסטר
        <select value={view.term} onchange={e => setTerm(e.currentTarget.value)}>
          <option value="">הכול</option>
          {#each years as year (year.key)}
            <optgroup label={year.label}>
              <option value={year.key}>כל שנת {year.label}</option>
              {#each year.semesters as semester (semester.key)}<option value={semester.key}>{semester.label}</option>{/each}
            </optgroup>
          {/each}
        </select>
      </label>
    {/if}
    <label>קורס
      <select value={view.courseId} onchange={e => set({ courseId: e.currentTarget.value })}>
        <option value="">כל הקורסים</option>
        {#each termCourses as course (course.id)}<option value={String(course.id)}>{courseTitle(course)}</option>{/each}
      </select>
    </label>
    <label>מועד הגשה
      <select value={String(view.days)} onchange={e => set({ days: Number(e.currentTarget.value) })}>
        {#each ranges as range (range.days)}<option value={String(range.days)}>{range.label}</option>{/each}
      </select>
    </label>
    <label>מצב הגשה
      <select value={view.status} onchange={e => set({ status: e.currentTarget.value })}>
        <option value="">הכול</option>
        {#each Object.entries(statusFilters) as [key, { label }] (key)}<option value={key}>{label}</option>{/each}
      </select>
    </label>
    <div class="direction">
      <span id="urgent-label">דחיפות</span>
      <button type="button" aria-describedby="urgent-label" aria-pressed={view.urgentOnly} onclick={() => set({ urgentOnly: !view.urgentOnly })}>דחופות בלבד</button>
    </div>
    <label>מיון לפי
      <select value={view.sort} onchange={e => set({ sort: e.currentTarget.value, reverse: false })}>
        {#each Object.entries(sorts) as [key, label] (key)}<option value={key}>{label}</option>{/each}
      </select>
    </label>
    <div class="direction">
      <span id="direction-label">סדר</span>
      <button type="button" aria-describedby="direction-label" title="היפוך הסדר" onclick={() => set({ reverse: !view.reverse })}>
        <Icon name="refresh" size={14} />{directions[view.sort][view.reverse ? 1 : 0]}
      </button>
    </div>
  </div>
{/if}

<style>
  .bar { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
  button { display: inline-flex; align-items: center; gap: 6px; padding: 6px 12px; border: 1px solid var(--line); border-radius: 8px; font-size: 13px; }
  button:hover { background: var(--green-tint); }
  [aria-pressed='true'] { background: var(--green); border-color: var(--green); color: #fff; }
  [aria-pressed='true']:hover { background: var(--green-dark); }
  .clear { border-color: transparent; color: var(--muted); text-decoration: underline; }
  .chevron { display: grid; transition: transform .15s; }
  .chevron.open { transform: rotate(180deg); }
  .panel { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 180px), 1fr)); gap: 12px; padding: 14px; border: 1px solid var(--line); border-radius: 12px; background: var(--bg); }
  .wide { grid-column: 1 / -1; }
  label, .direction { display: grid; gap: 5px; align-content: start; min-width: 0; font-size: 12px; font-weight: 600; color: var(--muted); }
  input, select, .direction button { width: 100%; min-height: 38px; padding: 0 10px; border: 1px solid #dbe5db; border-radius: 9px; background: #fff; color: var(--ink); font: inherit; font-size: 14px; font-weight: 400; }
  .direction [aria-pressed='true'] { background: var(--green); color: #fff; }
  select:focus-visible { outline: 3px solid #89b79d; outline-offset: 2px; }
</style>
