import assert from 'node:assert/strict';
import test from 'node:test';
import { assignmentStats } from '../src/lib/assignmentStats.js';
import { loadMoodle, saveMoodle } from '../src/lib/moodleData.js';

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
  };
}

// Same flow as the dashboard: every save fires moodle-changed and the numbers are read again.
function openDashboard(t) {
  const storage = new Map();
  globalThis.localStorage = {
    getItem: k => storage.get(k) ?? null,
    setItem: (k, v) => storage.set(k, v),
  };
  globalThis.window = new EventTarget();
  t.after(() => {
    delete globalThis.localStorage;
    delete globalThis.window;
  });
  const dashboard = { stats: null };
  window.addEventListener('moodle-changed', () => {
    dashboard.stats = assignmentStats(loadMoodle('user'), now);
  });
  saveMoodle('user', snapshot());
  return dashboard;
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
  assert.deepEqual(assignmentStats(data, now, [1, 6]), { open: 4, urgent: 1, submitted: 0 });
  assert.deepEqual(assignmentStats(data, now, [6]), { open: 5, urgent: 2, submitted: 0 });
});

test('submission status changes received from Moodle update the counts', t => {
  const dashboard = openDashboard(t);
  assert.deepEqual(dashboard.stats, { open: 5, urgent: 2, submitted: 1 });

  const submitted = loadMoodle('user');
  submitted.assignments[0].status = 'submitted';
  saveMoodle('user', submitted);
  assert.deepEqual(dashboard.stats, { open: 4, urgent: 1, submitted: 2 });

  const reopened = loadMoodle('user');
  reopened.assignments[0].status = 'reopened';
  saveMoodle('user', reopened);
  assert.deepEqual(dashboard.stats, { open: 5, urgent: 2, submitted: 1 });
});

test('a sync with a new assignment updates the counts', t => {
  const dashboard = openDashboard(t);
  const data = loadMoodle('user');
  data.assignments.push({ id: 7, due: due(24), status: 'new' });
  saveMoodle('user', data);
  assert.deepEqual(dashboard.stats, { open: 6, urgent: 3, submitted: 1 });
});
