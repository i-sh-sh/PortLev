import { completed } from './moodleData.js';
import { assignmentsInRange } from './assignmentDates.js';

export const URGENT_DAYS = 7;

// Count the dashboard numbers from the local snapshot. Hidden assignments are skipped.
export function assignmentStats(snapshot, now = new Date()) {
  const preferences = snapshot?.preferences;
  const shown = (snapshot?.assignments ?? []).filter(a => !preferences?.[a.id]?.hidden);
  const open = shown.filter(a => !completed(a, preferences));
  return {
    open: open.length,
    urgent: assignmentsInRange(open, URGENT_DAYS, now).length,
    submitted: shown.length - open.length,
  };
}
