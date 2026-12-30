<script>
  import { onMount } from 'svelte';
  import { apiPost, apiPatch, apiDelete } from '../lib/api.js';
  import { courseTitle } from '../lib/moodleSemester.js';
  import { editableValues, lessonChanges } from '../lib/scheduleEditing.js';
  import { remainingConflicts } from '../lib/scheduleConflicts.js';
  import { session } from '../lib/session.svelte.js';

  let { day, dayName, courses = [], hour = 12, lesson = null, onAdded, onClose } = $props();
  const uid = session.user.uid;
  let courseName = $state('');
  let original = $state(null);
  let courseId = $state('');
  let start = $state('12:00');
  let end = $state('13:00');
  let kind = $state('lecture');
  let room = $state('');
  let busy = $state(false);
  let confirmingDelete = $state(false);
  let error = $state('');
  let conflicts = $state([]);
  let visibleConflicts = $derived(remainingConflicts(conflicts, start, end));
  let invalidTime = $derived(start >= end || visibleConflicts.length > 0);
  function timesChanged() {
    // Re-evaluate the known conflicts immediately. Saving always checks the server again.
    if (conflicts.length) error = '';
  }
  let dialog;
  let requestId = crypto.randomUUID();
  let lastPayload = '';
  let active = true;
  function loadEditValues() {
    original = editableValues(lesson);
    courseName = original.course_name;
    start = original.start_time;
    end = original.end_time;
    room = original.room;
    error = '';
    conflicts = [];
  }
  onMount(() => {
    if (lesson) loadEditValues();
    else {
      start = `${String(hour).padStart(2, '0')}:00`;
      end = hour === 23 ? '23:59' : `${String(hour + 1).padStart(2, '0')}:00`;
      courseId = courses[0] ? String(courses[0].id) : '';
    }
    dialog.showModal();
    return () => { active = false; };
  });
  async function save(event) {
    event.preventDefault();
    if (busy || confirmingDelete) return;
    if (start >= end) { error = 'שעת הסיום צריכה להיות אחרי שעת ההתחלה.'; return; }
    const changes = lesson ? lessonChanges(original, { course_name: courseName, start_time: start, end_time: end, room }) : null;
    if (changes && !Object.keys(changes).length) { onClose(); return; }
    const newLesson = { course_id: Number(courseId), weekday: day, start_time: start, end_time: end, lesson_type: kind, room: room.trim() };
    const payload = JSON.stringify(newLesson);
    if (lastPayload && payload !== lastPayload) requestId = crypto.randomUUID();
    lastPayload = payload;
    busy = true;
    error = '';
    conflicts = [];
    let saved = false;
    try {
      if (lesson) {
        await apiPatch(`/api/schedule/lessons/${encodeURIComponent(lesson.id)}?scope=series`, changes);
      } else await apiPost('/api/schedule/lessons', { request_id: requestId, lessons: [newLesson] });
      saved = true;
      if (active && session.user?.uid === uid) await onAdded();
    } catch (e) {
      if (active) {
        if (saved) error = 'השיעור נשמר, אך טעינת המערכת המעודכנת נכשלה. נסו שוב.';
        else if (e.code === 'schedule_conflict' && e.conflicts?.length) conflicts = e.conflicts;
        else error = [404, 409, 422].includes(e.status) ? e.message : 'לא ניתן לשמור את השיעור. נסו שוב.';
      }
    } finally { busy = false; }
  }
  async function removeLesson() {
    if (busy || !lesson || !confirmingDelete) return;
    busy = true;
    error = '';
    let removed = false;
    try {
      await apiDelete(`/api/schedule/lessons/${encodeURIComponent(lesson.id)}?scope=series`);
      removed = true;
      if (active && session.user?.uid === uid) await onAdded();
    } catch (e) {
      if (active) error = removed ? 'השיעור נמחק, אך טעינת המערכת המעודכנת נכשלה. נסו שוב.'
        : e.status === 404 ? e.message : 'לא ניתן למחוק את השיעור. נסו שוב.';
    } finally { busy = false; }
  }
</script>

<dialog bind:this={dialog} aria-labelledby="lesson-title" aria-describedby={confirmingDelete ? 'lesson-delete-description' : undefined} oncancel={e => { if (busy) e.preventDefault(); else onClose(); }}>
  <form onsubmit={save}>
    <div class="modal-heading"><h2 id="lesson-title">{confirmingDelete ? 'מחיקת שיעור?' : lesson ? 'עריכת שיעור' : `שיעור חדש ביום ${dayName}`}</h2><button type="button" class="close" aria-label="סגירה" disabled={busy} onclick={onClose}>×</button></div>
    {#if confirmingDelete}
      <div class="delete-confirmation">
        <strong>{courseTitle({ fullname: lesson.course_name })}</strong>
        <p id="lesson-delete-description">השיעור יוסר מהמערכת הקבועה שלך. שיעורים אחרים של אותו קורס יישארו במערכת.</p>
      </div>
      <div class="actions"><button type="button" class="confirm-delete" disabled={busy} onclick={removeLesson}>{busy ? 'מוחק…' : 'כן, למחוק את השיעור'}</button><button type="button" disabled={busy} onclick={() => { confirmingDelete = false; error = ''; }}>חזרה לעריכה</button></div>
    {:else}
    {#if lesson}
      <label>שם הקורס<input bind:value={courseName} maxlength="500" required disabled={busy} /></label>
    {:else}
      <p>השיעור יופיע בכל שבוע ביום {dayName}.</p>
      <label>קורס<select bind:value={courseId} required disabled={busy}><option value="" disabled>בחירת קורס</option>{#each courses as course}<option value={String(course.id)}>{course.fullname}</option>{/each}</select></label>
    {/if}
    <div class="times"><label>משעה<input type="time" step="60" bind:value={start} oninput={timesChanged} aria-invalid={invalidTime} aria-describedby={visibleConflicts.length ? 'lesson-conflicts' : undefined} required disabled={busy} /></label><label>עד שעה<input type="time" step="60" bind:value={end} oninput={timesChanged} aria-invalid={invalidTime} aria-describedby={visibleConflicts.length ? 'lesson-conflicts' : undefined} required disabled={busy} /></label></div>
    {#if !lesson}<label>סוג שיעור<select bind:value={kind} disabled={busy}><option value="lecture">הרצאה</option><option value="practice">תרגול</option></select></label>{/if}
    <label>בניין וחדר<input bind:value={room} maxlength="120" placeholder="למשל: ישראל 304" required={!lesson} disabled={busy} /></label>
    {#if visibleConflicts.length}
      <div class="conflict-panel" id="lesson-conflicts" role="alert">
        <strong>השיעור חופף לשיעורים הבאים</strong>
        <ul>{#each visibleConflicts as conflict (`${conflict.id}:${conflict.date}`)}
          <li>{conflict.course_name} · {conflict.date.split('-').reverse().join('.')} · <bdi>{conflict.start_time}–{conflict.end_time}</bdi></li>
        {/each}</ul>
        <span>בחרו שעות אחרות ונסו לשמור שוב.</span>
      </div>
    {/if}
    <div class="actions"><button class="btn-primary" disabled={busy || (lesson ? !courseName.trim() : !courseId || !room.trim())}>{busy ? 'שומר…' : lesson ? 'שמירת שינויים' : 'הוסף שיעור'}</button><button type="button" onclick={onClose} disabled={busy}>ביטול</button></div>
    {#if lesson}<div class="delete-section"><button type="button" class="delete-lesson" disabled={busy} onclick={() => { confirmingDelete = true; error = ''; }}>מחיקת שיעור</button></div>{/if}
    {/if}
    {#if error}<p role="alert">{error}</p>{/if}
  </form>
</dialog>
<style>
  dialog { width: min(440px, calc(100% - 32px)); padding: 24px; border: 1px solid var(--line); border-radius: 18px; color: var(--ink); box-shadow: var(--shadow); }
  dialog::backdrop { background: #10251c66; backdrop-filter: blur(2px); }
  form { display: grid; gap: 15px; }
  .modal-heading { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
  h2 { font-size: 20px; } p { font-size: 13px; color: var(--muted); }
  .close { font-size: 24px; color: var(--muted); }
  label { display: grid; gap: 6px; font-size: 13px; font-weight: 600; min-width: 0; }
  input, select { width: 100%; padding: 10px; border: 1px solid var(--line); border-radius: 9px; background: white; color: var(--ink); font: inherit; }
  input[type=time] { direction: ltr; }
  .times { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
  .actions { display: flex; align-items: center; gap: 16px; }
  .actions .btn-primary { padding: 10px 20px; }
  .delete-section { border-top: 1px solid var(--line); padding-top: 12px; }
  .delete-lesson { color: var(--danger); font-size: 13px; padding: 4px 0; }
  .delete-lesson:hover { text-decoration: underline; }
  .delete-confirmation { display: grid; gap: 8px; padding: 14px; background: #fff5f3; border-radius: 10px; }
  .delete-confirmation p { line-height: 1.6; }
  .confirm-delete { padding: 10px 14px; border-radius: 9px; background: var(--danger); color: white; font-size: 13px; }
  input[aria-invalid="true"] { border-color: var(--danger); }
  .conflict-panel { padding: 12px; border: 1px solid #efc4c4; border-radius: 10px; background: #fff5f3; font-size: 13px; }
  .conflict-panel ul { margin: 8px 0; padding-inline-start: 20px; }
  .conflict-panel span { font-size: 12px; }
  [role=alert] { color: var(--danger); }
</style>
