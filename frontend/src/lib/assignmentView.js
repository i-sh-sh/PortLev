// What the assignments screen shows and in which order: urgency, filters, sorting and
// sections (עמית, #235). Pure functions: what counts as done is passed in by the caller.
import { assignmentsInRange } from './assignmentDates.js';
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

// Same 7-day window as the dashboard counter, so both always show the same number.
export function urgencyOf(assignment, done, now = new Date()) {
  if (done) return 'done';
  const days = daysLeft(assignment, now);
  if (days === null) return 'none';
  if (days < 0) return 'past';
  return days < URGENT_DAYS ? 'urgent' : 'later';
}

// Neutral wording for the past: Moodle often does not tell us if it was submitted.
export function dueLabel(assignment, now = new Date()) {
  const days = daysLeft(assignment, now);
  if (days === null || days < -30) return '';
  if (days === 0) return assignment.due * 1000 < now.getTime() ? 'המועד עבר היום' : 'היום';
  if (days === 1) return 'מחר';
  if (days === -1) return 'עבר אתמול';
  const count = Math.abs(days) === 2 ? 'יומיים' : `${Math.abs(days)} ימים`;
  return days > 0 ? `עוד ${count}` : `עבר לפני ${count}`;
}

export const defaultView = Object.freeze({
  query: '', courseId: '', term: '', days: 0, urgentOnly: false, sort: 'urgency', reverse: false,
});
// 'urgency' is the default screen: this week on top, the rest folded. 'due' is one full list by time.
export const sorts = { urgency: 'הכי דחופות לשבוע הקרוב', due: 'זמן (כל המטלות)', course: 'שם הקורס' };

export const activeFilters = view =>
  [view.query.trim(), view.courseId, view.term, view.days, view.urgentOnly].filter(Boolean).length;

// Drop saved choices that no longer fit, for example a course that was removed.
export function validView(saved, courses) {
  const view = { ...defaultView };
  for (const key of Object.keys(defaultView)) {
    if (typeof saved?.[key] === typeof defaultView[key]) view[key] = saved[key];
  }
  if (!Object.hasOwn(sorts, view.sort)) view.sort = defaultView.sort;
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
  done: { title: 'הוגשו', direction: -1 },
};
const urgencyOrder = ['urgent', 'later', 'none', 'past', 'done'];
// Reversed: the old ones first, then from the farthest date to the nearest.
const reversedOrder = ['past', 'later', 'urgent', 'none', 'done'];

// Split into titled sections. `open` is the starting state: only the first section by
// urgency, so the screen starts short, and everything once the student filters.
export function assignmentSections(assignments, view, { courses, isDone, now = new Date() }) {
  const turn = view.reverse ? -1 : 1;
  const narrowed = activeFilters(view) > 0;
  if (view.sort === 'course') {
    const sections = courses
      .map(course => ({
        key: `course-${course.id}`,
        title: courseTitle(course),
        items: assignments.filter(a => String(a.courseId) === String(course.id)).sort(byDue(1)),
        open: narrowed,
      }))
      .filter(section => section.items.length);
    return sections.sort((a, b) => turn * a.title.localeCompare(b.title, 'he'));
  }
  const groups = Object.fromEntries(urgencyOrder.map(key => [key, []]));
  for (const a of assignments) groups[urgencyOf(a, isDone(a), now)].push(a);
  const order = view.reverse ? reversedOrder : urgencyOrder;
  for (const key of order) groups[key].sort(byDue(turn * urgencySections[key].direction));
  // One list from the most urgent to the least (or back). Plain date order would start with old ones.
  if (view.sort === 'due') {
    return [{ key: 'all', title: 'כל המטלות', items: order.flatMap(key => groups[key]), open: true }];
  }
  return order
    .map((key, index) => ({
      key,
      title: urgencySections[key].title,
      items: groups[key],
      open: narrowed || index === 0,
    }))
    // The urgent section stays even when empty, to say there is nothing urgent.
    .filter(section => section.items.length || (section.key === 'urgent' && !narrowed));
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
