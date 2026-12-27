import assert from 'node:assert/strict';
import test from 'node:test';
import { getCurrentWeekday } from '../src/lib/scheduleDates.js';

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
