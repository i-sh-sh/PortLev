<script>
  import { onMount } from 'svelte';
  import { apiPost } from '../lib/api.js';
  import { session } from '../lib/session.svelte.js';

  let { day, dayName, courses, hour = 12, onAdded, onClose } = $props();
  const uid = session.user.uid;
  let courseId = $state('');
  let start = $state('12:00');
  let end = $state('13:00');
  let kind = $state('lecture');
  let room = $state('');
  let busy = $state(false);
  let error = $state('');
  let dialog;
  let requestId = crypto.randomUUID();
  let lastPayload = '';
  let active = true;
  onMount(() => {
    start = `${String(hour).padStart(2, '0')}:00`;
    end = hour === 23 ? '23:59' : `${String(hour + 1).padStart(2, '0')}:00`;
    courseId = courses[0] ? String(courses[0].id) : '';
    dialog.showModal();
    return () => { active = false; };
  });
  async function save(event) {
    event.preventDefault();
    if (busy) return;
    if (start >= end) { error = 'שעת הסיום צריכה להיות אחרי שעת ההתחלה.'; return; }
    const lesson = { course_id: Number(courseId), weekday: day, start_time: start, end_time: end, lesson_type: kind, room: room.trim() };
    const payload = JSON.stringify(lesson);
    if (lastPayload && payload !== lastPayload) requestId = crypto.randomUUID();
    lastPayload = payload;
    busy = true;
    error = '';
    try {
      await apiPost('/api/schedule/lessons', { request_id: requestId, lessons: [lesson] });
      if (active && session.user?.uid === uid) onAdded();
    } catch (e) {
      if (active) error = [409, 422].includes(e.status) ? e.message : 'לא ניתן לשמור את השיעור. נסו שוב.';
    } finally { busy = false; }
  }
</script>

<dialog bind:this={dialog} aria-labelledby="lesson-title" oncancel={e => { if (busy) e.preventDefault(); else onClose(); }}>
  <form onsubmit={save}>
    <div class="modal-heading"><h2 id="lesson-title">שיעור חדש ביום {dayName}</h2><button type="button" class="close" aria-label="סגירה" disabled={busy} onclick={onClose}>×</button></div>
    <p>השיעור יופיע בכל שבוע ביום {dayName}.</p>
    <label>קורס<select bind:value={courseId} required disabled={busy}><option value="" disabled>בחירת קורס</option>{#each courses as course}<option value={String(course.id)}>{course.fullname}</option>{/each}</select></label>
    <div class="times"><label>משעה<input type="time" step="60" bind:value={start} required disabled={busy} /></label><label>עד שעה<input type="time" step="60" bind:value={end} required disabled={busy} /></label></div>
    <label>סוג שיעור<select bind:value={kind} disabled={busy}><option value="lecture">הרצאה</option><option value="practice">תרגול</option></select></label>
    <label>בניין וחדר<input bind:value={room} maxlength="120" placeholder="למשל: ישראל 304" required disabled={busy} /></label>
    {#if error}<p role="alert">{error}</p>{/if}
    <div class="actions"><button class="btn-primary" disabled={busy || !courseId || !room.trim()}>{busy ? 'מוסיף שיעור…' : 'הוסף שיעור'}</button><button type="button" onclick={onClose} disabled={busy}>ביטול</button></div>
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
  [role=alert] { color: var(--danger); }
</style>
