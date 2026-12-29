<!-- AB#103: weekly calendar layout. Lesson rendering and week navigation are separate tasks. -->
<script>
  import { getCurrentWeekday, getInitialScheduleHour, SCHEDULE_START_HOUR, SCHEDULE_END_HOUR } from '../lib/scheduleDates.js';

  let { lessons = null, weekStart = '' } = $props();

  const days = ['ראשון', 'שני', 'שלישי', 'רביעי', 'חמישי', 'שישי', 'שבת'];
  const hours = Array.from({ length: SCHEDULE_END_HOUR - SCHEDULE_START_HOUR + 1 }, (_, index) => SCHEDULE_START_HOUR + index);
  const today = getCurrentWeekday();
  let calendarScroll = $state();
  let positionedWeek;
  let positionedWithData = false;

  $effect(() => {
    const calendar = calendarScroll;
    const week = weekStart;
    const weekLessons = lessons;
    if (!calendar || (positionedWeek === week && (positionedWithData || weekLessons === null))) return;

    const initialHour = getInitialScheduleHour(weekLessons ?? []);
    const firstRow = calendar.querySelector('tbody tr');
    const initialRow = calendar.querySelector(`tbody tr[data-hour="${initialHour}"]`);
    calendar.scrollTop = initialRow.getBoundingClientRect().top - firstRow.getBoundingClientRect().top;
    positionedWeek = week;
    positionedWithData = weekLessons !== null;
  });

  function formatHour(hour) {
    return `${String(hour % 24).padStart(2, '0')}:00`;
  }
</script>

<section class="schedule-page" aria-labelledby="schedule-title">
  <header class="schedule-heading">
    <h1 id="schedule-title">מערכת השעות שלי</h1>
    <p>השיעורים יוצגו כאן לאחר חיבור מערכת השעות.</p>
  </header>

  <div class="card calendar">
    <div class="calendar-scroll" bind:this={calendarScroll} role="region" aria-label="לוח שבועי, ניתן לגלילה אנכית ואופקית" tabindex="0">
      <table class="week-grid" aria-label="מערכת שעות שבועית">
        <thead>
          <tr>
            <th scope="col" class="time-heading">שעה</th>
            {#each days as day, index (day)}
              <th scope="col" class:current-day={index === today} aria-current={index === today ? 'date' : undefined}>
                {day}
                {#if index === today}<span class="today-label">היום</span>{/if}
              </th>
            {/each}
          </tr>
        </thead>
        <tbody>
          {#each hours.slice(0, -1) as hour (hour)}
            <tr data-hour={hour}>
              <th scope="row" class="hour-label" dir="ltr">{formatHour(hour)}</th>
              {#each days as day, index (day)}
                <td class:current-day={index === today}></td>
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

  .calendar { overflow: hidden; min-width: 0; }
  .calendar-scroll {
    overflow: auto;
    max-width: 100%;
    max-height: clamp(320px, calc(100dvh - 225px), 650px);
  }
  .calendar-scroll:focus-visible { outline: 3px solid #89b79d; outline-offset: -3px; }

  .week-grid {
    --hour-height: 44px;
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
    z-index: 1;
    height: 58px;
    font-size: 14px;
    font-weight: 700;
    color: var(--ink);
    background: #f8faf6;
    border-bottom: 1px solid var(--line);
    text-align: center;
  }
  .time-heading, .hour-label { width: 66px; }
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
