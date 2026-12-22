import assert from 'node:assert/strict';
import test from 'node:test';
import { hasHiddenCache, splitByHidden, loadHiddenIds, cacheHiddenIds } from '../src/lib/moodleHidden.js';

test('hidden ids persist when moodle returns new assignment data', () => {
  const hiddenIds = [42, 99];
  const first = [{ id: 42, status: 'new' }, { id: 43, status: 'new' }];
  const refreshed = [{ id: 42, status: 'submitted' }, { id: 44, status: 'new' }];
  assert.deepEqual(splitByHidden(first, hiddenIds), { visible: [first[1]], hidden: [first[0]] });
  assert.deepEqual(splitByHidden(refreshed, hiddenIds), { visible: [refreshed[1]], hidden: [refreshed[0]] });
  assert.deepEqual(splitByHidden(refreshed, [99]).visible, refreshed);
  assert.equal(refreshed[0].status, 'submitted');
});

test('cached hidden ids are isolated per user and do not touch imported data', t => {
  const data = new Map([['portlev:moodle:alice', '{"assignments":[{"id":42,"status":"submitted"}]}']]);
  const prior = Object.getOwnPropertyDescriptor(globalThis, 'localStorage');
  Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: {
    getItem: key => data.get(key) ?? null,
    setItem: (key, value) => data.set(key, value),
  } });
  t.after(() => {
    if (prior) Object.defineProperty(globalThis, 'localStorage', prior);
    else delete globalThis.localStorage;
  });
  assert.equal(hasHiddenCache('alice'), false);
  cacheHiddenIds('alice', [42]);
  cacheHiddenIds('bob', [43]);
  assert.deepEqual(loadHiddenIds('alice'), [42]);
  assert.deepEqual(loadHiddenIds('bob'), [43]);
  cacheHiddenIds('carol', []);
  assert.equal(hasHiddenCache('carol'), true); // an empty list is an answer too
  assert.equal(data.get('portlev:moodle:alice'), '{"assignments":[{"id":42,"status":"submitted"}]}');
});
