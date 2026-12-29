const weekdays = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

export const SCHEDULE_START_HOUR = 12;
export const SCHEDULE_END_HOUR = 22;
export const SCHEDULE_HOUR_HEIGHT = 80;

export function getInitialScheduleHour(lessons = []) {
  let earliest = SCHEDULE_START_HOUR;
  for (const lesson of lessons) {
    if (!/^([01]\d|2[0-3]):[0-5]\d$/.test(lesson.start_time)) continue;
    earliest = Math.min(earliest, Number(lesson.start_time.slice(0, 2)));
  }
  return earliest;
}

// Include the entire final lesson, rounding a partial hour up to the next row boundary.
export function getScheduleEndHour(lessons = []) {
  let latest = SCHEDULE_END_HOUR;
  for (const lesson of lessons) {
    if (!/^([01]\d|2[0-3]):[0-5]\d$/.test(lesson.end_time)) continue;
    const [hour, minute] = lesson.end_time.split(':').map(Number);
    latest = Math.max(latest, hour + (minute > 0 ? 1 : 0));
  }
  return latest;
}

// Return the weekday in Israel, with Sunday = 0 and Saturday = 6.
export function getCurrentWeekday(now = new Date()) {
  const weekday = new Intl.DateTimeFormat('en-US', {
    timeZone: 'Asia/Jerusalem',
    weekday: 'short',
  }).format(now);

  return weekdays.indexOf(weekday);
}
