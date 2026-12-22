import assert from 'node:assert/strict';
import test from 'node:test';
import { isSubmitted } from '../src/lib/moodleData.js';

test('submission status follows Moodle', () => {
  assert.equal(isSubmitted({ status: 'submitted' }), true);
  for (const status of ['new', 'draft', 'reopened', 'unknown']) {
    assert.equal(isSubmitted({ status }), false);
  }
});
