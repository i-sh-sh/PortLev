// When the Moodle data refreshes by itself (עמית, #223).
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  isDue, lastUpdatedLabel, noteAttempt, noteSuccess, refreshTimes, requestRefresh, REFRESH_EVERY_MS, shouldAutoRefresh,
} from '../src/lib/moodleAutoRefresh.js';

const start = new Date(2026, 11, 22, 18).getTime();
let users = 0;
const newUser = () => `user-${++users}`; // the module keeps a copy in memory

function storage(t, { full = false } = {}) {
  const data = new Map();
  globalThis.localStorage = {
    getItem: k => data.get(k) ?? null,
    setItem: (k, v) => { if (full) throw new Error('quota'); data.set(k, v); },
  };
  t.after(() => { delete globalThis.localStorage; });
  return data;
}

test('due when never refreshed, and again after exactly half an hour', t => {
  storage(t);
  const uid = newUser();
  assert.equal(isDue(uid, start), true);
  noteSuccess(uid, start);
  assert.equal(isDue(uid, start), false);
  assert.equal(isDue(uid, start + REFRESH_EVERY_MS - 1), false);
  assert.equal(isDue(uid, start + REFRESH_EVERY_MS), true);
});

test('a failed attempt also waits half an hour, and keeps the last success time', t => {
  storage(t);
  const uid = newUser();
  noteSuccess(uid, start);
  const later = start + REFRESH_EVERY_MS;
  noteAttempt(uid, later);
  assert.equal(isDue(uid, later + 60_000), false);
  assert.deepEqual(refreshTimes(uid), { attemptedAt: later, succeededAt: start });
});

test('the last updated line: today, yesterday or a date, and nothing before a success', () => {
  const label = (...time) => lastUpdatedLabel(new Date(...time).getTime(), new Date(2027, 0, 1, 0, 5));
  assert.equal(label(2027, 0, 1, 0, 1), 'היום ב-00:01');
  assert.equal(label(2026, 11, 31, 23, 58), 'אתמול ב-23:58');
  assert.equal(label(2026, 11, 30, 9, 5), 'ב-30.12.2026 ב-09:05');
  assert.equal(lastUpdatedLabel(0), '');
});

test('a new login makes a refresh due at once', t => {
  storage(t);
  const uid = newUser();
  noteSuccess(uid, start);
  requestRefresh(uid);
  assert.equal(isDue(uid, start + 1000), true);
  assert.equal(refreshTimes(uid).succeededAt, start);
});

test('a refresh in another tab counts here too, but not for another user', t => {
  const data = storage(t);
  const uid = newUser();
  noteAttempt(uid, start - REFRESH_EVERY_MS);
  data.set(`portlev:moodle-refresh:${uid}`, JSON.stringify({ attemptedAt: start, succeededAt: start }));
  assert.equal(isDue(uid, start + 1000), false);
  assert.equal(isDue(newUser(), start + 1000), true);
});

test('full or damaged storage does not cause a refresh every minute', t => {
  storage(t, { full: true });
  const uid = newUser();
  noteAttempt(uid, start);
  assert.equal(isDue(uid, start + 60_000), false);

  const data = storage(t);
  const other = newUser();
  data.set(`portlev:moodle-refresh:${other}`, 'not json');
  assert.equal(isDue(other, start), true);
});

test('a clock that was moved back does not stop the refresh', t => {
  storage(t);
  const uid = newUser();
  noteSuccess(uid, start + 5 * REFRESH_EVERY_MS);
  assert.equal(isDue(uid, start), true);
});

test('runs only for a connected, imported, visible and online page that is not busy', t => {
  storage(t);
  const ready = { uid: newUser(), connected: true, imported: true, busy: false, visible: true, online: true, now: start };
  assert.equal(shouldAutoRefresh(ready), true);
  for (const change of [{ uid: undefined }, { connected: false }, { imported: false }, { busy: true }, { visible: false }, { online: false }]) {
    assert.equal(shouldAutoRefresh({ ...ready, ...change }), false, JSON.stringify(change));
  }
  noteSuccess(ready.uid, start);
  assert.equal(shouldAutoRefresh({ ...ready, now: start + 1000 }), false);
});
