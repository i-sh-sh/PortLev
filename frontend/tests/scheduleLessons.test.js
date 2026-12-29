import assert from 'node:assert/strict';
import test from 'node:test';
import { currentSunday, blockPosition, lessonDay } from '../src/lib/scheduleLessons.js';

test('week starts on Sunday using the calendar date in Israel', () => {
  assert.equal(currentSunday(new Date('2026-12-26T23:30:00Z')), '2026-12-27');
  assert.equal(currentSunday(new Date('2026-12-25T10:00:00Z')), '2026-12-20');
});
test('fractional hours have the correct grid position and duration', () => {
  const lesson = { date: '2026-12-27', start_time: '09:30', end_time: '11:15' };
  assert.equal(lessonDay(lesson), 0);
  assert.deepEqual(blockPosition(lesson), { hour: 9, top: 42, height: 136 });
  assert.equal(blockPosition({ start_time: '00:00', end_time: '00:01' }).height, 2);
});
