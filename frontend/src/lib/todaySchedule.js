// Pure helpers for filtering today's schedule lessons on the Dashboard (Asia/Jerusalem).
import { courseTitle } from './moodleSemester.js';

export function israelTodayIso(now = new Date()) {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Jerusalem',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).formatToParts(now);
  const value = type => parts.find(part => part.type === type).value;
  return `${value('year')}-${value('month')}-${value('day')}`;
}

export function lessonsForToday(lessons = [], now = new Date()) {
  if (!Array.isArray(lessons)) return [];
  const todayIso = israelTodayIso(now);
  return lessons
    .filter(lesson => lesson && lesson.date === todayIso)
    .map(lesson => ({
      ...lesson,
      title: courseTitle({ fullname: lesson.course_name || '' }),
      roomDisplay: lesson.room ? lesson.room : 'מיקום לא ידוע',
    }))
    .sort((a, b) => (a.start_time || '').localeCompare(b.start_time || ''));
}
