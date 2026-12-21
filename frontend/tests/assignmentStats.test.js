import assert from 'node:assert/strict';
import test from 'node:test';
import { assignmentStats } from '../src/lib/assignmentStats.js';

const now = new Date(2026, 11, 21, 12);
const due = day => new Date(2026, 11, day, 23, 59).getTime() / 1000;

function snapshot() {
  return {
    assignments: [
      { id: 1, due: due(22), status: 'new' },
      { id: 2, due: due(27), status: 'unknown' },
      { id: 3, due: due(28), status: 'new' },
      { id: 4, due: null, status: 'draft' },
      { id: 5, due: due(20), status: 'new' },
      { id: 6, due: due(23), status: 'submitted' },
    ],
    preferences: {},
  };
}

test('counts open, urgent and submitted assignments', () => {
  assert.deepEqual(assignmentStats(snapshot(), now), { open: 5, urgent: 2, submitted: 1 });
});

test('counts are zero without assignments', () => {
  const zero = { open: 0, urgent: 0, submitted: 0 };
  assert.deepEqual(assignmentStats(null, now), zero);
  assert.deepEqual(assignmentStats({ assignments: [] }, now), zero);
});

test('hidden assignments are not counted', () => {
  const data = snapshot();
  data.preferences = { 1: { hidden: true }, 6: { hidden: true } };
  assert.deepEqual(assignmentStats(data, now), { open: 4, urgent: 1, submitted: 0 });
});
