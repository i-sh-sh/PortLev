import assert from 'node:assert/strict';
import test from 'node:test';
import { assignmentsInRange } from '../src/lib/assignmentDates.js';

test('date filters include today from midnight and exclude the next boundary', () => {
  const now = new Date(2026, 11, 31, 15);
  const due = (day, hour = 0) => new Date(2026, 11, day, hour).getTime() / 1000;
  const list = [null, due(30, 23), due(31), due(31, 9), due(32), due(33), due(38), due(45)]
    .map((due, id) => ({ id, due }));
  for (const [days, expected] of [[1, [2, 3]], [2, [2, 3, 4]], [7, [2, 3, 4, 5]], [14, [2, 3, 4, 5, 6]]]) {
    assert.deepEqual(assignmentsInRange(list, days, now).map(a => a.id), expected);
  }
});
