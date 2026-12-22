<!-- The assignments list. Full page: sections, filters and sorting. Dashboard: only what is urgent. -->
<script>
  import { onMount } from 'svelte';
  import Icon from './Icon.svelte';
  import AssignmentFilters from './AssignmentFilters.svelte';
  import { session } from '../lib/session.svelte.js';
  import { loadMoodle, isSubmitted } from '../lib/moodleData.js';
  import { apiGet, apiPost } from '../lib/api.js';
  import { loadHiddenIds, cacheHiddenIds, hasHiddenCache, splitByHidden } from '../lib/moodleHidden.js';
  import { assignmentStats } from '../lib/assignmentStats.js';
  import {
    assignmentSections, daysLeft, defaultView, dueLabel, filterAssignments, statusLabels, urgencyOf, validView,
  } from '../lib/assignmentView.js';
  import { courseTitle } from '../lib/moodleSemester.js';
  import { canRefresh } from '../lib/moodleRefresh.js';
  import { moodleSync, refreshMoodle } from '../lib/moodleSync.svelte.js';

  let { filterable = false, onHiddenChange = () => {} } = $props();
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

  // Hidden assignments are saved on the server (אוראל, #231). The browser copy is shown first,
  // so only a first visit has to wait for the server.
  let hiddenIds = $state.raw(loadHiddenIds(uid));
  let hiddenReady = $state(hasHiddenCache(uid));
  let hiddenBusy = $state(false);
  let hiddenError = $state('');
  let mounted = false;

  function hiddenErrorMessage(error, action) {
    if (error?.status === 401) return 'יש להתחבר מחדש לאתר כדי לעדכן את העדפות ההסתרה.';
    if (error?.status === 404) return 'שירות ההסתרה אינו זמין בשרת.';
    if (error?.status === 422) return 'מזהה המטלה אינו תקין. נסו לעדכן את הייבוא.';
    if (error?.status === 503) return 'לא ניתן לגשת להעדפות ההסתרה בשרת. נסו שוב.';
    return `לא ניתן ${action} את העדפות ההסתרה. נסו שוב.`;
  }

  // One request at a time: send it, then show the list the server answered with.
  async function syncHidden(request, action) {
    if (!snapshot || hiddenBusy || session.user?.uid !== uid) return;
    hiddenBusy = true;
    hiddenError = '';
    try {
      const result = await request();
      if (!mounted || session.user?.uid !== uid) return;
      hiddenIds = result.hidden_ids;
      cacheHiddenIds(uid, hiddenIds);
      hiddenReady = true;
      onHiddenChange(hiddenIds);
    } catch (error) {
      if (mounted && session.user?.uid === uid) hiddenError = hiddenErrorMessage(error, action);
    } finally {
      hiddenBusy = false;
    }
  }
  const HIDDEN_URL = '/api/moodle/preferences/hidden';
  const refreshHidden = () => syncHidden(() => apiGet(HIDDEN_URL), 'לטעון');
  const setHidden = (a, hidden) => syncHidden(() => apiPost(HIDDEN_URL, { assignment_id: a.id, hidden }), 'לשמור');
  const restoreAll = list => syncHidden(() => apiPost(`${HIDDEN_URL}/restore`, { assignment_ids: list.map(a => a.id) }), 'לשמור');

  onMount(() => {
    mounted = true;
    const refresh = () => {
      snapshot = loadMoodle(uid);
      view = validView(view, snapshot?.courses ?? []);
      void refreshHidden();
    };
    void refreshHidden();
    const tick = () => { now = new Date(); }; // coming back to the tab on another day
    window.addEventListener('moodle-changed', refresh);
    window.addEventListener('focus', tick);
    const clock = setInterval(tick, 60_000); // a due time can pass while the page is open
    return () => {
      mounted = false;
      window.removeEventListener('moodle-changed', refresh);
      window.removeEventListener('focus', tick);
      clearInterval(clock);
    };
  });

  let courses = $derived(snapshot?.courses ?? []);
  let courseNames = $derived(new Map(courses.map(course => [String(course.id), courseTitle(course)])));
  let context = $derived({ courses, isDone: isSubmitted, now });
  let all = $derived(snapshot?.assignments ?? []);
  let shown = $derived(splitByHidden(all, hiddenIds).visible);
  let matching = $derived(filterAssignments(all, view, context));
  let split = $derived(splitByHidden(matching, hiddenIds));
  let visible = $derived(split.visible);
  let hidden = $derived(assignmentSections(split.hidden, { ...defaultView, sort: 'due' }, context)[0].items);
  let sections = $derived(assignmentSections(visible, view, context).filter(s => filterable || s.key === 'urgent'));
  let stats = $derived(assignmentStats(snapshot, now, hiddenIds));

  const ofUrgency = key => shown.filter(a => urgencyOf(a, isSubmitted(a), now) === key);
  let late = $derived(ofUrgency('overdue').length);
  let next = $derived(ofUrgency('later').sort((a, b) => a.due - b.due)[0]);

  // From the dashboard straight to the open "late" section.
  function openLate() {
    try { sessionStorage.setItem(viewKey, JSON.stringify({ view: defaultView, toggled: { overdue: true } })); } catch { /* the list still opens */ }
  }

  const isOpen = (key, start) => toggled[key] ?? start;
  // Another sort or filter starts from its own default, without old open/closed choices.
  function changeView(next) { view = next; toggled = {}; }
</script>

{#snippet card(a, isHidden = false)}
  {@const submitted = isSubmitted(a)}
  {@const status = Object.hasOwn(statusLabels, a.status) ? a.status : 'unknown'}
  {@const urgency = urgencyOf(a, submitted, now)}
  {@const due = a.due ? new Date(a.due * 1000) : null}
  {@const label = submitted ? '' : dueLabel(a, now)}
  <article class="assignment-card">
    <div class="assignment-heading">
      <p class="course-name">{courseNames.get(String(a.courseId)) || 'קורס Moodle'}</p>
      <h3><a href={a.url} target="_blank" rel="noopener noreferrer">{a.name}</a></h3>
    </div>
    <div class="assignment-details">
      {#if label}
        <span class="days" class:urgent={urgency === 'urgent'} class:soon={urgency === 'overdue' || (urgency === 'urgent' && daysLeft(a, now) <= 1)}>{label}</span>
      {/if}
      <div class="due-date">
        <Icon name="calendar" size={14} />
        {#if due}
          <time datetime={due.toISOString()}>{due.toLocaleString('he-IL', { dateStyle: 'short', timeStyle: 'short' })}</time>
        {:else}
          <span>ללא מועד הגשה</span>
        {/if}
      </div>
      <span class="status" class:done={submitted} class:unknown={status === 'unknown'}>
        {statusLabels[status]}
      </span>
    </div>
    <footer class="assignment-actions">
      {#if isHidden}
        <button type="button" class="restore" disabled={hiddenBusy} onclick={() => setHidden(a, false)}>
          <Icon name="eye" size={14} />
          החזרה לרשימה
        </button>
      {:else}
        <button type="button" class="hide" disabled={hiddenBusy} onclick={() => setHidden(a, true)}>
          <Icon name="eyeOff" size={14} />
          הסתרה
        </button>
      {/if}
    </footer>
  </article>
{/snippet}

{#snippet nothingUrgent()}
  <p class="quiet">אין מטלות להגשה ב-7 הימים הקרובים.{#if next}{' '}הבאה בתור: <a class="next" href={next.url} target="_blank" rel="noopener noreferrer">{next.name}</a> ({dueLabel(next, now)}).{/if}</p>
{/snippet}

{#snippet group(key, title, items, start)}
  {@const open = isOpen(key, start)}
  <section class="group">
    <h3 class="group-title">
      <button type="button" aria-expanded={open} onclick={() => { toggled[key] = !open; }}>
        <span class="chevron" class:open><Icon name="chevron" size={16} /></span>
        {title}<span class="count" class:late={key === 'overdue'}>{items.length}</span>
      </button>
    </h3>
    {#if open}
      {#if key === 'check'}<p class="quiet">Moodle לא מסר אם המטלות האלה הוגשו. כדאי לפתוח אותן שם ולבדוק.</p>{/if}
      {#if key === 'hidden'}
        <button type="button" class="restore-all" disabled={hiddenBusy} onclick={() => restoreAll(items)}>החזרת כולן לרשימה</button>
      {/if}
      {#if items.length}
        <div class="assignment-grid">{#each items as a (a.id)}{@render card(a, key === 'hidden')}{/each}</div>
      {:else if key === 'urgent'}{@render nothingUrgent()}{/if}
    {/if}
  </section>
{/snippet}

<section class="card imported">
  <h2>{filterable ? 'מטלות והגשות' : 'הכי דחופות לשבוע הקרוב'}</h2>
  {#if snapshot}
    {#if filterable}
      <p>{stats.urgent} דחופות · {#if late}<strong class="late-text">{late} באיחור</strong>{' · '}{/if}{stats.open} פתוחות בסך הכול</p>
    {/if}
    {#if snapshot.partial}<p role="status">הייבוא חלקי. אפשר לנסות שוב עם "עדכון נתונים".</p>{/if}
    {#if hiddenError}<p role="alert">{hiddenError} <button type="button" class="retry" disabled={hiddenBusy} onclick={refreshHidden}>נסה שוב</button></p>{/if}
    {#if !hiddenReady && hiddenBusy}
      <p role="status">טוען העדפות הסתרה...</p>
    {:else if !all.length}
      <p class="quiet">אין מטלות בקורסים שיובאו.</p>
    {:else if filterable}
      <AssignmentFilters bind:view={() => view, changeView} {courses} />
      {#if matching.length !== all.length}
        <p class="quiet" role="status">מוצגות {visible.length} מתוך {shown.length} מטלות</p>
      {/if}
      {#each sections as s (s.key)}{@render group(s.key, s.title, s.items, s.open)}{/each}
      {#if !visible.length && matching.length !== all.length}<p class="quiet">אין מטלות שמתאימות לסינון.</p>{/if}
      {#if !shown.length}<p class="quiet">כל המטלות מוסתרות. אפשר להחזיר אותן מ"מוסתרות".</p>{/if}
      {#if hidden.length}{@render group('hidden', 'מוסתרות', hidden, false)}{/if}
    {:else}
      {#if sections[0]?.items.length}
        <div class="assignment-grid">{#each sections[0].items as a (a.id)}{@render card(a)}{/each}</div>
      {:else}{@render nothingUrgent()}{/if}
      {#if late}
        <a class="late-link" href="#/assignments" onclick={openLate}><Icon name="alert" size={16} />{late === 1 ? 'מטלה אחת באיחור' : `${late} מטלות באיחור`}, עוד לא הוגשו</a>
      {/if}
      <a class="all-link" href="#/assignments">לכל המטלות ({shown.length})</a>
    {/if}
    <small>ההסתרה משפיעה על האתר בלבד.</small>
  {:else}<p>אפשר להשתמש באתר ללא Moodle.</p>{/if}
  {#if canRefresh(snapshot) && session.moodle !== 'none'}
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
  .assignment-actions button:disabled, .restore-all:disabled { opacity: .6; cursor: wait; }
  .retry { color: var(--green); font-weight: 700; text-decoration: underline; }
  .restore { color: var(--green); font-weight: 600; }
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
  .count.late { background: #fbe4e4; color: var(--danger); }
  .late-text { color: var(--danger); }
  .late-link { justify-self: start; display: inline-flex; align-items: center; gap: 6px; padding: 7px 12px; border-radius: 9px; background: #fbe4e4; color: var(--danger); font-size: 14px; font-weight: 700; }
  .late-link:hover { text-decoration: underline; }
  .next { color: var(--green); font-weight: 700; text-decoration: underline; }
  .quiet { color: var(--muted); font-size: 14px; }
  .restore-all { justify-self: start; padding: 6px 12px; border: 1px solid #cfe0d2; border-radius: 9px; background: var(--green-tint); color: var(--green); font-size: 13px; font-weight: 700; }
  .all-link { justify-self: start; color: var(--green); font-weight: 700; text-decoration: underline; }
  .refresh { display: flex; align-items: center; flex-wrap: wrap; gap: 8px 14px; font-size: 13px; color: var(--muted); }
  .refresh a { color: var(--green); text-decoration: underline; }
  .refresh-button { display: inline-flex; align-items: center; gap: 6px; padding: 7px 12px; border: 1px solid #cfe0d2; border-radius: 9px; background: var(--green-tint); color: var(--green); font-weight: 700; }
  .refresh-button:disabled { opacity: .7; cursor: wait; }
  .refresh-error { color: #8a5210; }
</style>
