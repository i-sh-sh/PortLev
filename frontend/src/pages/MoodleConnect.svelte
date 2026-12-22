<script>
  import { onDestroy, onMount } from 'svelte';
  import MoodleDisconnect from '../components/MoodleDisconnect.svelte';
  import { apiPost } from '../lib/api.js';
  import { session, refreshMoodleStatus } from '../lib/session.svelte.js';
  import { loadMoodle, removeMoodle, saveMoodle } from '../lib/moodleData.js';
  import { moodleErrorMessage } from '../lib/moodleErrors.js';
  import { latestSemesterCourseIds } from '../lib/moodleSemester.js';
  import { openMoodleLogin, closeMoodleLogin } from '../lib/moodleLogin.js';
  import { takeMoodleToken } from '../lib/moodleHandoff.js';
  import { noteSuccess } from '../lib/moodleAutoRefresh.js';
  let snapshot = $state(loadMoodle(session.user.uid));
  let step = $state('summary');
  let token = $state('');
  let courses = $state([]);
  let selected = $state([]);
  let search = $state('');
  let busy = $state(false);
  let error = $state('');
  let controller;
  let visible = $derived(courses.filter(c => `${c.fullname} ${c.shortname}`.toLowerCase().includes(search.toLowerCase())));
  function cancel() {
    controller?.abort(); controller = null;
    token = ''; courses = []; selected = []; search = ''; busy = false; error = ''; step = 'summary';
    closeMoodleLogin();
  }
  onDestroy(cancel);
  // Keep the numbers here correct when the sidebar button refreshes the data (#222).
  onMount(() => {
    const update = () => snapshot = loadMoodle(session.user?.uid);
    window.addEventListener('moodle-changed', update);
    return () => window.removeEventListener('moodle-changed', update);
  });
  function openLogin() {
    openMoodleLogin();
  }
  async function run(value = token) {
    if (busy || !value.trim()) return;
    busy = true; error = '';
    const active = new AbortController(); controller = active;
    const uid = session.user.uid;
    try {
      const result = await apiPost('/api/moodle/courses', { token: value }, active.signal);
      if (active.signal.aborted || session.user?.uid !== uid) return;
      token = ''; courses = result;
      selected = latestSemesterCourseIds(result);
      closeMoodleLogin(); step = 'courses';
      void refreshMoodleStatus();
    } catch (e) {
      if (!active.signal.aborted && session.user?.uid === uid) {
        error = moodleErrorMessage(e);
      }
    } finally {
      if (controller === active) { busy = false; controller = null; }
    }
  }
  async function importSelected() {
    if (busy || selected.length < 1 || selected.length > 100) return;
    const active = new AbortController();
    controller = active;
    const uid = session.user.uid;
    busy = true;
    error = '';
    try {
      const result = await apiPost('/api/moodle/import', { course_ids: [...selected] }, active.signal);
      if (active.signal.aborted || session.user?.uid !== uid) return;
      try {
        saveMoodle(uid, result);
      } catch {
        error = 'לא ניתן לשמור את המטלות בדפדפן. בדקו את הגדרות האחסון ונסו שוב.';
        return;
      }
      snapshot = result;
      noteSuccess(uid); // a new import is already up to date (#223)
      window.location.hash = '#/assignments';
    } catch (e) {
      if (!active.signal.aborted && session.user?.uid === uid) {
        if (e.status === 400 || e.status === 409) step = 'login';
        error = moodleErrorMessage(e);
      }
    } finally {
      if (controller === active) { busy = false; controller = null; }
    }
  }
  function paste(event) {
    event.preventDefault(); const value = event.clipboardData.getData('text'); token = value; run(value);
  }
  function drop(event) {
    event.preventDefault(); if (busy) return;
    const value = event.dataTransfer.getData('text/uri-list').split('\n').find(s => s && !s.startsWith('#')) || event.dataTransfer.getData('text/plain');
    token = value; run(value);
  }
  // A link pasted in the login or register form (עמית): check it now and go to the course step.
  // On failure the login step stays open with the error, so the student can try again.
  const handedOver = takeMoodleToken();
  if (handedOver) { step = 'login'; run(handedOver); }
</script>

<section class="card box">
  <h1>חיבור ל-Moodle</h1>
  <p>חיבור ובחירת קורסים מהמרכז האקדמי לב. ההזדהות מתבצעת ב-Moodle; הסיסמה אינה מועברת ל-PortLev.</p>
  {#if snapshot}
    <p>נשמרו {snapshot.courses.length} קורסים ו־{snapshot.assignments.length} מטלות.</p>
    {#if snapshot.partial}<p role="status">הייבוא חלקי: Moodle החזיר אזהרות או שחסרים נתונים מחלק מהקורסים.</p>{/if}
  {/if}
  {#if step === 'summary'}
    <MoodleDisconnect bind:busy />
    <button class="btn-primary" disabled={busy} onclick={() => { step = 'login'; }}>{snapshot && session.moodle !== 'none' ? 'החלפת קורסים' : 'חיבור Moodle'}</button>
    {#if snapshot}<button disabled={busy} onclick={() => { removeMoodle(session.user.uid); snapshot = null; }}>הסרת הייבוא המקומי</button>{/if}
    <a href="#/dashboard">חזרה לאתר</a>
  {:else}
    {#if step === 'login'}
      <button class="btn-primary" disabled={busy} onclick={openLogin}>פתיחת ההזדהות ב-Moodle</button>
      <p>לאחר ההזדהות, גררו לכאן את הקישור לפתיחת Moodle Mobile או העתיקו והדביקו אותו. אין חזרה אוטומטית לאתר.</p>
      <form onsubmit={e => { e.preventDefault(); run(); }} ondragover={e => e.preventDefault()} ondrop={drop}>
        <label for="credential">קישור Moodle Mobile או טוקן גישה</label>
        <input id="credential" type="password" autocomplete="off" bind:value={token} onpaste={paste} disabled={busy} />
        <button class="btn-primary" disabled={busy || !token.trim()}>המשך</button>
      </form>
    {:else}
      <h2>בחירת קורסים</h2>
      <label for="search">חיפוש לפי שם קורס</label>
      <input id="search" type="search" bind:value={search} />
      <p>נבחרו {selected.length} מתוך {courses.length} קורסים (עד 100)</p>
      <div class="courses">
        {#each visible as course}
          <label><input type="checkbox" value={course.id} bind:group={selected} disabled={busy} />{course.fullname || course.shortname}</label>
        {:else}<p>{courses.length ? 'אין קורסים התואמים לחיפוש' : 'לא נמצאו קורסים בחשבון'}</p>{/each}
      </div>
      <button class="btn-primary" disabled={busy || selected.length < 1 || selected.length > 100} onclick={importSelected}>ייבוא</button>
    {/if}
    {#if busy}<p role="status">{step === 'courses' ? 'מייבא מטלות מהקורסים שנבחרו…' : 'בודק חיבור וטוען קורסים…'}</p>{/if}
    <button onclick={cancel}>ביטול וסגירה</button>
  {/if}
  {#if error}<p role="alert">{error}</p>{/if}
</section>

<style>
  .box { max-width: 720px; padding: 28px; display: grid; gap: 16px; }
  h1 { font-size: 24px; } p { color: var(--muted); }
  form { display: grid; gap: 12px; padding: 20px; border: 2px dashed var(--line); border-radius: 12px; }
  input:not([type=checkbox]) { width: 100%; padding: 12px; border: 1px solid var(--line); border-radius: 8px; }
  .courses { max-height: 360px; overflow: auto; display: grid; gap: 8px; }
  .courses label { display: flex; gap: 10px; padding: 10px; }
  button { padding: 10px; } button:disabled { opacity: .5; cursor: wait; }
  [role=alert] { color: var(--danger); }
</style>
