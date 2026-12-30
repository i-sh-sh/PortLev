<!-- The assignments list. Full page: sections, filters and sorting. Dashboard: only what is urgent. -->
<script>
  import { onMount } from 'svelte';
  import Icon from './Icon.svelte';
  import AssignmentEditor from './AssignmentEditor.svelte';
  import { applyOverrides } from '../lib/assignmentOverrides.js';
  import AssignmentFilters from './AssignmentFilters.svelte';
  import { session } from '../lib/session.svelte.js';
  import { loadMoodle, saveMoodle, isSubmitted } from '../lib/moodleData.js';
  import { apiPost } from '../lib/api.js';
  import { portalData, loadPortalData, savePortalData } from '../lib/portalData.svelte.js';
  import { loadHiddenIds, cacheHiddenIds, hasHiddenCache, splitByHidden } from '../lib/moodleHidden.js';
  import { assignmentStats } from '../lib/assignmentStats.js';
  import {
    assignmentSections, defaultView, dueLabel, dueTone, filterAssignments, isDefaultView, statusLabels, statusOf, urgencyOf, validView,
  } from '../lib/assignmentView.js';
  import { courseTitle } from '../lib/moodleSemester.js';
  import { canRefresh } from '../lib/moodleRefresh.js';
  import { lastUpdatedLabel, refreshTimes } from '../lib/moodleAutoRefresh.js';
  import { moodleSync, refreshMoodle } from '../lib/moodleSync.svelte.js';

  let { filterable = false, onHiddenChange = () => {}, onOverridesChange = () => {} } = $props();
  const uid = session.user.uid;
  let now = $state(new Date());
  let snapshot = $state(loadMoodle(uid));

  let overrides = $state(portalData.resources.overrides?.data?.overrides ?? {});
  let overridesReady = $state(portalData.resources.overrides?.ready ?? false);
  let overridesBusy = $state(false);
  let overridesError = $state('');
  let editing = $state(null);
  const OVERRIDES_URL = '/api/moodle/preferences/overrides';

  async function refreshOverrides(force = false) {
    if (overridesBusy) return;
    const cached = portalData.resources.overrides;
    if (!force && cached?.ready) {
      overrides = cached.data.overrides;
      overridesReady = true;
      onOverridesChange(overrides);
      return;
    }
    overridesBusy = true;
    overridesError = '';
    try {
      const result = await loadPortalData(uid, 'overrides', OVERRIDES_URL, force);
      if (!mounted || session.user?.uid !== uid) return;
      if (!result) return;
      overrides = result.overrides;
      overridesReady = true;
      onOverridesChange(overrides);
    } catch {
      if (mounted) overridesError = 'לא ניתן לטעון את העריכות האישיות. נסו שוב.';
    } finally {
      overridesBusy = false;
    }
  }

  function savedOverride(id, fields) {
    const next = { ...overrides };
    if (Object.keys(fields).length) next[String(id)] = fields;
    else delete next[String(id)];
    overrides = next;
    savePortalData(uid, 'overrides', { overrides: next });
    onOverridesChange(next);
    editing = null;
  }

  async function resetOverride(assignment) {
    if (overridesBusy) return;
    overridesBusy = true;
    overridesError = '';
    try {
      const result = await apiPost(`${OVERRIDES_URL}/${assignment.id}/reset`, { course_id: assignment.courseId });
      if (!mounted || session.user?.uid !== uid) return;
      const latest = loadMoodle(uid) ?? snapshot;
      snapshot = { ...latest, assignments: latest.assignments.map(a => a.id === assignment.id ? result.assignment : a) };
      savedOverride(assignment.id, {});
      try { saveMoodle(uid, snapshot); }
      catch { overridesError = 'העריכה אופסה, אך לא ניתן לשמור את נתוני המקור בדפדפן.'; }
    } catch {
      if (mounted) overridesError = 'האיפוס נכשל. העריכה נשמרה. ודאו שהחיבור ל־Moodle פעיל ונסו שוב.';
    } finally {
      overridesBusy = false;
    }
  }

  function openEdit(assignment, event) {
    event.currentTarget.closest('details').open = false;
    editing = assignment;
  }

  // The screen always opens on the most urgent assignments, so an old filter cannot hide one.
  // The last choice is kept until the tab closes or the student logs out, one click away.
  const viewKey = `portlev:assignments-view:${uid}`;
  function savedView() {
    try { return validView(JSON.parse(sessionStorage.getItem(viewKey)), snapshot?.courses ?? []); } catch { return defaultView; }
  }
  let view = $state.raw(defaultView);
  let toggled = $state({}); // sections the student opened or closed by hand
  let canRestore = $state(!isDefaultView(savedView())); // until the student chooses something else

  // Hidden assignments are saved on the server (אוראל, #231). The browser copy is shown first,
  // so only a first visit has to wait for the server.
  let hiddenIds = $state.raw(portalData.resources.hidden?.data?.hidden_ids ?? loadHiddenIds(uid));
  let hiddenReady = $state(portalData.resources.hidden?.ready || hasHiddenCache(uid));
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
      if (!result) return;
      hiddenIds = result.hidden_ids;
      savePortalData(uid, 'hidden', { hidden_ids: hiddenIds });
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
  function refreshHidden(force = false) {
    const cached = portalData.resources.hidden;
    if (!force && cached?.ready) {
      hiddenIds = cached.data.hidden_ids;
      hiddenReady = true;
      cacheHiddenIds(uid, hiddenIds);
      onHiddenChange(hiddenIds);
      return;
    }
    return syncHidden(() => loadPortalData(uid, 'hidden', HIDDEN_URL, force), 'לטעון');
  }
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
    void refreshOverrides();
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
  let effectiveSnapshot = $derived(applyOverrides(snapshot, overrides));
  let all = $derived(effectiveSnapshot?.assignments ?? []);
  let shown = $derived(splitByHidden(all, hiddenIds).visible);
  let matching = $derived(filterAssignments(all, view, context));
  let split = $derived(splitByHidden(matching, hiddenIds));
  let visible = $derived(split.visible);
  let hidden = $derived(assignmentSections(split.hidden, { ...defaultView, sort: 'due' }, context)[0].items);
  let sections = $derived(assignmentSections(visible, view, context).filter(s => filterable || s.key === 'urgent'));
  let stats = $derived(assignmentStats(effectiveSnapshot, now, hiddenIds));

  // The time is kept outside Svelte, so read it again when a refresh ends and on every tick.
  let updated = $derived.by(() => {
    void moodleSync.busy;
    return lastUpdatedLabel(refreshTimes(uid).succeededAt, now);
  });
  let next = $derived(shown.filter(a => urgencyOf(a, isSubmitted(a), now) === 'later').sort((a, b) => a.due - b.due)[0]);

  const isOpen = (key, start) => toggled[key] ?? start;
  // Another sort or filter starts from its own default, without old open/closed choices.
  function changeView(next) {
    if (isDefaultView(next) && isDefaultView(view)) return; // nothing changed, keep the last choice
    view = next;
    toggled = {};
    canRestore = false;
    try { sessionStorage.setItem(viewKey, JSON.stringify(next)); } catch { /* the choice just won't be remembered */ }
  }
</script>

{#snippet card(a, isHidden = false)}
  {@const submitted = isSubmitted(a)}
  {@const status = statusOf(a, now)}
  {@const due = a.due ? new Date(a.due * 1000) : null}
  {@const label = submitted ? '' : dueLabel(a, now)}
  <article class="assignment-card">
    <div class="assignment-heading">
      <div class="card-top">
        <p class="course-name">{courseNames.get(String(a.courseId)) || 'קורס Moodle'}</p>
        <details class="assignment-menu" name="assignment-menu">
          <summary aria-label={`אפשרויות עבור ${a.name}`} title="אפשרויות מטלה">⋯</summary>
          <div class="menu-options">
            <button type="button" disabled={!overridesReady || overridesBusy} onclick={event => openEdit(a, event)}>עריכה</button>
            {#if overrides[String(a.id)]}
              <button type="button" disabled={overridesBusy} onclick={event => { event.currentTarget.closest('details').open = false; resetOverride(a); }}>איפוס לגרסת Moodle</button>
            {/if}
          </div>
        </details>
      </div>
      <h3><a href={a.url} target="_blank" rel="noopener noreferrer">{a.name}</a></h3>
    </div>
    {#if overrides[String(a.id)]}<span class="edited">נערכה אישית</span>{/if}
    <div class="assignment-details">
      {#if label}
        <span class="days {dueTone(a, now)}">{label}</span>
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
        {title}<span class="count">{items.length}</span>
      </button>
    </h3>
    {#if open}
      {#if key === 'past' && items.some(a => statusOf(a, now) === 'unknown')}<p class="quiet">על חלק מהמטלות Moodle לא מסר אם הוגשו. כדאי לפתוח אותן שם ולבדוק.</p>{/if}
      {#if key === 'hidden'}
        <button type="button" class="restore-all" disabled={hiddenBusy} onclick={() => restoreAll(items)}>החזרת כולן לרשימה</button>
      {/if}
      {#if items.length}
        <div class="assignment-grid">{#each items as a (a.id)}{@render card(a, key === 'hidden')}{/each}</div>
      {:else if key === 'urgent'}{@render nothingUrgent()}{/if}
    {/if}
  </section>
{/snippet}

{#if editing}
  <AssignmentEditor
    assignment={editing}
    original={snapshot.assignments.find(a => a.id === editing.id)}
    onSaved={savedOverride}
    onClose={() => { editing = null; }}
  />
{/if}

<section class="card imported">
  <h2>{filterable ? 'מטלות והגשות' : 'הכי דחופות לשבוע הקרוב'}</h2>
  {#if snapshot}
    {#if filterable}
      <p>{stats.urgent} דחופות · {stats.open} פתוחות בסך הכול</p>
    {/if}
    {#if updated}<p class="quiet">עודכן לאחרונה: {updated}</p>{/if}
    {#if hiddenError}<p role="alert">{hiddenError} <button type="button" class="retry" disabled={hiddenBusy} onclick={() => refreshHidden(true)}>נסה שוב</button></p>{/if}
    {#if overridesError}<p role="alert">{overridesError} <button type="button" class="retry" disabled={overridesBusy} onclick={() => refreshOverrides(true)}>נסה שוב</button></p>{/if}
    {#if overridesReady && overridesBusy}<p class="quiet" role="status">מעדכן עריכות אישיות…</p>{/if}
    {#if !overridesReady}
      <p role="status">{overridesBusy ? 'טוען עריכות אישיות…' : 'יש לטעון את העריכות האישיות כדי להציג את המטלות.'}</p>
    {:else if !hiddenReady && hiddenBusy}
      <p role="status">טוען העדפות הסתרה...</p>
    {:else if !all.length}
      <p class="quiet">אין מטלות בקורסים שיובאו.</p>
    {:else if filterable}
      <AssignmentFilters bind:view={() => view, changeView} {courses} onRestore={canRestore ? () => changeView(savedView()) : null} />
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
  .card-top { display: flex; align-items: start; gap: 6px; }
  .card-top .course-name { flex: 1; }
  .assignment-menu { position: relative; flex: none; }
  .assignment-menu summary { display: grid; place-items: center; width: 28px; height: 24px; cursor: pointer; border-radius: 6px; font-size: 22px; line-height: 1; color: var(--muted); list-style: none; }
  .assignment-menu summary::-webkit-details-marker { display: none; }
  .assignment-menu summary:hover { background: var(--green-tint); }
  .assignment-menu summary:focus-visible { outline: 3px solid #89b79d; }
  .menu-options { position: absolute; inset-inline-end: 0; top: 28px; z-index: 5; min-width: 170px; padding: 5px; border: 1px solid var(--line); border-radius: 10px; background: white; box-shadow: var(--shadow); }
  .menu-options button { display: block; width: 100%; text-align: start; padding: 8px 10px; border-radius: 6px; font-size: 13px; }
  .menu-options button:hover { background: var(--green-tint); }
  .edited { align-self: start; padding: 2px 7px; border-radius: 6px; color: var(--green); background: var(--green-tint); font-size: 11px; }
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
  .days.far { background: var(--green-soft); color: var(--green-dark); }
  .days.soon { background: #fbe4e4; color: var(--danger); }
  .group { display: grid; gap: 10px; padding-top: 10px; border-top: 1px solid var(--line); }
  .group-title button { display: flex; align-items: center; gap: 8px; width: 100%; padding: 6px 4px; border-radius: 8px; color: var(--ink); font-size: 16px; font-weight: 700; text-align: start; }
  .group-title button:hover { background: var(--green-tint); }
  .chevron { display: grid; transform: rotate(90deg); transition: transform .15s; }
  .chevron.open { transform: none; }
  .count { padding: 1px 9px; border-radius: 99px; background: var(--green-soft); color: var(--green-dark); font-size: 12px; }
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
