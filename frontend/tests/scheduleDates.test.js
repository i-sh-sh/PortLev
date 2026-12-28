import assert from 'node:assert/strict';
import test from 'node:test';
import { getCurrentWeekday, getInitialScheduleHour } from '../src/lib/scheduleDates.js';

test('weekdays are indexed from Sunday to Saturday', () => {
  for (let day = 0; day < 7; day++) {
    assert.equal(getCurrentWeekday(new Date(Date.UTC(2026, 11, 27 + day, 12))), day);
  }
});

test('the highlighted day uses Israel time even when UTC is still on Saturday', () => {
  assert.equal(getCurrentWeekday(new Date('2026-12-26T21:59:59Z')), 6);
  assert.equal(getCurrentWeekday(new Date('2026-12-26T22:00:00Z')), 0);
});

test('the day boundary respects daylight saving time in Israel', () => {
  assert.equal(getCurrentWeekday(new Date('2026-07-04T20:59:59Z')), 6);
  assert.equal(getCurrentWeekday(new Date('2026-07-04T21:00:00Z')), 0);
});

test('initial schedule scroll uses the earliest start time across the week, rounded down', () => {
  const lessons = [
    { date: '2026-12-27', start_time: '11:00' },
    { date: '2026-12-30', start_time: '08:30' },
    { date: '2026-12-31', start_time: '14:00' },
  ];
  assert.equal(getInitialScheduleHour(lessons), 8);
  assert.equal(getInitialScheduleHour([{ start_time: '10:00' }]), 10);
});

test('an empty week opens at 09:00 and the display cannot start before 06:00', () => {
  assert.equal(getInitialScheduleHour(), 9);
  assert.equal(getInitialScheduleHour([]), 9);
  assert.equal(getInitialScheduleHour([{ start_time: '05:30' }]), 6);
  assert.equal(getInitialScheduleHour([{ start_time: '23:00' }]), 23);
  assert.equal(getInitialScheduleHour([{ start_time: 'invalid' }]), 9);
});
