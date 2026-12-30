import assert from 'node:assert/strict';
import test from 'node:test';
import { currentSunday, blockPosition, lessonDay, layoutLessons } from '../src/lib/scheduleLessons.js';

test('week starts on Sunday using the calendar date in Israel', () => {
  assert.equal(currentSunday(new Date('2026-12-26T23:30:00Z')), '2026-12-27');
  assert.equal(currentSunday(new Date('2026-12-25T10:00:00Z')), '2026-12-20');
});
test('fractional hours have the correct grid position and duration', () => {
  const lesson = { date: '2026-12-27', start_time: '09:30', end_time: '11:15' };
  assert.equal(lessonDay(lesson), 0);
  assert.deepEqual(blockPosition(lesson), { hour: 9, top: 34, height: 108 });
  assert.equal(blockPosition({ start_time: '00:00', end_time: '00:01' }).height, 2);
});

const lesson = (id, start_time, end_time, date = '2026-12-27') => ({ id, date, start_time, end_time });

test('independent and adjacent lessons use the full width without mutating their data', () => {
  const input = Object.freeze([
    Object.freeze(lesson('later', '11:15', '12:00')),
    Object.freeze(lesson('early', '09:30', '11:15')),
  ]);
  const result = layoutLessons(input);
  assert.deepEqual(result.map(item => [item.lesson.id, item.column, item.columns]), [
    ['early', 0, 1], ['later', 0, 1],
  ]);
  assert.equal(result[0].lesson, input[1]);
  assert.deepEqual(result[0].position, blockPosition(input[1]));
  assert.deepEqual(input.map(item => item.id), ['later', 'early']);
  assert.deepEqual(layoutLessons(), []);
});

test('partial overlaps across different hour rows receive different columns', () => {
  const result = layoutLessons([lesson('a', '09:30', '11:15'), lesson('b', '10:00', '12:00')]);
  assert.deepEqual(result.map(item => [item.column, item.columns, item.position.hour]), [
    [0, 2, 9], [1, 2, 10],
  ]);
});

test('three simultaneous lessons, including identical times, stay separately accessible', () => {
  const result = layoutLessons([
    lesson('z', '09:00', '12:00'), lesson('b', '09:00', '12:00'), lesson('nested', '10:00', '11:00'),
  ]);
  assert.deepEqual(result.map(item => [item.lesson.id, item.column, item.columns]), [
    ['b', 0, 3], ['z', 1, 3], ['nested', 2, 3],
  ]);
});

test('a chain of overlaps reuses columns and the following group regains full width', () => {
  const result = layoutLessons([
    lesson('a', '09:00', '10:00'), lesson('b', '09:30', '11:00'),
    lesson('c', '10:00', '10:30'), lesson('d', '11:00', '12:00'),
  ]);
  assert.deepEqual(result.map(item => [item.lesson.id, item.column, item.columns]), [
    ['a', 0, 2], ['b', 1, 2], ['c', 0, 2], ['d', 0, 1],
  ]);
});

test('dates and separate occurrences of the same series are laid out independently', () => {
  const result = layoutLessons([
    lesson('series', '09:00', '11:00', '2027-01-03'),
    lesson('other', '10:00', '12:00'), lesson('series', '09:00', '11:00'),
  ]);
  assert.deepEqual(result.map(item => [item.lesson.id, item.lesson.date, item.columns]), [
    ['series', '2026-12-27', 2], ['other', '2026-12-27', 2], ['series', '2027-01-03', 1],
  ]);
});

test('generated schedules never put simultaneous lessons in the same visual column', () => {
  let seed = 104;
  const next = max => ((seed = (seed * 1664525 + 1013904223) >>> 0) % max);
  const clock = value => `${String(Math.floor(value / 60)).padStart(2, '0')}:${String(value % 60).padStart(2, '0')}`;
  for (let run = 0; run < 80; run++) {
    const input = Array.from({ length: 30 }, (_, index) => {
      const start = 6 * 60 + next(16 * 60);
      return lesson(String(index), clock(start), clock(Math.min(1439, start + 1 + next(120))),
        `2026-12-${27 + next(3)}`);
    });
    const result = layoutLessons(input);
    assert.equal(result.length, input.length);
    for (const [index, a] of result.entries()) {
      assert.ok(a.column >= 0 && a.column < a.columns);
      for (const b of result.slice(index + 1)) {
        if (a.lesson.date === b.lesson.date && a.lesson.start_time < b.lesson.end_time && b.lesson.start_time < a.lesson.end_time) {
          assert.notEqual(a.column, b.column);
          assert.equal(a.columns, b.columns);
        }
      }
    }
  }
});

test('cards stay compact and similar while the duration marker preserves real time', () => {
  const result = layoutLessons([lesson('short', '13:45', '14:30'), lesson('long', '16:30', '19:45')]);
  assert.equal(result[0].cardHeight, 80);
  assert.equal(result[1].cardHeight, 96);
  assert.ok(result[1].position.height > result[1].cardHeight * 2);
});

test('a compact card never covers a following card, even at a column group boundary', () => {
  const result = layoutLessons([lesson('short', '09:00', '09:15'), lesson('next', '09:20', '10:30'),
    lesson('other', '09:20', '10:00')]);
  assert.ok(result[0].cardHeight <= 20 / 60 * 64 - 4);
  const late = layoutLessons([lesson('late', '23:55', '23:59')])[0];
  assert.ok(late.cardHeight <= 5 / 60 * 64 - 4);
});
