// These are the conflicts returned by the last save attempt. A later save is
// always checked against the latest schedule on the server, including other tabs.
export function remainingConflicts(conflicts, start, end) {
  if (!start || !end || start >= end) return [];
  return conflicts.filter(lesson => start < lesson.end_time && lesson.start_time < end);
}
