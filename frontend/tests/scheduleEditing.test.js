import test from 'node:test';
import assert from 'node:assert/strict';
import { editableValues, lessonChanges } from '../src/lib/scheduleEditing.js';

test('editing loads the permanent lesson values and sends only changed fields', () => {
  const lesson = { course_name: 'Override', start_time: '10:00', end_time: '11:00', room: 'Override room',
    series_values: { course_name: 'Original', start_time: '09:00', end_time: '11:00', room: null } };
  const series = editableValues(lesson);
  assert.equal(series.course_name, 'Original');
  assert.deepEqual(lessonChanges(series, { ...series, start_time: '08:30', room: '  New room  ' }),
    { start_time: '08:30', room: 'New room' });
  assert.deepEqual(lessonChanges(series, series), {});
  const withRoom = { ...series, room: 'Old room' };
  assert.equal(lessonChanges(withRoom, { ...withRoom, room: ' ' }).room, null);
  assert.equal(editableValues({ course_name: 'Older lesson', start_time: '10:00', end_time: '11:00' }).course_name, 'Older lesson');
});
