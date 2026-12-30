import test from 'node:test';
import assert from 'node:assert/strict';
import { createUserDataCache } from '../src/lib/userDataCache.js';

function deferred() {
  let resolve, reject;
  const promise = new Promise((yes, no) => { resolve = yes; reject = no; });
  return { promise, resolve, reject };
}

test('startup and different pages share one request, then navigation reuses the answer', async () => {
  const pending = deferred();
  let calls = 0;
  let state;
  const cache = createUserDataCache(() => { calls++; return pending.promise; }, value => { state = value; });
  cache.reset('alice');
  const dashboard = cache.load('alice', 'schedule', '/schedule');
  const calendar = cache.load('alice', 'schedule', '/schedule');
  assert.equal(dashboard, calendar);
  await Promise.resolve();
  assert.equal(calls, 1);
  pending.resolve({ lessons: [{ id: 'new' }] });
  await dashboard;
  assert.equal(state.resources.schedule.ready, true);
  assert.equal((await cache.load('alice', 'schedule', '/schedule')).lessons[0].id, 'new');
  assert.equal(calls, 1);
});

test('refresh after a mutation wins over an older in-flight read and updates all consumers', async () => {
  const old = deferred(), fresh = deferred();
  const requests = [old, fresh];
  let state;
  const cache = createUserDataCache(() => requests.shift().promise, value => { state = value; });
  cache.reset('alice');
  const first = cache.load('alice', 'schedule', '/schedule');
  const second = cache.load('alice', 'schedule', '/schedule', true);
  await Promise.resolve();
  fresh.resolve({ lessons: [{ id: 'added-today' }] });
  await second;
  old.resolve({ lessons: [] });
  await first;
  assert.equal(state.resources.schedule.data.lessons[0].id, 'added-today');
  assert.equal(state.resources.schedule.loading, false);
});

test('logout, account change and logging back into the same account discard old responses', async () => {
  const old = deferred();
  let state;
  const cache = createUserDataCache(() => old.promise, value => { state = value; });
  cache.reset('alice');
  const first = cache.load('alice', 'overrides', '/overrides');
  await Promise.resolve();
  cache.reset();
  cache.reset('bob');
  assert.equal(await cache.load('alice', 'overrides', '/overrides'), null);
  cache.reset('alice');
  cache.set('alice', 'overrides', { overrides: { current: {} } });
  old.resolve({ overrides: { obsolete: {} } });
  assert.equal(await first, null);
  assert.deepEqual(state.resources.overrides.data, { overrides: { current: {} } });
});

test('preference writes invalidate pending reads and a failed refresh preserves useful data', async () => {
  const pending = deferred();
  let fail = false;
  let state;
  const cache = createUserDataCache(() => fail ? Promise.reject(new Error('offline')) : pending.promise,
    value => { state = value; });
  cache.reset('alice');
  const loading = cache.load('alice', 'hidden', '/hidden');
  await Promise.resolve();
  cache.set('alice', 'hidden', { hidden_ids: [42] });
  pending.resolve({ hidden_ids: [] });
  await loading;
  assert.deepEqual(state.resources.hidden.data.hidden_ids, [42]);
  fail = true;
  await assert.rejects(cache.load('alice', 'hidden', '/hidden', true));
  assert.equal(state.resources.hidden.ready, true);
  assert.deepEqual(state.resources.hidden.data.hidden_ids, [42]);
  assert.equal(state.resources.hidden.loading, false);
});

test('a failed initial load can be retried instead of caching an empty successful result', async () => {
  let fail = true;
  let state;
  const cache = createUserDataCache(async () => { if (fail) throw new Error('offline'); return { lessons: [] }; },
    value => { state = value; });
  cache.reset('alice');
  await assert.rejects(cache.load('alice', 'schedule', '/schedule'));
  assert.equal(state.resources.schedule.ready, false);
  fail = false;
  await cache.load('alice', 'schedule', '/schedule');
  assert.equal(state.resources.schedule.ready, true);
  assert.equal(state.resources.schedule.error, null);
});
