// hidden ids are stored on the server. keep a per-user copy for temporary network failures.
const cacheKey = uid => `portlev:moodle-hidden:${uid}`;

export function loadHiddenIds(uid) {
  try {
    const cached = JSON.parse(localStorage.getItem(cacheKey(uid)));
    return Array.isArray(cached) ? cached : [];
  } catch {
    return [];
  }
}

// False only before the first answer from the server in this browser.
export function hasHiddenCache(uid) {
  try { return localStorage.getItem(cacheKey(uid)) !== null; } catch { return false; }
}

export function cacheHiddenIds(uid, ids) {
  try { localStorage.setItem(cacheKey(uid), JSON.stringify(ids)); } catch { /* server remains the source of truth */ }
}

export function splitByHidden(assignments, hiddenIds) {
  const hiddenSet = new Set(hiddenIds);
  const visible = [];
  const hidden = [];
  for (const assignment of assignments) {
    (hiddenSet.has(assignment.id) ? hidden : visible).push(assignment);
  }
  return { visible, hidden };
}
