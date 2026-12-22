// Urgency, filters, sorting and sections of the assignments screen (עמית, #235).
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  activeFilters, assignmentSections, daysLeft, defaultView, dueLabel, dueTone, filterAssignments,
  isDefaultView, statusOf, termOptions, urgencyOf, validView,
} from '../src/lib/assignmentView.js';
import { assignmentStats } from '../src/lib/assignmentStats.js';
import { courseTerm, courseTitle, hebrewYear } from '../src/lib/moodleSemester.js';

const now = new Date(2026, 11, 22, 15);
const due = (day, hour = 23, minute = 59) => new Date(2026, 11, day, hour, minute).getTime() / 1000;
const courses = [
  { id: 1, fullname: '120221.2.5787 - אלגברה לינארית ב' },
  { id: 2, fullname: '150101.3.5786 - אוטומטים' },
  { id: 3, fullname: 'סדנה בלי קוד' },
];
const list = [
  { id: 1, courseId: 1, name: 'תרגיל 1', due: due(24), status: 'new' },
  { id: 2, courseId: 1, name: 'תרגיל 2', due: due(22), status: 'new' },
  { id: 3, courseId: 2, name: 'תרגיל 3', due: due(31), status: 'new' },
  { id: 4, courseId: 2, name: 'מבחן בית', due: due(10), status: 'unknown' },
  { id: 5, courseId: 3, name: 'סיכום', due: null, status: 'new' },
  { id: 6, courseId: 1, name: 'תרגיל 0', due: due(23), status: 'submitted' },
  { id: 7, courseId: 2, name: 'תרגיל ישן', due: due(1), status: 'new' },
];
const context = { courses, isDone: a => a.status === 'submitted', now };
const view = change => ({ ...defaultView, ...change });
const ids = change => filterAssignments(list, view(change), context).map(a => a.id);
const sections = change => assignmentSections(list, view(change), context)
  .map(s => [s.key, s.items.map(a => a.id), s.open]);

test('urgency counts calendar days: today through the next 7 days', () => {
  const at = (day, ...time) => urgencyOf({ due: due(day, ...time) }, false, now);
  assert.equal(at(21, 23, 59), 'past');
  assert.equal(at(22, 14, 59), 'past'); // passed earlier today
  assert.equal(at(22, 15, 1), 'urgent');
  assert.equal(at(28, 23, 59), 'urgent');
  assert.equal(at(29, 0, 0), 'later');
  assert.equal(urgencyOf({ due: null }, false, now), 'none');
  assert.equal(urgencyOf({ due: due(22) }, true, now), 'done');
});

test('late is a submission status, only when Moodle says it was not submitted', () => {
  const all = ['new', 'draft', 'reopened', 'unknown', 'submitted', 'something new'];
  const on = day => all.map(status => statusOf({ due: due(day), status }, now));
  assert.deepEqual(on(20), ['late', 'late', 'reopened', 'unknown', 'submitted', 'unknown']);
  assert.deepEqual(on(24), ['new', 'draft', 'reopened', 'unknown', 'submitted', 'unknown']);
  assert.equal(statusOf({ due: null, status: 'new' }, now), 'new');
});

test('a passed assignment becomes old after a month', () => {
  assert.equal(urgencyOf({ due: due(-8), status: 'new' }, false, now), 'past'); // 30 days ago
  assert.equal(urgencyOf({ due: due(-9), status: 'new' }, false, now), 'old');
});

test('the urgent section shows the same number as the dashboard counter', () => {
  const urgent = assignmentSections(list, defaultView, context).find(s => s.key === 'urgent');
  assert.equal(urgent.items.length, assignmentStats({ assignments: list }, now).urgent);
  const passedToday = { id: 9, courseId: 1, name: 'x', due: due(22, 9, 0), status: 'new' };
  assert.equal(assignmentStats({ assignments: [...list, passedToday] }, now).urgent, urgent.items.length);
});

test('days left are not shifted by daylight saving', () => {
  const start = new Date(2026, 2, 26, 12);
  assert.equal(daysLeft({ due: new Date(2026, 2, 29, 12).getTime() / 1000 }, start), 3);
  const autumn = new Date(2026, 9, 24, 12);
  assert.equal(daysLeft({ due: new Date(2026, 9, 26, 1).getTime() / 1000 }, autumn), 2);
});

test('due labels', () => {
  const label = (day, ...time) => dueLabel({ due: due(day, ...time) }, now);
  assert.equal(label(22), 'היום');
  assert.equal(label(22, 9, 0), 'המועד עבר היום');
  assert.equal(label(23), 'מחר');
  assert.equal(label(24), 'בעוד יומיים');
  assert.equal(label(27), 'בעוד 5 ימים');
  assert.equal(label(21), 'עבר אתמול');
  assert.equal(label(20), 'עבר לפני יומיים');
  assert.equal(label(-20), '');
  assert.equal(dueLabel({ due: null }, now), '');
});

test('tag color: red up to 48 hours, orange this week, green when far', () => {
  const tone = (day, ...time) => dueTone({ due: due(day, ...time) }, now); // now is 22.12 at 15:00
  assert.equal(tone(22, 15, 1), 'soon');
  assert.equal(tone(24, 15, 0), 'soon'); // exactly 48 hours
  assert.equal(tone(24, 15, 1), 'urgent');
  assert.equal(tone(28, 23, 59), 'urgent');
  assert.equal(tone(29, 0, 0), 'far');
  assert.equal(tone(21), ''); // passed
  assert.equal(dueTone({ due: null }, now), '');
});

test('by default only the urgent section is open, nearest first', () => {
  assert.deepEqual(sections(), [
    ['urgent', [2, 1], true], ['later', [3], false], ['none', [5], false],
    ['past', [4, 7], false], ['done', [6], false],
  ]);
});

test('reversed urgency starts with the oldest', () => {
  assert.deepEqual(sections({ reverse: true }).map(([key, items]) => [key, items]), [
    ['past', [7, 4]], ['later', [3]], ['urgent', [1, 2]], ['none', [5]], ['done', [6]],
  ]);
  assert.equal(sections({ reverse: true })[0][2], true);
});

test('by time: one open list from the most urgent to the least, and back', () => {
  assert.deepEqual(sections({ sort: 'due' }), [['all', [2, 1, 3, 5, 4, 7, 6], true]]);
  // Reversed: the old ones, then from the farthest date to the nearest. Submitted stay last.
  assert.deepEqual(sections({ sort: 'due', reverse: true }), [['all', [7, 4, 3, 1, 2, 5, 6], true]]);
});

test('sorting by course, both directions', () => {
  const byCourse = sections({ sort: 'course' });
  assert.deepEqual(byCourse.map(s => s[0]), ['course-2', 'course-1', 'course-3']);
  assert.deepEqual(byCourse[1][1], [2, 1, 6]); // most urgent first, submitted last
  assert.deepEqual(sections({ sort: 'course', reverse: true }).map(s => s[0]), ['course-3', 'course-1', 'course-2']);
  const lost = assignmentSections(list, view({ sort: 'course' }), { ...context, courses: courses.slice(0, 2) });
  assert.deepEqual(lost.at(-1).items.map(a => a.id), [5]); // its course is missing, still shown
});

test('the urgent section stays when empty, but not while filtering', () => {
  const quiet = [list[2]];
  assert.deepEqual(assignmentSections(quiet, defaultView, context).map(s => s.key), ['urgent', 'later']);
  const filtered = assignmentSections(quiet, view({ query: 'תרגיל' }), context);
  assert.deepEqual(filtered.map(s => [s.key, s.open]), [['later', true]]);
});

test('filters by course, term, range, urgency and text, also together', () => {
  assert.deepEqual(ids({ courseId: '2' }), [3, 4, 7]);
  assert.deepEqual(ids({ term: '5787.2' }), [1, 2, 6]);
  assert.deepEqual(ids({ term: '5786' }), [3, 4, 7]);
  assert.deepEqual(ids({ days: 1 }), [2]);
  assert.deepEqual(ids({ urgentOnly: true }), [1, 2]);
  assert.deepEqual(['missing', 'late', 'reopened', 'draft', 'submitted', 'unknown'].map(status => ids({ status })),
    [[1, 2, 3, 5, 7], [7], [], [], [6], [4]]);
  assert.deepEqual(ids({ query: ' אוטומטים ' }), [3, 4, 7]);
  assert.deepEqual(ids({ term: '5787', query: 'תרגיל 2' }), [2]);
  assert.equal(activeFilters(view({ term: '5787', query: ' ', sort: 'due' })), 1);
});

test('terms come only from the imported courses, newest first', () => {
  assert.deepEqual(termOptions(courses), [
    { key: '5787', label: 'תשפ"ז', semesters: [{ key: '5787.2', label: 'סמסטר א\' תשפ"ז' }] },
    { key: '5786', label: 'תשפ"ו', semesters: [{ key: '5786.3', label: 'סמסטר ב\' תשפ"ו' }] },
  ]);
  assert.equal(courseTerm(courses[2]), null);
  assert.equal(courseTitle(courses[0]), 'אלגברה לינארית ב');
  assert.equal(courseTitle(courses[2]), 'סדנה בלי קוד');
  assert.deepEqual([5775, 5776, 5780, 5790].map(hebrewYear), ['תשע"ה', 'תשע"ו', 'תש"פ', 'תש"צ']);
});

test('saved choices that no longer fit are dropped', () => {
  assert.deepEqual(validView(null, courses), defaultView);
  assert.equal(isDefaultView(validView({}, courses)), true);
  assert.equal(isDefaultView(view({ sort: 'due' })), false);
  assert.equal(isDefaultView(view({ courseId: '1' })), false);
  assert.deepEqual(validView({ courseId: '9', term: '5700', sort: 'toString', status: 'toString', days: 'x', extra: 1 }, courses), defaultView);
  const good = view({ courseId: '1', term: '5787.2', sort: 'due', reverse: true });
  assert.deepEqual(validView(good, courses), good);
  assert.equal(validView({ courseId: '2', term: '5787' }, courses).courseId, '');
});
