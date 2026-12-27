import assert from 'node:assert/strict';
import test from 'node:test';
import { applyOverrides, changedFields, localDateTime } from '../src/lib/assignmentOverrides.js';

test('edits overlay only personal fields without changing imported Moodle data', () => {
  const original = { assignments: [{ id: 1, name: 'Moodle', due: 123, status: 'new' }, { id: 2, name: 'Other' }] };
  const result = applyOverrides(original, { '1': { name: 'Personal', due: null, status: 'submitted' } });
  assert.equal(result.assignments[0].name, 'Personal');
  assert.equal(result.assignments[0].due, null);
  assert.equal(result.assignments[0].status, 'new');
  assert.equal(original.assignments[0].name, 'Moodle');
  assert.equal(original.assignments[0].due, 123);
  assert.equal(result.assignments[1], original.assignments[1]);
  assert.deepEqual(applyOverrides(original, {}), original);
});

test('name-only edit allows the next Moodle date to show and survives reimport', () => {
  const overrides = { '1': { name: 'Personal' } };
  for (const due of [100, 200]) {
    const result = applyOverrides({ assignments: [{ id: 1, name: 'Moodle', due }] }, overrides);
    assert.equal(result.assignments[0].name, 'Personal');
    assert.equal(result.assignments[0].due, due);
  }
});

test('save only changed fields and preserve untouched Moodle seconds', () => {
  const original = { name: 'Moodle', due: new Date(2026, 11, 20, 14, 30, 59).getTime() / 1000 };
  assert.deepEqual(changedFields(original, original.name, localDateTime(original.due)), {});
  assert.deepEqual(changedFields(original, 'Personal', localDateTime(original.due)), { name: 'Personal' });
  assert.deepEqual(changedFields(original, original.name, ''), { due: null });
  assert.equal(localDateTime(null), '');
  const input = '2026-12-21T15:45';
  assert.equal(changedFields(original, original.name, input).due, new Date(input).getTime() / 1000);
});
