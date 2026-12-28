const weekdays = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

export const SCHEDULE_START_HOUR = 6;
export const SCHEDULE_END_HOUR = 24;
const DEFAULT_START_HOUR = 9;

export function getInitialScheduleHour(lessons = []) {
  let earliest = SCHEDULE_END_HOUR;
  for (const lesson of lessons) {
    if (!/^([01]\d|2[0-3]):[0-5]\d$/.test(lesson.start_time)) continue;
    earliest = Math.min(earliest, Number(lesson.start_time.slice(0, 2)));
  }
  return earliest === SCHEDULE_END_HOUR ? DEFAULT_START_HOUR : Math.max(SCHEDULE_START_HOUR, earliest);
}

// Return the weekday in Israel, with Sunday = 0 and Saturday = 6.
export function getCurrentWeekday(now = new Date()) {
  const weekday = new Intl.DateTimeFormat('en-US', {
    timeZone: 'Asia/Jerusalem',
    weekday: 'short',
  }).format(now);

  return weekdays.indexOf(weekday);
}
