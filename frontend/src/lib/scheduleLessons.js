import { SCHEDULE_HOUR_HEIGHT, getScheduleEndHour } from './scheduleDates.js';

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

// Give every overlapping occurrence its own column within its calendar date.
// Touching lessons can reuse a column; independent groups regain the full width.
export function layoutLessons(lessons = []) {
  const byDate = new Map();
  for (const lesson of lessons) {
    if (!byDate.has(lesson.date)) byDate.set(lesson.date, []);
    byDate.get(lesson.date).push(lesson);
  }

  const placed = [];
  for (const date of [...byDate.keys()].sort()) {
    const ordered = byDate.get(date).toSorted((a, b) =>
      a.start_time.localeCompare(b.start_time) || a.end_time.localeCompare(b.end_time) || a.id.localeCompare(b.id));
    let group = [];
    let columnEnds = [];
    let groupEnd = -1;
    function finishGroup() {
      for (const item of group) placed.push({ ...item, columns: columnEnds.length });
      group = [];
      columnEnds = [];
      groupEnd = -1;
    }

    for (const lesson of ordered) {
      const start = minutes(lesson.start_time);
      const end = minutes(lesson.end_time);
      if (start >= groupEnd) finishGroup();
      let column = columnEnds.findIndex(until => until <= start);
      if (column === -1) column = columnEnds.length;
      columnEnds[column] = end;
      group.push({ lesson, position: blockPosition(lesson), column });
      groupEnd = Math.max(groupEnd, end);
    }
    finishGroup();
  }
  return placed.map(item => {
    const start = minutes(item.lesson.start_time);
    const horizontalOverlap = other => item.column / item.columns < (other.column + 1) / other.columns
      && other.column / other.columns < (item.column + 1) / item.columns;
    const nextStart = Math.min(getScheduleEndHour(lessons) * 60, ...placed
      .filter(other => other !== item && other.lesson.date === item.lesson.date
        && minutes(other.lesson.start_time) > start && horizontalOverlap(other))
      .map(other => minutes(other.lesson.start_time)));
    // Compact cards have similar sizes; never cover the next lesson's clickable card.
    const available = (nextStart - start) / 60 * SCHEDULE_HOUR_HEIGHT - 4;
    return { ...item, cardHeight: Math.max(0.5, Math.min(96, Math.max(80, item.position.height), available)) };
  });
}
