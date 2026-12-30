<!-- AB#103/104: weekly calendar and occurrence layout. Week navigation is a separate task. -->
<script>
  import { onMount } from 'svelte';
  import { courseTitle } from '../lib/moodleSemester.js';
  import ScheduleLessonContent from '../components/ScheduleLessonContent.svelte';
  import LessonEditor from '../components/LessonEditor.svelte';
  import { portalData, loadPortalData, loadPortalSchedule, scheduleKey } from '../lib/portalData.svelte.js';
  import { session } from '../lib/session.svelte.js';
  import { lessonDay, layoutLessons } from '../lib/scheduleLessons.js';
  import { getCurrentWeekday, getInitialScheduleHour, SCHEDULE_HOUR_HEIGHT, getScheduleEndHour } from '../lib/scheduleDates.js';

  let { lessons = null, weekStart = '' } = $props();

  const days = ['ראשון', 'שני', 'שלישי', 'רביעי', 'חמישי', 'שישי', 'שבת'];
  const uid = session.user.uid;
  let week = $derived(weekStart || portalData.week);
  let resource = $derived(portalData.resources[scheduleKey(week)]);
  let loaded = $derived(resource?.data?.lessons ?? null);
  let courses = $derived(portalData.resources.courses?.data?.courses ?? []);
  let busy = $derived(!resource?.ready && resource?.loading);
  let error = $derived(resource?.error ? 'לא ניתן לטעון את מערכת השעות. נסו שוב.' :
    portalData.resources.courses?.error ? 'לא ניתן לטעון את הקורסים. נסו שוב.' : '');
  let choosing = $state(false);
  let selectedDay = $state(null);
  let selectedHour = $state(12);
  let editingLesson = $state(null);
  let displayed = $derived(lessons ?? loaded ?? []);
  let placed = $derived(layoutLessons(displayed));
  let firstHour = $derived(getInitialScheduleHour(displayed));
  let lastHour = $derived(getScheduleEndHour(displayed));
  let hours = $derived(Array.from({ length: lastHour - firstHour + 1 }, (_, index) => firstHour + index));

  async function refresh(force = true) {
    try { await loadPortalSchedule(uid, week, force); } catch { /* shared resource exposes the error */ }
  }
  async function refreshCourses() {
    try { await loadPortalData(uid, 'courses', '/api/schedule/courses', true); } catch { /* retry remains available */ }
  }
  onMount(() => {
    void refresh(false);
  });
  function choose(day, hour = 12) {
    if (day === 6) return;
    selectedHour = hour;
    selectedDay = day;
    choosing = false;
  }
  async function added() {
    // Finish updating shared data before closing the modal and allowing navigation.
    await loadPortalSchedule(uid, week, true);
    selectedDay = null;
    editingLesson = null;
  }
  const today = getCurrentWeekday();
  let calendarScroll = $state();
  let positionedWeek;
  let positionedHour;

  $effect(() => {
    const calendar = calendarScroll;
    const week = weekStart;
    const weekLessons = lessons ?? loaded;
    const initialHour = getInitialScheduleHour(weekLessons ?? []);
    if (!calendar || (positionedWeek === week && positionedHour === initialHour)) return;
    const firstRow = calendar.querySelector('tbody tr');
    const initialRow = calendar.querySelector(`tbody tr[data-hour="${initialHour}"]`);
    calendar.scrollTop = initialRow.getBoundingClientRect().top - firstRow.getBoundingClientRect().top;
    positionedWeek = week;
    positionedHour = initialHour;
  });

  function formatHour(hour) {
    return `${String(hour % 24).padStart(2, '0')}:00`;
  }
</script>

<section class="schedule-page" aria-labelledby="schedule-title">
  <header class="schedule-heading">
    <h1 id="schedule-title">מערכת השעות שלי</h1>
    <p>השיעורים השבועיים שלך, במקום אחד.</p>
  </header>

  <div class="schedule-toolbar">
    {#if choosing}<span role="status">בחרו יום להוספת השיעור</span><button class="cancel-choice" onclick={() => { choosing = false; }}>ביטול</button>{/if}
    <button class="btn-primary add-lesson" disabled={busy || !courses.length} onclick={() => { choosing = !choosing; }}>+ הוספת שיעור</button>
  </div>
  {#if error}<p role="alert">{error} <button onclick={() => { refresh(); refreshCourses(); }}>נסה שוב</button></p>{/if}
  {#if !busy && !courses.length && !error}<p class="course-note">כדי להוסיף שיעור, <a href="#/moodle">בחרו וייבאו קורסים מ־Moodle</a>.</p>{/if}
  {#if busy}<p role="status">טוען מערכת שעות…</p>{/if}
  {#if !busy && !error && !displayed.length}<p class="empty-note">אין שיעורים במערכת לשבוע זה.</p>{/if}
  {#if selectedDay !== null}
    <LessonEditor day={selectedDay} dayName={days[selectedDay]} {courses} hour={selectedHour} onAdded={added} onClose={() => { selectedDay = null; }} />
  {/if}
  {#if editingLesson}
    <LessonEditor lesson={editingLesson} onAdded={added} onClose={() => { editingLesson = null; }} />
  {/if}
  <div class="card calendar">
    <!-- svelte-ignore a11y_no_noninteractive_tabindex (keyboard users must be able to focus and scroll the calendar) -->
    <div class="calendar-scroll" bind:this={calendarScroll} role="region" aria-label="לוח שבועי, ניתן לגלילה אנכית ואופקית" tabindex="0">
      <table style={`--hour-height: ${SCHEDULE_HOUR_HEIGHT}px`} class="week-grid" aria-label="מערכת שעות שבועית">
        <thead>
          <tr>
            <th scope="col" class="time-heading">שעה</th>
            {#each days as day, index (day)}
              <th scope="col" class:current-day={index === today} aria-current={index === today ? 'date' : undefined}>
                {#if choosing && index < 6}
                  <button class="choose-heading" onclick={() => choose(index)} aria-label={`הוספת שיעור ביום ${day}`}>{day}<span class="plus">+</span></button>
                {:else}
                  {day}
                  {#if index === today}<span class="today-label">היום</span>{/if}
                {/if}
              </th>
            {/each}
          </tr>
        </thead>
        <tbody>
          {#each hours.slice(0, -1) as hour (hour)}
            <tr data-hour={hour}>
              <th scope="row" class="hour-label" dir="ltr">{formatHour(hour)}</th>
              {#each days as day, index (day)}
                <td class:current-day={index === today}>
                  {#each placed.filter(item => lessonDay(item.lesson) === index && item.position.hour === hour) as { lesson, position, column, columns, cardHeight } (`${lesson.id}:${lesson.date}`)}
                    <span class="lesson-span" aria-hidden="true" style:top={`${position.top}px`} style:height={`${position.height}px`} style:inset-inline-start={`calc(100% * ${column} / ${columns} + 4px)`}></span>
                    <button type="button" class="lesson-block" onclick={() => { editingLesson = lesson; }} aria-label={`עריכת ${courseTitle({ fullname: lesson.course_name })}, ${lesson.start_time}–${lesson.end_time}`} style:top={`${position.top}px`} style:height={`${cardHeight}px`} style:inset-inline-start={`calc(100% * ${column} / ${columns} + 4px)`} style:width={`calc(100% / ${columns} - 8px)`} style:background={/^#[0-9a-f]{6}$/i.test(lesson.color ?? '') ? lesson.color : '#E4EDF9'} title={`לחצו לעריכה · ${courseTitle({ fullname: lesson.course_name })} · ${lesson.start_time}–${lesson.end_time}${lesson.room ? ` · בניין: ${lesson.room}` : ''}`}>
                      <ScheduleLessonContent name={courseTitle({ fullname: lesson.course_name })} room={lesson.room} kind={lesson.lesson_type} startTime={lesson.start_time} endTime={lesson.end_time} />
                    </button>
                  {/each}
                  {#if choosing && index < 6}<button class="day-target" aria-label={`בחירת יום ${day}, שעה ${formatHour(hour)}`} onclick={() => choose(index, hour)}></button>{/if}
                </td>
              {/each}
            </tr>
          {/each}
        </tbody>
        <tfoot>
          <tr>
            <th scope="row" class="hour-label" dir="ltr">{formatHour(hours.at(-1))}</th>
            <td colspan="7"></td>
          </tr>
        </tfoot>
      </table>
    </div>
  </div>
</section>

<style>
  .schedule-page { min-width: 0; }
  .schedule-heading { margin-bottom: 20px; }
  .schedule-heading h1 { font-size: 26px; font-weight: 800; color: var(--ink); }
  .schedule-heading p { margin-top: 4px; color: var(--muted); font-size: 14px; }

  .schedule-toolbar { display: flex; justify-content: flex-end; align-items: center; gap: 12px; margin-bottom: 12px; color: var(--muted); font-size: 14px; }
  .add-lesson { min-height: 38px; padding: 8px 16px; font-size: 14px; }
  .cancel-choice { text-decoration: underline; }
  [role=alert] { color: var(--danger); margin-bottom: 10px; }
  [role=alert] button, .course-note a { text-decoration: underline; }
  .course-note { font-size: 14px; color: var(--muted); margin-bottom: 12px; }
  .empty-note { color: var(--muted); margin-bottom: 12px; }
  .choose-heading { display: flex; align-items: center; justify-content: center; gap: 8px; width: 100%; height: 100%; background: #204d3e18; color: var(--green); }
  .plus { display: grid; place-items: center; width: 24px; height: 24px; border-radius: 50%; background: white; font-size: 20px; box-shadow: 0 2px 8px #204d3e20; }
  .day-target { position: absolute; inset: 0; z-index: 4; width: 100%; height: 100%; background: #203b3026; transition: background .15s; }
  .day-target:hover { background: #204d3e44; box-shadow: inset 0 0 0 2px #204d3e66; }
  .lesson-block { position: absolute; z-index: 2; border-radius: 8px; border-inline-start: 3px solid #204d3e33; overflow: hidden; color: var(--ink); box-shadow: 0 2px 4px #203b300a; }
  .lesson-block { padding: 0; text-align: start; cursor: pointer; }
  .lesson-span { position: absolute; width: 3px; border-radius: 3px; background: #204d3e38; pointer-events: none; z-index: 1; }
  .lesson-block:hover { filter: brightness(.97); box-shadow: 0 3px 9px #203b3022; }
  .lesson-block:focus-visible { outline: 3px solid var(--green); outline-offset: -3px; }
  .calendar { overflow: hidden; min-width: 0; }
  .calendar-scroll {
    overflow: auto;
    max-width: 100%;
    max-height: clamp(320px, calc(100dvh - 225px), 650px);
  }
  .calendar-scroll:focus-visible { outline: 3px solid #89b79d; outline-offset: -3px; }

  .week-grid {
    width: 100%;
    min-width: 760px;
    table-layout: fixed;
    border-collapse: separate;
    border-spacing: 0;
    direction: rtl;
  }
  th, td { border-inline-end: 1px solid var(--line); }
  tr > :last-child { border-inline-end: 0; }
  thead th {
    position: sticky;
    top: 0;
    z-index: 5;
    height: 58px;
    font-size: 14px;
    font-weight: 700;
    color: var(--ink);
    background: #f8faf6;
    border-bottom: 1px solid var(--line);
    text-align: center;
  }
  .time-heading, .hour-label { width: 66px; }
  tbody td { position: relative; padding: 0; }
  tbody td, tbody th {
    height: var(--hour-height);
    border-bottom: 1px solid var(--line);
    vertical-align: top;
  }
  .hour-label { padding: 4px 6px; color: var(--muted); font-size: 12px; font-weight: 500; text-align: center; font-variant-numeric: tabular-nums; }
  tbody .current-day { background: #f4f8f2; }
  thead .current-day { background: var(--green-soft); color: var(--green); }
  .today-label { display: block; color: var(--green); font-size: 11px; font-weight: 500; }
  tfoot th, tfoot td { height: 26px; }
</style>
