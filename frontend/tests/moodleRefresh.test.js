// Refreshing the imported Moodle data with the token saved on the server (עמית, #222).
import test from 'node:test';
import assert from 'node:assert/strict';
import { canRefresh, mergeRefresh, refreshImport } from '../src/lib/moodleRefresh.js';
import { loadMoodle, saveMoodle, removeMoodle } from '../src/lib/moodleData.js';

const uid = 'user';
const snapshot = () => ({
  courses: [{ id: 10, fullname: 'A' }, { id: 20, fullname: 'B' }],
  assignments: [
    { id: 1, courseId: 10, name: 'one', due: 100, status: 'submitted' },
    { id: 2, courseId: 20, name: 'two', due: 200, status: 'new' },
  ],
  preferences: { 2: { hidden: true } },
  partial: false,
});
const answer = (assignments, partial = false) => ({ courses: snapshot().courses, assignments, partial });

function browser(t) {
  const storage = new Map();
  globalThis.localStorage = {
    getItem: k => storage.get(k) ?? null,
    setItem: (k, v) => storage.set(k, v),
    removeItem: k => storage.delete(k),
  };
  globalThis.window = new EventTarget();
  t.after(() => {
    delete globalThis.localStorage;
    delete globalThis.window;
  });
  saveMoodle(uid, snapshot());
}

test('new data replaces the old, and the student preferences stay', () => {
  const merged = mergeRefresh(snapshot(), answer([
    { id: 1, courseId: 10, name: 'one', due: 150, status: 'submitted' },
    { id: 2, courseId: 20, name: 'two', due: 200, status: 'submitted' },
    { id: 3, courseId: 20, name: 'three', due: 300, status: 'new' },
  ]));
  assert.deepEqual(merged.assignments.map(a => [a.id, a.due, a.status]),
    [[1, 150, 'submitted'], [2, 200, 'submitted'], [3, 300, 'new']]);
  assert.deepEqual(merged.preferences, { 2: { hidden: true } });
});

test('an assignment deleted in Moodle disappears', () => {
  const merged = mergeRefresh(snapshot(), answer([snapshot().assignments[0]]));
  assert.deepEqual(merged.assignments.map(a => a.id), [1]);
});

test('a status Moodle did not return in time keeps the last known one', () => {
  const merged = mergeRefresh(snapshot(), answer([
    { id: 1, courseId: 10, name: 'one', due: 100, status: 'unknown' },
    { id: 3, courseId: 10, name: 'three', due: 300, status: 'unknown' },
  ]));
  assert.deepEqual(merged.assignments.map(a => a.status), ['submitted', 'unknown']);
});

test('a partial answer keeps the assignments of a course that is missing from it', () => {
  const merged = mergeRefresh(snapshot(), answer([snapshot().assignments[0]], true));
  assert.deepEqual(merged.assignments.map(a => a.id), [1, 2]);
  assert.equal(merged.partial, true);
});

test('the request carries only the chosen course ids, never a token', async t => {
  browser(t);
  const calls = [];
  const saved = await refreshImport(uid, async (...args) => {
    calls.push(args);
    return answer(snapshot().assignments);
  });
  assert.equal(saved, true);
  assert.deepEqual(calls, [['/api/moodle/import', { course_ids: [10, 20] }]]);
});

test('a mark made while the refresh is running is kept', async t => {
  browser(t);
  await refreshImport(uid, async () => {
    saveMoodle(uid, { ...loadMoodle(uid), preferences: { 1: { completed: false } } });
    return answer(snapshot().assignments);
  });
  assert.deepEqual(loadMoodle(uid).preferences, { 1: { completed: false } });
});

test('a failed refresh leaves the saved data as it was', async t => {
  browser(t);
  await assert.rejects(refreshImport(uid, async () => { throw new Error('offline'); }));
  assert.deepEqual(loadMoodle(uid), snapshot());
});

test('the answer is dropped after logout, removal or a new course choice', async t => {
  browser(t);
  const fresh = answer([]);
  assert.equal(await refreshImport(uid, async () => fresh, () => false), false);
  assert.deepEqual(loadMoodle(uid), snapshot());

  const other = { ...snapshot(), courses: [{ id: 30 }], assignments: [] };
  assert.equal(await refreshImport(uid, async () => { saveMoodle(uid, other); return fresh; }), false);
  assert.deepEqual(loadMoodle(uid), other);

  assert.equal(await refreshImport(uid, async () => { removeMoodle(uid); return fresh; }), false);
  assert.equal(loadMoodle(uid), null);
});

test('nothing is sent when no courses were imported', async t => {
  browser(t);
  removeMoodle(uid);
  assert.equal(canRefresh(null), false);
  assert.equal(canRefresh({ courses: [] }), false);
  assert.equal(await refreshImport(uid, () => assert.fail('should not call the server')), false);
});
