import assert from 'node:assert/strict';
import test from 'node:test';
import { latestSemesterCourseIds } from '../src/lib/moodleSemester.js';

test('selects all courses from the newest year and semester, regardless of moodle id or list order', () => {
  const courses = [
    { id: 78362, fullname: '120221.2.5787 - algebra' },
    { id: 99999, fullname: '150015.3.5786 - data structures' },
    { id: 77797, fullname: '120304.1.5787 - logic' },
    { id: 78360, fullname: '151111.2.5787 - operating systems' },
    { id: 79517, fullname: '110102.2.5787 - religious studies' },
  ];
  assert.deepEqual(latestSemesterCourseIds(courses), [78362, 78360]);
});

test('a newer year takes precedence over the previous year semester b', () => {
  assert.deepEqual(latestSemesterCourseIds([
    { id: 1, shortname: '151101.3.5786' },
    { id: 2, shortname: '120304.1.5787' },
  ]), [2]);
});

test('ignores unrecognized codes and uses shortname when fullname has no code', () => {
  assert.deepEqual(latestSemesterCourseIds([
    { id: 1, fullname: 'general information' },
    { id: 2, fullname: 'course', shortname: '150101.2.5787' },
    { id: 3, fullname: '150101.4.5788 - invalid semester' },
    { id: 4, fullname: '150101.2.57870 - invalid year' },
  ]), [2]);
  assert.deepEqual(latestSemesterCourseIds([{ id: 1, fullname: 'general information' }]), []);
  assert.deepEqual(latestSemesterCourseIds([]), []);
});


test('religious studies does not affect the newest semester suggestion', () => {
  assert.deepEqual(latestSemesterCourseIds([
    { id: 1, shortname: '110102.2.5788' },
    { id: 2, fullname: '151111.2.5787 - operating systems' },
  ]), [2]);
  assert.deepEqual(latestSemesterCourseIds([{ id: 1, shortname: '110102.2.5788' }]), []);
});