import test from 'node:test';
import assert from 'node:assert/strict';
import { remainingConflicts } from '../src/lib/scheduleConflicts.js';
import { sendRequest } from '../src/lib/apiTransport.js';

const conflict = { id: 'lesson-a', course_name: 'Course', date: '2027-01-03', start_time: '10:00', end_time: '12:00' };

test('conflict details survive transport and are separate from request-id errors', async t => {
  t.mock.method(globalThis, 'fetch', async () => new Response(JSON.stringify({ code: 'schedule_conflict', detail: 'חפיפה', conflicts: [conflict, null, { id: 'bad' }] }), { status: 409 }));
  await assert.rejects(sendRequest('/api/schedule/lessons', {}), error => {
    assert.equal(error.status, 409);
    assert.equal(error.code, 'schedule_conflict');
    assert.deepEqual(error.conflicts, [conflict]);
    return true;
  });
});

test('the warning clears for corrected/adjacent times and returns for another overlap', () => {
  assert.deepEqual(remainingConflicts([conflict], '11:00', '13:00'), [conflict]);
  assert.deepEqual(remainingConflicts([conflict], '12:00', '13:00'), []);
  assert.deepEqual(remainingConflicts([conflict], '09:00', '10:00'), []);
  assert.deepEqual(remainingConflicts([conflict], '12:00', '11:00'), []);
  assert.deepEqual(remainingConflicts([conflict], '10:00', '11:00'), [conflict]);
});
