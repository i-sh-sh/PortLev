import { isSubmitted } from './moodleData.js';
import { splitByHidden } from './moodleHidden.js';
import { assignmentsInRange, hasPassed } from './assignmentDates.js';

export const URGENT_DAYS = 7;

// Count the dashboard numbers from the local snapshot. Hidden assignments are skipped.
export function assignmentStats(snapshot, now = new Date(), hiddenIds = []) {
  const { visible: shown } = splitByHidden(snapshot?.assignments ?? [], hiddenIds);
  const open = shown.filter(a => !isSubmitted(a));
  return {
    open: open.length,
    urgent: assignmentsInRange(open, URGENT_DAYS, now).filter(a => !hasPassed(a, now)).length,
    submitted: shown.length - open.length,
  };
}
