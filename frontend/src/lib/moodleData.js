// Local snapshots contain imported data only, never Moodle credentials.
export const key = uid => `portlev:moodle:${uid}`;
export function loadMoodle(uid) {
  try { return JSON.parse(localStorage.getItem(key(uid))) || null; } catch { return null; }
}
export function saveMoodle(uid, snapshot) {
  localStorage.setItem(key(uid), JSON.stringify(snapshot));
  window.dispatchEvent(new Event('moodle-changed'));
}
export function removeMoodle(uid) {
  localStorage.removeItem(key(uid));
  window.dispatchEvent(new Event('moodle-changed'));
}
export const isSubmitted = a => a.status === 'submitted';
