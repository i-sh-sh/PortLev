// What the assignments screen shows and in which order: urgency, filters, sorting and
// sections (עמית, #235). Pure functions: what counts as done is passed in by the caller.
import { assignmentsInRange, hasPassed } from './assignmentDates.js';
import { URGENT_DAYS } from './assignmentStats.js';
import { courseTerm, courseTitle } from './moodleSemester.js';

const DAY_MS = 24 * 60 * 60 * 1000;
const midnight = date => new Date(date.getFullYear(), date.getMonth(), date.getDate());

// Calendar days from today: 0 is today, negative has passed, null has no due date.
export function daysLeft(assignment, now = new Date()) {
  if (!assignment.due) return null;
  // Rounding absorbs the hour that daylight saving adds or removes.
  return Math.round((midnight(new Date(assignment.due * 1000)) - midnight(now)) / DAY_MS);
}

// Moodle's own answer, plus 'late'. In Moodle, 'draft' is work that was saved but never sent,
// and 'reopened' is a new attempt that the lecturer opened.
export const statusLabels = {
  submitted: 'הוגשה', new: 'לא הוגשה', late: 'באיחור', reopened: 'נפתחה להגשה מחדש',
  draft: 'ההגשה לא הושלמה', unknown: 'מצב הגשה לא ידוע',
};
// Late only when Moodle confirmed it was not submitted, so never for 'unknown' or a reopened one.
const isLate = (a, now) => ['new', 'draft'].includes(a.status) && hasPassed(a, now);
export function statusOf(assignment, now = new Date()) {
  if (isLate(assignment, now)) return 'late';
  return Object.hasOwn(statusLabels, assignment.status) ? assignment.status : 'unknown';
}
export const statusFilters = {
  missing: { label: 'עוד לא הוגשו', match: a => ['new', 'draft', 'reopened'].includes(a.status) },
  late: { label: 'באיחור', match: isLate },
  reopened: { label: 'הגשה מחדש', match: a => a.status === 'reopened' },
  draft: { label: 'ההגשה לא הושלמה', match: a => a.status === 'draft' },
  submitted: { label: 'הוגשו', match: a => a.status === 'submitted' },
  unknown: { label: 'לא ידוע', match: (a, now) => statusOf(a, now) === 'unknown' },
};
const OLD_DAYS = 30; // after a month a missed assignment moves out of the way

// Same 7-day window as the dashboard counter, so both always show the same number.
export function urgencyOf(assignment, done, now = new Date()) {
  if (done) return 'done';
  const days = daysLeft(assignment, now);
  if (days === null) return 'none';
  if (hasPassed(assignment, now)) return days < -OLD_DAYS ? 'old' : 'past';
  return days < URGENT_DAYS ? 'urgent' : 'later';
}

// Tag color: red up to 48 hours before the due time, orange later this week, green when far.
export function dueTone(assignment, now = new Date()) {
  const urgency = urgencyOf(assignment, false, now);
  if (urgency !== 'urgent') return urgency === 'later' ? 'far' : '';
  return assignment.due * 1000 - now.getTime() <= 2 * DAY_MS ? 'soon' : 'urgent';
}

// Neutral wording for the past; whether it is late is part of the submission status.
export function dueLabel(assignment, now = new Date()) {
  const days = daysLeft(assignment, now);
  if (days === null || days < -OLD_DAYS) return '';
  if (days === 0) return hasPassed(assignment, now) ? 'המועד עבר היום' : 'היום';
  if (days === 1) return 'מחר';
  if (days === -1) return 'עבר אתמול';
  const count = Math.abs(days) === 2 ? 'יומיים' : `${Math.abs(days)} ימים`;
  return days > 0 ? `בעוד ${count}` : `עבר לפני ${count}`;
}

export const defaultView = Object.freeze({
  query: '', courseId: '', term: '', status: '', days: 0, urgentOnly: false, sort: 'urgency', reverse: false,
});
export const isDefaultView = view => Object.keys(defaultView).every(key => view[key] === defaultView[key]);
// 'urgency' is the default screen: this week on top, the rest folded. 'due' is one full list by time.
export const sorts = { urgency: 'הכי דחופות לשבוע הקרוב', due: 'זמן (כל המטלות)', course: 'שם הקורס' };

export const activeFilters = view =>
  [view.query.trim(), view.courseId, view.term, view.status, view.days, view.urgentOnly].filter(Boolean).length;

// Drop saved choices that no longer fit, for example a course that was removed.
export function validView(saved, courses) {
  const view = { ...defaultView };
  for (const key of Object.keys(defaultView)) {
    if (typeof saved?.[key] === typeof defaultView[key]) view[key] = saved[key];
  }
  if (!Object.hasOwn(sorts, view.sort)) view.sort = defaultView.sort;
  if (!Object.hasOwn(statusFilters, view.status)) view.status = '';
  if (view.term && !courses.some(c => inTerm(c, view.term))) view.term = '';
  if (!courses.some(c => String(c.id) === view.courseId && inTerm(c, view.term))) view.courseId = '';
  return view;
}

// A term is either a whole year ('5787') or one semester ('5787.2').
export function inTerm(course, term) {
  if (!term) return true;
  const own = courseTerm(course);
  return !!own && (own.key === term || String(own.year) === term);
}

export function filterAssignments(assignments, view, { courses, isDone, now = new Date() }) {
  const byId = new Map(courses.map(c => [String(c.id), c]));
  const query = view.query.trim().toLowerCase();
  const inRange = view.days ? assignmentsInRange(assignments, view.days, now) : assignments;
  return inRange.filter(a => {
    const course = byId.get(String(a.courseId));
    return (!view.courseId || String(a.courseId) === view.courseId)
      && (!view.term || (course && inTerm(course, view.term)))
      && (!view.status || statusFilters[view.status].match(a, now))
      && (!view.urgentOnly || urgencyOf(a, isDone(a), now) === 'urgent')
      && (!query || `${a.name} ${course?.fullname ?? ''}`.toLowerCase().includes(query));
  });
}

const byName = (a, b) => a.name.localeCompare(b.name, 'he', { numeric: true });
// Assignments without a due date stay last in both directions.
const byDue = direction => (a, b) => {
  if (!a.due || !b.due) return (a.due ? 0 : 1) - (b.due ? 0 : 1) || byName(a, b);
  return direction * (a.due - b.due) || byName(a, b);
};

const urgencySections = {
  urgent: { title: 'הכי דחופות לשבוע הקרוב', direction: 1 },
  later: { title: 'בהמשך', direction: 1 },
  none: { title: 'בלי מועד הגשה', direction: 1 },
  past: { title: 'המועד עבר', direction: -1 },
  old: { title: 'ישנות, לפני יותר מחודש', direction: -1 },
  done: { title: 'הוגשו', direction: -1 },
};
const urgencyOrder = ['urgent', 'later', 'none', 'past', 'old', 'done'];
// Reversed: the old ones first, then from the farthest date to the nearest.
const reversedOrder = ['old', 'past', 'later', 'urgent', 'none', 'done'];

function groupByUrgency(assignments, { isDone, now }, turn = 1) {
  const groups = Object.fromEntries(urgencyOrder.map(key => [key, []]));
  for (const a of assignments) groups[urgencyOf(a, isDone(a), now)].push(a);
  for (const key of urgencyOrder) groups[key].sort(byDue(turn * urgencySections[key].direction));
  return groups;
}

// Split into titled sections. `open` is the starting state: only the first section by
// urgency, so the screen starts short, and everything once the student filters.
export function assignmentSections(assignments, view, { courses, isDone, now = new Date() }) {
  const turn = view.reverse ? -1 : 1;
  const narrowed = activeFilters(view) > 0;
  if (view.sort === 'course') {
    const mostUrgentFirst = list => {
      const groups = groupByUrgency(list, { isDone, now });
      return urgencyOrder.flatMap(key => groups[key]);
    };
    const sections = courses
      .map(course => ({
        key: `course-${course.id}`,
        title: courseTitle(course),
        items: mostUrgentFirst(assignments.filter(a => String(a.courseId) === String(course.id))),
        open: narrowed,
      }))
      .filter(section => section.items.length)
      .sort((a, b) => turn * a.title.localeCompare(b.title, 'he'));
    // Never drop an assignment only because its course is missing from the import.
    const known = new Set(courses.map(course => String(course.id)));
    const rest = assignments.filter(a => !known.has(String(a.courseId)));
    if (rest.length) sections.push({ key: 'course-other', title: 'קורסים אחרים', items: mostUrgentFirst(rest), open: narrowed });
    return sections;
  }
  const groups = groupByUrgency(assignments, { isDone, now }, turn);
  const order = view.reverse ? reversedOrder : urgencyOrder;
  // One list from the most urgent to the least (or back). Plain date order would start with old ones.
  if (view.sort === 'due') {
    return [{ key: 'all', title: 'כל המטלות', items: order.flatMap(key => groups[key]), open: true }];
  }
  return order
    // The urgent section stays even when empty, to say there is nothing urgent.
    .filter(key => groups[key].length || (key === 'urgent' && !narrowed))
    .map((key, index) => ({
      key,
      title: urgencySections[key].title,
      items: groups[key],
      open: narrowed || index === 0,
    }));
}

// Years and semesters that exist in the imported courses, newest first.
export function termOptions(courses) {
  const years = new Map();
  for (const course of courses) {
    const term = courseTerm(course);
    if (!term) continue;
    if (!years.has(term.year)) years.set(term.year, { key: String(term.year), label: term.yearLabel, semesters: new Map() });
    years.get(term.year).semesters.set(term.key, { key: term.key, label: term.label });
  }
  return [...years.values()]
    .sort((a, b) => b.key - a.key)
    .map(year => ({ ...year, semesters: [...year.semesters.values()].sort((a, b) => b.key.localeCompare(a.key)) }));
}
