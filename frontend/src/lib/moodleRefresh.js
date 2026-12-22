// Refresh the imported Moodle data with the token already saved on the server (עמית, #222).
// The browser sends only the course ids that were chosen in the import, never a token.
import { loadMoodle, saveMoodle } from './moodleData.js';

const courseKey = snapshot => (snapshot?.courses ?? []).map(c => String(c.id)).sort().join(',');

export const canRefresh = snapshot => (snapshot?.courses?.length ?? 0) > 0;

// Join a fresh import with what is already saved, without losing what we know:
// - Moodle may not return every submission status in time ('unknown'), so keep the last known one.
// - In a partial answer, a course with no assignments may simply be missing, so keep its old ones.
export function mergeRefresh(previous, result) {
  const old = new Map(previous.assignments.map(a => [a.id, a]));
  const assignments = result.assignments.map(a => {
    const known = old.get(a.id)?.status;
    return a.status === 'unknown' && known ? { ...a, status: known } : a;
  });
  if (result.partial) {
    const received = new Set(result.assignments.map(a => a.courseId));
    assignments.push(...previous.assignments.filter(a => !received.has(a.courseId)));
  }
  return { ...previous, ...result, assignments, preferences: previous.preferences ?? {} };
}

// Returns true when new data was saved. A failed request throws and leaves the saved data as is.
export async function refreshImport(uid, post, isCurrent = () => true) {
  const before = loadMoodle(uid);
  if (!canRefresh(before)) return false;
  const result = await post('/api/moodle/import', { course_ids: before.courses.map(c => c.id) });
  // Read again: the student may have marked, hidden, re-imported or removed data meanwhile.
  const latest = loadMoodle(uid);
  if (!isCurrent() || !latest || courseKey(latest) !== courseKey(before)) return false;
  saveMoodle(uid, mergeRefresh(latest, result));
  return true;
}
