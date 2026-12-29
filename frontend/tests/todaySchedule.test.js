import assert from 'node:assert/strict';
import test from 'node:test';
import { israelTodayIso, lessonsForToday } from '../src/lib/todaySchedule.js';

test('israelTodayIso respects Asia/Jerusalem midnight rollover from UTC', () => {
  // 2026-12-28 22:30 UTC is already 2026-12-29 00:30 in Israel (UTC+2).
  assert.equal(israelTodayIso(new Date('2026-12-28T22:30:00Z')), '2026-12-29');
});

test('lessonsForToday filters by Israel date, sorts chronologically and cleans titles', () => {
  const now = new Date('2026-12-29T10:00:00Z');
  const week = [
    { id: '2', course_name: '151111.2.5787 - מערכות הפעלה', date: '2026-12-29', start_time: '14:00', end_time: '16:00', room: 'חדר 305' },
    { id: '1', course_name: '150101.2.5787 - אוטומטים', date: '2026-12-29', start_time: '09:00', end_time: '11:00', room: null },
    { id: '3', course_name: 'מבני נתונים', date: '2026-12-30', start_time: '10:00', end_time: '12:00', room: '102' },
  ];

  const today = lessonsForToday(week, now);
  assert.deepEqual(today.map(l => l.id), ['1', '2']);
  assert.equal(today[0].title, 'אוטומטים');
  assert.equal(today[0].roomDisplay, 'מיקום לא ידוע');
  assert.equal(today[1].title, 'מערכות הפעלה');
  assert.equal(today[1].roomDisplay, 'חדר 305');
});
