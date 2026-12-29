import { SCHEDULE_HOUR_HEIGHT } from './scheduleDates.js';

// Calendar dates and positions use Israel's local date and minute precision.
export function currentSunday(now = new Date()) {
  const parts = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Jerusalem', year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(now);
  const value = type => parts.find(part => part.type === type).value;
  const date = new Date(Date.UTC(Number(value('year')), Number(value('month')) - 1, Number(value('day'))));
  date.setUTCDate(date.getUTCDate() - date.getUTCDay());
  return date.toISOString().slice(0, 10);
}

export const minutes = time => Number(time.slice(0, 2)) * 60 + Number(time.slice(3, 5));
export const lessonDay = lesson => new Date(`${lesson.date}T12:00:00`).getDay();
export function blockPosition(lesson, hourHeight = SCHEDULE_HOUR_HEIGHT) {
  const start = minutes(lesson.start_time);
  return {
    hour: Math.floor(start / 60),
    top: start % 60 / 60 * hourHeight + 2,
    height: Math.max(2, (minutes(lesson.end_time) - start) / 60 * hourHeight - 4),
  };
}
