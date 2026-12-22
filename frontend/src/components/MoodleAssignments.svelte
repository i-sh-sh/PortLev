<!-- The assignments list. Full page: sections, filters and sorting. Dashboard: only what is urgent. -->
<script>
  import { onMount } from 'svelte';
  import Icon from './Icon.svelte';
  import AssignmentFilters from './AssignmentFilters.svelte';
  import { session } from '../lib/session.svelte.js';
  import { loadMoodle, saveMoodle, completed } from '../lib/moodleData.js';
  import { assignmentStats } from '../lib/assignmentStats.js';
  import {
    assignmentSections, daysLeft, defaultView, dueLabel, filterAssignments, urgencyOf, validView,
  } from '../lib/assignmentView.js';
  import { courseTitle } from '../lib/moodleSemester.js';
  import { canRefresh } from '../lib/moodleRefresh.js';
  import { moodleSync, refreshMoodle } from '../lib/moodleSync.svelte.js';

  let { filterable = false } = $props();
  const uid = session.user.uid;
  let now = $state(new Date());
  let snapshot = $state(loadMoodle(uid));

  // The chosen filters and open sections are kept until the tab closes or the student logs out.
  const viewKey = `portlev:assignments-view:${uid}`;
  function savedView() {
    try { return JSON.parse(sessionStorage.getItem(viewKey)) ?? {}; } catch { return {}; }
  }
  // svelte-ignore state_referenced_locally (only the starting value is needed)
  const saved = filterable ? savedView() : {};
  // svelte-ignore state_referenced_locally (only the starting value is needed)
  let view = $state.raw(validView(saved.view, snapshot?.courses ?? []));
  let toggled = $state(saved.toggled ?? {}); // sections the student opened or closed by hand
  $effect(() => {
    if (!filterable) return;
    const value = JSON.stringify({ view, toggled });
    try { sessionStorage.setItem(viewKey, value); } catch { /* the choices just won't be remembered */ }
  });

  onMount(() => {
    const refresh = () => {
      snapshot = loadMoodle(uid);
      view = validView(view, snapshot?.courses ?? []);
    };
    const tick = () => { now = new Date(); }; // coming back to the tab on another day
    window.addEventListener('moodle-changed', refresh);
    window.addEventListener('focus', tick);
    return () => {
      window.removeEventListener('moodle-changed', refresh);
      window.removeEventListener('focus', tick);
    };
  });

  function updateAll(list, change) {
    const preferences = { ...snapshot.preferences };
    for (const a of list) preferences[a.id] = { ...preferences[a.id], ...change };
    saveMoodle(uid, { ...snapshot, preferences });
  }
  const update = (a, change) => updateAll([a], change);

  let courses = $derived(snapshot?.courses ?? []);
  let courseNames = $derived(new Map(courses.map(course => [String(course.id), courseTitle(course)])));
  const isDone = a => completed(a, snapshot?.preferences);
  const isHidden = a => !!snapshot?.preferences?.[a.id]?.hidden;
  let context = $derived({ courses, isDone, now });
  let all = $derived(snapshot?.assignments ?? []);
  let shown = $derived(all.filter(a => !isHidden(a)));
  let matching = $derived(filterAssignments(all, view, context));
  let visible = $derived(matching.filter(a => !isHidden(a)));
  let hidden = $derived(assignmentSections(matching.filter(isHidden), { ...defaultView, sort: 'due', reverse: true }, context)[0].items);
  let sections = $derived(assignmentSections(visible, view, context).filter(s => filterable || s.key === 'urgent'));
  let stats = $derived(assignmentStats(snapshot, now));

  const isOpen = (key, start) => toggled[key] ?? start;
  // Another sort or filter starts from its own default, without old open/closed choices.
  function changeView(next) { view = next; toggled = {}; }
</script>

{#snippet card(a)}
  {@const isComplete = isDone(a)}
  {@const statusUnknown = a.status === 'unknown' && snapshot.preferences?.[a.id]?.completed === undefined}
  {@const due = a.due ? new Date(a.due * 1000) : null}
  {@const label = isComplete ? '' : dueLabel(a, now)}
  <article class="assignment-card">
    <div class="assignment-heading">
      <p class="course-name">{courseNames.get(String(a.courseId)) || 'קורס Moodle'}</p>
      <h3><a href={a.url} target="_blank" rel="noopener noreferrer">{a.name}</a></h3>
    </div>
    <div class="assignment-details">
      {#if label}
        <span class="days" class:urgent={urgencyOf(a, isComplete, now) === 'urgent'} class:soon={urgencyOf(a, isComplete, now) === 'urgent' && daysLeft(a, now) <= 1}>{label}</span>
      {/if}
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
      {#if isHidden(a)}
        <button type="button" class="complete" onclick={() => update(a, { hidden: false })}>
          <Icon name="eye" size={14} />
          החזרה לרשימה
        </button>
      {:else}
        <button type="button" class="hide" onclick={() => update(a, { hidden: true })}>
          <Icon name="eyeOff" size={14} />
          הסתרה
        </button>
      {/if}
    </footer>
  </article>
{/snippet}

{#snippet group(key, title, items, start)}
  {@const open = isOpen(key, start)}
  <section class="group">
    <h3 class="group-title">
      <button type="button" aria-expanded={open} onclick={() => { toggled[key] = !open; }}>
        <span class="chevron" class:open><Icon name="chevron" size={16} /></span>
        {title}<span class="count">{items.length}</span>
      </button>
    </h3>
    {#if open}
      {#if key === 'hidden'}
        <button type="button" class="restore-all" onclick={() => updateAll(items, { hidden: false })}>החזרת כולן לרשימה</button>
      {/if}
      {#if items.length}
        <div class="assignment-grid">{#each items as a (a.id)}{@render card(a)}{/each}</div>
      {:else}<p class="quiet">אין מטלות להגשה ב-7 הימים הקרובים.</p>{/if}
    {/if}
  </section>
{/snippet}

<section class="card imported">
  <h2>{filterable ? 'מטלות והגשות' : 'דחוף השבוע'}</h2>
  {#if snapshot}
    {#if filterable}
      <p>{stats.urgent} דחופות · {stats.open} פתוחות בסך הכול</p>
    {/if}
    {#if snapshot.partial}<p role="status">הייבוא חלקי. אפשר לנסות שוב עם "עדכון נתונים".</p>{/if}
    {#if filterable}
      <AssignmentFilters bind:view={() => view, changeView} {courses} />
      {#if matching.length !== all.length}
        <p class="quiet" role="status">מוצגות {visible.length} מתוך {shown.length} מטלות</p>
      {/if}
      {#each sections as s (s.key)}{@render group(s.key, s.title, s.items, s.open)}{/each}
      {#if !visible.length && matching.length !== all.length}<p class="quiet">אין מטלות שמתאימות לסינון.</p>{/if}
      {#if all.length && !shown.length}<p class="quiet">כל המטלות מוסתרות. אפשר להחזיר אותן מ"מוסתרות".</p>{/if}
      {#if hidden.length}{@render group('hidden', 'מוסתרות', hidden, false)}{/if}
    {:else}
      {#if sections[0]?.items.length}
        <div class="assignment-grid">{#each sections[0].items as a (a.id)}{@render card(a)}{/each}</div>
      {:else}<p class="quiet">אין מטלות להגשה ב-7 הימים הקרובים.</p>{/if}
      <a class="all-link" href="#/assignments">לכל המטלות ({shown.length})</a>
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
  .assignment-card h3 { margin-top: 3px; color: var(--ink); font-size: 15px; line-height: 1.4; }
  .assignment-card h3 a:hover { text-decoration: underline; }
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
  .days { padding: 2px 8px; border-radius: 12px; background: var(--bg); color: var(--muted); font-size: 12px; font-weight: 700; }
  .days.urgent { background: #fdf0dc; color: #8a5210; }
  .days.soon { background: #fbe4e4; color: var(--danger); }
  .group { display: grid; gap: 10px; padding-top: 10px; border-top: 1px solid var(--line); }
  .group-title button { display: flex; align-items: center; gap: 8px; width: 100%; padding: 6px 4px; border-radius: 8px; color: var(--ink); font-size: 16px; font-weight: 700; text-align: start; }
  .group-title button:hover { background: var(--green-tint); }
  .chevron { display: grid; transform: rotate(90deg); transition: transform .15s; }
  .chevron.open { transform: none; }
  .count { padding: 1px 9px; border-radius: 99px; background: var(--green-soft); color: var(--green-dark); font-size: 12px; }
  .quiet { color: var(--muted); font-size: 14px; }
  .restore-all { justify-self: start; padding: 6px 12px; border: 1px solid #cfe0d2; border-radius: 9px; background: var(--green-tint); color: var(--green); font-size: 13px; font-weight: 700; }
  .all-link { justify-self: start; color: var(--green); font-weight: 700; text-decoration: underline; }
  .refresh { display: flex; align-items: center; flex-wrap: wrap; gap: 8px 14px; font-size: 13px; color: var(--muted); }
  .refresh a { color: var(--green); text-decoration: underline; }
  .refresh-button { display: inline-flex; align-items: center; gap: 6px; padding: 7px 12px; border: 1px solid #cfe0d2; border-radius: 9px; background: var(--green-tint); color: var(--green); font-weight: 700; }
  .refresh-button:disabled { opacity: .7; cursor: wait; }
  .refresh-error { color: #8a5210; }
</style>
